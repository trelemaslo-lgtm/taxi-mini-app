import os
import uuid
import sqlite3
import time
import json
from typing import Any, Dict, List, Optional

DB_PATH = "taxi.db"
# The app promises that an ad disappears 60 minutes after it was published.
AD_TTL_SECONDS = 60 * 60


def now_ts() -> int:
    return int(time.time())


class _Connection(sqlite3.Connection):
    """sqlite3's own "with" only commits or rolls back; also close, or connections leak."""
    def __exit__(self, *exc):
        try:
            return super().__exit__(*exc)
        finally:
            self.close()


def get_conn():
    """Supabase/Postgres when DATABASE_URL is set, otherwise a local SQLite file."""
    url = os.environ.get("DATABASE_URL", "").strip()
    if url:
        import postgres
        return postgres.Connection(url)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False, factory=_Connection)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_conn()
    cur = conn.cursor()

    # ADS
    cur.execute("""
    CREATE TABLE IF NOT EXISTS ads (
      id TEXT PRIMARY KEY,
      role TEXT NOT NULL,
      name TEXT NOT NULL,
      phone TEXT NOT NULL,
      carBrand TEXT DEFAULT '',
      carNumber TEXT DEFAULT '',
      photo TEXT DEFAULT '',
      from_place TEXT NOT NULL,
      to_place TEXT NOT NULL,
      type TEXT NOT NULL,
      price TEXT NOT NULL,
      seats INTEGER DEFAULT 0,
      comment TEXT DEFAULT '',
      lat REAL,
      lng REAL,
      created_at INTEGER NOT NULL
    )
    """)

    # LIKES (points per ad or per driver phone)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS likes (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      ad_id TEXT NOT NULL,
      phone TEXT NOT NULL,
      created_at INTEGER NOT NULL
    )
    """)

    # STATS by phone
    cur.execute("""
    CREATE TABLE IF NOT EXISTS user_stats (
      phone TEXT PRIMARY KEY,
      points INTEGER DEFAULT 0,
      likes_count INTEGER DEFAULT 0,
      rating REAL DEFAULT 4.0
    )
    """)

    # VIEWS (unique/cooldown)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS views (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      ad_id TEXT NOT NULL,
      viewer_key TEXT NOT NULL,
      created_at INTEGER NOT NULL
    )
    """)

    # NEWS (admin posts)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS news (
      id TEXT PRIMARY KEY,
      title TEXT NOT NULL,
      body TEXT NOT NULL,
      image TEXT DEFAULT '',
      created_at INTEGER NOT NULL
    )
    """)

    # REPORTS
    cur.execute("""
    CREATE TABLE IF NOT EXISTS reports (
      id TEXT PRIMARY KEY,
      ad_id TEXT,
      reporter_phone TEXT,
      reason TEXT NOT NULL,
      created_at INTEGER NOT NULL
    )
    """)


    # Telegram users (1 telegram user = 1 profile)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS telegram_users (
      telegram_id TEXT PRIMARY KEY,
      first_name TEXT DEFAULT '',
      last_name TEXT DEFAULT '',
      username TEXT DEFAULT '',
      photo_url TEXT DEFAULT '',
      auth_date INTEGER NOT NULL,
      created_at INTEGER NOT NULL,
      updated_at INTEGER NOT NULL
    )
    """)



    # VIP drivers
    cur.execute("""
    CREATE TABLE IF NOT EXISTS vip_drivers (
      id TEXT PRIMARY KEY,
      phone TEXT NOT NULL,
      active INTEGER NOT NULL DEFAULT 1,
      expires_at INTEGER NOT NULL,
      created_at INTEGER NOT NULL
    )
    """)

    # Boost ads
    cur.execute("""
    CREATE TABLE IF NOT EXISTS boosts (
      id TEXT PRIMARY KEY,
      ad_id TEXT NOT NULL,
      phone TEXT NOT NULL,
      active INTEGER NOT NULL DEFAULT 1,
      expires_at INTEGER NOT NULL,
      created_at INTEGER NOT NULL
    )
    """)

    # Promo codes
    cur.execute("""
    CREATE TABLE IF NOT EXISTS promo_codes (
      code TEXT PRIMARY KEY,
      discount_percent INTEGER NOT NULL,
      max_uses INTEGER NOT NULL DEFAULT 1,
      used_count INTEGER NOT NULL DEFAULT 0,
      active INTEGER NOT NULL DEFAULT 1,
      created_at INTEGER NOT NULL
    )
    """)

    # Donations
    cur.execute("""
    CREATE TABLE IF NOT EXISTS donations (
      id TEXT PRIMARY KEY,
      phone TEXT DEFAULT '',
      amount REAL NOT NULL,
      created_at INTEGER NOT NULL
    )
    """)

    # Daily deals banner
    cur.execute("""
    CREATE TABLE IF NOT EXISTS daily_deals (
      id TEXT PRIMARY KEY,
      title TEXT NOT NULL,
      body TEXT NOT NULL,
      active INTEGER NOT NULL DEFAULT 1,
      created_at INTEGER NOT NULL
    )
    """)



    # Ride orders (Uber-like flow)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS ride_orders (
      id TEXT PRIMARY KEY,
      client_phone TEXT NOT NULL,
      client_name TEXT DEFAULT '',
      from_place TEXT NOT NULL,
      to_place TEXT NOT NULL,
      ride_time TEXT NOT NULL,
      people_count INTEGER NOT NULL,
      note TEXT DEFAULT '',
      status TEXT NOT NULL,
      driver_phone TEXT DEFAULT '',
      offer_price TEXT DEFAULT '',
      cancel_reason TEXT DEFAULT '',
      canceled_by TEXT DEFAULT '',
      created_at INTEGER NOT NULL,
      updated_at INTEGER NOT NULL
    )
    """)

    # Order status/cancel history
    cur.execute("""
    CREATE TABLE IF NOT EXISTS order_events (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      order_id TEXT NOT NULL,
      event_type TEXT NOT NULL,
      actor_phone TEXT DEFAULT '',
      payload TEXT DEFAULT '',
      created_at INTEGER NOT NULL
    )
    """)


    # Driver profiles / verification / trust
    cur.execute("""
    CREATE TABLE IF NOT EXISTS driver_profiles (
      phone TEXT PRIMARY KEY,
      level INTEGER DEFAULT 1,
      trust_score REAL DEFAULT 50,
      verified INTEGER DEFAULT 0,
      busy INTEGER DEFAULT 0,
      available INTEGER DEFAULT 1,
      pinned INTEGER DEFAULT 0,
      updated_at INTEGER NOT NULL
    )
    """)

    # Reviews
    cur.execute("""
    CREATE TABLE IF NOT EXISTS reviews (
      id TEXT PRIMARY KEY,
      driver_phone TEXT NOT NULL,
      reviewer_phone TEXT NOT NULL,
      rating INTEGER NOT NULL,
      comment TEXT DEFAULT '',
      created_at INTEGER NOT NULL
    )
    """)

    # Favorites (saved drivers)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS favorites (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      user_phone TEXT NOT NULL,
      driver_phone TEXT NOT NULL,
      created_at INTEGER NOT NULL,
      UNIQUE(user_phone, driver_phone)
    )
    """)

    # Route subscriptions
    cur.execute("""
    CREATE TABLE IF NOT EXISTS route_subscriptions (
      id TEXT PRIMARY KEY,
      user_phone TEXT NOT NULL,
      from_place TEXT NOT NULL,
      to_place TEXT NOT NULL,
      active INTEGER NOT NULL DEFAULT 1,
      created_at INTEGER NOT NULL
    )
    """)

    # Notifications (app side history)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS notifications (
      id TEXT PRIMARY KEY,
      user_phone TEXT NOT NULL,
      title TEXT NOT NULL,
      body TEXT NOT NULL,
      read INTEGER NOT NULL DEFAULT 0,
      created_at INTEGER NOT NULL
    )
    """)

    # Calendar bookings
    cur.execute("""
    CREATE TABLE IF NOT EXISTS bookings (
      id TEXT PRIMARY KEY,
      ad_id TEXT DEFAULT '',
      client_phone TEXT NOT NULL,
      driver_phone TEXT DEFAULT '',
      booking_time TEXT NOT NULL,
      seats INTEGER NOT NULL DEFAULT 1,
      status TEXT NOT NULL,
      created_at INTEGER NOT NULL
    )
    """)

    # Moderator flags (anti-spam)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS moderation_flags (
      id TEXT PRIMARY KEY,
      actor_phone TEXT NOT NULL,
      kind TEXT NOT NULL,
      score INTEGER NOT NULL,
      note TEXT DEFAULT '',
      created_at INTEGER NOT NULL
    )
    """)

    # Hidden ads by moderation
    cur.execute("""
    CREATE TABLE IF NOT EXISTS hidden_ads (
      ad_id TEXT PRIMARY KEY,
      reason TEXT DEFAULT '',
      created_at INTEGER NOT NULL
    )
    """)

    # Support / ticket center
    cur.execute("""
    CREATE TABLE IF NOT EXISTS support_tickets (
      id TEXT PRIMARY KEY,
      user_phone TEXT NOT NULL,
      subject TEXT NOT NULL,
      message TEXT NOT NULL,
      status TEXT NOT NULL,
      admin_reply TEXT DEFAULT '',
      created_at INTEGER NOT NULL,
      updated_at INTEGER NOT NULL
    )
    """)

    # Additive migration: NULL layout preserves count-only legacy ads.
    for table, column in (("ads", "seat_layout"), ("ads", "topic_id"), ("ads", "contact_phone"), ("ads", "mail"), ("likes", "liker"), ("bookings", "seat_ids"), ("ride_orders", "desired_price"), ("reviews", "order_id")):
        columns = {c[0] for c in cur.execute(f"SELECT * FROM {table} LIMIT 0").description}
        if column not in columns:
            cur.execute(f"ALTER TABLE {table} ADD COLUMN {column} TEXT")
    conn.commit()
    conn.close()
    import smart
    import social
    import travel
    import topics
    import news
    import donate
    import bot
    smart.init()
    social.init()
    travel.init()
    topics.init()
    news.init()
    donate.init()
    bot.init()


# ---------------- ADS ----------------
def insert_ad(ad: Dict[str, Any]) -> None:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
      INSERT INTO ads (
        id, role, name, phone, carBrand, carNumber, photo,
        from_place, to_place, type, price, seats, comment,
        lat, lng, created_at
      ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, (
        ad["id"], ad["role"], ad["name"], ad["phone"],
        ad.get("carBrand", ""), ad.get("carNumber", ""), ad.get("photo", ""),
        ad["from"], ad["to"], ad["type"], ad["price"],
        int(ad.get("seats", 0)), ad.get("comment", ""),
        ad.get("lat", None), ad.get("lng", None),
        int(ad["created_at"])
    ))
    if ad.get("seat_layout") is not None:
        cur.execute("UPDATE ads SET seat_layout=? WHERE id=?", (json.dumps(ad["seat_layout"]), ad["id"]))
    cur.execute("UPDATE ads SET topic_id=?, contact_phone=?, mail=? WHERE id=?", (ad.get("topic_id"), ad.get("contact_phone"), "1" if ad.get("mail") else None, ad["id"]))
    conn.commit()
    conn.close()
    ensure_user_stats(ad["phone"])


def ad_dict(r) -> Dict[str, Any]:
    ad = {k: r[k] for k in ("id", "role", "name", "phone", "carBrand", "carNumber", "photo", "type", "price", "seats",
                            "comment", "lat", "lng", "created_at")}
    return {**ad, "from": r["from_place"], "to": r["to_place"], "topic_id": r["topic_id"] or "",
            "contact_phone": r["contact_phone"] or r["phone"], "mail": r["mail"] == "1",
            "seat_layout": json.loads(r["seat_layout"]) if r["seat_layout"] is not None else None}


def list_ads() -> List[Dict[str, Any]]:
    conn = get_conn()
    cur = conn.cursor()
    rows = cur.execute("""
      SELECT a.* FROM ads a
      LEFT JOIN hidden_ads h ON h.ad_id = a.id
      WHERE h.ad_id IS NULL AND a.created_at > ?
      ORDER BY a.created_at DESC
    """, (now_ts() - AD_TTL_SECONDS,)).fetchall()
    conn.close()

    return [ad_dict(r) for r in rows]


def get_ad(ad_id: str) -> Optional[Dict[str, Any]]:
    conn = get_conn()
    cur = conn.cursor()
    row = cur.execute("""
      SELECT a.* FROM ads a
      LEFT JOIN hidden_ads h ON h.ad_id = a.id
      WHERE a.id=? AND h.ad_id IS NULL AND a.created_at > ?
    """, (ad_id, now_ts() - AD_TTL_SECONDS)).fetchone()
    conn.close()
    return ad_dict(row) if row else None


def update_seats(ad_id: str, seats: int) -> bool:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("UPDATE ads SET seats=? WHERE id=? AND seat_layout IS NULL", (int(seats), ad_id))
    conn.commit()
    ok = cur.rowcount > 0
    conn.close()
    return ok


def tell_booked(conn, ad, title: str) -> None:
    import smart
    for r in conn.execute("SELECT DISTINCT client_phone FROM bookings WHERE ad_id=? AND status='pending'", (ad["id"],)).fetchall():
        smart.notify(conn, r["client_phone"], title,
                     smart.route_text(ad["from_place"], ad["to_place"]) + ". Siz bron qilgan e’lon. Haydovchi bilan bog‘laning.")


def update_ad(ad_id: str, phone: str, ad: Dict[str, Any], before: Dict[str, Any]) -> str:
    """Changes the owner's ad. Returns what went wrong, or "".

    `before` is the free seats the owner saw: a booking made meanwhile must not be overwritten.
    """
    with get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("""SELECT * FROM ads WHERE id=? AND phone=? AND created_at > ?
            AND NOT EXISTS (SELECT 1 FROM hidden_ads WHERE ad_id=ads.id)""", (ad_id, phone, now_ts() - AD_TTL_SECONDS)).fetchone()
        if not row:
            return "not_found"
        old = ad_dict(row)
        if (before.get("seats"), before.get("seat_layout")) != (old["seats"], old["seat_layout"]):
            return "seats_changed"
        conn.execute("""UPDATE ads SET from_place=?,to_place=?,type=?,price=?,seats=?,seat_layout=?,comment=?,topic_id=?,contact_phone=?,mail=?
            WHERE id=?""", (ad["from"], ad["to"], ad["type"], ad["price"], ad["seats"],
                            json.dumps(ad["seat_layout"]) if ad["seat_layout"] is not None else None,
                            ad["comment"], ad["topic_id"], ad["contact_phone"], "1" if ad["mail"] else None, ad_id))
        if any(ad[k] != old[k] for k in ("from", "to", "type", "price")):
            tell_booked(conn, row, "Haydovchi e’lonni o‘zgartirdi")
    return ""


def delete_ad(ad_id: str, phone: str) -> bool:
    """False only for somebody else's ad; one that is already gone needs nothing more."""
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM ads WHERE id=?", (ad_id,)).fetchone()
        if not row or row["phone"] != phone:
            return not row
        if conn.execute("DELETE FROM ads WHERE id=?", (ad_id,)).rowcount and row["created_at"] > now_ts() - AD_TTL_SECONDS:
            tell_booked(conn, row, "Haydovchi e’lonni o‘chirdi")
    return True


# ---------------- Likes/Points ----------------
def ensure_user_stats(phone: str) -> None:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
      INSERT INTO user_stats (phone, points, likes_count, rating)
      VALUES (?,0,0,4.0) ON CONFLICT DO NOTHING
    """, (phone,))
    conn.commit()
    conn.close()


def add_like(ad_id: str, phone: str, liker: str = "") -> bool:
    """One point for the ad's owner (phone), once per person who likes the ad."""
    ensure_user_stats(phone)

    conn = get_conn()
    cur = conn.cursor()

    if liker:
        cur.execute("BEGIN IMMEDIATE")
        if cur.execute("SELECT 1 FROM likes WHERE ad_id=? AND liker=?", (ad_id, liker)).fetchone():
            conn.close()
            return False
    cur.execute("""
      INSERT INTO likes (ad_id, phone, created_at, liker)
      VALUES (?,?,?,?)
    """, (ad_id, phone, now_ts(), liker or None))

    # update stats
    cur.execute("""
      UPDATE user_stats
      SET points = points + 1,
          likes_count = likes_count + 1
      WHERE phone = ?
    """, (phone,))

    conn.commit()
    conn.close()
    return True


def stats_for(phones) -> Dict[str, Dict[str, Any]]:
    """Points and ratings of several people in two queries: the database may be on another server."""
    out = {p: {"phone": p, "points": 0, "likes_count": 0, "rating": None, "ratings_count": 0, "tags": {}} for p in phones}
    if not out:
        return out
    marks, args = ",".join("?" * len(out)), tuple(out)
    with get_conn() as conn:
        for r in conn.execute(f"SELECT phone, points, likes_count FROM user_stats WHERE phone IN ({marks})", args):
            out[r["phone"]].update(points=r["points"], likes_count=r["likes_count"])
        # reviews.driver_phone holds whoever was rated, driver or passenger
        reviews = conn.execute(f"SELECT driver_phone, rating, comment, order_id FROM reviews WHERE driver_phone IN ({marks})", args).fetchall()
    totals = {}
    for r in reviews:
        st = out[r["driver_phone"]]
        st["ratings_count"] += 1
        totals[r["driver_phone"]] = totals.get(r["driver_phone"], 0) + r["rating"]
        st["rating"] = round(totals[r["driver_phone"]] / st["ratings_count"], 2)
        for tag in (r["comment"] or "").split(",") if r["order_id"] else ():
            if tag:
                st["tags"][tag] = st["tags"].get(tag, 0) + 1
    return out


def get_user_stats(phone: str) -> Dict[str, Any]:
    ensure_user_stats(phone)
    return stats_for([phone])[phone]


def points_for_ad_owner(phone: str) -> int:
    st = get_user_stats(phone)
    return st["points"]


# ---------------- Views ----------------
def count_views(ad_ids) -> Dict[str, int]:
    out = dict.fromkeys(ad_ids, 0)
    if out:
        with get_conn() as conn:
            for r in conn.execute(f"SELECT ad_id, COUNT(*) c FROM views WHERE ad_id IN ({','.join('?' * len(out))}) GROUP BY ad_id", tuple(out)):
                out[r["ad_id"]] = r["c"]
    return out


def add_view(ad_id: str, viewer_key: str, cooldown_seconds: int = 3600) -> bool:
    """
    Unique view by viewer_key per cooldown window.
    viewer_key can be device_id or telegram user id or phone
    """
    conn = get_conn()
    cur = conn.cursor()
    cutoff = now_ts() - cooldown_seconds

    row = cur.execute("""
      SELECT id FROM views
      WHERE ad_id=? AND viewer_key=? AND created_at > ?
      LIMIT 1
    """, (ad_id, viewer_key, cutoff)).fetchone()

    if row:
        conn.close()
        return False

    cur.execute("""
      INSERT INTO views (ad_id, viewer_key, created_at)
      VALUES (?,?,?)
    """, (ad_id, viewer_key, now_ts()))

    conn.commit()
    conn.close()
    return True


# ---------------- Admin Analytics ----------------
def analytics() -> Dict[str, Any]:
    conn = get_conn()
    cur = conn.cursor()
    ads = cur.execute("SELECT COUNT(*) as c FROM ads").fetchone()["c"]
    users = cur.execute("SELECT COUNT(*) as c FROM user_stats").fetchone()["c"]
    likes = cur.execute("SELECT COUNT(*) as c FROM likes").fetchone()["c"]
    views = cur.execute("SELECT COUNT(*) as c FROM views").fetchone()["c"]
    conn.close()
    return {"ads": ads, "users": users, "likes": likes, "views": views}


# ---------------- Telegram Users ----------------
def upsert_telegram_user(user: Dict[str, Any], auth_date: int) -> Dict[str, Any]:
    telegram_id = str(user.get("id", "")).strip()
    if not telegram_id:
        raise ValueError("missing_telegram_id")

    first_name = str(user.get("first_name", "") or "")
    last_name = str(user.get("last_name", "") or "")
    username = str(user.get("username", "") or "")
    photo_url = str(user.get("photo_url", "") or "")

    now = now_ts()
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
      INSERT INTO telegram_users (
        telegram_id, first_name, last_name, username, photo_url,
        auth_date, created_at, updated_at
      ) VALUES (?,?,?,?,?,?,?,?)
      ON CONFLICT(telegram_id) DO UPDATE SET
        first_name=excluded.first_name,
        last_name=excluded.last_name,
        username=excluded.username,
        photo_url=excluded.photo_url,
        auth_date=excluded.auth_date,
        updated_at=excluded.updated_at
    """, (telegram_id, first_name, last_name, username, photo_url, int(auth_date), now, now))
    conn.commit()
    conn.close()

    return {
        "telegram_id": telegram_id,
        "first_name": first_name,
        "last_name": last_name,
        "username": username,
        "photo_url": photo_url,
        "auth_date": int(auth_date)
    }


def get_telegram_user(telegram_id: str) -> Optional[Dict[str, Any]]:
    conn = get_conn()
    cur = conn.cursor()
    row = cur.execute("SELECT * FROM telegram_users WHERE telegram_id=?", (str(telegram_id),)).fetchone()
    conn.close()
    if not row:
        return None
    return {
        "telegram_id": row["telegram_id"],
        "first_name": row["first_name"],
        "last_name": row["last_name"],
        "username": row["username"],
        "photo_url": row["photo_url"],
        "auth_date": row["auth_date"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


# ---------------- Monetization / Admin ----------------
def grant_vip(phone: str, days: int = 30) -> Dict[str, Any]:
    expires_at = now_ts() + max(1, int(days)) * 86400
    row_id = f"vip_{uuid.uuid4().hex}"
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
      INSERT INTO vip_drivers (id, phone, active, expires_at, created_at)
      VALUES (?,?,?,?,?)
    """, (row_id, phone, 1, expires_at, now_ts()))
    conn.commit()
    conn.close()
    return {"id": row_id, "phone": phone, "expires_at": expires_at}


def boost_ad(ad_id: str, phone: str, days: int = 7) -> Dict[str, Any]:
    expires_at = now_ts() + max(1, int(days)) * 86400
    row_id = f"boost_{uuid.uuid4().hex}"
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
      INSERT INTO boosts (id, ad_id, phone, active, expires_at, created_at)
      VALUES (?,?,?,?,?,?)
    """, (row_id, ad_id, phone, 1, expires_at, now_ts()))
    conn.commit()
    conn.close()
    return {"id": row_id, "ad_id": ad_id, "phone": phone, "expires_at": expires_at}


def create_promo(code: str, discount_percent: int, max_uses: int = 1) -> Dict[str, Any]:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
      INSERT INTO promo_codes (code, discount_percent, max_uses, used_count, active, created_at)
      VALUES (?,?,?,?,?,?)
      ON CONFLICT(code) DO UPDATE SET discount_percent=excluded.discount_percent, max_uses=excluded.max_uses,
        used_count=excluded.used_count, active=excluded.active, created_at=excluded.created_at
    """, (code.upper().strip(), int(discount_percent), int(max_uses), 0, 1, now_ts()))
    conn.commit()
    conn.close()
    return {"code": code.upper().strip(), "discount_percent": int(discount_percent), "max_uses": int(max_uses)}


def apply_promo(code: str) -> Optional[Dict[str, Any]]:
    conn = get_conn()
    cur = conn.cursor()
    c = code.upper().strip()
    row = cur.execute("SELECT * FROM promo_codes WHERE code=? AND active=1", (c,)).fetchone()
    if not row:
        conn.close()
        return None

    if int(row["used_count"]) >= int(row["max_uses"]):
        conn.close()
        return None

    cur.execute("UPDATE promo_codes SET used_count = used_count + 1 WHERE code=?", (c,))
    conn.commit()
    out = {
        "code": c,
        "discount_percent": int(row["discount_percent"]),
        "used_count": int(row["used_count"]) + 1,
        "max_uses": int(row["max_uses"])
    }
    conn.close()
    return out


def add_donation(phone: str, amount: float) -> Dict[str, Any]:
    row_id = f"don_{uuid.uuid4().hex}"
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("INSERT INTO donations (id, phone, amount, created_at) VALUES (?,?,?,?)", (row_id, phone, float(amount), now_ts()))
    conn.commit()
    conn.close()
    return {"id": row_id, "phone": phone, "amount": float(amount)}


def set_daily_deal(title: str, body: str) -> Dict[str, Any]:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("UPDATE daily_deals SET active=0 WHERE active=1")
    row_id = f"deal_{uuid.uuid4().hex}"
    cur.execute("INSERT INTO daily_deals (id, title, body, active, created_at) VALUES (?,?,?,?,?)", (row_id, title, body, 1, now_ts()))
    conn.commit()
    conn.close()
    return {"id": row_id, "title": title, "body": body}


def get_daily_deal() -> Optional[Dict[str, Any]]:
    conn = get_conn()
    cur = conn.cursor()
    row = cur.execute("SELECT * FROM daily_deals WHERE active=1 ORDER BY created_at DESC LIMIT 1").fetchone()
    conn.close()
    if not row:
        return None
    return {"id": row["id"], "title": row["title"], "body": row["body"], "created_at": row["created_at"]}


def get_driver_of_week() -> Optional[Dict[str, Any]]:
    conn = get_conn()
    cur = conn.cursor()
    row = cur.execute("SELECT phone, points FROM user_stats ORDER BY points DESC LIMIT 1").fetchone()
    conn.close()
    if not row:
        return None
    return {"phone": row["phone"], "points": row["points"], "rating": get_user_stats(row["phone"])["rating"]}


def monetization_overview() -> Dict[str, Any]:
    conn = get_conn()
    cur = conn.cursor()
    now = now_ts()
    vip = cur.execute("SELECT COUNT(*) as c FROM vip_drivers WHERE active=1 AND expires_at>?", (now,)).fetchone()["c"]
    boosts = cur.execute("SELECT COUNT(*) as c FROM boosts WHERE active=1 AND expires_at>?", (now,)).fetchone()["c"]
    promo = cur.execute("SELECT COUNT(*) as c FROM promo_codes WHERE active=1").fetchone()["c"]
    donations = cur.execute("SELECT COALESCE(SUM(amount),0) as s FROM donations").fetchone()["s"]
    conn.close()
    return {
        "vip_active": int(vip),
        "boost_active": int(boosts),
        "promo_active": int(promo),
        "donations_total": float(donations or 0),
        "driver_of_week": get_driver_of_week(),
        "daily_deal": get_daily_deal(),
    }


# ---------------- Ride Orders ----------------
def create_order(data: Dict[str, Any]) -> Dict[str, Any]:
    order_id = f"ord_{uuid.uuid4().hex}"
    now = now_ts()
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
      INSERT INTO ride_orders (
        id, client_phone, client_name, from_place, to_place, ride_time,
        people_count, note, status, driver_phone, offer_price,
        cancel_reason, canceled_by, created_at, updated_at
      ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, (
      order_id,
      str(data.get("client_phone", "")),
      str(data.get("client_name", "")),
      str(data.get("from", "")),
      str(data.get("to", "")),
      str(data.get("ride_time", "")),
      int(data.get("people_count", 1)),
      str(data.get("note", "")),
      "pending",
      "",
      "",
      "",
      "",
      now,
      now
    ))
    if data.get("smart_kind"):
        import secrets
        cur.execute("INSERT INTO smart_rides VALUES(?,?,?,?,0)",
                    (order_id,data["smart_kind"],data.get("smart_details",""),f"{secrets.randbelow(1000000):06d}"))
    if data.get("desired_price"):
        cur.execute("UPDATE ride_orders SET desired_price=? WHERE id=?", (str(data["desired_price"]), order_id))
    cur.execute("INSERT INTO order_events (order_id, event_type, actor_phone, payload, created_at) VALUES (?,?,?,?,?)",
                (order_id, "created", str(data.get("client_phone", "")), "", now))
    conn.commit()
    conn.close()
    return get_order(order_id)


def _row_to_order(row: Any) -> Dict[str, Any]:
    return {
      "id": row["id"],
      "client_phone": row["client_phone"],
      "client_name": row["client_name"],
      "from": row["from_place"],
      "to": row["to_place"],
      "ride_time": row["ride_time"],
      "people_count": row["people_count"],
      "note": row["note"],
      "status": row["status"],
      "driver_phone": row["driver_phone"],
      "offer_price": row["offer_price"],
      "desired_price": row["desired_price"],
      "cancel_reason": row["cancel_reason"],
      "canceled_by": row["canceled_by"],
      "created_at": row["created_at"],
      "updated_at": row["updated_at"],
    }


def get_order(order_id: str) -> Optional[Dict[str, Any]]:
    conn = get_conn()
    cur = conn.cursor()
    row = cur.execute("SELECT * FROM ride_orders WHERE id=?", (order_id,)).fetchone()
    conn.close()
    if not row:
        return None
    return _row_to_order(row)


def local_time(ts: int) -> str:
    """The way ride_time is written: Uzbekistan's clock, without a zone."""
    return time.strftime("%Y-%m-%dT%H:%M", time.gmtime(ts + 5 * 3600))


def list_orders(phone: str = "", role: str = "") -> List[Dict[str, Any]]:
    conn = get_conn()
    cur = conn.cursor()
    q = "SELECT * FROM ride_orders"
    params = []
    if role == "client" and phone:
        q += " WHERE client_phone=?"
        params.append(phone)
    elif role == "driver" and phone:
        q += """ WHERE (driver_phone=? OR (status='pending' AND client_phone<>?
            AND NOT EXISTS (SELECT 1 FROM order_events e WHERE e.order_id=ride_orders.id
              AND e.actor_phone=? AND e.event_type='rejected')
            AND NOT (length(ride_time)=16 AND ride_time<?) AND NOT (ride_time='' AND created_at<?)))"""
        # nobody needs a request whose time passed 3 hours ago, or one for any time after 3 days
        params.extend([phone,phone,phone,local_time(now_ts()-3*3600),now_ts()-3*86400])
    elif phone:
        q += " WHERE client_phone=? OR driver_phone=?"
        params.extend([phone, phone])
    q += " ORDER BY created_at DESC"
    rows = cur.execute(q, tuple(params)).fetchall()
    conn.close()
    return [_row_to_order(r) for r in rows]


def change_order(order_id, where, args, updates, values, event, actor, payload=""):
    """Atomic transition. Callers supply fixed SQL predicates, never user SQL."""
    conn = get_conn()
    try:
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            before=conn.execute("SELECT client_phone,driver_phone,from_place,to_place FROM ride_orders WHERE id=?", (order_id,)).fetchone()
            cur = conn.execute(
                f"UPDATE ride_orders SET {updates}, updated_at=? WHERE id=? AND ({where})",
                (*values, now_ts(), order_id, *args))
            if cur.rowcount != 1:
                return None
            conn.execute(
                "INSERT INTO order_events (order_id,event_type,actor_phone,payload,created_at) VALUES (?,?,?,?,?)",
                (order_id,event,actor,payload,now_ts()))
            if event in ("offered","accepted","offer_declined","done","canceled"):
                import smart
                after=conn.execute("SELECT client_phone,driver_phone,offer_price FROM ride_orders WHERE id=?", (order_id,)).fetchone()
                other=after["client_phone"] if actor!=after["client_phone"] else (after["driver_phone"] or before["driver_phone"])
                titles={"offered":"Narx taklifi","accepted":"Safar tasdiqlandi","offer_declined":"Taklif rad etildi","done":"Safar yakunlandi","canceled":"Safar bekor qilindi"}
                route=smart.route_text(before["from_place"],before["to_place"])
                kind=conn.execute("SELECT kind FROM smart_rides WHERE order_id=?", (order_id,)).fetchone()
                parcel=bool(kind) and kind["kind"]=="delivery"
                section="Posilka" if parcel else "Safarlarim"
                if parcel:titles.update(accepted="Posilka kelishildi",done="Posilka topshirildi",canceled="Posilka bekor qilindi")
                if event=="offered":
                    text=f"{route}: {smart.money_text(after['offer_price'])}. {section} bo‘limida qabul qiling yoki rad eting."
                elif event=="done":
                    text=f"{route}. {section} bo‘limida baho bering."
                else:
                    text=f"{route}. {section} bo‘limini tekshiring."
                smart.notify(conn,other,titles[event],text,"parcels" if parcel else "")
            if event in ("done","canceled"):
                conn.execute("DELETE FROM ride_locations WHERE order_id=?", (order_id,))
    finally:
        conn.close()
    return get_order(order_id)


def respond_order(order_id, driver_phone, action, offer_price="", reason=""):
    if action == "reject":
        # Declining an open request must not cancel it for other drivers.
        return change_order(order_id, "status='pending' AND client_phone<>?", (driver_phone,),
                            "status='pending'", (), "rejected",driver_phone)
    return change_order(order_id, "status='pending' AND client_phone<>?", (driver_phone,),
                        "status='offered',driver_phone=?,offer_price=?", (driver_phone,offer_price),
                        "offered",driver_phone)


def decide_offer(order_id, client_phone, accept):
    if accept:
        return change_order(order_id, "status='offered' AND client_phone=?", (client_phone,),
                            "status='accepted'", (), "accepted", client_phone)
    return change_order(order_id, "status='offered' AND client_phone=?", (client_phone,),
                        "status='pending',driver_phone='',offer_price=''", (), "offer_declined", client_phone)


def update_order_status(order_id, status, actor_phone):
    previous = {"on_the_way": "accepted", "done": "on_the_way"}.get(status)
    if not previous:
        return None
    return change_order(order_id, "status=? AND driver_phone=?", (previous,actor_phone),
                        "status=?", (status,), status, actor_phone)


def cancel_order(order_id, actor_phone, reason):
    return change_order(order_id,
                        "status IN ('pending','offered','accepted','on_the_way') AND (client_phone=? OR driver_phone=?)",
                        (actor_phone,actor_phone), "status='canceled',canceled_by=?,cancel_reason=?",
                        (actor_phone,reason),"canceled",actor_phone)


def order_stats() -> Dict[str, Any]:
    conn = get_conn(); cur = conn.cursor()
    total = cur.execute("SELECT COUNT(*) c FROM ride_orders").fetchone()["c"]
    pending = cur.execute("SELECT COUNT(*) c FROM ride_orders WHERE status='pending'").fetchone()["c"]
    accepted = cur.execute("SELECT COUNT(*) c FROM ride_orders WHERE status='accepted'").fetchone()["c"]
    on_the_way = cur.execute("SELECT COUNT(*) c FROM ride_orders WHERE status='on_the_way'").fetchone()["c"]
    done = cur.execute("SELECT COUNT(*) c FROM ride_orders WHERE status='done'").fetchone()["c"]
    canceled = cur.execute("SELECT COUNT(*) c FROM ride_orders WHERE status='canceled'").fetchone()["c"]
    reasons_rows = cur.execute("SELECT cancel_reason, COUNT(*) c FROM ride_orders WHERE status='canceled' GROUP BY cancel_reason ORDER BY c DESC").fetchall()
    conn.close()
    return {
      "total": int(total), "pending": int(pending), "accepted": int(accepted),
      "on_the_way": int(on_the_way), "done": int(done), "canceled": int(canceled),
      "cancel_reasons": [{"reason": r["cancel_reason"] or "unknown", "count": int(r["c"])} for r in reasons_rows]
    }


def json_dumps(obj: Any) -> str:
    try:
        return json.dumps(obj, ensure_ascii=False)
    except Exception:
        return "{}"


# ---------------- Drivers / Reviews / Trust ----------------
def ensure_driver_profile(phone: str) -> None:
    conn = get_conn(); cur = conn.cursor()
    cur.execute("INSERT INTO driver_profiles (phone, updated_at) VALUES (?,?) ON CONFLICT DO NOTHING", (phone, now_ts()))
    conn.commit(); conn.close()


def set_driver_verified(phone: str, verified: int) -> Dict[str, Any]:
    ensure_driver_profile(phone)
    conn = get_conn(); cur = conn.cursor()
    cur.execute("UPDATE driver_profiles SET verified=?, updated_at=? WHERE phone=?", (1 if verified else 0, now_ts(), phone))
    conn.commit(); conn.close()
    return get_driver_profile(phone)


def set_driver_busy(phone: str, busy: int) -> Dict[str, Any]:
    ensure_driver_profile(phone)
    conn = get_conn(); cur = conn.cursor()
    available = 0 if busy else 1
    cur.execute("UPDATE driver_profiles SET busy=?, available=?, updated_at=? WHERE phone=?", (1 if busy else 0, available, now_ts(), phone))
    conn.commit(); conn.close()
    return get_driver_profile(phone)


def pin_driver(phone: str, pinned: int) -> Dict[str, Any]:
    ensure_driver_profile(phone)
    conn = get_conn(); cur = conn.cursor()
    cur.execute("UPDATE driver_profiles SET pinned=?, updated_at=? WHERE phone=?", (1 if pinned else 0, now_ts(), phone))
    conn.commit(); conn.close()
    return get_driver_profile(phone)


def get_driver_profile(phone: str) -> Dict[str, Any]:
    ensure_driver_profile(phone)
    conn = get_conn(); cur = conn.cursor()
    r = cur.execute("SELECT * FROM driver_profiles WHERE phone=?", (phone,)).fetchone()
    conn.close()
    return {
      "phone": r["phone"], "level": int(r["level"]), "trust_score": float(r["trust_score"]),
      "verified": int(r["verified"]), "busy": int(r["busy"]), "available": int(r["available"]), "pinned": int(r["pinned"])
    }


def recalc_driver_level_and_trust(phone: str) -> Dict[str, Any]:
    ensure_driver_profile(phone)
    st = get_user_stats(phone)
    conn = get_conn(); cur = conn.cursor()
    rev = cur.execute("SELECT COALESCE(AVG(rating),0) a, COUNT(*) c FROM reviews WHERE driver_phone=?", (phone,)).fetchone()
    avg_rating = float(rev["a"] or 0)
    review_count = int(rev["c"] or 0)
    level = 1 + min(9, st["points"] // 20)
    trust = min(100.0, max(0.0, 40 + avg_rating * 10 + min(30, review_count) * 0.5 + min(20, st["points"]/10)))
    cur.execute("UPDATE driver_profiles SET level=?, trust_score=?, updated_at=? WHERE phone=?", (int(level), float(trust), now_ts(), phone))
    conn.commit(); conn.close()
    return get_driver_profile(phone)


# Ready-made comments, by who is being rated. The app holds their wording (RATE_TAGS).
REVIEW_TAGS = {"driver": ("clean", "ontime", "polite", "careful", "late", "reckless"),
               "client": ("ontime", "polite", "late", "rude")}


def rate_order(order_id: str, actor_phone: str, rating: int, tags=()) -> Optional[Dict[str, Any]]:
    """The two people of a finished ride rate each other, once per ride (rating again replaces it)."""
    order = get_order(order_id)
    if not order or order["status"] != "done" or actor_phone not in (order["client_phone"], order["driver_phone"]):
        return None
    by_client = actor_phone == order["client_phone"]
    rated = order["driver_phone"] if by_client else order["client_phone"]
    known = REVIEW_TAGS["driver" if by_client else "client"]
    if not set(tags) <= set(known):
        raise ValueError("invalid_tags")
    comment = ",".join(t for t in known if t in tags)
    with get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("DELETE FROM reviews WHERE order_id=? AND reviewer_phone=?", (order_id, actor_phone))
        conn.execute("INSERT INTO reviews (id, driver_phone, reviewer_phone, rating, comment, created_at, order_id) VALUES (?,?,?,?,?,?,?)",
                     (f"rev_{uuid.uuid4().hex}", rated, actor_phone, rating, comment, now_ts(), order_id))
    if by_client:
        recalc_driver_level_and_trust(rated)
    return get_user_stats(rated)


def ratings_given(phone: str) -> Dict[str, Any]:
    with get_conn() as conn:
        return {r["order_id"]: (r["rating"], r["comment"].split(",") if r["comment"] else []) for r in
                conn.execute("SELECT order_id, rating, comment FROM reviews WHERE reviewer_phone=? AND order_id IS NOT NULL", (phone,))}


def list_reviews(driver_phone: str) -> List[Dict[str, Any]]:
    conn = get_conn(); cur = conn.cursor()
    rows = cur.execute("SELECT * FROM reviews WHERE driver_phone=? ORDER BY created_at DESC", (driver_phone,)).fetchall()
    conn.close()
    return [{"id":r["id"],"driver_phone":r["driver_phone"],"rating":r["rating"],"comment":r["comment"],"created_at":r["created_at"]} for r in rows]


def top_drivers(limit: int = 10) -> List[Dict[str, Any]]:
    conn = get_conn(); cur = conn.cursor()
    rows = cur.execute("SELECT * FROM driver_profiles ORDER BY pinned DESC, verified DESC, trust_score DESC, level DESC LIMIT ?", (int(limit),)).fetchall()
    conn.close()
    return [{"phone":r["phone"],"level":r["level"],"trust_score":r["trust_score"],"verified":r["verified"],"busy":r["busy"],"available":r["available"],"pinned":r["pinned"]} for r in rows]


# ---------------- Favorites / News / Reports / Notifications ----------------
def toggle_favorite(user_phone: str, driver_phone: str) -> Dict[str, Any]:
    conn = get_conn(); cur = conn.cursor()
    ex = cur.execute("SELECT id FROM favorites WHERE user_phone=? AND driver_phone=?", (user_phone, driver_phone)).fetchone()
    if ex:
        cur.execute("DELETE FROM favorites WHERE id=?", (ex["id"],))
        fav = False
    else:
        cur.execute("INSERT INTO favorites (user_phone, driver_phone, created_at) VALUES (?,?,?)", (user_phone, driver_phone, now_ts()))
        fav = True
    conn.commit(); conn.close()
    return {"favorite": fav}


def list_favorites(user_phone: str) -> List[Dict[str, Any]]:
    conn = get_conn(); cur = conn.cursor()
    rows = cur.execute("SELECT driver_phone, created_at FROM favorites WHERE user_phone=? ORDER BY created_at DESC", (user_phone,)).fetchall()
    conn.close()
    return [{"driver_phone":r["driver_phone"],"created_at":r["created_at"]} for r in rows]


def add_report(ad_id: str, reporter_phone: str, reason: str) -> Dict[str, Any]:
    rid = f"rep_{uuid.uuid4().hex}"
    conn = get_conn(); cur = conn.cursor()
    cur.execute("INSERT INTO reports (id, ad_id, reporter_phone, reason, created_at) VALUES (?,?,?,?,?)", (rid, ad_id, reporter_phone, reason, now_ts()))
    conn.commit(); conn.close()
    add_moderation_flag(reporter_phone, "report", 2, reason)
    auto = maybe_auto_hide_ad(ad_id, threshold=3)
    return {"id": rid, "auto_hide": auto}


def list_reports() -> List[Dict[str, Any]]:
    conn = get_conn(); cur = conn.cursor()
    rows = cur.execute("SELECT * FROM reports ORDER BY created_at DESC").fetchall()
    conn.close()
    return [{"id":r["id"],"ad_id":r["ad_id"],"reporter_phone":r["reporter_phone"],"reason":r["reason"],"created_at":r["created_at"]} for r in rows]


def clear_notifications(user_phone: str) -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM notifications WHERE user_phone=?", (user_phone,))


def push_notification(user_phone: str, title: str, body: str) -> Dict[str, Any]:
    nid = f"ntf_{uuid.uuid4().hex}"
    conn = get_conn(); cur = conn.cursor()
    cur.execute("INSERT INTO notifications (id, user_phone, title, body, read, created_at) VALUES (?,?,?,?,0,?)", (nid, user_phone, title, body, now_ts()))
    conn.commit(); conn.close()
    return {"id": nid}


def list_notifications(user_phone: str) -> List[Dict[str, Any]]:
    conn = get_conn(); cur = conn.cursor()
    rows = cur.execute("SELECT * FROM notifications WHERE user_phone=? ORDER BY created_at DESC", (user_phone,)).fetchall()
    conn.close()
    return [{"id":r["id"],"title":r["title"],"body":r["body"],"read":r["read"],"created_at":r["created_at"]} for r in rows]


# ---------------- Booking / Route Subscription / Moderation ----------------
def create_booking(ad_id: str, client_phone: str, driver_phone: str, booking_time: str, seats: int, seat_ids=None) -> Optional[Dict[str, Any]]:
    bid = f"book_{uuid.uuid4().hex}"
    conn = get_conn()
    try:
        # Claim seats and create the booking in a single transaction.
        with conn:
            selected = None
            if ad_id:
                conn.execute("BEGIN IMMEDIATE")
                ad = conn.execute("""SELECT seats, seat_layout FROM ads
                    WHERE id=? AND phone=? AND role='driver' AND created_at > ?
                    AND NOT EXISTS (SELECT 1 FROM hidden_ads WHERE ad_id=ads.id)""",
                    (ad_id,driver_phone,now_ts() - AD_TTL_SECONDS)).fetchone()
                if not ad or ad["seats"] < seats:
                    return None
                layout = json.loads(ad["seat_layout"]) if ad["seat_layout"] is not None else None
                if layout is not None:
                    selected = seat_ids if seat_ids is not None else layout[:seats]
                    if len(selected) != seats or not set(selected).issubset(layout):
                        return None
                    remaining = [seat for seat in layout if seat not in selected]
                    conn.execute("UPDATE ads SET seats=?,seat_layout=? WHERE id=?",
                                 (len(remaining),json.dumps(remaining),ad_id))
                elif seat_ids is not None:
                    return None
                else:
                    conn.execute("UPDATE ads SET seats=seats-? WHERE id=?", (seats,ad_id))
            elif seat_ids is not None:
                return None
            conn.execute("""
                INSERT INTO bookings (id, ad_id, client_phone, driver_phone, booking_time, seats, status, created_at, seat_ids)
                VALUES (?,?,?,?,?,?,?,?,?)
            """, (bid,ad_id,client_phone,driver_phone,booking_time,seats,"pending",now_ts(),
                  json.dumps(selected) if selected is not None else None))
            import smart
            smart.notify(conn, driver_phone, "Yangi bron",
                         " · ".join(filter(None, (smart.time_text(booking_time), f"{seats} kishi"))) + ". Bronlar bo‘limini tekshiring.")
    finally:
        conn.close()
    return {"id": bid, "seat_ids": selected}


def add_route_subscription(user_phone: str, from_place: str, to_place: str) -> Dict[str, Any]:
    sid = f"sub_{uuid.uuid4().hex}"
    conn = get_conn(); cur = conn.cursor()
    cur.execute("INSERT INTO route_subscriptions (id, user_phone, from_place, to_place, active, created_at) VALUES (?,?,?,?,1,?)",
                (sid, user_phone, from_place, to_place, now_ts()))
    conn.commit(); conn.close()
    return {"id": sid}


def list_route_subscriptions(user_phone: str) -> List[Dict[str, Any]]:
    conn = get_conn(); cur = conn.cursor()
    rows = cur.execute("SELECT * FROM route_subscriptions WHERE user_phone=? AND active=1 ORDER BY created_at DESC", (user_phone,)).fetchall()
    conn.close()
    return [{"id":r["id"],"from":r["from_place"],"to":r["to_place"],"created_at":r["created_at"]} for r in rows]


def add_moderation_flag(actor_phone: str, kind: str, score: int, note: str = "") -> Dict[str, Any]:
    mid = f"mod_{uuid.uuid4().hex}"
    conn = get_conn(); cur = conn.cursor()
    cur.execute("INSERT INTO moderation_flags (id, actor_phone, kind, score, note, created_at) VALUES (?,?,?,?,?,?)",
                (mid, actor_phone, kind, int(score), note, now_ts()))
    conn.commit(); conn.close()
    return {"id": mid}


def anti_spam_score(actor_phone: str, window_seconds: int = 3600) -> Dict[str, Any]:
    cutoff = now_ts() - int(window_seconds)
    conn = get_conn(); cur = conn.cursor()
    rows = cur.execute("SELECT COALESCE(SUM(score),0) s, COUNT(*) c FROM moderation_flags WHERE actor_phone=? AND created_at>?", (actor_phone, cutoff)).fetchone()
    conn.close()
    s = int(rows["s"] or 0); c = int(rows["c"] or 0)
    level = "ok" if s < 8 else "warn" if s < 20 else "block"
    return {"actor_phone": actor_phone, "score": s, "events": c, "level": level}



def list_bookings(client_phone: str = "", driver_phone: str = "") -> List[Dict[str, Any]]:
    conn = get_conn(); cur = conn.cursor()
    q = "SELECT * FROM bookings"
    params = []
    if client_phone and driver_phone:
        q += " WHERE client_phone=? OR driver_phone=?"
        params += [client_phone, driver_phone]
    elif client_phone:
        q += " WHERE client_phone=?"
        params += [client_phone]
    elif driver_phone:
        q += " WHERE driver_phone=?"
        params += [driver_phone]
    q += " ORDER BY created_at DESC"
    rows = cur.execute(q, tuple(params)).fetchall()
    conn.close()
    return [{"id":r["id"],"ad_id":r["ad_id"],"client_phone":r["client_phone"],"driver_phone":r["driver_phone"],"booking_time":r["booking_time"],"seats":r["seats"],"seat_ids":json.loads(r["seat_ids"]) if r["seat_ids"] is not None else None,"status":r["status"],"created_at":r["created_at"]} for r in rows]


def driver_calendar(driver_phone: str) -> List[Dict[str, Any]]:
    conn = get_conn(); cur = conn.cursor()
    rows = cur.execute("SELECT id, booking_time, seats, seat_ids, status, client_phone FROM bookings WHERE driver_phone=? AND status!='canceled' ORDER BY booking_time ASC", (driver_phone,)).fetchall()
    conn.close()
    return [{"id":r["id"],"booking_time":r["booking_time"],"seats":r["seats"],"seat_ids":json.loads(r["seat_ids"]) if r["seat_ids"] is not None else None,"status":r["status"],"client_phone":r["client_phone"]} for r in rows]


def due_booking_reminders(within_minutes: int = 30) -> List[Dict[str, Any]]:
    # expects booking_time in ISO-like "YYYY-MM-DDTHH:MM" or similar parseable by datetime.fromisoformat
    # booking_time comes from the user's <input type="datetime-local">, i.e. local
    # Uzbekistan time (UTC+5) without a zone. The server runs in UTC, so compare
    # against local "now", not utcnow() (that was 5 hours off).
    import datetime
    import os
    tz_offset_hours = float(os.environ.get("APP_TZ_OFFSET_HOURS", "5"))
    now = datetime.datetime.utcnow() + datetime.timedelta(hours=tz_offset_hours)
    end = now + datetime.timedelta(minutes=int(within_minutes))
    rows = list_bookings()
    due = []
    for b in rows:
        t = str(b.get("booking_time", "")).strip().replace(" ", "T")
        try:
            bt = datetime.datetime.fromisoformat(t)
        except Exception:
            continue
        if bt.tzinfo is not None:
            # explicit zone given: convert to the same naive local time as `now`
            bt = (bt.astimezone(datetime.timezone.utc).replace(tzinfo=None)
                  + datetime.timedelta(hours=tz_offset_hours))
        if now <= bt <= end and b.get("status") in {"pending", "accepted"}:
            due.append(b)
    return due



def maybe_auto_hide_ad(ad_id: str, threshold: int = 3) -> Dict[str, Any]:
    if not ad_id:
        return {"hidden": False, "reports": 0}
    conn = get_conn(); cur = conn.cursor()
    # Count people, not reports: one user must not be able to hide an ad alone.
    c = cur.execute("SELECT COUNT(DISTINCT reporter_phone) c FROM reports WHERE ad_id=?", (ad_id,)).fetchone()["c"]
    hidden = cur.execute("SELECT ad_id FROM hidden_ads WHERE ad_id=?", (ad_id,)).fetchone()
    if int(c) >= int(threshold) and not hidden:
        cur.execute("INSERT INTO hidden_ads (ad_id, reason, created_at) VALUES (?,?,?)", (ad_id, f"auto_flag_{c}", now_ts()))
        conn.commit()
        hidden = True
    conn.close()
    return {"hidden": bool(hidden), "reports": int(c)}


def create_ticket(user_phone: str, subject: str, message: str) -> Dict[str, Any]:
    tid = f"tic_{uuid.uuid4().hex}"
    conn = get_conn(); cur = conn.cursor()
    cur.execute("INSERT INTO support_tickets (id, user_phone, subject, message, status, admin_reply, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)",
                (tid, user_phone, subject, message, "open", "", now_ts(), now_ts()))
    conn.commit(); conn.close()
    return {"id": tid}


def list_tickets(user_phone: str = "") -> List[Dict[str, Any]]:
    conn = get_conn(); cur = conn.cursor()
    if user_phone:
        rows = cur.execute("SELECT * FROM support_tickets WHERE user_phone=? ORDER BY created_at DESC", (user_phone,)).fetchall()
    else:
        rows = cur.execute("SELECT * FROM support_tickets ORDER BY created_at DESC").fetchall()
    conn.close()
    return [{"id":r["id"],"user_phone":r["user_phone"],"subject":r["subject"],"message":r["message"],"status":r["status"],"admin_reply":r["admin_reply"],"created_at":r["created_at"],"updated_at":r["updated_at"]} for r in rows]


def reply_ticket(ticket_id: str, admin_reply: str, status: str = "answered") -> Optional[Dict[str, Any]]:
    conn = get_conn(); cur = conn.cursor()
    cur.execute("UPDATE support_tickets SET admin_reply=?, status=?, updated_at=? WHERE id=?", (admin_reply, status, now_ts(), ticket_id))
    conn.commit()
    row = cur.execute("SELECT * FROM support_tickets WHERE id=?", (ticket_id,)).fetchone()
    conn.close()
    if not row: return None
    return {"id":row["id"],"status":row["status"],"admin_reply":row["admin_reply"]}


def ops_analytics() -> Dict[str, Any]:
    conn = get_conn(); cur = conn.cursor()
    top_routes = cur.execute("SELECT from_place, to_place, COUNT(*) c FROM ads GROUP BY from_place, to_place ORDER BY c DESC LIMIT 10").fetchall()
    top_dr = cur.execute("SELECT phone, points FROM user_stats ORDER BY points DESC LIMIT 10").fetchall()
    total_orders = cur.execute("SELECT COUNT(*) c FROM ride_orders").fetchone()["c"]
    canceled = cur.execute("SELECT COUNT(*) c FROM ride_orders WHERE status='canceled'").fetchone()["c"]
    cancellation_rate = (float(canceled)/float(total_orders)*100.0) if total_orders else 0.0
    hidden_ads = cur.execute("SELECT COUNT(*) c FROM hidden_ads").fetchone()["c"]
    open_tickets = cur.execute("SELECT COUNT(*) c FROM support_tickets WHERE status='open'").fetchone()["c"]
    conn.close()
    return {
      "top_routes": [{"from":r["from_place"],"to":r["to_place"],"count":int(r["c"])} for r in top_routes],
      "top_drivers": [{"phone":r["phone"],"points":int(r["points"])} for r in top_dr],
      "cancellation_rate": round(cancellation_rate,2),
      "hidden_ads": int(hidden_ads),
      "open_tickets": int(open_tickets)
    }
