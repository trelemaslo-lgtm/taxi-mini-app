import importlib.util
import os
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
import smart


class ChatTests(unittest.TestCase):
    def test_signed_chat_and_sender_identity(self):
        path=Path(__file__).resolve().parents[1]/"ws-server"/"app.py"
        spec=importlib.util.spec_from_file_location("smart_chat",path)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        with patch.dict(os.environ,{"WS_AUTH_SECRET":"x"*40}):
            client=TestClient(module.app)
            with client.websocket_connect("/ws?uid=123") as ws:
                ws.send_json({"type":"auth","ticket":"fake"})
                with self.assertRaises(WebSocketDisconnect):ws.receive_json()
            ticket=smart.ticket("123")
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
            with client.websocket_connect("/ws") as ws:
                ws.send_json({"type":"auth","ticket":ticket})
                with self.assertRaises(WebSocketDisconnect):ws.receive_json()
