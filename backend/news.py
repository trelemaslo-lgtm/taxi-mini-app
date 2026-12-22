"""News with a picture and likes, and the banner shown when the app opens. Only admins publish them."""
import base64
import binascii
import re
import uuid

import db

MAX_PICTURE = 1_500_000   # characters of base64, about 1.1 MB
PICTURE = re.compile(r"data:(image/(?:jpeg|png|webp));base64,([A-Za-z0-9+/]+={0,2})")


def init():
    with db.get_conn() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS media (id TEXT PRIMARY KEY, mime TEXT NOT NULL, data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS news_likes (news_id TEXT NOT NULL, phone TEXT NOT NULL, PRIMARY KEY (news_id, phone));
        CREATE TABLE IF NOT EXISTS banner (id INTEGER PRIMARY KEY, media_id TEXT NOT NULL);
        """)


def picture(data):
    match = PICTURE.fullmatch(data) if isinstance(data, str) and len(data) <= MAX_PICTURE else None
    if not match:
        raise ValueError("invalid_image")
    try:
        base64.b64decode(match[2], validate=True)
    except binascii.Error:
        raise ValueError("invalid_image")
    return match.groups()


def add_media(conn, mime, data):
    media_id = uuid.uuid4().hex
    conn.execute("INSERT INTO media VALUES(?,?,?)", (media_id, mime, data))
    return media_id


def media(media_id):
    with db.get_conn() as conn:
        r = conn.execute("SELECT mime,data FROM media WHERE id=?", (media_id,)).fetchone()
    return (r["mime"], base64.b64decode(r["data"])) if r else None


def add(title, body, image=""):
    found = picture(image) if image else None
    with db.get_conn() as conn:
        media_id = add_media(conn, *found) if found else ""
        news_id = f"news_{uuid.uuid4().hex}"
        conn.execute("INSERT INTO news (id,title,body,image,created_at) VALUES(?,?,?,?,?)", (news_id, title, body, media_id, db.now_ts()))
    return news_id


def latest(phone):
    with db.get_conn() as conn:
        rows = conn.execute("""SELECT n.id,n.title,n.body,n.image,n.created_at,
              (SELECT COUNT(*) FROM news_likes l WHERE l.news_id=n.id) AS likes,
              (SELECT COUNT(*) FROM news_likes l WHERE l.news_id=n.id AND l.phone=?) AS liked
            FROM news n ORDER BY n.created_at DESC, n.id LIMIT 30""", (phone,)).fetchall()
    return [{**{k: r[k] for k in ("id", "title", "body", "image", "created_at")}, "likes": int(r["likes"]), "liked": bool(r["liked"])} for r in rows]


def like(news_id, phone, liked):
    """Sets this person's like; the new count, or None when the news is gone."""
    with db.get_conn() as conn:
        if not conn.execute("SELECT 1 FROM news WHERE id=?", (news_id,)).fetchone():
            return None
        if liked:
            conn.execute("INSERT INTO news_likes VALUES(?,?) ON CONFLICT DO NOTHING", (news_id, phone))
        else:
            conn.execute("DELETE FROM news_likes WHERE news_id=? AND phone=?", (news_id, phone))
        return int(conn.execute("SELECT COUNT(*) AS c FROM news_likes WHERE news_id=?", (news_id,)).fetchone()["c"])


def delete(news_id):
    with db.get_conn() as conn:
        conn.execute("DELETE FROM media WHERE id=(SELECT image FROM news WHERE id=?)", (news_id,))
        conn.execute("DELETE FROM news_likes WHERE news_id=?", (news_id,))
        return conn.execute("DELETE FROM news WHERE id=?", (news_id,)).rowcount == 1


def banner():
    with db.get_conn() as conn:
        r = conn.execute("SELECT media_id FROM banner WHERE id=1").fetchone()
    return r["media_id"] if r else ""


def set_banner(image):
    """Replaces the banner; an empty image takes it down."""
    found = picture(image) if image else None
    with db.get_conn() as conn:
        conn.execute("DELETE FROM media WHERE id=(SELECT media_id FROM banner WHERE id=1)")
        conn.execute("DELETE FROM banner WHERE id=1")
        media_id = add_media(conn, *found) if found else ""
        if media_id:
            conn.execute("INSERT INTO banner VALUES(1,?)", (media_id,))
    return media_id
