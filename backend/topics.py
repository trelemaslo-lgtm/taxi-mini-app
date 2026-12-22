"""Topics: every ad belongs to one. An admin creates them.

A "route" topic sets where the ad goes; a "price" topic sets the price and the address is typed in.
"""
import uuid

import db
import travel

COLORS = {"accent", "blue", "green", "red", "amber", "violet", "pink", "teal", "slate"}


def init():
    with db.get_conn() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS topics (
          id TEXT PRIMARY KEY, kind TEXT NOT NULL, name TEXT NOT NULL, emoji TEXT NOT NULL, color TEXT NOT NULL,
          from_place TEXT NOT NULL, to_place TEXT NOT NULL, price INTEGER NOT NULL,
          created_at INTEGER NOT NULL, deleted INTEGER NOT NULL
        );
        """)
        # Deleted topics stay as rows, so the first two come only with a new database.
        if not conn.execute("SELECT COUNT(*) c FROM topics").fetchone()["c"]:
            for n, (a, b, emoji, color) in enumerate((("Samarqand", "Toshkent", "🚕", "blue"), ("Toshkent", "Samarqand", "🕌", "amber")), 1):
                conn.execute("INSERT INTO topics VALUES(?,?,?,?,?,?,?,?,?,0) ON CONFLICT DO NOTHING",
                             (f"first-{n}", "route", f"{a} – {b}", emoji, color, a, b, 0, n))


def as_dict(r):
    return {**{k: r[k] for k in ("id", "kind", "name", "emoji", "color", "price")}, "from": r["from_place"], "to": r["to_place"]}


def every():
    with db.get_conn() as conn:
        return [as_dict(r) for r in conn.execute("SELECT * FROM topics WHERE deleted=0 ORDER BY created_at, id")]


def get(topic_id):
    with db.get_conn() as conn:
        r = conn.execute("SELECT * FROM topics WHERE id=? AND deleted=0", (str(topic_id or ""),)).fetchone()
    return as_dict(r) if r else None


def save(data):
    """Creates a topic, or changes the one named by "id". None when that one is gone."""
    kind, name, emoji = data.get("kind"), str(data.get("name") or "").strip(), str(data.get("emoji") or "").strip()
    if kind not in ("route", "price") or not 1 <= len(name) <= 40 or data.get("color") not in COLORS:
        raise ValueError("invalid_topic")
    if not 1 <= len(emoji) <= 16 or any(c.isalnum() or c.isspace() or c.isascii() for c in emoji):
        raise ValueError("invalid_emoji")
    places, price = ["", ""], 0
    if kind == "route":
        places = travel.route(data)
    else:
        price = data.get("price")
        if type(price) is not int or not 0 < price <= 10**9:
            raise ValueError("invalid_price")
    values = (kind, name, emoji, data["color"], *places, price)
    with db.get_conn() as conn:
        if data.get("id"):
            changed = conn.execute("""UPDATE topics SET kind=?,name=?,emoji=?,color=?,from_place=?,to_place=?,price=?
                WHERE id=? AND deleted=0""", (*values, str(data["id"]))).rowcount
            return str(data["id"]) if changed else None
        topic_id = uuid.uuid4().hex
        conn.execute("INSERT INTO topics VALUES(?,?,?,?,?,?,?,?,?,0)", (topic_id, *values, db.now_ts()))
    return topic_id


def delete(topic_id):
    with db.get_conn() as conn:
        return conn.execute("UPDATE topics SET deleted=1 WHERE id=? AND deleted=0", (topic_id,)).rowcount == 1
