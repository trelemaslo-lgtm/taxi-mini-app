"""Orders typed to the bot: "Ingichkadan Samarqandga 2 kishi, soat 8 da".

Telegram posts each message to /api/bot/webhook. The answer to that request is the bot's reply.
Nothing is ordered until the person presses the button under the summary."""
import hashlib
import hmac
import json
import os
import re
import secrets
from datetime import date, datetime, timedelta, timezone

import requests

import db
import smart
import social

UZT = timezone(timedelta(hours=5))   # ride times are stored as local wall-clock time
DRAFT_SECONDS = 3600
EXAMPLE = "Ingichkadan Samarqandga 2 kishi, soat 8 da"


def init():
    with db.get_conn() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS bot_drafts (
          telegram_id TEXT PRIMARY KEY, data TEXT NOT NULL, nonce TEXT NOT NULL, updated_at INTEGER NOT NULL)""")


# ---------------- Understanding the text ----------------
CYRILLIC = {**dict(zip("абвгдезийклмнопрстуфхыэқҳ", "abvgdeziyklmnoprstufxieqh")),
            "ё": "yo", "ж": "j", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "'", "ь": "", "ю": "yu", "я": "ya", "ў": "o'", "ғ": "g'"}
NUMBERS = {"bir": 1, "ikki": 2, "uch": 3, "to'rt": 4, "besh": 5, "olti": 6, "yetti": 7, "sakkiz": 8, "to'qqiz": 9, "o'n": 10,
           "o'n bir": 11, "o'n ikki": 12, "yigirma": 20, "o'ttiz": 30, "qirq": 40, "ellik": 50, "yuz": 100}
MONTHS = "yanvar fevral mart aprel may iyun iyul avgust sentabr oktabr noyabr dekabr".split()
WEEKDAYS = "dushanba seshanba chorshanba payshanba juma shanba yakshanba".split()
IGNORED = set("""va da ham uchun kerak kere kerek taksi taxi mashina moshina buyurtma buyurtmani bering ber bormi bor boraman boramiz borish
    bormoqchiman bormoqchimiz ketish ketaman ketamiz ketmoqchiman ketmoqchimiz men menga biz bizga iltimos salom assalomu assalom alaykum
    aka uka opa kim yuradi yuramiz yuraman jo'naymiz jo'nayman qiling qilib bo'ladi bo'lsa bo'ladimi topib top narx narxi soat kuni kun
    vaqt vaqti so'm som sum ming yuk bilan edi ekan kishi odam ta joy bugun tez hozir yo'lga chiqamiz chiqaman""".split())


def normal(text):
    text = re.sub("[‘’ʻʼ`´]", "'", text.lower())
    text = "".join(CYRILLIC.get(c, c) for c in text)
    for word in sorted(NUMBERS, key=len, reverse=True):
        text = re.sub(rf"(?<![\w']){word}(?=ta\b|(?![\w']))", str(NUMBERS[word]), text)
    return text


def parse(text, now, asked=""):
    """What this message says; anything it does not mention is left out."""
    out, left = {}, normal(text)
    if asked == "time" and re.fullmatch(r"\s*\d{1,2}([:.]\d{2})?\s*", left):
        left = "soat " + left

    def take(pattern):
        nonlocal left
        m = re.search(pattern, left)
        if m:
            left = left[:m.start()] + " , " + left[m.end():]
        return m

    if take(r"\byarim\s+soat(dan)?\s+(keyin|so'ng)\b"):
        out["at"] = now + timedelta(minutes=30)
    elif m := take(r"\b(\d{1,3})\s*(daqiqa|daq|minut|min|soat)(?:dan)?\s+(?:keyin|so'ng)\b"):
        out["at"] = now + timedelta(minutes=int(m[1])*(60 if m[2] == "soat" else 1))
    elif take(r"\bhozir\w*"):
        out["at"] = now + timedelta(minutes=15)

    for part, words in (("am", r"ertalab\w*|tongda|saharda"), ("pm", r"kechqurun\w*|kechki|oqshom\w*"),
                        ("noon", r"tushda|peshinda|kunduzi"), ("night", r"kechasi|tunda")):
        if take(rf"\b(?:{words})\b"):
            out["part"] = part
    if take(r"\bindin(?:ga)?\b"):
        out["day"] = now.date() + timedelta(days=2)
    elif take(r"\bertaga(?:ga|lik)?\b"):
        out["day"] = now.date() + timedelta(days=1)
    elif take(r"\bbugun\w*"):
        out["day"] = now.date()
    elif m := take(rf"\b({'|'.join(WEEKDAYS)})\s+kuni\w*"):   # "Juma" alone is also a town
        out["day"] = now.date() + timedelta(days=(WEEKDAYS.index(m[1])-now.weekday()) % 7)
    else:
        m = take(rf"\b(\d{{1,2}})\s*-?\s*({'|'.join(MONTHS)})\w*")
        found = (int(m[1]), MONTHS.index(m[2])+1) if m else None
        if not m:
            m = re.search(r"\b(\d{1,2})[./](0[1-9]|1[0-2])\b(?:[./]\d{2,4})?", left)
            if m and int(m[1]) > 12 and not re.search(r"soat\s*$", left[:m.start()]):
                found = (int(m[1]), int(m[2]))
                left = left[:m.start()] + " , " + left[m.end():]
        if found:
            try:
                day = date(now.year, found[1], found[0])
                out["day"] = day if day >= now.date() else date(now.year+1, found[1], found[0])
            except ValueError:
                pass
    if "at" not in out:
        ending = r"\s*(yarim)?\s*(?:larda|da|ga|lar)?(?![\w'])"
        m = (take(r"\bsoat\s*(\d{1,2})(?:[:.](\d{2}))?" + ending) or take(r"\b(\d{1,2}):(\d{2})" + ending)
             or take(r"\b(\d{1,2})(?:\.(\d{2}))?(?=\s*(?:yarim(?:da)?|larda|da)(?![\w']))" + ending))
        if m and int(m[1]) < 24 and int(m[2] or 0) < 60:
            out["clock"] = [int(m[1]), 30 if m[3] else int(m[2] or 0)]
    if m := take(r"\b(\d{1,3}(?:[ .,]\d{3})+|\d+)\s*(ming|k|so'm|som|sum)\b(?:\s*(?:so'm|som|sum)\w*)?"):
        price = int(re.sub(r"\D", "", m[1]))*(1000 if m[2] in ("ming", "k") else 1)
        if 0 < price <= 10**9:
            out["price"] = price
    if m := take(r"\b(\d{1,2})\s*(?:ta\s*)?(?:kishi|odam|yo'lovchi|nafar|joy)\w*") or take(r"\b(\d{1,2})\s*ta(?:miz)?\b"):
        if 1 <= int(m[1]) <= 20:
            out["people"] = int(m[1])
    elif take(r"\b(?:yolg'iz|o'zim)\b"):
        out["people"] = 1

    # Places: "-dan" marks where from, "-ga" where to; "A - B" also works.
    phrase, parts, arrow = [], [], False
    for word in re.findall(r"[a-z']+|[-–—→>]+|[^\sa-z']+", left):
        name = None
        if re.fullmatch(r"[-–—→>]+", word):
            arrow = True
        elif not re.match(r"[a-z]", word) or word in IGNORED:
            pass
        elif word in ("dan", "ga", "gacha"):
            name = ("from" if word == "dan" else "to", phrase)
        elif word.endswith("dan") and len(word) > 5:
            name = ("from", phrase + [word[:-3]])
        elif m := re.fullmatch(r"(.{2,})gacha|(.{3,})ga|(.{2,}k)ka|(.{2,}q)qa", word):
            name = ("to", phrase + [next(filter(None, m.groups()))])
        else:
            phrase.append(word)
            continue
        if name and name[1]:
            out[name[0]] = place(name[1])
        elif phrase:
            parts.append(phrase)
        phrase = []
    if phrase:
        parts.append(phrase)
    if asked in ("from", "to") and asked not in out and parts:
        out[asked] = place(parts[0])
    elif not asked and "from" not in out and "to" not in out:
        if arrow and len(parts) == 2:
            out["from"], out["to"] = map(place, parts)
        elif len(parts) == 1 and len(parts[0]) == 2:
            out["from"], out["to"] = ([w] and place([w]) for w in parts[0])
    return out


def place(words):
    return " ".join(w[:1].upper()+w[1:] for w in words[-3:]).replace("'", "‘")[:60]


def when(draft, now):
    """The ride time meant by the draft, or None if it must be asked."""
    if draft.get("at"):
        at = datetime.fromisoformat(draft["at"])
        return at if at > now else None
    if not draft.get("clock"):
        return None
    hour, minute = draft["clock"]
    part, day = draft.get("part"), draft.get("day")
    later = hour < 12 and (part == "pm" or (part == "night" and hour >= 6) or (part != "am" and part != "night" and 1 <= hour <= 5))
    hours = [hour+12] if later else [hour, hour+12] if hour < 12 and not part else [hour]
    days = [date.fromisoformat(day)] if day else [now.date(), now.date()+timedelta(days=1)]
    for d in days:
        for h in hours:
            at = datetime(d.year, d.month, d.day, h, minute, tzinfo=UZT)
            if at > now:
                return at
    return None


# ---------------- Conversation ----------------
def reply(chat, text, buttons=None, edit=None):
    message = {"method": "editMessageText" if edit else "sendMessage", "chat_id": chat, "text": text,
               "link_preview_options": {"is_disabled": True}, "reply_markup": {"inline_keyboard": buttons or [[smart.app_button()]]}}
    if edit:
        message["message_id"] = edit
    return message


def load_draft(tg):
    with db.get_conn() as conn:
        row = conn.execute("SELECT data FROM bot_drafts WHERE telegram_id=? AND updated_at>?", (tg, db.now_ts()-DRAFT_SECONDS)).fetchone()
    return json.loads(row["data"]) if row else {}


def save_draft(tg, draft):
    nonce = secrets.token_hex(8)   # an old summary's button must not send a newer draft
    with db.get_conn() as conn:
        conn.execute("""INSERT INTO bot_drafts VALUES(?,?,?,?) ON CONFLICT(telegram_id) DO UPDATE SET
            data=excluded.data,nonce=excluded.nonce,updated_at=excluded.updated_at""", (tg, json.dumps(draft), nonce, db.now_ts()))
    return nonce


def take_draft(tg, nonce):
    """Only one press can take it, however many times the button is tapped."""
    with db.get_conn() as conn:
        row = conn.execute("DELETE FROM bot_drafts WHERE telegram_id=? AND nonce=? AND updated_at>? RETURNING data",
                           (tg, nonce, db.now_ts()-DRAFT_SECONDS)).fetchone()
    return json.loads(row["data"]) if row else None


def on_message(message, now):
    chat, tg, text = message["chat"]["id"], str(message["from"]["id"]), message.get("text")
    if not isinstance(text, str) or len(text) > 500:
        return reply(chat, f"Buyurtmani matn qilib yozing. Masalan:\n{EXAMPLE}")
    if not smart.binding(tg):
        return reply(chat, "Buyurtma berish uchun avval ilovani ochib, telefon raqamingizni ulashing.")
    if text.startswith("/"):
        return reply(chat, f"Salom! Taksi kerak bo‘lsa, shu yerga yozing. Masalan:\n{EXAMPLE}\n\nMen buyurtmani tuzaman, siz tasdiqlaysiz.")
    if re.search(r"\b(?:posilka|pochta)", normal(text)):
        return reply(chat, "Posilkani ilovadagi “Posilka” bo‘limida yuboring: u yerda rasm va qabul qiluvchi kiritiladi.", [[smart.app_button("parcels")]])
    draft = load_draft(tg)
    asked = draft.pop("ask", "")
    found = parse(text, now, asked)
    if not found:
        return reply(chat, f"Tushunmadim. Qayerdan, qayerga va soat nechada ekanini yozing. Masalan:\n{EXAMPLE}")
    if "to" in found and not asked:
        draft = {}   # a new request, not a correction
    if "at" in found:
        for key in ("clock", "day", "part"):
            draft.pop(key, None)
        found["at"] = found["at"].isoformat()
    elif {"clock", "day", "part"} & found.keys():
        draft.pop("at", None)
        if "clock" in found and "part" not in found:
            draft.pop("part", None)
    if "day" in found:
        found["day"] = found["day"].isoformat()
    draft.update(found)
    if draft.get("from") and draft.get("from") == draft.get("to"):
        draft.pop("to" if asked == "to" else "from")
    at = when(draft, now)
    for key, missing, question in (("to", not draft.get("to"), "Qayerga borasiz?"), ("from", not draft.get("from"), "Qayerdan ketasiz?"),
                                   ("time", not at, "Soat nechada ketasiz? Masalan: ertaga soat 8 da")):
        if missing:
            save_draft(tg, {**draft, "ask": key})
            return reply(chat, question)
    nonce = save_draft(tg, draft)
    return reply(chat, summary(draft, at, now) + "\n\nTo‘g‘rimi? O‘zgartirish uchun yozing, masalan: soat 9 da",
                 [[{"text": "✅ Yuborish", "callback_data": "ok:"+nonce}, {"text": "❌ Bekor", "callback_data": "no:"+nonce}]])


def summary(draft, at, now):
    day = {0: "bugun", 1: "ertaga"}.get((at.date()-now.date()).days, at.strftime("%d.%m"))
    lines = [f"📍 {smart.route_text(draft['from'], draft['to'])}", f"🕐 {day}, {at:%H:%M}", f"👥 {draft.get('people', 1)} kishi"]
    if draft.get("price"):
        lines.append(f"💰 {smart.money_text(draft['price'])}")
    return "\n".join(lines)


def on_button(query, now):
    tg, message = str(query["from"]["id"]), query["message"]
    chat, edit = message["chat"]["id"], message["message_id"]
    smart.telegram_later("answerCallbackQuery", {"callback_query_id": query["id"]})   # stops the button's spinner
    action, _, nonce = str(query.get("data", "")).partition(":")
    account, draft = smart.binding(tg), take_draft(tg, nonce)
    if not account or not draft:
        return reply(chat, "Bu buyurtma eskirgan yoki allaqachon yuborilgan. Yangisini yozib yuboring.", edit=edit)
    if action != "ok":
        return reply(chat, "Buyurtma bekor qilindi.", edit=edit)
    at = when(draft, now)
    if not at:
        save_draft(tg, {**draft, "ask": "time"})
        return reply(chat, "Bu vaqt o‘tib ketdi. Yangi vaqtni yozing, masalan: soat 9 da", edit=edit)
    order = db.create_order({"smart_kind": "ride", "client_phone": account["phone"],
        "client_name": social.people([account["phone"]], False)[account["phone"]]["name"], "from": draft["from"], "to": draft["to"],
        "ride_time": at.strftime("%Y-%m-%dT%H:%M"), "people_count": draft.get("people", 1), "desired_price": str(draft.get("price") or "")})
    smart.announce_order(order)
    return reply(chat, summary(draft, at, now) + "\n\n✅ Buyurtma yuborildi. Haydovchi narx taklif qilsa, shu yerga xabar keladi.", edit=edit)


def on_update(update):
    now = datetime.now(UZT)
    if (update.get("callback_query") or {}).get("message"):
        return on_button(update["callback_query"], now)
    message = update.get("message") or {}
    if (message.get("chat") or {}).get("type") == "private" and message.get("from"):
        return on_message(message, now)
    return None


# ---------------- Switching it on and off ----------------
def secret():
    return hmac.new(os.environ["TELEGRAM_BOT_TOKEN"].strip().encode(), b"bot-webhook", hashlib.sha256).hexdigest()


def telegram(method, data=None):
    try:
        r = requests.post(smart.telegram_url(method), json=data or {}, timeout=15).json()
    except (requests.RequestException, ValueError) as e:
        raise RuntimeError(type(e).__name__) from None   # the full error contains the token
    if not r.get("ok"):
        raise RuntimeError(str(r.get("description", "telegram_error")))
    return r["result"]


def status(url):
    info = telegram("getWebhookInfo")
    return {"enabled": info.get("url") == url, "other": bool(info.get("url")) and info["url"] != url,
            "username": telegram("getMe").get("username", ""), "last_error": info.get("last_error_message", "")}


def switch(url, on):
    if on:
        telegram("setWebhook", {"url": url, "secret_token": secret(), "allowed_updates": ["message", "callback_query"], "max_connections": 5})
    elif status(url)["enabled"]:   # never removes another program's webhook
        telegram("deleteWebhook")