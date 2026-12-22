"""Authenticated, foreground-only chat transport. It stores nothing: the backend keeps the messages."""
import asyncio
import json
import os
import time
import urllib.request
from fastapi import FastAPI, WebSocket, WebSocketDisconnect

app = FastAPI()
connections = {}
used = {}


BACKEND_URL=os.environ.get("BACKEND_URL","https://taxi-mini-app.onrender.com")


def verify(ticket):
    """The backend signed the ticket, so it also checks it; no secret is shared between the services."""
    request=urllib.request.Request(BACKEND_URL+"/api/chat/verify",data=json.dumps({"ticket":ticket}).encode(),
                                   headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(request,timeout=20) as response:
        return json.load(response)


async def authenticate(ticket):
    if not isinstance(ticket,str) or len(ticket)>2048:return None
    try:
        data=await asyncio.to_thread(verify,ticket)
        now=time.time()
        for nonce,expiry in list(used.items()):
            if expiry<=now:used.pop(nonce,None)
        if data["nonce"] in used or len(used)>=10000:return None   # a ticket works once
        used[data["nonce"]]=data["exp"]
        return data["phone"]
    except (OSError,ValueError,KeyError):return None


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
        uid=await authenticate(first.get("ticket")) if isinstance(first,dict) and first.get("type")=="auth" else None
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
