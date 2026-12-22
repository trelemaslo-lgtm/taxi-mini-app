"""Stored chat messages and the profiles people show each other."""
import json
import re
import threading

import db
import smart

KEEP_SECONDS = 30*86400
NOTIFY_AFTER = 8   # seconds; someone with the chat open has read the message by then
PHOTO = re.compile(r"https://[^\s\"'()\\<>]{1,500}|data:image/(?:jpeg|png|webp);base64,[A-Za-z0-9+/=]{1,100000}")


COVERS = {"sea", "sunset", "forest", "night", "rose", "gold"}
FEATURES = ("ac", "trunk", "nosmoke", "child", "door", "mail", "charger", "quiet")
CAR_PHOTOS = 4


def init():
    with db.get_conn() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS chat_messages (
          id INTEGER PRIMARY KEY AUTOINCREMENT, sender TEXT NOT NULL, recipient TEXT NOT NULL,
          text TEXT NOT NULL, created_at INTEGER NOT NULL, read_at INTEGER
        );
        CREATE INDEX IF NOT EXISTS chat_messages_pair ON chat_messages(sender, recipient, id);
        CREATE INDEX IF NOT EXISTS chat_messages_inbox ON chat_messages(recipient, id);
        CREATE TABLE IF NOT EXISTS user_profiles (
          phone TEXT PRIMARY KEY, name TEXT NOT NULL, role TEXT NOT NULL, car_brand TEXT NOT NULL,
          car_number TEXT NOT NULL, photo TEXT NOT NULL, bio TEXT NOT NULL, updated_at INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS profile_extras (
          phone TEXT PRIMARY KEY, cover TEXT NOT NULL DEFAULT '', features TEXT NOT NULL DEFAULT '', car_photos TEXT NOT NULL DEFAULT '[]'
        );
        """)


# ---------------- Chat ----------------
def send(sender, to, text):
    """Returns the stored message or the reason it was refused."""
    now = db.now_ts()
    with db.get_conn() as conn:
        if not conn.execute("SELECT 1 FROM account_bindings WHERE phone=?", (to,)).fetchone():
            return None, "not_registered"
        recent = conn.execute("SELECT COUNT(*) c FROM chat_messages WHERE sender=? AND created_at>?", (sender, now-60)).fetchone()["c"]
        # One person must not be able to write to everybody.
        strangers = conn.execute("""SELECT COUNT(DISTINCT m.recipient) c FROM chat_messages m WHERE m.sender=? AND m.created_at>?
            AND m.recipient<>? AND NOT EXISTS (SELECT 1 FROM chat_messages r WHERE r.sender=m.recipient AND r.recipient=m.sender)""",
            (sender, now-3600, to)).fetchone()["c"]
        if recent >= 30 or strangers >= 20:
            return None, "too_many"
        announced = conn.execute("SELECT 1 FROM chat_messages WHERE sender=? AND recipient=? AND read_at IS NULL AND created_at>?",
                                 (sender, to, now-3600)).fetchone()
        conn.execute("DELETE FROM chat_messages WHERE created_at<?", (now-KEEP_SECONDS,))
        message_id = conn.execute("INSERT INTO chat_messages(sender,recipient,text,created_at) VALUES(?,?,?,?) RETURNING id",
                                  (sender, to, text, now)).fetchone()["id"]
    if not announced:   # one Telegram message per unread conversation, not per line
        later(notify_unread, message_id)
    return {"id": message_id, "mine": True, "text": text, "ts": now}, None


def later(function, *args):
    timer = threading.Timer(NOTIFY_AFTER, function, args)
    timer.daemon = True
    timer.start()


def notify_unread(message_id):
    with db.get_conn() as conn:
        message = conn.execute("SELECT * FROM chat_messages WHERE id=? AND read_at IS NULL", (message_id,)).fetchone()
        if not message:
            return
        chats = [r["telegram_id"] for r in conn.execute("""SELECT a.telegram_id FROM account_bindings a
            LEFT JOIN telegram_notify n ON n.telegram_id=a.telegram_id
            WHERE a.phone=? AND COALESCE(n.enabled,1)=1""", (message["recipient"],))]
    name = people([message["sender"]])[message["sender"]]["name"] or "Foydalanuvchi"
    smart.deliver(chats, f"Yangi xabar\n{smart.plain_text(name, 40)}: {smart.plain_text(message['text'], 120)}", "chats")


def conversation(me, peer, after=0):
    """The latest messages with one person. Asking for them means they are read."""
    with db.get_conn() as conn:
        conn.execute("UPDATE chat_messages SET read_at=? WHERE recipient=? AND sender=? AND read_at IS NULL", (db.now_ts(), me, peer))
        rows = conn.execute("""SELECT id,sender,text,created_at FROM chat_messages
            WHERE ((sender=? AND recipient=?) OR (sender=? AND recipient=?)) AND id>? ORDER BY id DESC LIMIT 100""",
            (me, peer, peer, me, after)).fetchall()
        read = conn.execute("SELECT MAX(id) m FROM chat_messages WHERE sender=? AND recipient=? AND read_at IS NOT NULL", (me, peer)).fetchone()["m"]
    return {"messages": [{"id": r["id"], "mine": r["sender"] == me, "text": r["text"], "ts": r["created_at"]} for r in reversed(rows)],
            "read_up_to": read or 0}


def threads(me, photos=False):
    with db.get_conn() as conn:
        last = [r["last"] for r in conn.execute("""SELECT MAX(id) AS last FROM chat_messages WHERE sender=? OR recipient=?
            GROUP BY CASE WHEN sender=? THEN recipient ELSE sender END ORDER BY MAX(id) DESC LIMIT 100""", (me, me, me))]
        if not last:
            return []
        rows = conn.execute(f"SELECT * FROM chat_messages WHERE id IN ({','.join('?'*len(last))}) ORDER BY id DESC", tuple(last)).fetchall()
        unread = {r["sender"]: r["c"] for r in conn.execute(
            "SELECT sender, COUNT(*) c FROM chat_messages WHERE recipient=? AND read_at IS NULL GROUP BY sender", (me,))}
    out = []
    for r in rows:
        mine = r["sender"] == me
        out.append({"phone": r["recipient"] if mine else r["sender"], "text": r["text"], "ts": r["created_at"], "mine": mine,
                    "read": r["read_at"] is not None})
    who = people([t["phone"] for t in out], photos)
    for t in out:
        t.update(who[t["phone"]], unread=unread.get(t["phone"], 0))
    return out


# ---------------- Profiles ----------------
def people(phones, photos=True):
    """Name and photo by phone; the Telegram name until someone fills in a profile."""
    out = {p: {"name": "", "photo": ""} for p in phones}
    if out:
        column = "photo" if photos else "''"
        marks, args = ",".join("?"*len(out)), tuple(out)
        with db.get_conn() as conn:
            for r in conn.execute(f"""SELECT a.phone, t.first_name FROM account_bindings a
                    JOIN telegram_users t ON t.telegram_id=a.telegram_id WHERE a.phone IN ({marks})""", args):
                out[r["phone"]]["name"] = r["first_name"]
            for r in conn.execute(f"SELECT phone,name,{column} AS photo FROM user_profiles WHERE phone IN ({marks})", args):
                out[r["phone"]] = {"name": r["name"], "photo": r["photo"]}
    return out


def save_profile(account, data):
    def text(key, limit):
        return str(data.get(key) or "").strip()[:limit]
    name, photo = text("name", 60), str(data.get("photo") or "")
    if not name:
        raise ValueError("name_required")
    driver = data.get("role") == "driver" and bool(account["driver_allowed"])
    values = (account["phone"], name, "driver" if driver else "client", text("carBrand", 40) if driver else "",
              text("carNumber", 20) if driver else "", photo if PHOTO.fullmatch(photo) else "", text("bio", 300), db.now_ts())
    with db.get_conn() as conn:
        conn.execute("""INSERT INTO user_profiles VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(phone) DO UPDATE SET name=excluded.name,
            role=excluded.role,car_brand=excluded.car_brand,car_number=excluded.car_number,photo=excluded.photo,
            bio=excluded.bio,updated_at=excluded.updated_at""", values)
        # An older copy of the app sends neither: what is stored stays.
        if data.get("cover") in COVERS:
            save_extra(conn, account["phone"], "cover", data["cover"])
        if driver and isinstance(data.get("features"), list):
            save_extra(conn, account["phone"], "features", ",".join(f for f in FEATURES if f in data["features"]))


def save_extra(conn, phone, column, value):
    conn.execute(f"INSERT INTO profile_extras(phone,{column}) VALUES(?,?) ON CONFLICT(phone) DO UPDATE SET {column}=excluded.{column}", (phone, value))


def save_car_photos(phone, photos):
    """The pictures a driver chose to show to passengers; an empty list hides them."""
    if not isinstance(photos, list) or len(photos) > CAR_PHOTOS or not all(
            isinstance(p, str) and p.startswith("data:") and PHOTO.fullmatch(p) for p in photos):
        raise ValueError("invalid_photos")
    with db.get_conn() as conn:
        save_extra(conn, phone, "car_photos", json.dumps(photos))


def public_profile(phone):
    """What anybody in the app may see about a registered person. Reviewers stay anonymous."""
    with db.get_conn() as conn:
        account = conn.execute("SELECT approved_at FROM account_bindings WHERE phone=?", (phone,)).fetchone()
        if not account:
            return None
        saved = conn.execute("SELECT * FROM user_profiles WHERE phone=?", (phone,)).fetchone()
        extra = conn.execute("SELECT * FROM profile_extras WHERE phone=?", (phone,)).fetchone()
        trips = conn.execute("SELECT COUNT(*) c FROM ride_orders WHERE status='done' AND (driver_phone=? OR client_phone=?)", (phone, phone)).fetchone()["c"]
        reviews = conn.execute("SELECT rating,comment,created_at FROM reviews WHERE driver_phone=? AND order_id IS NOT NULL ORDER BY created_at DESC LIMIT 10", (phone,)).fetchall()
    stats = db.stats_for([phone])[phone]
    ads = [a for a in db.list_ads() if a["phone"] == phone]
    role = saved["role"] if saved else (ads[0]["role"] if ads else "client")
    return {"phone": phone, **people([phone])[phone], "role": role,
            "car_brand": saved["car_brand"] if saved else "", "car_number": saved["car_number"] if saved else "",
            "saved": bool(saved), "cover": extra["cover"] if extra else "",
            "features": extra["features"].split(",") if extra and extra["features"] and role == "driver" else [],
            "car_photos": json.loads(extra["car_photos"]) if extra and role == "driver" else [],
            "bio": saved["bio"] if saved else "", "since": account["approved_at"], "trips": trips,
            "verified": role == "driver" and smart.driver_verified(phone),
            **{k: stats[k] for k in ("rating", "ratings_count", "points", "tags")},
            "reviews": [{"rating": r["rating"], "tags": r["comment"].split(",") if r["comment"] else [], "ts": r["created_at"]} for r in reviews],
            "ads": [{k: a[k] for k in ("id", "from", "to", "price", "seats", "type")} for a in ads[:5]]}