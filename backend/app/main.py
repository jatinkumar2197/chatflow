"""Serve the API and, if built, the React app on a single origin."""
import logging
import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError, IntegrityError
from starlette.concurrency import run_in_threadpool
from .database import Base, engine, ROOT, FRONTEND, HOSTED
from .routers import auth, users, chat


@asynccontextmanager
async def lifespan(app):
    for attempt in range(3):
        try:
            await run_in_threadpool(Base.metadata.create_all, bind=engine)
            break
        except SQLAlchemyError as exc:
            logging.error("Database startup failed (%s). Check public host, port, database and credentials.",
                          type(exc).__name__)
            if attempt == 2:
                raise RuntimeError("ChatFlow database unavailable") from None
            await asyncio.sleep(2 ** attempt)
    try:
        yield
    finally:
        engine.dispose()


app = FastAPI(title="ChatFlow API", lifespan=lifespan)
origins = [FRONTEND] if HOSTED else [FRONTEND, "http://localhost:5173", "http://127.0.0.1:5173"]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"])
app.mount("/static", StaticFiles(directory=ROOT / "app/static"), name="static")
for module in (auth, users, chat):
    app.include_router(module.router)


@app.exception_handler(SQLAlchemyError)
async def db_error(request, exc):
    if isinstance(exc, IntegrityError):
        return JSONResponse({"detail": "This record conflicts with an existing one."}, status_code=409)
    return JSONResponse({"detail": "Database unavailable. Retry shortly."}, status_code=503)


@app.get("/health")
@app.get("/health/db")
def health():
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status": "healthy", "database": "connected"}


dist = ROOT.parent / "frontend/dist"
if (dist / "index.html").is_file():
    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str):
        if path.split("/")[0] in {"api", "static", "assets"}:
            raise HTTPException(404)
        return FileResponse(dist / "index.html", headers={"Cache-Control": "no-cache"})
else:
    @app.get("/")
    def root():
        return {"service": "ChatFlow API", "status": "ok"}
