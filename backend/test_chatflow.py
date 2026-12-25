"""End-to-end smoke test using a temporary SQLite file and two real WebSockets."""
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from urllib.error import HTTPError
from websockets.sync.client import connect


class ChatFlowTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        self.base = f"http://127.0.0.1:{port}"
        env = dict(os.environ, DATABASE_URL=f"sqlite:///{Path(temp.name) / 'test.db'}",
                   RENDER="", CHATFLOW_PRODUCTION="0", SECRET_KEY=secrets.token_urlsafe(48),
                   FRONTEND_ORIGIN=self.base)
        process = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app",
                                    "--port", str(port), "--log-level", "warning"],
                                   cwd=Path(__file__).parent, env=env)
        self.addCleanup(process.wait, 10)
        self.addCleanup(process.terminate)
        for _ in range(100):
            try:
                if self.request("/health/db")["database"] == "connected":
                    break
            except OSError:
                time.sleep(.1)
        else:
            self.fail("Server did not become ready")

    def request(self, path, token="", data=None, method=None, status=200):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        req = urllib.request.Request(self.base + path, json.dumps(data).encode() if data is not None else None,
                                     headers, method=method)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            res = opener.open(req, timeout=10)
        except HTTPError as exc:
            res = exc
        with res:
            self.assertEqual(status, res.status, path)
            return json.load(res)

    def register(self, name):
        data = {"username": name, "email": name + "@example.com", "password": "temporary-test"}
        account = self.request("/api/auth/register", data=data, status=201)
        qr = account["user"]["qr_uuid"]
        self.addCleanup((Path(__file__).parent / "app/static/qrcodes" / (qr + ".png")).unlink, missing_ok=True)
        return account["access_token"], account["user"]

    def listen(self, token):
        ws = self.enterContext(connect(self.base.replace("http:", "ws:") + "/api/ws", close_timeout=2))
        ws.send(token)
        self.event(ws, "ready")
        return ws

    def event(self, ws, kind):
        for _ in range(25):
            msg = json.loads(ws.recv(timeout=5))
            if msg["type"] == kind:
                return msg
        self.fail("Missing " + kind)

    def test_chat(self):
        self.request("/api/profile", status=401)
        a, alice = self.register("Alice")
        b, bob = self.register("Bobby")
        self.request("/api/message", a, {"receiver_id": alice["id"], "message": "self"}, status=400)
        self.request("/api/message", a, {"receiver_id": bob["id"], "message": "  "}, status=422)
        self.request("/api/scan-qr", a, {"qr_uuid": alice["qr_uuid"]}, status=400)
        self.assertEqual(self.request("/api/scan-qr", b, {"qr_uuid": alice["qr_uuid"]})["user"]["id"], alice["id"])
        first, second = self.listen(a), self.listen(b)
        first.send(json.dumps({"type": "typing", "receiver_id": bob["id"], "is_typing": True}))
        self.assertTrue(self.event(second, "typing")["is_typing"])
        first.send(json.dumps({"type": "message", "receiver_id": bob["id"], "message": "Hi 👋"}))
        message = self.event(second, "message")["data"]
        self.assertEqual(message["message"], "Hi 👋")
        self.assertEqual(self.request("/api/conversations", b)[0]["unread_count"], 1)
        self.request("/api/messages/1", b)
        self.assertEqual(self.event(first, "read_receipt")["reader_id"], bob["id"])
        target = "/api/message/" + str(message["id"])
        self.request(target, b, {"message": "edit"}, "PUT", 403)
        self.request(target, b, method="DELETE", status=403)
        self.request(target, a, {"message": "edited"}, "PUT")
        self.assertEqual(self.event(second, "message_edited")["data"]["message"], "edited")
        self.request(target, a, method="DELETE")
        self.assertEqual(self.event(second, "message_deleted")["data"]["id"], message["id"])
        second.close()
        for text in ["offline A", "offline B"]:
            self.request("/api/message", a, {"receiver_id": bob["id"], "message": text}, status=201)
        self.listen(b)
        latest = self.request("/api/messages/1?limit=1", b)
        self.assertEqual(latest[0]["message"], "offline B")
        self.assertEqual(self.request("/api/messages/1?limit=1&offset=1", b)[0]["message"], "offline A")
        self.assertEqual(self.request("/api/conversations", b)[0]["unread_count"], 0)


if __name__ == "__main__":
    unittest.main()
