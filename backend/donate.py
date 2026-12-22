"""Donations by card transfer: a person says they sent money, and it counts once an admin has seen it arrive.

No payment service is connected, so nothing here moves money or proves that it moved.
"""
import re
import time
import uuid

import db
import smart
import social

TASHKENT = 5 * 3600
MAX_WAITING = 3   # unchecked transfers one person may have


def init():
    with db.get_conn() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS donate_card (id INTEGER PRIMARY KEY, card TEXT NOT NULL, holder TEXT NOT NULL, goal INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS donation_claims (
          id TEXT PRIMARY KEY, phone TEXT NOT NULL, amount INTEGER NOT NULL, message TEXT NOT NULL, hidden INTEGER NOT NULL,
          status TEXT NOT NULL, created_at INTEGER NOT NULL
        );
        """)


def month_start(now):
    local = time.gmtime(now + TASHKENT)
    return now + TASHKENT - ((local.tm_mday - 1) * 86400 + local.tm_hour * 3600 + local.tm_min * 60 + local.tm_sec) - TASHKENT


def card():
    with db.get_conn() as conn:
        r = conn.execute("SELECT card,holder,goal FROM donate_card WHERE id=1").fetchone()
    return {k: r[k] for k in ("card", "holder", "goal")} if r else None


def set_card(data):
    """An empty number closes donations."""
    number, holder, goal = re.sub(r"\s", "", str(data.get("card") or "")), str(data.get("holder") or "").strip()[:60], data.get("goal") or 0
    if number and not re.fullmatch(r"[0-9]{16}", number):
        raise ValueError("invalid_card")
    if number and not holder:
        raise ValueError("missing_holder")
    if type(goal) is not int or not 0 <= goal <= 10**12:
        raise ValueError("invalid_goal")
    with db.get_conn() as conn:
        conn.execute("DELETE FROM donate_card WHERE id=1")
        if number:
            conn.execute("INSERT INTO donate_card VALUES(1,?,?,?)", (number, holder, goal))


def overview(phone):
    with db.get_conn() as conn:
        month = conn.execute("SELECT COALESCE(SUM(amount),0) AS s FROM donation_claims WHERE status='confirmed' AND created_at>=?",
                             (month_start(db.now_ts()),)).fetchone()["s"]
        top = conn.execute("""SELECT phone,SUM(amount) AS total,MAX(created_at) AS last FROM donation_claims
            WHERE status='confirmed' AND hidden=0 GROUP BY phone ORDER BY total DESC,last LIMIT 10""").fetchall()
        mine = conn.execute("SELECT amount,status,created_at FROM donation_claims WHERE phone=? ORDER BY created_at DESC,id LIMIT 5", (phone,)).fetchall()
    who = social.people({r["phone"] for r in top}, False)
    return {"card": card(), "month": int(month),
            "top": [{"name": who[r["phone"]]["name"] or "Do‘stimiz", "total": int(r["total"]), "me": r["phone"] == phone} for r in top],
            "mine": [{k: r[k] for k in ("amount", "status", "created_at")} for r in mine]}


def claim(phone, data, admins):
    """False when this person already has too many transfers waiting."""
    amount, message = data.get("amount"), str(data.get("message") or "").strip()[:200]
    if type(amount) is not int or not 1000 <= amount <= 10**9:
        raise ValueError("invalid_amount")
    if not card():
        raise ValueError("donations_closed")
    with db.get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if conn.execute("SELECT COUNT(*) AS c FROM donation_claims WHERE phone=? AND status='pending'", (phone,)).fetchone()["c"] >= MAX_WAITING:
            return False
        conn.execute("INSERT INTO donation_claims VALUES(?,?,?,?,?,'pending',?)",
                     (uuid.uuid4().hex, phone, amount, message, int(data.get("hidden") is True), db.now_ts()))
    smart.deliver(sorted(admins), f"Yangi donat: {smart.money_text(amount)}\nPul kartaga tushganini tekshirib, admin panelda tasdiqlang.")
    return True


def waiting():
    with db.get_conn() as conn:
        rows = conn.execute("SELECT * FROM donation_claims WHERE status='pending' ORDER BY created_at,id LIMIT 100").fetchall()
    who = social.people({r["phone"] for r in rows}, False)
    return [{"name": who[r["phone"]]["name"], **{k: r[k] for k in ("id", "phone", "amount", "message", "created_at")}} for r in rows]


def decide(claim_id, confirmed):
    """Settles a transfer once; only a confirmed one is added to the donations."""
    with db.get_conn() as conn:
        if conn.execute("UPDATE donation_claims SET status=? WHERE id=? AND status='pending'",
                        ("confirmed" if confirmed else "rejected", claim_id)).rowcount != 1:
            return False
        r = conn.execute("SELECT phone,amount,created_at FROM donation_claims WHERE id=?", (claim_id,)).fetchone()
        money = smart.money_text(r["amount"])
        if confirmed:
            conn.execute("INSERT INTO donations (id,phone,amount,created_at) VALUES(?,?,?,?)", (claim_id, r["phone"], float(r["amount"]), r["created_at"]))
            smart.notify(conn, r["phone"], "Donatingiz uchun rahmat!", f"{money} qabul qilindi. Loyihani qo‘llab-quvvatlaganingizdan xursandmiz.")
        else:
            smart.notify(conn, r["phone"], "Donat tasdiqlanmadi", f"{money} kartaga tushgani ko‘rinmadi. O‘tkazgan bo‘lsangiz, Yordam bo‘limiga yozing.")
    return True
