import os
import time
import uuid
import json
import hmac
import hashlib
from urllib.parse import parse_qsl, quote
from flask import Flask, request, jsonify, g
from flask_cors import CORS

import db
import smart
import social
import travel
import topics
import news
import donate
import bot
import logging
import math

app = Flask(__name__)

# CORS
CORS(app, resources={r"/api/*": {"origins": "*"}})

# Init DB
db.init_db()


# Bad numbers in a request (e.g. "days": "abc", "seats": "") used to crash with a 500.
@app.errorhandler(ValueError)
@app.errorhandler(TypeError)
def handle_bad_input(e):
    return jsonify({"ok": False, "error": "invalid_input", "detail": str(e)}), 400


def verify_telegram_signature(init_data: str, bot_token: str, max_age_seconds: int = 86400):
    """Check Telegram's signature and age; returns the signed fields."""
    pairs = dict(parse_qsl(init_data, keep_blank_values=True))
    received_hash = pairs.pop("hash", None)
    if not received_hash:
        return False, "missing_hash", None

    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    computed_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()

    if not hmac.compare_digest(computed_hash, received_hash):
        return False, "invalid_hash", None

    auth_date = int(pairs.get("auth_date", "0") or 0)
    if auth_date <= 0:
        return False, "invalid_auth_date", None

    now = int(time.time())
    if auth_date > now + 60 or now - auth_date > max_age_seconds:
        return False, "stale_auth_data", None
    return True, "ok", pairs


def verify_telegram_init_data(init_data: str, bot_token: str, max_age_seconds: int = 86400):
    ok, reason, pairs = verify_telegram_signature(init_data, bot_token, max_age_seconds)
    if not ok:
        return False, reason, None

    raw_user = pairs.get("user")
    if not raw_user:
        return False, "missing_user", None

    try:
        user = json.loads(raw_user)
    except Exception:
        return False, "invalid_user_json", None

    if not isinstance(user, dict) or not user.get("id"):
        return False, "invalid_user", None
    return True, "ok", {"user": user, "auth_date": int(pairs["auth_date"])}


def configured_admin_ids():
    return {value.strip() for value in os.environ.get("ADMIN_TELEGRAM_IDS", "").split(",") if value.strip()}


@app.before_request
def protect_admin_routes():
    if request.method == "OPTIONS":
        return
    path = request.path
    privileged = (path.startswith("/api/admin/") or path == "/api/orders/stats"
                  or (path == "/api/support/tickets" and request.method == "GET" and not request.args.get("user_phone", "").strip())
                  or (path.startswith("/api/support/tickets/") and path.endswith("/reply"))
                  or path in ("/api/notifications/push","/api/bookings/reminders","/api/integrations/bot/status"))
    if not privileged:
        return
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    admins = configured_admin_ids()
    if not token or not admins:
        return jsonify({"ok": False, "error": "admin_not_configured"}), 503
    ok, _, parsed = verify_telegram_init_data(request.headers.get("X-Telegram-Init-Data", ""), token, int(os.environ.get("TELEGRAM_INITDATA_MAX_AGE","86400")))
    if not ok:
        return jsonify({"ok": False, "error": "admin_auth_required"}), 401
    if str(parsed["user"].get("id")) not in admins:
        return jsonify({"ok": False, "error": "admin_forbidden"}), 403
    g.admin = True


# All remaining API endpoints require Telegram's signed init data and an approved
# phone binding. The endpoint map fails closed for new, unclassified routes.
ACTOR_FIELDS = {
    "api_ads_create":"phone", "api_ads_update":"phone", "api_ads_seats":"phone", "api_ads_delete":"phone",
    "api_orders_create":"client_phone","api_orders_respond":"driver_phone",
    "api_offer_decision":"client_phone","api_orders_status":"actor_phone","api_orders_cancel":"actor_phone",
    "api_orders_rate":"actor_phone","api_favorites_toggle":"user_phone",
    "api_reports_create":"reporter_phone","api_booking_create":"client_phone",
    "api_route_subscribe":"user_phone","api_support_ticket_create":"user_phone"
}
QUERY_FIELDS = {
    "api_orders_list":"phone","api_favorites_list":"user_phone","api_notifications_list":"user_phone",
    "api_route_subscriptions_list":"user_phone","api_moderation_score":"actor_phone",
    "api_support_tickets_list":"user_phone"
}
PATH_FIELDS = {"api_user_stats","api_driver_availability","api_driver_calendar"}
BOUND_READS = {"api_topics_list","api_ads_list","api_ads_get","api_driver_of_week","api_daily_deal_get",
    "api_top_drivers","api_driver_profile","api_driver_reviews","api_news_list","api_news_like","api_banner_get","api_donate","api_donate_overview",
    "api_payment_providers","api_maps_deeplink","api_ads_view","api_ads_like",
    "api_promo_apply","api_ws_ticket","api_account_notify","api_smart_ride","api_smart_location",
    "api_smart_alert","api_smart_match","api_mark_notifications","api_account_car_photos","api_notifications_clear","api_smart_pin_reset",
    "api_chat_send","api_chat_messages","api_chat_threads","api_account_profile","api_public_profile",
    "api_parcels_create","api_parcels_list","api_schedules_list","api_schedules_create","api_schedules_delete"}
DRIVER_ACTIONS={"api_orders_respond","api_orders_status","api_driver_availability","api_driver_calendar","api_smart_location","api_schedules_create"}


@app.before_request
def require_bound_identity():
    if request.method=="OPTIONS" or not request.path.startswith("/api/"):
        return
    ep=request.endpoint
    if ep in ("health","api_auth_telegram","api_ws_verify","api_bot_webhook","api_media"):
        return
    if getattr(g,"admin",False):
        return
    token=os.environ.get("TELEGRAM_BOT_TOKEN","").strip()
    if not token:
        return jsonify(ok=False,error="auth_not_configured"),503
    ok,_,parsed=verify_telegram_init_data(request.headers.get("X-Telegram-Init-Data",""),token,
                    int(os.environ.get("TELEGRAM_INITDATA_MAX_AGE","86400")))
    if not ok:
        return jsonify(ok=False,error="telegram_auth_required"),401
    g.tg=str(parsed["user"]["id"])
    g.account=smart.binding(g.tg)
    if ep in ("api_account_request","api_account_status","api_account_contact"):
        return
    if not g.account:
        return jsonify(ok=False,error="phone_approval_required"),403
    phone=g.account["phone"]
    body=request.get_json(silent=True) if request.method in ("POST","DELETE","PATCH") else {}
    if body is None:body={}
    if not isinstance(body,dict):return jsonify(ok=False,error="invalid_body"),400
    if ep in ACTOR_FIELDS:
        allowed=str(body.get(ACTOR_FIELDS[ep],"")).strip()==phone
    elif ep in QUERY_FIELDS:
        allowed=request.args.get(QUERY_FIELDS[ep],"").strip()==phone
    elif ep in PATH_FIELDS:
        allowed=request.view_args.get("phone")==phone
    elif ep=="api_bookings_list":
        values=[request.args.get(k,"").strip() for k in ("client_phone","driver_phone")]
        allowed=phone in values and all(v in ("",phone) for v in values)
    else:
        allowed=ep in BOUND_READS
    if not allowed:
        return jsonify(ok=False,error="identity_mismatch"),403
    if (ep in DRIVER_ACTIONS or (ep=="api_ads_create" and body.get("role")=="driver")
        or (ep=="api_orders_list" and request.args.get("role")=="driver")) and not g.account["driver_allowed"]:
        return jsonify(ok=False,error="driver_approval_required"),403


@app.after_request
def no_private_cache(response):
    if request.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control","no-store")
    return response


@app.get("/api/account")
def api_account_status():
    return jsonify(ok=True,binding=g.account)


@app.post("/api/account/request")
def api_account_request():
    data=request.get_json(force=True)
    phone=str(data.get("phone","")).strip()
    driver=data.get("driver_requested",False)
    if not smart.canonical_phone(phone) or type(driver) is not bool:
        return jsonify(ok=False,error="invalid_phone"),400
    if g.account and g.account["phone"]!=phone:
        return jsonify(ok=False,error="phone_already_bound"),409
    smart.request_binding(g.tg,phone,driver)
    return jsonify(ok=True,pending=True)


@app.post("/api/account/contact")
def api_account_contact():
    """Bind the number Telegram itself signed for this user."""
    data=request.get_json(force=True)
    if not isinstance(data,dict) or not isinstance(data.get("contact"),str):
        return jsonify(ok=False,error="invalid_contact"),400
    ok,_,fields=verify_telegram_signature(data["contact"],os.environ.get("TELEGRAM_BOT_TOKEN","").strip(),600)
    try:
        contact=json.loads(fields["contact"]) if ok else None
    except (KeyError,ValueError):
        contact=None
    # The contact must belong to the signed-in user, not to someone whose contact was forwarded.
    if not isinstance(contact,dict) or str(contact.get("user_id"))!=g.tg:
        return jsonify(ok=False,error="invalid_contact"),400
    phone=smart.canonical_phone(str(contact.get("phone_number","")))
    if not phone:
        return jsonify(ok=False,error="invalid_contact"),400
    account=smart.bind_verified(g.tg,"+"+phone)
    if not account:
        return jsonify(ok=False,error="binding_conflict"),409
    return jsonify(ok=True,binding=account)


@app.post("/api/account/notify")
def api_account_notify():
    """Whether the bot may write to this user, and whether they want new requests as a driver."""
    data=request.get_json(force=True) or {}
    if type(data.get("driver")) is not bool or type(data.get("enabled")) is not bool:
        return jsonify(ok=False,error="invalid_input"),400
    smart.set_notify(g.tg,data["driver"],data["enabled"])
    return jsonify(ok=True)


@app.get("/api/admin/accounts")
def api_admin_accounts():
    return jsonify(ok=True,requests=smart.requests_list())


@app.post("/api/admin/accounts/approve")
def api_admin_approve():
    data=request.get_json(force=True)
    tg=str(data.get("telegram_id",""))
    phone=str(data.get("phone","")).strip()
    driver=data.get("driver_allowed",False)
    if not tg.isdecimal() or type(driver) is not bool or not smart.approve(tg,phone,driver):
        return jsonify(ok=False,error="binding_conflict"),409
    return jsonify(ok=True)


@app.post("/api/chat/ticket")
def api_ws_ticket():
    return jsonify(ok=True,ticket=smart.ticket(g.account["phone"]))


@app.post("/api/chat/verify")
def api_ws_verify():
    """For the chat server: whose signed ticket is this?"""
    data=smart.check_ticket((request.get_json(force=True) or {}).get("ticket"))
    return jsonify(data) if data else (jsonify(ok=False,error="invalid_ticket"),403)


@app.post("/api/chat/messages")
def api_chat_send():
    data=request.get_json(force=True) or {}
    text,to=data.get("text"),data.get("to")
    if not isinstance(text,str) or not text.strip() or len(text)>2000 or not isinstance(to,str):
        return jsonify(ok=False,error="invalid_message"),400
    to=smart.bound_phone(to.strip())
    if to==g.account["phone"]:
        return jsonify(ok=False,error="own_number"),400
    message,refused=social.send(g.account["phone"],to,text.strip())
    if refused:
        return jsonify(ok=False,error=refused),404 if refused=="not_registered" else 429
    return jsonify(ok=True,message=message)


@app.get("/api/chat/messages")
def api_chat_messages():
    peer=smart.bound_phone(request.args.get("peer","").strip())
    return jsonify(ok=True,**social.conversation(g.account["phone"],peer,int(request.args.get("after","0"))))


@app.get("/api/chat/threads")
def api_chat_threads():
    return jsonify(ok=True,threads=social.threads(g.account["phone"],request.args.get("photos")=="1"))


@app.post("/api/account/profile")
def api_account_profile():
    """The device keeps the profile; this copy is what other people see."""
    social.save_profile(g.account,request.get_json(force=True) or {})
    return jsonify(ok=True)


@app.post("/api/account/car-photos")
def api_account_car_photos():
    social.save_car_photos(g.account["phone"], (request.get_json(force=True) or {}).get("photos"))
    return jsonify(ok=True)


@app.get("/api/profiles/<path:phone>")
def api_public_profile(phone):
    profile=social.public_profile(smart.bound_phone(phone))
    return jsonify(ok=True,profile=profile) if profile else (jsonify(ok=False,error="not_found"),404)


@app.get("/api/smart/rides/<order_id>")
def api_smart_ride(order_id):
    ride=smart.ride_data(order_id,g.account["phone"])
    return jsonify(ok=True,ride=ride) if ride else (jsonify(ok=False,error="not_participant"),403)


@app.post("/api/smart/rides/<order_id>/pin/reset")
def api_smart_pin_reset(order_id):
    import secrets
    with db.get_conn() as conn:
        changed=conn.execute("""UPDATE smart_rides SET pin=?, attempts=0 WHERE order_id=?
          AND EXISTS(SELECT 1 FROM ride_orders WHERE id=? AND client_phone=? AND status='accepted')""",
          (f"{secrets.randbelow(1000000):06d}",order_id,order_id,g.account["phone"])).rowcount
        return jsonify(ok=bool(changed)),200 if changed else 403


@app.post("/api/smart/rides/<order_id>/location")
def api_smart_location(order_id):
    data=request.get_json(force=True)
    coords=None
    if data.get("stop") is not True:
        if data.get("consent") is not True:
            return jsonify(ok=False,error="consent_required"),400
        coords=[data.get(k) for k in ("lat","lng","accuracy")]
        if any(type(x) not in (int,float) or not math.isfinite(x) for x in coords) or not (-90<=coords[0]<=90 and -180<=coords[1]<=180 and 0<=coords[2]<=10000):
            return jsonify(ok=False,error="invalid_coordinates"),400
    return jsonify(ok=True) if smart.location(order_id,g.account["phone"],coords) else (jsonify(ok=False,error="not_active_driver"),403)


@app.post("/api/smart/rides/<order_id>/alert")
def api_smart_alert(order_id):
    data=request.get_json(force=True)
    message=str(data.get("message","")).strip()
    if not message or len(message)>500:return jsonify(ok=False,error="invalid_message"),400
    aid=smart.alert(order_id,g.account["phone"],message)
    return jsonify(ok=True,id=aid) if aid else (jsonify(ok=False,error="unavailable_or_recent"),409)


@app.get("/api/admin/safety")
def api_admin_safety():
    with db.get_conn() as conn:
        rows=conn.execute("SELECT * FROM safety_alerts ORDER BY created_at DESC LIMIT 100").fetchall()
        return jsonify(ok=True,alerts=[dict(r) for r in rows])


@app.post("/api/admin/safety/<alert_id>")
def api_admin_safety_ack(alert_id):
    with db.get_conn() as conn:
        changed=conn.execute("UPDATE safety_alerts SET acknowledged_at=? WHERE id=? AND acknowledged_at IS NULL",(db.now_ts(),alert_id)).rowcount
        return jsonify(ok=bool(changed)),200 if changed else 409


@app.post("/api/notifications/read")
def api_mark_notifications():
    with db.get_conn() as conn:
        conn.execute("UPDATE notifications SET read=1 WHERE user_phone=?",(g.account["phone"],))
    return jsonify(ok=True)


@app.get("/api/smart/match")
def api_smart_match():
    start=request.args.get("from","").strip().casefold()
    end=request.args.get("to","").strip().casefold()
    count=int(request.args.get("seats",1))
    price=int(request.args.get("max_price",10**9))
    if not start or not end or not 1<=count<=6 or not 1<=price<=10**9:
        return jsonify(ok=False,error="invalid_filters"),400
    ads=[a for a in db.list_ads() if a["role"]=="driver" and a["phone"]!=g.account["phone"] and
         start in a["from"].casefold() and end in a["to"].casefold() and a["seats"]>=count and
         str(a["price"]).isdecimal() and 0<int(a["price"])<=price]
    ads.sort(key=lambda a:(int(a["price"]),-a["created_at"]))
    verified=smart.verified_drivers()
    for a in ads[:30]:a["verified"]=a["phone"] in verified
    return jsonify(ok=True,ads=ads[:30])


# ---------------- BASIC ----------------
@app.get("/")
def root():
    return jsonify({"ok": True, "service": "711 TAXI BACKEND", "time": int(time.time())})


@app.get("/api/health")
def health():
    return jsonify({"ok": True})




@app.post("/api/auth/telegram")
def api_auth_telegram():
    data = request.get_json(force=True) or {}
    init_data = (data.get("initData") or "").strip()
    if not init_data:
        return jsonify({"ok": False, "error": "missing_init_data"}), 400

    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not bot_token:
        return jsonify({"ok": False, "error": "missing_bot_token"}), 500

    max_age_seconds = int(os.environ.get("TELEGRAM_INITDATA_MAX_AGE", "86400"))
    ok, reason, parsed = verify_telegram_init_data(init_data, bot_token, max_age_seconds=max_age_seconds)
    if not ok:
        return jsonify({"ok": False, "error": reason}), 401

    user = parsed["user"]
    auth_date = parsed["auth_date"]
    saved = db.upsert_telegram_user(user, auth_date)

    return jsonify({"ok": True, "profile": saved, "is_admin": str(user.get("id")) in configured_admin_ids(), "binding": smart.binding(str(user.get("id")))})


# ---------------- ADS API ----------------
@app.get("/api/ads")
def api_ads_list():
    ads = db.list_ads()
    return jsonify(with_owner_stats(ads))


def with_owner_stats(ads):
    stats, views = db.stats_for({a["phone"] for a in ads}), db.count_views([a["id"] for a in ads])
    verified = smart.verified_drivers()
    for a in ads:
        a.update({k: stats[a["phone"]][k] for k in ("points", "rating", "ratings_count", "tags")})
        a["views"] = views[a["id"]]
        a["verified"] = a["role"] == "driver" and a["phone"] in verified
    return ads


SEAT_IDS = {"front", "rear_left", "rear_middle", "rear_right"}


def valid_seat_ids(value):
    return isinstance(value, list) and all(isinstance(x, str) and x in SEAT_IDS for x in value) and len(set(value)) == len(value)


def ad_fields(data, role):
    """What its owner may set in an ad, checked. Returns (fields, error)."""
    topic = topics.get(data.get("topic_id"))
    if not topic:
        return None, "topic_required"
    data = {**data, **({"from": topic["from"], "to": topic["to"]} if topic["kind"] == "route" else {"price": topic["price"]})}
    for k in ("from", "to", "type", "price"):
        if not data.get(k):
            return None, f"missing_{k}"
    # the feed sorts and filters by price, so only a positive whole number is useful
    price = str(data["price"]).strip()
    if not (price.isascii() and price.isdigit() and int(price) > 0):
        return None, "invalid_price"
    places = [str(data[k]).strip() for k in ("from", "to")]
    if not all(places) or places[0].lower() == places[1].lower():
        return None, "invalid_route"
    seats = int(data.get("seats") or 0)
    if not 0 <= seats <= 6:
        return None, "invalid_seats"
    layout = data.get("seat_layout")
    if layout is not None and (role != "driver" or not valid_seat_ids(layout) or len(layout) != data.get("seats")):
        return None, "invalid_seat_layout"
    # the number people call; the account's own number unless the driver gave another one
    contact = str(data.get("contact_phone") or "").strip()
    if contact and contact != g.account["phone"]:
        digits = smart.canonical_phone(contact)
        if not digits or len(digits) < 9:
            return None, "invalid_contact_phone"
        contact = "+" + ("998" if len(digits) == 9 else "") + digits
    return {"from": places[0], "to": places[1], "type": str(data["type"]), "price": price, "seats": seats, "seat_layout": layout,
            "comment": str(data.get("comment") or ""), "topic_id": topic["id"], "contact_phone": contact or None, "mail": data.get("mail") is True}, None


@app.post("/api/ads")
def api_ads_create():
    data = request.get_json(force=True) or {}
    for k in ("role", "name", "phone"):
        if not data.get(k):
            return jsonify({"ok": False, "error": f"missing_{k}"}), 400
    if data["role"] not in ("driver", "client"):
        return jsonify({"ok": False, "error": "invalid_role"}), 400
    fields, error = ad_fields(data, data["role"])
    if error:
        return jsonify({"ok": False, "error": error}), 400
    ad_id = str(uuid.uuid4())
    db.insert_ad({**fields, "id": ad_id, "created_at": int(time.time()), "lat": data.get("lat"), "lng": data.get("lng"),
                  **{k: data[k] for k in ("role", "name", "phone")}, **{k: data.get(k, "") for k in ("carBrand", "carNumber", "photo")}})
    return jsonify({"ok": True, "id": ad_id})


@app.patch("/api/ads/<ad_id>")
def api_ads_update(ad_id):
    data = request.get_json(force=True) or {}
    ad = db.get_ad(ad_id)
    if not ad or ad["phone"] != g.account["phone"]:
        return jsonify(ok=False, error="not_found"), 404
    fields, error = ad_fields(data, ad["role"])
    before = data.get("before")
    if not error and not isinstance(before, dict):
        error = "invalid_input"
    if error:
        return jsonify(ok=False, error=error), 400
    error = db.update_ad(ad_id, ad["phone"], fields, before)
    return (jsonify(ok=False, error=error), 409 if error == "seats_changed" else 404) if error else jsonify(ok=True)


@app.get("/api/topics")
def api_topics_list():
    return jsonify(ok=True, topics=topics.every())


@app.post("/api/admin/topics")
def api_admin_topic_save():
    topic_id = topics.save(request.get_json(force=True) or {})
    return jsonify(ok=True, id=topic_id) if topic_id else (jsonify(ok=False, error="not_found"), 404)


@app.delete("/api/admin/topics/<topic_id>")
def api_admin_topic_delete(topic_id):
    ok = topics.delete(topic_id)
    return jsonify(ok=ok), 200 if ok else 404


@app.get("/api/ads/<ad_id>")
def api_ads_get(ad_id):
    ad = db.get_ad(ad_id)
    if not ad:
        return jsonify({"ok": False, "error": "not_found"}), 404

    stats = db.get_user_stats(ad["phone"])
    ad.update({k: stats[k] for k in ("points", "rating", "ratings_count", "tags")})
    ad["views"] = db.count_views([ad_id])[ad_id]
    return jsonify(ad)


@app.post("/api/ads/<ad_id>/view")
def api_ads_view(ad_id):
    ad = db.get_ad(ad_id)
    if not ad:
        return jsonify({"ok": False, "error": "not_found"}), 404

    viewer_key = g.account["phone"]
    changed = db.add_view(ad_id, viewer_key, cooldown_seconds=3600)
    return jsonify({"ok": True, "counted": changed, "views": db.count_views([ad_id])[ad_id]})


@app.post("/api/ads/<ad_id>/like")
def api_ads_like(ad_id):
    ad = db.get_ad(ad_id)
    if not ad:
        return jsonify({"ok": False, "error": "not_found"}), 404

    me = g.account["phone"]
    added = ad["phone"] != me and db.add_like(ad_id, ad["phone"], me)
    return jsonify({"ok": True, "added": added, "points": db.get_user_stats(ad["phone"])["points"]})


@app.post("/api/ads/<ad_id>/seats")
def api_ads_seats(ad_id):
    ad = db.get_ad(ad_id)
    if not ad:
        return jsonify({"ok": False, "error": "not_found"}), 404

    data = request.get_json(force=True) or {}
    seats = data.get("seats")
    phone = data.get("phone")

    if seats is None:
        return jsonify({"ok": False, "error": "missing_seats"}), 400
    if phone is None:
        return jsonify({"ok": False, "error": "missing_phone"}), 400

    # only owner can update
    if ad["phone"] != phone:
        return jsonify({"ok": False, "error": "not_owner"}), 403

    seats = int(seats)
    if seats < 0: seats = 0
    if seats > 6: seats = 6

    ok = db.update_seats(ad_id, seats)
    return jsonify({"ok": ok, "seats": seats}), 200 if ok else 409


@app.delete("/api/ads/<ad_id>")
def api_ads_delete(ad_id):
    data = request.get_json(force=True) or {}
    phone = data.get("phone")
    if not phone:
        return jsonify({"ok": False, "error": "missing_phone"}), 400

    ok = db.delete_ad(ad_id, phone)
    if not ok:
        return jsonify({"ok": False, "error": "not_allowed"}), 403

    return jsonify({"ok": True})




# ---------------- ORDERS (Ride Request) ----------------
@app.post("/api/orders")
def api_orders_create():
    data = request.get_json(force=True) or {}
    required = ["client_phone", "from", "to", "ride_time", "people_count"]
    for k in required:
        if not data.get(k):
            return jsonify({"ok": False, "error": f"missing_{k}"}), 400

    count = data["people_count"]
    if isinstance(count, str) and count.strip().isdecimal():
        count = int(count)
    if type(count) is not int or not 1 <= count <= 2**53 - 1:
        return jsonify({"ok": False, "error": "invalid_people_count"}), 400

    desired = str(data.get("desired_price") or "").strip()
    if desired and (not desired.isdecimal() or not 0 < int(desired) <= 10**9):
        return jsonify({"ok": False, "error": "invalid_desired_price"}), 400
    kind=data.get("service_kind","ride")
    details=str(data.get("service_details","")).strip()
    if kind not in ("ride","family","delivery") or len(details)>500 or (kind!="ride" and (not details or data.get("recipient_consent") is not True)):
        return jsonify(ok=False,error="invalid_service"),400
    order = db.create_order({
        "smart_kind":kind,"smart_details":details,
        "desired_price": desired,
        "client_phone": str(data.get("client_phone", "")).strip(),
        "client_name": str(data.get("client_name", "")).strip(),
        "from": str(data.get("from", "")).strip(),
        "to": str(data.get("to", "")).strip(),
        "ride_time": str(data.get("ride_time", "")).strip(),
        "people_count": count,
        "note": str(data.get("note", "")).strip(),
    })
    smart.announce_order(order)
    return jsonify({"ok": True, "order": order})


@app.get("/api/orders")
def api_orders_list():
    phone = str(request.args.get("phone", "")).strip()
    role = str(request.args.get("role", "")).strip()
    return jsonify(orders_for(phone, role))


def orders_for(phone, role):
    rows=db.list_orders(phone=phone, role=role)
    # Open requests must not expose a passenger's phone or private note.
    with db.get_conn() as conn:
        kinds={r["order_id"]:r["kind"] for r in conn.execute("SELECT order_id,kind FROM smart_rides")}
        accepted={r["order_id"] for r in conn.execute("SELECT DISTINCT order_id FROM order_events WHERE event_type='accepted'")}
    given=db.ratings_given(phone)
    for row in rows:
        row["service_kind"]=kinds.get(row["id"],"ride")
        row["my_rating"],row["my_tags"]=given.get(row["id"],(None,[]))
        if row["client_phone"]!=phone and (row["status"] in ("pending","offered") or (row["status"]=="canceled" and row["id"] not in accepted)):
            row["client_phone"]=""
            row["client_name"]=""
            row["note"]=""
    return rows


# ---------------- PARCELS AND TIMETABLE ----------------
@app.post("/api/parcels")
def api_parcels_create():
    return jsonify(ok=True,order=travel.create_parcel(g.account,request.get_json(force=True) or {}))


@app.get("/api/parcels")
def api_parcels_list():
    # Whoever is heading that way may carry a parcel, also with the passenger role switched on.
    phone=g.account["phone"]
    own,others=([o for o in orders_for(phone,role) if o["service_kind"]=="delivery"][:30] for role in ("client","driver"))
    return jsonify(ok=True,parcels=travel.add_parcels(own+(others if g.account["driver_allowed"] else []),phone))


@app.get("/api/schedules")
def api_schedules_list():
    return jsonify(ok=True,schedules=travel.schedules())


@app.post("/api/schedules")
def api_schedules_create():
    if not travel.add_schedule(g.account["phone"],request.get_json(force=True) or {}):
        return jsonify(ok=False,error="too_many"),409
    return jsonify(ok=True)


@app.delete("/api/schedules/<schedule_id>")
def api_schedules_delete(schedule_id):
    ok=travel.delete_schedule(schedule_id,g.account["phone"])
    return jsonify(ok=ok),200 if ok else 404


# ---------------- BOT ----------------
def bot_url():
    return os.environ.get("RENDER_EXTERNAL_URL","https://taxi-mini-app.onrender.com").rstrip("/")+"/api/bot/webhook"


@app.post("/api/bot/webhook")
def api_bot_webhook():
    """Messages people write to the bot. Only Telegram knows the secret set together with the address."""
    if not os.environ.get("TELEGRAM_BOT_TOKEN","").strip() or not hmac.compare_digest(
            request.headers.get("X-Telegram-Bot-Api-Secret-Token","").encode(),bot.secret().encode()):
        return jsonify(ok=False,error="forbidden"),403
    try:
        return jsonify(bot.on_update(request.get_json(force=True)) or {})
    except Exception:
        logging.exception("Bot update failed")
        return jsonify({})   # an error status would make Telegram send the same message again and again


@app.route("/api/admin/bot",methods=["GET","POST"])
def api_admin_bot():
    try:
        if request.method=="POST":
            bot.switch(bot_url(),(request.get_json(force=True) or {}).get("enabled") is True)
        return jsonify(ok=True,**bot.status(bot_url()))
    except RuntimeError as e:
        return jsonify(ok=False,error=str(e)),502


@app.get("/api/orders/stats")
def api_orders_stats():
    return jsonify({"ok": True, "stats": db.order_stats()})


@app.post("/api/orders/<order_id>/respond")
def api_orders_respond(order_id):
    data = request.get_json(force=True) or {}
    driver_phone = str(data.get("driver_phone", "")).strip()
    action = str(data.get("action", "")).strip()  # accept|reject
    offer_price = str(data.get("offer_price", "")).strip()
    reason = str(data.get("reason", "")).strip()

    if not driver_phone:
        return jsonify({"ok": False, "error": "missing_driver_phone"}), 400
    if action not in {"accept", "reject"}:
        return jsonify({"ok": False, "error": "invalid_action"}), 400

    if action == "accept" and (not offer_price.isdecimal() or not 0 < int(offer_price) <= 10**9):
        return jsonify({"ok": False, "error": "invalid_offer"}), 400
    order = db.respond_order(order_id, driver_phone=driver_phone, action=action, offer_price=offer_price, reason=reason)
    if not order:
        return jsonify({"ok": False, "error": "order_conflict"}), 409
    for key in ("client_phone","client_name","note"):order[key]=""
    return jsonify({"ok": True, "order": order})


@app.post("/api/orders/<order_id>/offer")
def api_offer_decision(order_id):
    data = request.get_json(force=True) or {}
    phone = str(data.get("client_phone", "")).strip()
    accept = data.get("accept")
    if not phone or type(accept) is not bool:
        return jsonify({"ok": False, "error": "invalid_decision"}), 400
    order = db.decide_offer(order_id, phone, accept)
    if not order:
        return jsonify({"ok": False, "error": "order_conflict"}), 409
    return jsonify({"ok": True, "order": order})


@app.post("/api/orders/<order_id>/status")
def api_orders_status(order_id):
    data = request.get_json(force=True) or {}
    status = str(data.get("status", "")).strip()  # accepted|on_the_way|done
    actor_phone = str(data.get("actor_phone", "")).strip()
    if not actor_phone:
        return jsonify({"ok": False, "error": "missing_actor_phone"}), 400

    if status=="on_the_way":
        result=smart.start_ride(order_id,actor_phone,data.get("pin"))
        if result!="ok":
            return jsonify(ok=False,error=result),409
        order=db.get_order(order_id)
    else:
        order = db.update_order_status(order_id, status=status, actor_phone=actor_phone)
    if not order:
        return jsonify({"ok": False, "error": "not_found_or_invalid_status"}), 404
    return jsonify({"ok": True, "order": order})


@app.post("/api/orders/<order_id>/rate")
def api_orders_rate(order_id):
    data = request.get_json(force=True) or {}
    rating = data.get("rating")
    if type(rating) is not int or not 1 <= rating <= 5:
        return jsonify(ok=False,error="invalid_rating"),400
    tags = data.get("tags", [])
    if not isinstance(tags,list) or not all(isinstance(t,str) for t in tags):
        return jsonify(ok=False,error="invalid_tags"),400
    stats = db.rate_order(order_id, str(data.get("actor_phone","")).strip(), rating, tags)
    if not stats:
        return jsonify(ok=False,error="ride_not_finished"),409
    return jsonify(ok=True,rating=stats["rating"],ratings_count=stats["ratings_count"])


@app.post("/api/orders/<order_id>/cancel")
def api_orders_cancel(order_id):
    data = request.get_json(force=True) or {}
    actor_phone = str(data.get("actor_phone", "")).strip()
    reason = str(data.get("reason", "")).strip()
    if not actor_phone:
        return jsonify({"ok": False, "error": "missing_actor_phone"}), 400

    order = db.cancel_order(order_id, actor_phone=actor_phone, reason=reason)
    if not order:
        return jsonify({"ok": False, "error": "not_found"}), 404
    if order["client_phone"]!=actor_phone:
        for key in ("client_phone","client_name","note"):order[key]=""
    return jsonify({"ok": True, "order": order})


# ---------------- USERS STATS ----------------
@app.get("/api/users/<path:phone>/stats")
def api_user_stats(phone):
    st = db.get_user_stats(phone)
    return jsonify(st)


# ---------------- ADMIN ----------------
@app.get("/api/admin/analytics")
def api_admin_analytics():
    # later secure by ADMIN_TELEGRAM_ID + initData validation
    return jsonify(db.analytics())




@app.get("/api/admin/monetization")
def api_admin_monetization():
    return jsonify(db.monetization_overview())


@app.post("/api/admin/vip/grant")
def api_admin_vip_grant():
    data = request.get_json(force=True) or {}
    phone = str(data.get("phone", "")).strip()
    days = int(data.get("days", 30))
    if not phone:
        return jsonify({"ok": False, "error": "missing_phone"}), 400
    row = db.grant_vip(phone, days)
    return jsonify({"ok": True, "vip": row})


@app.post("/api/admin/boost")
def api_admin_boost():
    data = request.get_json(force=True) or {}
    ad_id = str(data.get("ad_id", "")).strip()
    days = int(data.get("days", 7))
    ad = db.get_ad(ad_id)
    if not ad:
        return jsonify({"ok": False, "error": "ad_not_found"}), 404
    row = db.boost_ad(ad_id, ad.get("phone", ""), days)
    return jsonify({"ok": True, "boost": row})


@app.post("/api/admin/promo")
def api_admin_promo_create():
    data = request.get_json(force=True) or {}
    code = str(data.get("code", "")).strip()
    discount = int(data.get("discount_percent", 10))
    max_uses = int(data.get("max_uses", 1))
    if not code:
        return jsonify({"ok": False, "error": "missing_code"}), 400
    row = db.create_promo(code, discount, max_uses)
    return jsonify({"ok": True, "promo": row})


@app.post("/api/promo/apply")
def api_promo_apply():
    data = request.get_json(force=True) or {}
    code = str(data.get("code", "")).strip()
    if not code:
        return jsonify({"ok": False, "error": "missing_code"}), 400
    row = db.apply_promo(code)
    if not row:
        return jsonify({"ok": False, "error": "invalid_or_exhausted"}), 400
    return jsonify({"ok": True, "promo": row})


@app.get("/api/donate")
def api_donate_overview():
    return jsonify({"ok": True, **donate.overview(g.account["phone"])})


@app.post("/api/donate")
def api_donate():
    if not donate.claim(g.account["phone"], request.get_json(force=True) or {}, configured_admin_ids()):
        return jsonify({"ok": False, "error": "too_many"}), 409
    return jsonify({"ok": True})


@app.get("/api/admin/donate")
def api_donate_admin():
    return jsonify({"ok": True, "card": donate.card(), "claims": donate.waiting()})


@app.post("/api/admin/donate")
def api_donate_card():
    donate.set_card(request.get_json(force=True) or {})
    return jsonify({"ok": True})


@app.post("/api/admin/donate/<claim_id>")
def api_donate_decide(claim_id):
    confirmed = (request.get_json(force=True) or {}).get("confirmed")
    if type(confirmed) is not bool:
        return jsonify({"ok": False, "error": "invalid_input"}), 400
    ok = donate.decide(claim_id, confirmed)
    return jsonify({"ok": ok}), 200 if ok else 409


@app.get("/api/driver-of-week")
def api_driver_of_week():
    return jsonify({"ok": True, "driver": db.get_driver_of_week()})


@app.get("/api/daily-deal")
def api_daily_deal_get():
    return jsonify({"ok": True, "deal": db.get_daily_deal()})


@app.post("/api/admin/daily-deal")
def api_daily_deal_set():
    data = request.get_json(force=True) or {}
    title = str(data.get("title", "")).strip()
    body = str(data.get("body", "")).strip()
    if not title or not body:
        return jsonify({"ok": False, "error": "missing_fields"}), 400
    row = db.set_daily_deal(title, body)
    return jsonify({"ok": True, "deal": row})



# ---------------- SOCIAL / TRUST / REVIEWS ----------------
@app.get("/api/drivers/top")
def api_top_drivers():
    limit = int(request.args.get("limit", "10"))
    drivers = db.top_drivers(limit=limit)
    stats = db.stats_for([d["phone"] for d in drivers])
    for d in drivers:
        d.update({k: stats[d["phone"]][k] for k in ("rating", "ratings_count")})
    who = social.people([d["phone"] for d in drivers])
    for d in drivers:
        d.update(who[d["phone"]])
    return jsonify({"ok": True, "drivers": drivers})


@app.get("/api/drivers/<path:phone>/profile")
def api_driver_profile(phone):
    return jsonify({"ok": True, "profile": db.get_driver_profile(phone)})


@app.get("/api/drivers/<path:phone>/reviews")
def api_driver_reviews(phone):
    return jsonify({"ok": True, "reviews": db.list_reviews(phone)})


@app.post("/api/admin/drivers/<path:phone>/verify")
def api_admin_verify_driver(phone):
    data = request.get_json(force=True) or {}
    verified = int(data.get("verified", 1))
    with db.get_conn() as conn:
        bound=conn.execute("SELECT 1 FROM account_bindings WHERE phone=? AND driver_allowed=1",(phone,)).fetchone()
    if verified and not bound:
        return jsonify(ok=False,error="driver_approval_required"),409
    return jsonify({"ok": True, "profile": db.set_driver_verified(phone, verified)})


@app.post("/api/admin/drivers/<path:phone>/pin")
def api_admin_pin_driver(phone):
    data = request.get_json(force=True) or {}
    pinned = int(data.get("pinned", 1))
    return jsonify({"ok": True, "profile": db.pin_driver(phone, pinned)})


@app.post("/api/drivers/<path:phone>/availability")
def api_driver_availability(phone):
    data = request.get_json(force=True) or {}
    busy = int(data.get("busy", 0))
    return jsonify({"ok": True, "profile": db.set_driver_busy(phone, busy)})


# ---------------- Favorites / Reports / News ----------------
@app.post("/api/favorites/toggle")
def api_favorites_toggle():
    data = request.get_json(force=True) or {}
    user_phone = str(data.get("user_phone", "")).strip()
    driver_phone = str(data.get("driver_phone", "")).strip()
    if not user_phone or not driver_phone:
      return jsonify({"ok": False, "error": "missing_fields"}), 400
    return jsonify({"ok": True, **db.toggle_favorite(user_phone, driver_phone)})


@app.get("/api/favorites")
def api_favorites_list():
    user_phone = str(request.args.get("user_phone", "")).strip()
    return jsonify({"ok": True, "favorites": db.list_favorites(user_phone)})


@app.post("/api/reports")
def api_reports_create():
    data = request.get_json(force=True) or {}
    ad_id = str(data.get("ad_id", "")).strip()
    reporter_phone = str(data.get("reporter_phone", "")).strip()
    reason = str(data.get("reason", "")).strip()
    if not reporter_phone or not reason:
      return jsonify({"ok": False, "error": "missing_fields"}), 400
    return jsonify({"ok": True, "report": db.add_report(ad_id, reporter_phone, reason)})


@app.get("/api/admin/reports")
def api_reports_list():
    return jsonify({"ok": True, "reports": db.list_reports()})


@app.post("/api/admin/news")
def api_news_create():
    data = request.get_json(force=True) or {}
    title, body = str(data.get("title") or "").strip()[:120], str(data.get("body") or "").strip()[:3000]
    if not title or not body:
        return jsonify({"ok": False, "error": "missing_fields"}), 400
    return jsonify({"ok": True, "id": news.add(title, body, data.get("image") or "")})


@app.delete("/api/admin/news/<news_id>")
def api_news_delete(news_id):
    ok = news.delete(news_id)
    return jsonify({"ok": ok}), 200 if ok else 404


@app.get("/api/news")
def api_news_list():
    return jsonify({"ok": True, "news": news.latest(g.account["phone"] if g.get("account") else "")})


@app.post("/api/news/<news_id>/like")
def api_news_like(news_id):
    liked = (request.get_json(force=True) or {}).get("liked")
    if type(liked) is not bool:
        return jsonify({"ok": False, "error": "invalid_input"}), 400
    likes = news.like(news_id, g.account["phone"], liked)
    if likes is None:
        return jsonify({"ok": False, "error": "not_found"}), 404
    return jsonify({"ok": True, "likes": likes})


@app.get("/api/banner")
def api_banner_get():
    return jsonify({"ok": True, "image": news.banner()})


@app.post("/api/admin/banner")
def api_banner_set():
    return jsonify({"ok": True, "image": news.set_banner((request.get_json(force=True) or {}).get("image") or "")})


# <img> can't send Telegram's signature, so pictures an admin published are open to anyone with their random id.
@app.get("/api/media/<media_id>")
def api_media(media_id):
    found = news.media(media_id)
    if not found:
        return jsonify({"ok": False, "error": "not_found"}), 404
    return app.response_class(found[1], mimetype=found[0], headers={
        "Cache-Control": "public, max-age=31536000, immutable", "X-Content-Type-Options": "nosniff"})


# ---------------- Notifications / Booking / Subscription / Moderation ----------------
@app.post("/api/notifications/push")
def api_notifications_push():
    data = request.get_json(force=True) or {}
    user_phone = str(data.get("user_phone", "")).strip()
    title = str(data.get("title", "")).strip()
    body = str(data.get("body", "")).strip()
    if not user_phone or not title:
      return jsonify({"ok": False, "error": "missing_fields"}), 400
    return jsonify({"ok": True, "notification": db.push_notification(user_phone, title, body)})


@app.get("/api/notifications")
def api_notifications_list():
    user_phone = str(request.args.get("user_phone", "")).strip()
    return jsonify({"ok": True, "notifications": db.list_notifications(user_phone)})


@app.delete("/api/notifications")
def api_notifications_clear():
    db.clear_notifications(g.account["phone"])
    return jsonify({"ok": True})


@app.post("/api/bookings")
def api_booking_create():
    data = request.get_json(force=True) or {}
    ad_id = str(data.get("ad_id", "")).strip()
    client_phone = str(data.get("client_phone", "")).strip()
    driver_phone = str(data.get("driver_phone", "")).strip()
    booking_time = str(data.get("booking_time", "")).strip()
    seats = data.get("seats", 1)
    if isinstance(seats, str) and seats.strip().isdecimal():
        seats = int(seats)
    if type(seats) is not int or not 1 <= seats <= 2**53 - 1:
        return jsonify({"ok": False, "error": "invalid_seats"}), 400
    if not client_phone or not booking_time or not driver_phone:
        return jsonify({"ok": False, "error": "missing_fields"}), 400
    selected = data.get("seat_ids")
    if selected is not None and (not valid_seat_ids(selected) or len(selected) != seats):
        return jsonify({"ok": False, "error": "invalid_seat_ids"}), 400
    if not ad_id:
        # Hand-typed number: use the spelling stored for the driver ("+998 90..." vs "+99890...").
        driver_phone = smart.bound_phone(driver_phone)
    row = db.create_booking(ad_id, client_phone, driver_phone, booking_time, seats, selected)
    if row is None:
        return jsonify({"ok": False, "error": "booking_unavailable"}), 409
    return jsonify({"ok": True, "booking": row})




@app.get("/api/bookings")
def api_bookings_list():
    client_phone = str(request.args.get("client_phone", "")).strip()
    driver_phone = str(request.args.get("driver_phone", "")).strip()
    return jsonify({"ok": True, "bookings": db.list_bookings(client_phone=client_phone, driver_phone=driver_phone)})


@app.get("/api/drivers/<path:phone>/calendar")
def api_driver_calendar(phone):
    return jsonify({"ok": True, "calendar": db.driver_calendar(phone)})


@app.get("/api/bookings/reminders")
def api_booking_reminders():
    within = int(request.args.get("within_minutes", "30"))
    # For bot worker / cron polling: returns bookings that need 30-min reminder ping
    return jsonify({"ok": True, "reminders": db.due_booking_reminders(within_minutes=within)})


@app.post("/api/subscriptions/routes")
def api_route_subscribe():
    data = request.get_json(force=True) or {}
    user_phone = str(data.get("user_phone", "")).strip()
    from_place = str(data.get("from", "")).strip()
    to_place = str(data.get("to", "")).strip()
    if not user_phone or not from_place or not to_place:
      return jsonify({"ok": False, "error": "missing_fields"}), 400
    return jsonify({"ok": True, "subscription": db.add_route_subscription(user_phone, from_place, to_place)})


@app.get("/api/subscriptions/routes")
def api_route_subscriptions_list():
    user_phone = str(request.args.get("user_phone", "")).strip()
    return jsonify({"ok": True, "subscriptions": db.list_route_subscriptions(user_phone)})


@app.get("/api/moderation/score")
def api_moderation_score():
    actor_phone = str(request.args.get("actor_phone", "")).strip()
    if not actor_phone:
      return jsonify({"ok": False, "error": "missing_actor_phone"}), 400
    return jsonify({"ok": True, "score": db.anti_spam_score(actor_phone)})



# ---------------- Moderator / Support Center ----------------
@app.post("/api/support/tickets")
def api_support_ticket_create():
    data = request.get_json(force=True) or {}
    user_phone = str(data.get("user_phone", "")).strip()
    subject = str(data.get("subject", "")).strip()
    message = str(data.get("message", "")).strip()
    if not user_phone or not subject or not message:
        return jsonify({"ok": False, "error": "missing_fields"}), 400
    row = db.create_ticket(user_phone, subject, message)
    return jsonify({"ok": True, "ticket": row})


@app.get("/api/support/tickets")
def api_support_tickets_list():
    user_phone = str(request.args.get("user_phone", "")).strip()
    return jsonify({"ok": True, "tickets": db.list_tickets(user_phone=user_phone)})


@app.post("/api/support/tickets/<ticket_id>/reply")
def api_support_ticket_reply(ticket_id):
    data = request.get_json(force=True) or {}
    reply = str(data.get("reply", "")).strip()
    status = str(data.get("status", "answered")).strip() or "answered"
    if not reply:
        return jsonify({"ok": False, "error": "missing_reply"}), 400
    row = db.reply_ticket(ticket_id, reply, status=status)
    if not row:
        return jsonify({"ok": False, "error": "not_found"}), 404
    return jsonify({"ok": True, "ticket": row})


@app.get("/api/admin/ops-analytics")
def api_admin_ops_analytics():
    return jsonify({"ok": True, "analytics": db.ops_analytics()})


# ---------------- Integrations ----------------
@app.get("/api/integrations/payments/providers")
def api_payment_providers():
    return jsonify({
        "ok": True,
        "providers": [
            {"code": "click", "status": "planned"},
            {"code": "payme", "status": "planned"}
        ]
    })


@app.get("/api/maps/deeplink")
def api_maps_deeplink():
    lat = str(request.args.get("lat", "")).strip()
    lng = str(request.args.get("lng", "")).strip()
    from_place = str(request.args.get("from", "")).strip()
    to_place = str(request.args.get("to", "")).strip()

    # URL-encode user text: spaces, "&", "#" etc. used to break the map links
    q = quote(f"{from_place} {to_place}".strip())
    if lat and lng:
        la, ln = quote(lat), quote(lng)
        yandex = f"https://yandex.com/maps/?rtext=~{la},{ln}"
        google = f"https://www.google.com/maps/dir/?api=1&destination={la},{ln}"
    else:
        yandex = f"https://yandex.com/maps/?text={q}" if q else "https://yandex.com/maps"
        google = f"https://www.google.com/maps/search/?api=1&query={q}" if q else "https://www.google.com/maps"

    return jsonify({"ok": True, "yandex": yandex, "google": google})


@app.post("/api/integrations/bot/status")
def api_bot_status_update():
    data = request.get_json(force=True) or {}
    user_phone = str(data.get("user_phone", "")).strip()
    title = str(data.get("title", "Status update")).strip()
    body = str(data.get("body", "")).strip()
    if not user_phone:
        return jsonify({"ok": False, "error": "missing_user_phone"}), 400
    row = db.push_notification(user_phone, title, body)
    return jsonify({"ok": True, "queued": row, "note": "Bot sender worker can poll notification history"})

# ---------------- RUN ----------------
if __name__ == "__main__":
    # Render uses PORT env
    port = int(os.environ.get("PORT", "10000"))
    app.run(host="0.0.0.0", port=port)
