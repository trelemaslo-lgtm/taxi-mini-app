import hashlib
import hmac
import json
import os
import time
from urllib.parse import urlencode, urlsplit

import smart

# Tests never write to real Telegram users.
smart.deliver=lambda chat_ids,text,screen="":None
smart.telegram_later=lambda method,data:None
import social
social.later=lambda function,*args:None
# Nor do they touch the real database: SQLite, or a throw-away local Postgres.
os.environ["DATABASE_URL"]=os.environ.get("TEST_DATABASE_URL","")


def empty_database():
    """Tests on Postgres start clean, as they do with a new SQLite file."""
    url=os.environ["DATABASE_URL"]
    if url:
        assert urlsplit(url).hostname in ("127.0.0.1","localhost"),"tests erase the database, so only a local one is allowed"
        import psycopg
        with psycopg.connect(url) as conn:conn.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public")


def signed_data(user_id, token="test-token", timestamp=None):
    pairs={"auth_date":str(int(time.time()) if timestamp is None else timestamp),
           "user":json.dumps({"id":user_id,"first_name":"Test"})}
    check="\n".join(f"{k}={v}" for k,v in sorted(pairs.items()))
    key=hmac.new(b"WebAppData",token.encode(),hashlib.sha256).digest()
    pairs["hash"]=hmac.new(key,check.encode(),hashlib.sha256).hexdigest()
    return urlencode(pairs)


def headers(user_id):
    return {"X-Telegram-Init-Data":signed_data(user_id)}


def signed_contact(user_id, phone, token="test-token", timestamp=None):
    pairs={"auth_date":str(int(time.time()) if timestamp is None else timestamp),
           "contact":json.dumps({"user_id":user_id,"phone_number":phone,"first_name":"Test"})}
    check="\n".join(f"{k}={v}" for k,v in sorted(pairs.items()))
    key=hmac.new(b"WebAppData",token.encode(),hashlib.sha256).digest()
    pairs["hash"]=hmac.new(key,check.encode(),hashlib.sha256).hexdigest()
    return urlencode(pairs)
