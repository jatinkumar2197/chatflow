"""Persist writes before broadcasting. No database session spans an idle socket."""
import asyncio
import time
from typing import Annotated
from anyio import from_thread
from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect, Query
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from .. import schemas, crud, models
from ..database import get_db, SessionLocal
from ..dependencies import get_current_user, authenticated_user
from ..auth import decode_access_token
from ..websocket import manager

router = APIRouter(prefix="/api", tags=["Chat"])
Me = Annotated[models.User, Depends(get_current_user)]
DB = Annotated[Session, Depends(get_db)]


async def publish(sender, receiver, event):
    await asyncio.gather(manager.send_to_user(sender, event), manager.send_to_user(receiver, event))


@router.get("/conversations", response_model=list[schemas.ConversationSummary])
def list_conversations(current_user: Me, db: DB):
    return crud.get_conversations_list(db, current_user.id)


def mark_read(db, reader, sender):
    if crud.mark_messages_read(db, reader_id=reader, sender_id=sender):
        from_thread.run(manager.send_to_user, sender, {"type": "read_receipt", "reader_id": reader})
        from_thread.run(manager.send_to_user, reader, {"type": "seen", "sender_id": sender})


@router.get("/messages/{user_id}", response_model=list[schemas.MessageOut])
def get_messages(user_id: int, current_user: Me, db: DB,
                 limit: int = Query(100, ge=1, le=200), offset: int = Query(0, ge=0)):
    if not db.get(models.User, user_id):
        raise HTTPException(404, "User not found")
    if offset == 0:
        mark_read(db, current_user.id, user_id)
    return crud.get_conversation(db, current_user.id, user_id, limit, offset)


def save_message(db, sender, msg):
    if sender == msg.receiver_id:
        raise HTTPException(400, "Cannot message yourself")
    if not db.get(models.User, msg.receiver_id):
        raise HTTPException(404, "Recipient not found")
    obj = crud.create_message(db, sender, msg)
    return schemas.MessageOut.model_validate(obj).model_dump(mode="json")


@router.post("/message", response_model=schemas.MessageOut, status_code=201)
def send_message(msg_in: schemas.MessageCreate, current_user: Me, db: DB):
    sender = current_user.id
    data = save_message(db, sender, msg_in)
    db.close()
    from_thread.run(publish, sender, msg_in.receiver_id, {"type": "message", "data": data})
    return data


def owned(db, message_id, user_id):
    message = db.get(models.Message, message_id)
    if not message or message.is_deleted:
        raise HTTPException(404, "Message not found")
    if message.sender_id != user_id:
        raise HTTPException(403, "You can only change your own messages")
    return message


@router.put("/message/{message_id}", response_model=schemas.MessageOut)
def edit_message(message_id: int, update: schemas.MessageUpdate, current_user: Me, db: DB):
    message = owned(db, message_id, current_user.id)
    updated = crud.edit_message(db, message, update.message)
    data = schemas.MessageOut.model_validate(updated).model_dump(mode="json")
    db.close()
    from_thread.run(publish, data["sender_id"], data["receiver_id"], {"type": "message_edited", "data": data})
    return data


@router.delete("/message/{message_id}")
def delete_message(message_id: int, current_user: Me, db: DB):
    message = owned(db, message_id, current_user.id)
    sender, receiver = message.sender_id, message.receiver_id
    crud.delete_message(db, message)
    from_thread.run(publish, sender, receiver, {"type": "message_deleted", "data": {"id": message_id}})
    return {"detail": "Message deleted"}


def identify(token):
    with SessionLocal() as db:
        user = authenticated_user(db, token)
        return user.id if user else None


def set_presence(uid, online):
    with SessionLocal() as db:
        user = db.get(models.User, uid)
        if user:
            crud.update_user_status(db, user, online)


def handle_write(uid, event):
    with SessionLocal() as db:
        if event["type"] == "message":
            msg = schemas.MessageCreate.model_validate(event)
            data = save_message(db, uid, msg)
            db.close()
            from_thread.run(publish, uid, msg.receiver_id, {"type": "message", "data": data})
        elif event["type"] == "read" and type(event.get("sender_id")) is int:
            mark_read(db, uid, event["sender_id"])
        elif event["type"] == "delivered" and type(event.get("id")) is int:
            msg = db.get(models.Message, event["id"])
            if msg and msg.receiver_id == uid and not msg.is_delivered:
                sender = msg.sender_id
                msg.is_delivered = True
                db.commit()
                from_thread.run(manager.send_to_user, sender, {"type": "delivered", "id": event["id"]})


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    try:
        # First frame carries the bearer token, keeping it out of HTTP access logs.
        token = await asyncio.wait_for(websocket.receive_text(), timeout=10)
        claims = decode_access_token(token)
        uid = await run_in_threadpool(identify, token) if claims else None
        if not uid:
            await websocket.close(code=1008)
            return
    except (TimeoutError, WebSocketDisconnect):
        return
    await manager.connect(uid, websocket)
    try:
        await run_in_threadpool(set_presence, uid, True)
        await websocket.send_json({"type": "ready"})
        await manager.broadcast_presence(uid, True)
        while True:
            try:
                lifetime = claims["exp"] - time.time()
                event = await asyncio.wait_for(websocket.receive_json(), lifetime)
                if not isinstance(event, dict):
                    continue
                action = event.get("type")
                if action == "typing" and type(event.get("receiver_id")) is int:
                    await manager.send_to_user(event["receiver_id"], {
                        "type": "typing", "sender_id": uid, "is_typing": bool(event.get("is_typing"))
                    })
                elif action in ("message", "read", "delivered"):
                    await run_in_threadpool(handle_write, uid, event)
            except (ValueError, HTTPException):
                await websocket.send_json({"type": "error", "detail": "Invalid chat event"})
    except TimeoutError:
        await websocket.close(code=1008)
    except WebSocketDisconnect:
        pass
    finally:
        manager.disconnect(uid, websocket)
        if not manager.is_online(uid):
            await run_in_threadpool(set_presence, uid, False)
            await manager.broadcast_presence(uid, False)
