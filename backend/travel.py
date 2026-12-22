"""Parcels (delivery orders with a photo and a recipient) and the drivers' regular timetable."""
import re
import uuid

import db
import smart
import social

SIZES = {"small": "Kichik", "medium": "O‘rta", "large": "Katta"}


def init():
    with db.get_conn() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS parcels (
          order_id TEXT PRIMARY KEY, size TEXT NOT NULL, item TEXT NOT NULL, photo TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS schedules (
          id TEXT PRIMARY KEY, phone TEXT NOT NULL, from_place TEXT NOT NULL, to_place TEXT NOT NULL,
          depart TEXT NOT NULL, days TEXT NOT NULL, price INTEGER NOT NULL, seats INTEGER NOT NULL, created_at INTEGER NOT NULL
        );
        """)


def route(data):
    places = [str(data.get(k) or "").strip()[:60] for k in ("from", "to")]
    if not all(places) or places[0].lower() == places[1].lower():
        raise ValueError("invalid_route")
    return places


def create_parcel(account, data):
    places = route(data)
    item, name = (str(data.get(k) or "").strip()[:80] for k in ("item", "recipient_name"))
    phone, price, photo = str(data.get("recipient_phone") or "").strip(), str(data.get("price") or "").strip(), str(data.get("photo") or "")
    if data.get("size") not in SIZES or not item or not smart.canonical_phone(phone):
        raise ValueError("invalid_parcel")
    if data.get("consent") is not True:
        raise ValueError("consent_required")
    ride_time = str(data.get("ride_time") or "")   # empty: any time
    if ride_time and not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d", ride_time):
        raise ValueError("invalid_time")
    if price and not (price.isascii() and price.isdecimal() and 0 < int(price) <= 10**9):
        raise ValueError("invalid_price")
    if photo and not (photo.startswith("data:") and social.PHOTO.fullmatch(photo)):
        raise ValueError("invalid_photo")
    order = db.create_order({"smart_kind": "delivery", "smart_details": ", ".join(filter(None, (name, phone))), "desired_price": price,
        "client_phone": account["phone"], "client_name": social.people([account["phone"]], False)[account["phone"]]["name"],
        "from": places[0], "to": places[1], "ride_time": ride_time, "people_count": 1, "note": str(data.get("note") or "").strip()[:300]})
    with db.get_conn() as conn:
        conn.execute("INSERT INTO parcels VALUES(?,?,?,?)", (order["id"], data["size"], item, photo))
    smart.announce_order(order, f"{SIZES[data['size']]}: {smart.plain_text(item, 60)}")
    return order


def add_parcels(orders, me):
    """The recipient is only for the sender and for the person who carries the parcel."""
    if orders:
        with db.get_conn() as conn:
            found = {r["order_id"]: r for r in conn.execute(
                f"""SELECT p.*, r.details FROM parcels p JOIN smart_rides r ON r.order_id=p.order_id
                    WHERE p.order_id IN ({','.join('?'*len(orders))})""", tuple(o["id"] for o in orders))}
        for o in orders:
            r = found.get(o["id"])
            o["parcel"] = {k: r[k] for k in ("size", "item", "photo")} if r else None
            if r and (o["client_phone"] == me or o["driver_phone"] == me and o["status"] in ("accepted", "on_the_way", "done")):
                o["recipient"] = r["details"].removeprefix("Qabul qiluvchi: ")
    return orders


def add_schedule(phone, data):
    places, days = route(data), data.get("days")
    depart, price, seats = str(data.get("depart")), data.get("price"), data.get("seats")
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", depart):
        raise ValueError("invalid_time")
    if not isinstance(days, list) or not days or not all(type(d) is int and 1 <= d <= 7 for d in days):
        raise ValueError("invalid_days")
    if type(price) is not int or not 0 < price <= 10**9 or type(seats) is not int or not 1 <= seats <= 8:
        raise ValueError("invalid_price_or_seats")
    with db.get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if conn.execute("SELECT COUNT(*) c FROM schedules WHERE phone=?", (phone,)).fetchone()["c"] >= 10:
            return False
        conn.execute("INSERT INTO schedules VALUES(?,?,?,?,?,?,?,?,?)", (uuid.uuid4().hex, phone, *places, depart,
                     "".join(map(str, sorted(set(days)))), price, seats, db.now_ts()))
    return True


def delete_schedule(schedule_id, phone):
    with db.get_conn() as conn:
        return conn.execute("DELETE FROM schedules WHERE id=? AND phone=?", (schedule_id, phone)).rowcount == 1


def schedules():
    with db.get_conn() as conn:
        rows = conn.execute("""SELECT s.*, u.car_brand, u.car_number FROM schedules s JOIN account_bindings a ON a.phone=s.phone
            LEFT JOIN user_profiles u ON u.phone=s.phone WHERE a.driver_allowed=1 ORDER BY s.depart, s.created_at LIMIT 500""").fetchall()
    phones = {r["phone"] for r in rows}
    who, stats = social.people(phones, False), db.stats_for(phones)
    return [{"id": r["id"], "phone": r["phone"], "name": who[r["phone"]]["name"], "from": r["from_place"], "to": r["to_place"],
             "depart": r["depart"], "days": [int(d) for d in r["days"]], "price": r["price"], "seats": r["seats"],
             "car": " ".join(filter(None, (r["car_brand"], r["car_number"]))),
             **{k: stats[r["phone"]][k] for k in ("rating", "ratings_count")}} for r in rows]