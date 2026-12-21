import hashlib
import hmac
import json
import time
from urllib.parse import urlencode

import smart

# Tests never write to real Telegram users.
smart.deliver=lambda chat_ids,text:None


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
