"""SMART account binding, signed chat tickets and ride controls."""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
import uuid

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


def ticket(phone):
    secret = os.environ.get("WS_AUTH_SECRET","")
    if len(secret)<32:return None
    body=base64.urlsafe_b64encode(json.dumps({"phone":phone,"exp":int(time.time())+120,"nonce":secrets.token_hex(16)},separators=(",",":")).encode()).decode()
    return body+"."+hmac.new(secret.encode(),body.encode(),hashlib.sha256).hexdigest()


def create_ride(order_id, kind, details):
    with db.get_conn() as conn:
        conn.execute("INSERT INTO smart_rides VALUES(?,?,?,?,0)",(order_id,kind,details,f"{secrets.randbelow(1000000):06d}"))


def ride_data(order_id, phone):
    order=db.get_order(order_id)
    if not order or phone not in (order["client_phone"],order["driver_phone"]):return None
    with db.get_conn() as conn:
        row=conn.execute("SELECT * FROM smart_rides WHERE order_id=?",(order_id,)).fetchone()
        loc=conn.execute("SELECT lat,lng,accuracy,updated_at FROM ride_locations WHERE order_id=? AND updated_at>=?",(order_id,db.now_ts()-45)).fetchone()
        result={"order_id":order_id,"status":order["status"],"kind":row["kind"] if row else "ride",
                "details":row["details"] if row and (phone==order["client_phone"] or order["status"] in ("accepted","on_the_way","done")) else "",
                "pin_required":bool(row),"pin_locked":bool(row and row["attempts"]>=5),
                "location":dict(loc) if loc and order["status"] in ("accepted","on_the_way") else None}
        if row and phone==order["client_phone"] and order["status"]=="accepted":
            result["pin"]=row["pin"]
        return result


def start_ride(order_id, driver, pin):
    with db.get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        order=conn.execute("SELECT * FROM ride_orders WHERE id=? AND driver_phone=? AND status='accepted'",(order_id,driver)).fetchone()
        if not order:return "conflict"
        row=conn.execute("SELECT * FROM smart_rides WHERE order_id=?",(order_id,)).fetchone()
        if row:
            if row["attempts"]>=5:return "pin_locked"
            if not isinstance(pin,str) or not hmac.compare_digest(row["pin"],pin):
                conn.execute("UPDATE smart_rides SET attempts=attempts+1 WHERE order_id=?",(order_id,))
                return "invalid_pin"
        conn.execute("UPDATE ride_orders SET status='on_the_way',updated_at=? WHERE id=?",(db.now_ts(),order_id))
        conn.execute("INSERT INTO order_events(order_id,event_type,actor_phone,payload,created_at) VALUES(?,?,?,?,?)",
                     (order_id,"on_the_way",driver,"",db.now_ts()))
        notify(conn,order["client_phone"],"Safar boshlandi","Haydovchi safarni boshladi.")
        return "ok"


def notify(conn, phone, title, body):
    if phone:
        conn.execute("INSERT INTO notifications(id,user_phone,title,body,read,created_at) VALUES(?,?,?,?,0,?)",
                     (uuid.uuid4().hex,phone,title,body,db.now_ts()))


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

def driver_verified(phone):
    with db.get_conn() as conn:
        row=conn.execute("""SELECT d.verified FROM driver_profiles d JOIN account_bindings a
            ON a.phone=d.phone WHERE d.phone=? AND a.driver_allowed=1""",(phone,)).fetchone()
        return bool(row and row["verified"])
