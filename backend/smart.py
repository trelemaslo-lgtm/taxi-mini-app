"""SMART account binding, signed chat tickets and ride controls."""
import base64
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import requests

import db


def init():
    with db.get_conn() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS account_bindings (
          telegram_id TEXT PRIMARY KEY, phone TEXT UNIQUE NOT NULL,
          canonical TEXT UNIQUE NOT NULL, driver_allowed INTEGER NOT NULL DEFAULT 0,
          approved_at INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS binding_requests (
          telegram_id TEXT PRIMARY KEY, phone TEXT NOT NULL, driver_requested INTEGER NOT NULL,
          requested_at INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS smart_rides (
          order_id TEXT PRIMARY KEY, kind TEXT NOT NULL, details TEXT NOT NULL DEFAULT '',
          pin TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS ride_locations (
          order_id TEXT PRIMARY KEY, lat REAL NOT NULL, lng REAL NOT NULL,
          accuracy REAL NOT NULL, updated_at INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS safety_alerts (
          id TEXT PRIMARY KEY, order_id TEXT NOT NULL, actor_phone TEXT NOT NULL,
          message TEXT NOT NULL, created_at INTEGER NOT NULL, acknowledged_at INTEGER
        );
        CREATE TABLE IF NOT EXISTS telegram_notify (
          telegram_id TEXT PRIMARY KEY, driver INTEGER NOT NULL, enabled INTEGER NOT NULL
        );
        """)


def binding(tg):
    with db.get_conn() as conn:
        row = conn.execute("SELECT * FROM account_bindings WHERE telegram_id=?", (tg,)).fetchone()
        return dict(row) if row else None


def canonical_phone(phone):
    if not isinstance(phone,str) or not re.fullmatch(r"\+?[0-9 ()-]{7,25}",phone):
        return None
    digits = re.sub(r"\D","",phone)
    return digits if 7 <= len(digits) <= 15 else None


def bound_phone(phone):
    """The approved account's own spelling of this number, or the input if unknown."""
    canonical = canonical_phone(phone)
    if not canonical:
        return phone
    with db.get_conn() as conn:
        row = conn.execute("SELECT phone FROM account_bindings WHERE canonical=?", (canonical,)).fetchone()
        return row["phone"] if row else phone


def request_binding(tg, phone, driver):
    with db.get_conn() as conn:
        conn.execute("""INSERT INTO binding_requests VALUES(?,?,?,?)
            ON CONFLICT(telegram_id) DO UPDATE SET phone=excluded.phone,
            driver_requested=excluded.driver_requested, requested_at=excluded.requested_at""",
            (tg, phone, int(driver), db.now_ts()))


def requests_list():
    with db.get_conn() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM binding_requests ORDER BY requested_at DESC LIMIT 200")]


def approve(tg, phone, driver):
    # Admin explicitly verifies phone ownership and driver eligibility outside app.
    # Never reassign an existing binding or silently merge legacy phone identities.
    canonical = canonical_phone(phone)
    if not canonical:
        return False
    with db.get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute("SELECT * FROM account_bindings WHERE telegram_id=? OR canonical=? OR phone=?",
                                (tg,canonical,phone)).fetchall()
        if existing and (len(existing)!=1 or existing[0]["telegram_id"]!=tg or existing[0]["phone"]!=phone):
            return False
        conn.execute("""INSERT INTO account_bindings VALUES(?,?,?,?,?)
             ON CONFLICT(telegram_id) DO UPDATE SET driver_allowed=excluded.driver_allowed""",
             (tg,phone,canonical,int(driver),db.now_ts()))
        conn.execute("DELETE FROM binding_requests WHERE telegram_id=?", (tg,))
        if not driver:
            conn.execute("UPDATE driver_profiles SET verified=0 WHERE phone=?", (phone,))
        return True


def bind_verified(tg, phone):
    """Bind a Telegram-signed number; the user picks passenger or driver freely.

    Never takes over another account's number, and never reopens a driver role an admin closed."""
    canonical = canonical_phone(phone)
    with db.get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute("SELECT * FROM account_bindings WHERE telegram_id=? OR canonical=?",
                                (tg,canonical)).fetchall()
        if existing:
            same = len(existing)==1 and existing[0]["telegram_id"]==tg and existing[0]["canonical"]==canonical
            return dict(existing[0]) if same else None
        conn.execute("INSERT INTO account_bindings VALUES(?,?,?,1,?)", (tg,phone,canonical,db.now_ts()))
        conn.execute("DELETE FROM binding_requests WHERE telegram_id=?", (tg,))
        return dict(conn.execute("SELECT * FROM account_bindings WHERE telegram_id=?", (tg,)).fetchone())


def _ticket_signature(body):
    key=hmac.new(os.environ["TELEGRAM_BOT_TOKEN"].strip().encode(),b"chat-ticket",hashlib.sha256).digest()
    return hmac.new(key,body.encode(),hashlib.sha256).hexdigest()


def ticket(phone):
    body=base64.urlsafe_b64encode(json.dumps({"phone":phone,"exp":int(time.time())+120,"nonce":secrets.token_hex(16)},separators=(",",":")).encode()).decode()
    return body+"."+_ticket_signature(body)


def check_ticket(value):
    """The chat server asks this, so it needs no secret of its own."""
    try:
        body,signature=value.split(".",1)
        if not hmac.compare_digest(signature.encode(),_ticket_signature(body).encode()):return None
        data=json.loads(base64.urlsafe_b64decode(body))
        return data if data["exp"]>time.time() else None
    except (AttributeError,KeyError,ValueError):return None


def create_ride(order_id, kind, details):
    with db.get_conn() as conn:
        conn.execute("INSERT INTO smart_rides VALUES(?,?,?,?,0)",(order_id,kind,details,f"{secrets.randbelow(1000000):06d}"))


def ride_data(order_id, phone):
    order=db.get_order(order_id)
    if not order or phone not in (order["client_phone"],order["driver_phone"]):return None
    with db.get_conn() as conn:
        row=conn.execute("SELECT * FROM smart_rides WHERE order_id=?",(order_id,)).fetchone()
        loc=conn.execute("SELECT lat,lng,accuracy,updated_at FROM ride_locations WHERE order_id=? AND updated_at>=?",(order_id,db.now_ts()-45)).fetchone()
        coded=bool(row) and row["kind"]!="delivery"   # a parcel changes hands without a code
        result={"order_id":order_id,"status":order["status"],"kind":row["kind"] if row else "ride",
                "details":row["details"] if row and (phone==order["client_phone"] or order["status"] in ("accepted","on_the_way","done")) else "",
                "pin_required":coded,"pin_locked":coded and row["attempts"]>=5,
                "location":dict(loc) if loc and order["status"] in ("accepted","on_the_way") else None}
        if coded and phone==order["client_phone"] and order["status"]=="accepted":
            result["pin"]=row["pin"]
        return result


def start_ride(order_id, driver, pin):
    with db.get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        order=conn.execute("SELECT * FROM ride_orders WHERE id=? AND driver_phone=? AND status='accepted'",(order_id,driver)).fetchone()
        if not order:return "conflict"
        row=conn.execute("SELECT * FROM smart_rides WHERE order_id=?",(order_id,)).fetchone()
        parcel=bool(row) and row["kind"]=="delivery"
        if row and not parcel:
            if row["attempts"]>=5:return "pin_locked"
            if not isinstance(pin,str) or not hmac.compare_digest(row["pin"],pin):
                conn.execute("UPDATE smart_rides SET attempts=attempts+1 WHERE order_id=?",(order_id,))
                return "invalid_pin"
        conn.execute("UPDATE ride_orders SET status='on_the_way',updated_at=? WHERE id=?",(db.now_ts(),order_id))
        conn.execute("INSERT INTO order_events(order_id,event_type,actor_phone,payload,created_at) VALUES(?,?,?,?,?)",
                     (order_id,"on_the_way",driver,"",db.now_ts()))
        if parcel:notify(conn,order["client_phone"],"Posilka yo‘lda",route_text(order["from_place"],order["to_place"])+". Posilkangizni olib ketishdi.","parcels")
        else:notify(conn,order["client_phone"],"Safar boshlandi","Haydovchi safarni boshladi.")
        return "ok"


_telegram=ThreadPoolExecutor(max_workers=4,thread_name_prefix="telegram")


def deliver(chat_ids, text, screen=""):
    """Send in the background: a slow Telegram must not slow the app down."""
    for chat_id in chat_ids:
        _telegram.submit(_send,chat_id,text,screen)


def telegram_url(method):
    return f"https://api.telegram.org/bot{os.environ.get('TELEGRAM_BOT_TOKEN','').strip()}/{method}"


def app_button(screen=""):
    app_url=os.environ.get("FRONTEND_URL","https://taxi-frontend-j5s5.onrender.com/")+(f"?open={screen}" if screen else "")
    return {"text":"Ilovani ochish","web_app":{"url":app_url}}


def telegram_later(method, data):
    _telegram.submit(_call,method,data)


def _send(chat_id, text, screen=""):
    _call("sendMessage",{"chat_id":chat_id,"text":text,"link_preview_options":{"is_disabled":True},
                         "reply_markup":{"inline_keyboard":[[app_button(screen)]]}})


def _call(method, message):
    for _ in range(2):
        try:
            r=requests.post(telegram_url(method),json=message,timeout=10)
            if r.status_code==429:   # Telegram asks to slow down
                time.sleep(min(int(r.json()["parameters"]["retry_after"]),30))
                continue
            if not r.ok and r.status_code!=403:   # 403: the user has not allowed the bot to write
                logging.warning("Telegram refused a message: HTTP %s",r.status_code)
        except (requests.RequestException,KeyError,ValueError) as e:
            logging.warning("Telegram message failed: %s",type(e).__name__)   # the full error contains the token
        return


def set_notify(tg, driver, enabled):
    with db.get_conn() as conn:
        conn.execute("""INSERT INTO telegram_notify VALUES(?,?,?) ON CONFLICT(telegram_id)
            DO UPDATE SET driver=excluded.driver,enabled=excluded.enabled""",(tg,int(driver),int(enabled)))


def notify(conn, phone, title, body, screen=""):
    if phone:
        conn.execute("INSERT INTO notifications(id,user_phone,title,body,read,created_at) VALUES(?,?,?,?,0,?)",
                     (uuid.uuid4().hex,phone,title,body,db.now_ts()))
        deliver([r["telegram_id"] for r in conn.execute("""SELECT a.telegram_id FROM account_bindings a
            LEFT JOIN telegram_notify n ON n.telegram_id=a.telegram_id
            WHERE a.phone=? AND COALESCE(n.enabled,1)=1""",(phone,))],f"{title}\n{body}",screen)


def plain_text(value, limit):
    """User-typed text, without anything Telegram would turn into a link or a mention."""
    return re.sub(r"[./:@\s]+"," ",str(value)).strip()[:limit]


def route_text(from_place, to_place):
    return " → ".join(plain_text(p,60) for p in (from_place,to_place))


def time_text(value):
    try:return datetime.fromisoformat(value).strftime("%d.%m %H:%M")
    except ValueError:return ""


def money_text(value):
    return f"{int(value):,} so‘m".replace(",","\u00a0")


def announce_order(order, parcel=""):
    """Tell every free driver about a new request (or a parcel, described in a few words); one passenger can't use this to flood them."""
    with db.get_conn() as conn:
        recent=conn.execute("SELECT COUNT(*) c FROM ride_orders WHERE client_phone=? AND created_at>?",
                            (order["client_phone"],db.now_ts()-600)).fetchone()["c"]
        if recent>3:return
        drivers=[r["telegram_id"] for r in conn.execute("""SELECT n.telegram_id FROM telegram_notify n
            JOIN account_bindings a ON a.telegram_id=n.telegram_id
            LEFT JOIN driver_profiles d ON d.phone=a.phone
            WHERE n.driver=1 AND n.enabled=1 AND a.driver_allowed=1 AND a.phone<>?
            AND COALESCE(d.available,1)=1""",(order["client_phone"],))]
    details=[time_text(order["ride_time"]),parcel or f"{order['people_count']} kishi"]
    if order["desired_price"]:details.append(money_text(order["desired_price"]))
    text=("Yangi posilka" if parcel else "Yangi buyurtma")+f"\n{route_text(order['from'],order['to'])}\n"+" · ".join(filter(None,details))
    deliver(drivers,text,"parcels" if parcel else "")


def location(order_id, phone, data):
    with db.get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        order=conn.execute("SELECT * FROM ride_orders WHERE id=? AND driver_phone=? AND status IN ('accepted','on_the_way')",(order_id,phone)).fetchone()
        if not order:return False
        if data is None:
            conn.execute("DELETE FROM ride_locations WHERE order_id=?",(order_id,))
        else:
            conn.execute("""INSERT INTO ride_locations VALUES(?,?,?,?,?) ON CONFLICT(order_id) DO UPDATE SET
                lat=excluded.lat,lng=excluded.lng,accuracy=excluded.accuracy,updated_at=excluded.updated_at""",
                (order_id,*data,db.now_ts()))
        conn.execute("DELETE FROM ride_locations WHERE updated_at<?",(db.now_ts()-300,))
        return True


def alert(order_id,phone,message):
    with db.get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        order=conn.execute("SELECT * FROM ride_orders WHERE id=? AND (client_phone=? OR driver_phone=?) AND status IN ('accepted','on_the_way')",(order_id,phone,phone)).fetchone()
        if not order:return None
        if conn.execute("SELECT 1 FROM safety_alerts WHERE order_id=? AND actor_phone=? AND created_at>?",(order_id,phone,db.now_ts()-60)).fetchone():return None
        aid=uuid.uuid4().hex
        conn.execute("INSERT INTO safety_alerts VALUES(?,?,?,?,?,NULL)",(aid,order_id,phone,message,db.now_ts()))
        notify(conn,order["driver_phone"] if phone==order["client_phone"] else order["client_phone"],"Xavfsizlik xabari","Safar ishtirokchisi yordam so‘radi. Ilovadagi safarni tekshiring.")
        return aid

def verified_drivers():
    with db.get_conn() as conn:
        return {r["phone"] for r in conn.execute("""SELECT d.phone FROM driver_profiles d JOIN account_bindings a
            ON a.phone=d.phone WHERE d.verified=1 AND a.driver_allowed=1""")}


def driver_verified(phone):
    return phone in verified_drivers()
