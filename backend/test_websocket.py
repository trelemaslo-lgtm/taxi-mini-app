import importlib.util
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from werkzeug.serving import make_server
import db
import smart
import test_auth_helpers  # keeps tests away from the real database


class ChatTests(unittest.TestCase):
    def test_signed_chat_and_sender_identity(self):
        path=Path(__file__).resolve().parents[1]/"ws-server"/"app.py"
        spec=importlib.util.spec_from_file_location("smart_chat",path)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        database=patch.object(db,"DB_PATH",folder.name+"/chat.db");database.start();self.addCleanup(database.stop)
        from app import app
        backend=make_server("127.0.0.1",0,app,threaded=True)   # the chat server checks tickets over real HTTP
        threading.Thread(target=backend.serve_forever,daemon=True).start()
        self.addCleanup(backend.server_close);self.addCleanup(backend.shutdown)
        with patch.dict(os.environ,{"TELEGRAM_BOT_TOKEN":"test-token"}), \
             patch.object(module,"BACKEND_URL",f"http://127.0.0.1:{backend.server_port}"):
            client=TestClient(module.app)
            def rejected(ticket):
                with client.websocket_connect("/ws?uid=123") as ws:
                    ws.send_json({"type":"auth","ticket":ticket})
                    with self.assertRaises(WebSocketDisconnect):ws.receive_json()
            ticket=smart.ticket("123")
            with patch.object(smart.time,"time",return_value=1):expired=smart.ticket("123")
            for bad in ("fake","fake.fake","\u0451.\u0451",ticket[:-1]+("0" if ticket[-1]!="0" else "1"),expired,None,5):
                rejected(bad)
            with client.websocket_connect("/ws") as first:
                first.send_json({"type":"auth","ticket":ticket})
                self.assertEqual(first.receive_json()["uid"],"123")
                with client.websocket_connect("/ws") as second:
                    second.send_json({"type":"auth","ticket":smart.ticket("456")})
                    self.assertEqual(second.receive_json()["uid"],"456")
                    first.send_json({"type":"message","from":"999","to":"456","text":"hello"})
                    self.assertEqual(second.receive_json()["from"],"123")
                    self.assertTrue(first.receive_json()["delivered"])
                first.send_json({"type":"message","to":"456","text":"offline"})
                self.assertFalse(first.receive_json()["delivered"])
            rejected(ticket)   # already used
