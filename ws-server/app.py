"""Authenticated, foreground-only chat transport. No chat history or presence broadcast."""
import asyncio
import base64
import hashlib
import hmac
import json
import os
import time
from fastapi import FastAPI, WebSocket, WebSocketDisconnect

app = FastAPI()
connections = {}
used = {}


def authenticate(ticket):
    key=os.environ.get("WS_AUTH_SECRET","")
    if len(key)<32 or not isinstance(ticket,str) or len(ticket)>2048:return None
    try:
        body,signature=ticket.split(".",1)
        expected=hmac.new(key.encode(),body.encode(),hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature,expected):return None
        data=json.loads(base64.urlsafe_b64decode(body))
        now=time.time()
        if not isinstance(data["phone"],str) or not data["phone"] or not now < data["exp"] <= now+121:return None
        for nonce,expiry in list(used.items()):
            if expiry<=now:used.pop(nonce,None)
        if data["nonce"] in used or len(used)>=10000:return None
        used[data["nonce"]]=data["exp"]
        return data["phone"]
    except (ValueError,TypeError,KeyError,AttributeError):return None


async def safe_send(ws,payload):
    try:
        await ws.send_json(payload)
        return True
    except Exception:return False


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept()
    uid=None
    try:
        first=await asyncio.wait_for(ws.receive_json(),timeout=8)
        uid=authenticate(first.get("ticket")) if isinstance(first,dict) and first.get("type")=="auth" else None
        if not uid:
            await ws.close(code=1008)
            return
        previous=connections.get(uid)
        connections[uid]=ws
        if previous and previous is not ws:
            try:await previous.close(code=1008)
            except Exception:pass
        await safe_send(ws,{"type":"hello","uid":uid})
        deadline=time.monotonic()+1800
        window=time.monotonic()
        count=0
        while time.monotonic()<deadline:
            data=await asyncio.wait_for(ws.receive_json(),timeout=max(.1,deadline-time.monotonic()))
            if not isinstance(data,dict):continue
            now=time.monotonic()
            if now-window>=5:window=now;count=0
            count+=1
            if count>40:
                await ws.close(code=1008)
                return
            kind=data.get("type")
            if kind=="ping":
                await safe_send(ws,{"type":"pong"})
                continue
            peer=data.get("to")
            if not isinstance(peer,str) or not peer or len(peer)>32 or peer==uid:continue
            target=connections.get(peer)
            if kind=="typing":
                if target:await safe_send(target,{"type":"typing","from":uid,"to":peer})
            elif kind in ("chat","message"):
                message=data.get("text")
                if not isinstance(message,str) or not message.strip() or len(message)>2000:continue
                payload={"type":"message","from":uid,"to":peer,"text":message.strip(),"ts":int(time.time())}
                delivered=bool(target and await safe_send(target,payload))
                await safe_send(ws,{"type":"sent_ack","to":peer,"delivered":delivered})
        await ws.close(code=1008)
    except (WebSocketDisconnect,asyncio.TimeoutError,ValueError,RuntimeError):
        try:await ws.close(code=1008)
        except Exception:pass
    finally:
        if uid and connections.get(uid) is ws:connections.pop(uid,None)
