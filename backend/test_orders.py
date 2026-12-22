import json
import tempfile
import unittest
from unittest.mock import patch

import db
import news
import smart
import social
import bot
from datetime import datetime
from test_auth_helpers import empty_database, headers as auth_headers, signed_contact


class OrderTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        database = patch.object(db, "DB_PATH", folder.name + "/orders.db")
        database.start()
        self.addCleanup(database.stop)
        empty_database()
        from app import app
        db.init_db()
        self.client = app.test_client()
        env=patch.dict("os.environ",{"TELEGRAM_BOT_TOKEN":"test-token","ADMIN_TELEGRAM_IDS":"10"})
        env.start();self.addCleanup(env.stop)
        with db.get_conn() as conn:
            for uid,phone in [(1,"123"),(2,"456"),(3,"789")]:
                conn.execute("INSERT INTO account_bindings VALUES(?,?,?,?,?)",(str(uid),phone,phone,1,db.now_ts()))

    def post(self,path,json):
        actor=next((json.get(k) for k in ("actor_phone","client_phone","driver_phone") if json.get(k)), "123")
        return self.client.post(path,json=json,headers=auth_headers({"123":1,"456":2,"789":3}[actor]))

    def submit(self, count, destination="Ingichka"):
        return self.post("/api/orders", json={
            "client_phone": "123", "from": "Samarqand", "to": destination,
            "ride_time": "2030-01-01T10:00", "people_count": count,
        })

    def test_invalid_counts(self):
        for value in (0, -1, 1.5, True, "3a", "0", 2**64):
            with self.subTest(value=value):
                self.assertEqual(self.submit(value).status_code, 400)

    @patch.object(db, "now_ts", return_value=1700000000)
    def test_distinct_orders_in_same_second(self, _clock):
        first = self.submit("2")
        second = self.submit(1, "Kattaqo‘rg‘on")
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(first.json["order"]["people_count"], 2)
        self.assertNotEqual(first.json["order"]["id"], second.json["order"]["id"])

    def test_booking_claims_only_available_driver_seats(self):
        db.insert_ad({"id": "trip", "role": "driver", "name": "Test", "phone": "456",
                      "from": "A", "to": "B", "type": "now", "price": "123",
                      "seats": 2, "created_at": db.now_ts()})

        def book(seats, phone="456", ad="trip"):
            return self.post("/api/bookings", json={
                "client_phone": "123", "driver_phone": phone, "ad_id": ad,
                "booking_time": "2030-01-01T10:00", "seats": seats,
            }).status_code

        for count in (-1, 0, 1.5, True):
            self.assertEqual(book(count), 400)
        self.assertEqual(book(1, phone="999"), 409)
        self.assertEqual(book(1), 200)
        self.assertEqual(book(2), 409)
        self.assertEqual(db.get_ad("trip")["seats"], 1)
        self.assertEqual(len(db.list_bookings()), 1)
        self.assertEqual(book(1, ad=""), 200)
        self.assertEqual(db.get_ad("trip")["seats"], 1)

    def test_seat_map_reservation_and_legacy_booking(self):
        db.insert_ad({"id":"mapped","role":"driver","name":"Test","phone":"456","from":"A","to":"B",
                      "type":"now","price":"25000","seats":2,"seat_layout":["front","rear_left"],"created_at":db.now_ts()})
        def book(seat_ids, count=1):
            data={"client_phone":"123","driver_phone":"456","ad_id":"mapped","booking_time":"2030-01-01T10:00","seats":count}
            if seat_ids is not None:data["seat_ids"]=seat_ids
            return self.post("/api/bookings",json=data)
        self.assertEqual(book(["rear_right"]).status_code,409)
        self.assertEqual(book(["front","front"],2).status_code,400)
        self.assertEqual(book(["front"]).status_code,200)
        self.assertEqual(book(["front"]).status_code,409)
        self.assertEqual(db.get_ad("mapped")["seat_layout"],["rear_left"])
        self.assertEqual(db.update_seats("mapped",4),False)
        self.assertEqual(book(None).json["booking"]["seat_ids"],["rear_left"])
        self.assertEqual(db.get_ad("mapped")["seats"],0)

    def test_offer_requires_client_decision_and_ordered_status(self):
        order=self.submit(1).json["order"]["id"]
        root="/api/orders/"+order
        offer=lambda driver,price:self.post(root+"/respond",json={"driver_phone":driver,"action":"accept","offer_price":price})
        decision=lambda phone,accept:self.post(root+"/offer",json={"client_phone":phone,"accept":accept})
        status=lambda phone,value:self.post(root+"/status",json={"actor_phone":phone,"status":value,"pin":smart.ride_data(order,"123").get("pin")})
        self.assertEqual(offer("456","0").status_code,400)
        self.assertEqual(offer("123","25000").status_code,409)
        self.assertEqual(offer("456","25000").json["order"]["status"],"offered")
        self.assertEqual(offer("789","23000").status_code,409)
        self.assertEqual(decision("789",True).status_code,409)
        self.assertEqual(decision("123",False).json["order"]["status"],"pending")
        self.assertEqual(offer("789","23000").status_code,200)
        self.assertEqual(decision("123",True).json["order"]["status"],"accepted")
        self.assertNotEqual(status("789","done").status_code,200)
        self.assertNotEqual(status("123","on_the_way").status_code,200)
        self.assertEqual(status("789","on_the_way").status_code,200)
        self.assertEqual(status("789","done").status_code,200)
        self.assertNotEqual(self.post(root+"/cancel",json={"actor_phone":"123","reason":"test"}).status_code,200)

    def test_admin_endpoints_require_signed_admin_identity(self):
        import hashlib
        import hmac
        import json
        import time
        from urllib.parse import urlencode

        def init_data(user_id):
            pairs={"auth_date":str(int(time.time())),"user":json.dumps({"id":user_id})}
            check="\n".join(f"{key}={value}" for key,value in sorted(pairs.items()))
            key=hmac.new(b"WebAppData",b"test-token",hashlib.sha256).digest()
            pairs["hash"]=hmac.new(key,check.encode(),hashlib.sha256).hexdigest()
            return urlencode(pairs)

        with patch.dict("os.environ",{"TELEGRAM_BOT_TOKEN":"test-token","ADMIN_TELEGRAM_IDS":"10"}):
            self.assertEqual(self.client.get("/api/admin/analytics").status_code,401)
            self.assertEqual(self.client.get("/api/support/tickets").status_code,401)
            self.assertEqual(self.client.get("/api/admin/analytics",headers={"X-Telegram-Init-Data":init_data(11)}).status_code,403)
            self.assertEqual(self.client.get("/api/admin/analytics",headers={"X-Telegram-Init-Data":init_data(10)}).status_code,200)

    def test_rest_identity_boundary(self):
        self.assertEqual(self.client.get("/api/orders?phone=123&role=client").status_code,401)
        self.assertEqual(self.client.get("/api/orders?phone=123&role=client",headers=auth_headers(2)).status_code,403)
        self.assertEqual(self.client.get("/api/bookings",headers=auth_headers(1)).status_code,403)
        self.assertEqual(self.client.get("/api/bookings?client_phone=123&driver_phone=456",headers=auth_headers(1)).status_code,403)
        self.assertEqual(self.client.get("/api/ads",headers=auth_headers(99)).status_code,403)
        self.assertEqual(self.client.post("/api/orders",json={"client_phone":"123"},headers=auth_headers(2)).status_code,403)
        self.assertEqual(self.client.post("/api/notifications/push",json={"user_phone":"123","title":"x"},headers=auth_headers(2)).status_code,403)
        self.assertEqual(self.client.get("/api/bookings/reminders",headers=auth_headers(2)).status_code,403)
        self.assertEqual(self.client.get("/api/orders?role=client&phone=123",headers=auth_headers(1)).status_code,200)

    def test_binding_approval_and_no_self_claim(self):
        phone="+998901234567"
        self.assertEqual(self.client.post("/api/account/request",json={"phone":phone,"driver_requested":True},headers=auth_headers(90)).status_code,200)
        payload={"telegram_id":"90","phone":phone,"driver_allowed":True}
        self.assertEqual(self.client.post("/api/admin/accounts/approve",json=payload,headers=auth_headers(90)).status_code,403)
        self.assertEqual(self.client.post("/api/admin/accounts/approve",json=payload,headers=auth_headers(10)).status_code,200)
        self.assertEqual(smart.binding("90")["phone"],phone)
        self.assertEqual(self.client.post("/api/admin/accounts/approve",json={**payload,"telegram_id":"91","phone":"998 90 123 45 67"},headers=auth_headers(10)).status_code,409)
        self.assertEqual(self.client.get("/api/ads",headers=auth_headers(90)).status_code,200)

    def test_smart_ride_privacy_pin_gps_alert_notifications(self):
        data={"client_phone":"123","from":"A","to":"B","ride_time":"2030-01-01T10:00","people_count":1,
              "service_kind":"family","service_details":"private recipient", "recipient_consent":True,"note":"private"}
        created=self.client.post("/api/orders",json=data,headers=auth_headers(1))
        self.assertEqual(created.status_code,200)
        oid=created.json["order"]["id"]
        root="/api/orders/"+oid
        ride="/api/smart/rides/"+oid
        pending=self.client.get("/api/orders?role=driver&phone=456",headers=auth_headers(2)).json[0]
        self.assertEqual(pending["client_phone"],"")
        self.assertEqual(pending["note"],"")
        self.assertEqual(pending["service_kind"],"family")
        self.assertEqual(self.client.get(ride,headers=auth_headers(2)).status_code,403)
        self.post(root+"/respond",json={"driver_phone":"456","action":"accept","offer_price":"25000"})
        self.assertEqual(self.client.get(ride,headers=auth_headers(2)).json["ride"]["details"],"")
        self.post(root+"/offer",json={"client_phone":"123","accept":True})
        p=self.client.get(ride,headers=auth_headers(1)).json["ride"]
        d=self.client.get(ride,headers=auth_headers(2)).json["ride"]
        self.assertNotIn("pin",d)
        self.assertEqual(d["details"],"private recipient")
        self.assertEqual(self.client.get(ride,headers=auth_headers(3)).status_code,403)
        self.assertEqual(self.post(root+"/status",json={"actor_phone":"456","status":"on_the_way","pin":"wrong"}).status_code,409)
        coords={"consent":True,"lat":39.7,"lng":66.8,"accuracy":20}
        self.assertEqual(self.client.post(ride+"/location",json=coords,headers=auth_headers(3)).status_code,403)
        self.assertEqual(self.client.post(ride+"/location",json={**coords,"consent":False},headers=auth_headers(2)).status_code,400)
        self.assertEqual(self.client.post(ride+"/location",json=coords,headers=auth_headers(2)).status_code,200)
        self.assertEqual(self.client.get(ride,headers=auth_headers(1)).json["ride"]["location"]["lat"],39.7)
        self.assertEqual(self.client.post(ride+"/location",json={"stop":True},headers=auth_headers(2)).status_code,200)
        self.assertIsNone(self.client.get(ride,headers=auth_headers(1)).json["ride"]["location"])
        self.assertEqual(self.post(root+"/status",json={"actor_phone":"456","status":"on_the_way","pin":p["pin"]}).status_code,200)
        self.assertEqual(self.client.post(ride+"/alert",json={"message":"test alert"},headers=auth_headers(1)).status_code,200)
        self.assertEqual(self.client.post(ride+"/alert",json={"message":"duplicate"},headers=auth_headers(1)).status_code,409)
        self.assertEqual(self.client.get("/api/admin/safety",headers=auth_headers(3)).status_code,403)
        alerts=self.client.get("/api/admin/safety",headers=auth_headers(10)).json["alerts"]
        self.assertEqual(len(alerts),1)
        self.assertEqual(self.client.post("/api/admin/safety/"+alerts[0]["id"],headers=auth_headers(10)).status_code,200)
        self.assertTrue(self.client.get("/api/notifications?user_phone=456",headers=auth_headers(2)).json["notifications"])
        self.assertEqual(self.client.post("/api/notifications/read",headers=auth_headers(2)).status_code,200)
        self.assertTrue(all(n["read"] for n in self.client.get("/api/notifications?user_phone=456",headers=auth_headers(2)).json["notifications"]))
        self.assertEqual(self.post(root+"/status",json={"actor_phone":"456","status":"done"}).status_code,200)
        self.assertEqual(self.client.post(ride+"/location",json=coords,headers=auth_headers(2)).status_code,403)

    def test_pin_brute_force_lock_and_owner_reset(self):
        oid=self.submit(1).json["order"]["id"]
        root="/api/orders/"+oid
        self.post(root+"/respond",json={"driver_phone":"456","action":"accept","offer_price":"25000"})
        self.post(root+"/offer",json={"client_phone":"123","accept":True})
        correct=smart.ride_data(oid,"123")["pin"]
        for _ in range(5):
            self.assertEqual(self.post(root+"/status",json={"actor_phone":"456","status":"on_the_way","pin":"wrong"}).json["error"],"invalid_pin")
        self.assertEqual(self.post(root+"/status",json={"actor_phone":"456","status":"on_the_way","pin":correct}).json["error"],"pin_locked")
        reset="/api/smart/rides/"+oid+"/pin/reset"
        self.assertEqual(self.client.post(reset,headers=auth_headers(2)).status_code,403)
        self.assertEqual(self.client.post(reset,headers=auth_headers(1)).status_code,200)
        new=smart.ride_data(oid,"123")["pin"]
        self.assertEqual(self.post(root+"/status",json={"actor_phone":"456","status":"on_the_way","pin":new}).status_code,200)

    def test_ads_expire_after_an_hour(self):
        def ad(name, age):
            db.insert_ad({"id":name,"role":"driver","name":"T","phone":"456","from":"A","to":"B","type":"now",
                          "price":"1000","seats":2,"created_at":db.now_ts()-age})
        ad("fresh",60);ad("old",3601)
        self.assertEqual([a["id"] for a in self.client.get("/api/ads",headers=auth_headers(1)).json],["fresh"])
        self.assertEqual(self.client.get("/api/ads/old",headers=auth_headers(1)).status_code,404)
        booking={"client_phone":"123","driver_phone":"456","booking_time":"2030-01-01T10:00","seats":1}
        self.assertEqual(self.post("/api/bookings",json={**booking,"ad_id":"old"}).status_code,409)
        self.assertEqual(self.post("/api/bookings",json={**booking,"ad_id":"fresh"}).status_code,200)

    def test_bad_ad_input_is_rejected(self):
        ad={"topic_id":"first-1","role":"driver","name":"T","phone":"456","type":"now","price":"1000","seats":2}
        for bad in ({"topic_id":""},{"topic_id":"none"},{"contact_phone":"12345"},{"contact_phone":"<b>998901112233"},{"seats":"abc"},{"seats":-1},{"seats":99},{"role":"admin"}):
            with self.subTest(bad=bad):
                self.assertEqual(self.client.post("/api/ads",json={**ad,**bad},headers=auth_headers(2)).status_code,400)
        self.assertEqual(self.client.post("/api/ads",json=ad,headers=auth_headers(2)).status_code,200)

    def test_one_user_cannot_hide_an_ad(self):
        db.insert_ad({"id":"trip","role":"driver","name":"T","phone":"456","from":"A","to":"B","type":"now",
                      "price":"1000","seats":2,"created_at":db.now_ts()})
        for _ in range(4):db.add_report("trip","123","spam")
        self.assertIsNotNone(db.get_ad("trip"))
        db.add_report("trip","789","spam");db.add_report("trip","555","spam")
        self.assertIsNone(db.get_ad("trip"))

    @patch.object(db, "now_ts", return_value=1700000000)
    def test_repeated_actions_in_same_second(self, _clock):
        for action in (lambda:db.create_ticket("123","s","m"),
                       lambda:db.set_daily_deal("t","b"),lambda:db.push_notification("123","t","b"),
                       lambda:db.add_report("x","123","spam"),
                       lambda:db.grant_vip("456"),lambda:db.boost_ad("x","456"),
                       lambda:db.add_route_subscription("123","A","B")):
            self.assertNotEqual(action()["id"],action()["id"])

    def test_hand_typed_driver_phone_matches_account(self):
        with db.get_conn() as conn:
            conn.execute("INSERT INTO account_bindings VALUES(?,?,?,?,?)",("4","+998901234567","998901234567",1,db.now_ts()))
        self.assertEqual(self.post("/api/bookings",json={"client_phone":"123","driver_phone":"998 90 123 45 67",
                         "booking_time":"2030-01-01T10:00","seats":1}).status_code,200)
        self.assertEqual(len(db.driver_calendar("+998901234567")),1)

    def share(self, uid, contact):
        return self.client.post("/api/account/contact",json={"contact":contact},headers=auth_headers(uid))

    def test_telegram_contact_binds_without_admin(self):
        self.assertEqual(self.client.get("/api/ads",headers=auth_headers(50)).status_code,403)
        r=self.share(50,signed_contact(50,"998901112233"))
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json["binding"]["phone"],"+998901112233")
        self.assertEqual(self.client.get("/api/ads",headers=auth_headers(50)).status_code,200)
        # anyone may work as a driver; only the "verified" mark needs an admin
        orders="/api/orders?role=driver&phone=%2B998901112233"
        self.assertEqual(self.client.get(orders,headers=auth_headers(50)).status_code,200)
        self.assertFalse(smart.driver_verified("+998901112233"))
        # an admin can close the driver role, and sharing the number again does not reopen it
        close={"telegram_id":"50","phone":"+998901112233","driver_allowed":False}
        self.assertEqual(self.client.post("/api/admin/accounts/approve",json=close,headers=auth_headers(10)).status_code,200)
        self.assertEqual(self.share(50,signed_contact(50,"+998901112233")).json["binding"]["driver_allowed"],0)
        self.assertEqual(self.client.get(orders,headers=auth_headers(50)).status_code,403)

    def test_contact_cannot_be_forged_or_stolen(self):
        import time
        good=signed_contact(51,"998901112244")
        self.assertEqual(self.client.post("/api/account/contact",json={"contact":good}).status_code,401)
        for bad in (signed_contact(52,"998901112244"),              # someone else's contact
                    good.replace("998901112244","998901112255"),    # edited number
                    signed_contact(51,"998901112244",token="other"),
                    signed_contact(51,"998901112244",timestamp=int(time.time())-3600),
                    auth_headers(51)["X-Telegram-Init-Data"],       # validly signed, but no contact
                    "","contact=1",None,5):
            with self.subTest(bad=bad):
                self.assertEqual(self.share(51,bad).status_code,400)
        self.assertIsNone(smart.binding("51"))
        self.assertEqual(self.share(51,good).status_code,200)
        self.assertEqual(self.share(52,signed_contact(52,"+998901112244")).status_code,409)
        self.assertEqual(self.share(51,signed_contact(51,"998909999999")).status_code,409)
        self.assertEqual(smart.binding("51")["phone"],"+998901112244")

    def test_ad_price_and_route_are_checked(self):
        self.assertEqual(self.share(60,signed_contact(60,"998901110060")).status_code,200)
        fixed=self.topic(kind="price",name="25 ming",price=25000).json["id"]
        ad={"topic_id":"first-1","role":"client","name":"P","phone":"+998901110060","from":" Ingichka ","to":"Samarqand","type":"now","price":25000,"seats":1}
        post=lambda **kw:self.client.post("/api/ads",json={**ad,**kw},headers=auth_headers(60))
        for bad in ({"price":"abc"},{"price":"-5"},{"price":"12.5"},{"price":"0"},{"price":"\u0662"},{"topic_id":fixed,"from":"  "},{"topic_id":fixed,"to":"ingichka"}):
            with self.subTest(bad=bad):
                self.assertEqual(post(**bad).status_code,400)
        self.assertEqual(post(price=30000).status_code,200)   # the topic decides the route
        self.assertEqual(post(topic_id=fixed,price=1).status_code,200)   # and here the price
        ads=self.client.get("/api/ads",headers=auth_headers(60)).json
        self.assertEqual({(x["from"],x["to"],x["price"]) for x in ads},{("Samarqand","Toshkent","30000"),("Ingichka","Samarqand","25000")})

    def topic(self,uid=10,**data):
        return self.client.post("/api/admin/topics",headers=auth_headers(uid),json={"kind":"route","name":"Mavzu","emoji":"🚕","color":"blue",**data})

    def test_admin_manages_topics(self):
        names=lambda:[t["name"] for t in self.client.get("/api/topics",headers=auth_headers(1)).json["topics"]]
        self.assertEqual(names(),["Samarqand – Toshkent","Toshkent – Samarqand"])
        route={"from":"Ingichka","to":"Navoiy"}
        self.assertEqual(self.topic(1,**route).status_code,403)
        self.assertEqual(self.client.delete("/api/admin/topics/first-1",headers=auth_headers(1)).status_code,403)
        for bad in ({"name":" "},{"name":"x"*41},{"kind":"x"},{"color":"url(x)"},{"emoji":"<b>"},{"emoji":"a"},{"emoji":""},{"to":"ingichka"},{"kind":"price"},{"kind":"price","price":"5"},{"kind":"price","price":0}):
            with self.subTest(bad=bad):self.assertEqual(self.topic(**{**route,**bad}).status_code,400)
        tid=self.topic(**route,emoji="👨‍👩‍👧‍👦").json["id"]
        self.assertEqual(self.topic(**route,id=tid,name="Navoiy yo‘li",color="pink",emoji="❄️").json["id"],tid)
        self.assertEqual(self.topic(**route,id="missing").status_code,404)
        self.assertEqual(names(),["Samarqand – Toshkent","Toshkent – Samarqand","Navoiy yo‘li"])
        for t in (tid,"first-1","first-2"):self.assertEqual(self.client.delete("/api/admin/topics/"+t,headers=auth_headers(10)).status_code,200)
        self.assertEqual(self.client.delete("/api/admin/topics/"+tid,headers=auth_headers(10)).status_code,404)
        db.init_db()   # a restart does not bring deleted topics back
        self.assertEqual(names(),[])

    def test_owner_edits_and_deletes_an_ad(self):
        ad={"topic_id":"first-1","role":"driver","name":"T","phone":"456","type":"now","price":"1000","seats":2,"seat_layout":["front","rear_left"],"contact_phone":"90 111 22 33"}
        aid=self.client.post("/api/ads",json=ad,headers=auth_headers(2)).json["id"]
        self.assertEqual(db.get_ad(aid)["contact_phone"],"+998901112233")
        def edit(uid=2,**kw):
            old=db.get_ad(aid)
            body={**ad,"phone":{1:"123",2:"456"}[uid],"before":{"seats":old["seats"],"seat_layout":old["seat_layout"]},**kw}
            r=self.client.patch("/api/ads/"+aid,json=body,headers=auth_headers(uid))
            return r.status_code,r.json.get("error")
        self.assertEqual(edit(1),(404,"not_found"))
        self.assertEqual(edit(phone="123"),(403,"identity_mismatch"))
        self.assertEqual(edit(before=None),(400,"invalid_input"))
        self.assertEqual((edit(mail=True),db.get_ad(aid)["mail"],edit(mail="1"),db.get_ad(aid)["mail"]),((200,None),True,(200,None),False))
        self.assertEqual(edit(topic_id="first-2",price="2000",comment="Yangi",contact_phone=""),(200,None))
        new=db.get_ad(aid)
        self.assertEqual([new[k] for k in ("from","to","price","comment","contact_phone","topic_id","name")],["Toshkent","Samarqand","2000","Yangi","456","first-2","T"])
        seen={"seats":2,"seat_layout":["front","rear_left"]}
        self.assertIsNotNone(db.create_booking(aid,"123","456","2030-01-01T10:00",1,["front"]))
        self.assertEqual(edit(before=seen),(409,"seats_changed"))   # the booked seat stays booked
        self.assertEqual(db.get_ad(aid)["seat_layout"],["rear_left"])
        notes=lambda:[n["title"] for n in self.client.get("/api/notifications?user_phone=123",headers=auth_headers(1)).json["notifications"]]
        self.assertEqual(edit(seats=1,seat_layout=["rear_left"],price="3000"),(200,None))
        self.assertEqual(notes(),["Haydovchi e’lonni o‘zgartirdi"])
        remove=lambda uid,phone:self.client.delete("/api/ads/"+aid,json={"phone":phone},headers=auth_headers(uid)).status_code
        self.assertEqual([remove(1,"123"),remove(2,"456"),remove(2,"456")],[403,200,200])   # pressing twice is no error
        self.assertEqual(notes().count("Haydovchi e’lonni o‘chirdi"),1)
        self.assertIn("Haydovchi e’lonni o‘chirdi",notes())
        self.assertIsNone(db.get_ad(aid))

    def test_ratings_come_from_finished_rides(self):
        def ride(status="done"):
            oid=db.create_order({"client_phone":"123","from":"A","to":"B","ride_time":"2030-01-01T10:00","people_count":1})["id"]
            with db.get_conn() as conn:
                conn.execute("UPDATE ride_orders SET driver_phone='456',status=? WHERE id=?",(status,oid))
            return oid
        def rate(oid,who,n):return self.post(f"/api/orders/{oid}/rate",{"actor_phone":who,"rating":n})
        stats=lambda phone,uid:self.client.get(f"/api/users/{phone}/stats",headers=auth_headers(uid)).json
        self.assertEqual((stats("456",2)["rating"],stats("456",2)["ratings_count"]),(None,0))
        db.add_like("x","456")   # likes give points, not stars
        self.assertIsNone(stats("456",2)["rating"])
        first=ride()
        self.assertEqual(rate(first,"123",5).json["rating"],5)
        self.assertEqual(rate(ride(),"123",2).json,{"ok":True,"rating":3.5,"ratings_count":2})
        self.assertEqual(rate(first,"123",3).json,{"ok":True,"rating":2.5,"ratings_count":2})   # replaced, not added
        self.assertEqual(rate(first,"456",4).json["rating"],4)   # the driver rates the passenger
        self.assertEqual((stats("123",1)["rating"],stats("456",2)["rating"]),(4,2.5))
        self.assertEqual([d["phone"] for d in db.top_drivers()],["456"])
        self.assertEqual(rate(first,"789",1).status_code,409)            # a stranger
        self.assertEqual(rate(ride("on_the_way"),"123",1).status_code,409)
        for bad in (0,6,"5",4.5,True,None):
            self.assertEqual(rate(first,"123",bad).status_code,400)
        # ready-made comments: each side has its own list, and rating again replaces them
        tag=lambda who,tags:self.post(f"/api/orders/{first}/rate",{"actor_phone":who,"rating":3,"tags":tags}).status_code
        self.assertEqual([tag("123",["late"]),tag("123",["polite","clean"]),tag("456",["rude"])],[200,200,200])
        for bad in (["rude"],["<b>"],"clean",[1]):
            self.assertEqual(tag("123",bad),400)
        self.assertEqual((stats("456",2)["tags"],stats("123",1)["tags"]),({"clean":1,"polite":1},{"rude":1}))
        mine=self.client.get("/api/orders?role=client&phone=123",headers=auth_headers(1)).json
        self.assertEqual({o["id"]:o["my_tags"] for o in mine}[first],["clean","polite"])
        self.assertEqual({o["id"]:o["my_rating"] for o in mine}[first],3)

    def test_telegram_messages(self):
        sent=[]
        prefs=lambda uid,**kw:self.client.post("/api/account/notify",json=kw,headers=auth_headers(uid)).status_code
        with patch.object(smart,"deliver",lambda chats,text,screen="":sent.extend((c,text) for c in chats)):
            def got():
                rows=[(c,t.split("\n")[0]) for c,t in sent];sent.clear();return rows
            self.submit(2)
            self.assertEqual(got(),[])                          # nobody works as a driver yet
            self.assertEqual([prefs(u,driver=True,enabled=True) for u in (1,2,3)],[200]*3)
            self.assertEqual(prefs(2,driver="yes",enabled=True),400)
            oid=self.submit(2,"evil.com/x @spam").json["order"]["id"]
            self.assertEqual({c for c,_ in sent},{"2","3"})     # all drivers except the passenger
            self.assertIn("Samarqand → evil com x spam\n01.01 10:00 · 2 kishi",sent[0][1])
            self.assertNotIn("123",sent[0][1])                  # the phone stays private
            got()
            self.post(f"/api/orders/{oid}/respond",{"driver_phone":"456","action":"accept","offer_price":"25000"})
            self.assertIn("25\u00a0000 so‘m",sent[0][1])
            self.assertEqual(got(),[("1","Narx taklifi")])
            self.post(f"/api/orders/{oid}/offer",{"client_phone":"123","accept":True})
            self.assertEqual(got(),[("2","Safar tasdiqlandi")])
            self.post("/api/bookings",{"client_phone":"123","driver_phone":"456","booking_time":"2030-01-01T10:00","seats":1})
            self.assertEqual(got(),[("2","Yangi bron")])
            prefs(3,driver=True,enabled=False)                  # switched off in settings
            self.client.post("/api/drivers/456/availability",json={"busy":True},headers=auth_headers(2))
            self.submit(1)
            self.assertEqual(got(),[])
            prefs(3,driver=True,enabled=True)
            self.submit(1)
            self.assertEqual(got(),[])                          # the 4th request in 10 minutes is not broadcast

    def test_telegram_sending(self):
        class Reply:
            def __init__(self,code):self.status_code=code;self.ok=code==200
            def json(self):return {"parameters":{"retry_after":3}}
        with patch.object(smart.time,"sleep") as sleep, patch.object(smart.requests,"post",side_effect=[Reply(429),Reply(200)]) as post:
            smart._send("5","salom")
        self.assertEqual((post.call_count,sleep.call_args.args),(2,(3,)))
        self.assertEqual((post.call_args.kwargs["json"]["chat_id"],post.call_args.kwargs["json"]["text"]),("5","salom"))
        with patch.object(smart.requests,"post",side_effect=smart.requests.ConnectionError("/bottest-token/")), self.assertLogs() as logs:
            smart._send("5","salom")
        self.assertNotIn("test-token",str(logs.output))

    def test_simultaneous_bookings_never_oversell(self):
        from concurrent.futures import ThreadPoolExecutor
        db.insert_ad({"id":"trip","role":"driver","name":"T","phone":"456","from":"A","to":"B","type":"now",
                      "price":"1000","seats":3,"lat":39.7123456,"lng":66.8123456,"created_at":db.now_ts()})
        with ThreadPoolExecutor(6) as pool:
            results=list(pool.map(lambda _:db.create_booking("trip","123","456","2030-01-01T10:00",1),range(12)))
        self.assertEqual((sum(r is not None for r in results),db.get_ad("trip")["seats"]),(3,0))
        self.assertEqual((db.get_ad("trip")["lat"],db.get_ad("trip")["lng"]),(39.7123456,66.8123456))

    def test_every_read_works_and_is_json(self):
        db.create_promo("x",10);db.create_promo("X",20,2)
        self.assertEqual(db.apply_promo("x")["discount_percent"],20)
        db.add_donation("123",5000);db.set_daily_deal("t","b");db.add_like("a","456");db.add_view("a","v")
        db.toggle_favorite("123","456");db.create_ticket("123","s","m");news.add("t","b");db.add_route_subscription("123","A","B")
        db.set_driver_verified("456",1);db.recalc_driver_level_and_trust("456")
        self.assertTrue(smart.driver_verified("456"))
        for url in ("analytics","monetization","ops-analytics","reports","accounts","safety"):
            self.assertEqual(self.client.get("/api/admin/"+url,headers=auth_headers(10)).status_code,200,url)
        for url in ("ads","topics","orders/stats","driver-of-week","daily-deal","drivers/top","drivers/456/profile","drivers/456/reviews","news","banner","donate",
                    "favorites?user_phone=123","notifications?user_phone=123","support/tickets?user_phone=123",
                    "subscriptions/routes?user_phone=123","moderation/score?actor_phone=123","bookings/reminders",
                    "smart/match?from=A&to=B&seats=1&max_price=100"):
            r=self.client.get("/api/"+url,headers=auth_headers(10 if url in ("orders/stats","bookings/reminders") else 1))
            self.assertEqual(r.status_code,200,url)
        self.assertEqual(db.monetization_overview()["donations_total"],5000.0)

    def test_chat_reaches_people_who_are_offline(self):
        def send(uid,to,text="Salom"):
            return self.client.post("/api/chat/messages",json={"to":to,"text":text},headers=auth_headers(uid))
        def get(uid,url):
            return self.client.get("/api/chat/"+url,headers=auth_headers(uid)).json
        with patch.object(social,"later") as later:
            first=send(1,"456","Salom t.me/spam").json["message"]
            send(1,"456","Yana")
            self.assertEqual(later.call_count,1)   # one Telegram message for the unread conversation
        with patch.object(smart,"deliver") as deliver:
            social.notify_unread(first["id"])
            self.assertEqual(deliver.call_args.args,(["2"],"Yangi xabar\nFoydalanuvchi: Salom t me spam","chats"))
        self.assertEqual([(t["phone"],t["unread"],t["text"]) for t in get(2,"threads")["threads"]],[("123",2,"Yana")])
        self.assertEqual(get(1,"messages?peer=456")["read_up_to"],0)
        self.assertEqual([(m["mine"],m["text"]) for m in get(2,"messages?peer=123")["messages"]],[(False,"Salom t.me/spam"),(False,"Yana")])
        seen=get(1,"messages?peer=456&after="+str(first["id"]))
        self.assertEqual((len(seen["messages"]),seen["read_up_to"]>first["id"]),(1,True))
        with patch.object(smart,"deliver") as deliver:
            social.notify_unread(first["id"]);deliver.assert_not_called()   # already read
        self.assertEqual(get(2,"threads")["threads"][0]["unread"],0)
        self.assertEqual(get(3,"threads")["threads"],[])   # nobody else sees the conversation
        self.assertEqual(get(3,"messages?peer=123")["messages"],[])
        self.assertEqual([send(1,"999").status_code,send(1,"123").status_code,send(1,"456"," ").status_code,send(1,"456","x"*2001).status_code],[404,400,400,400])
        for _ in range(28):self.assertEqual(send(1,"456").status_code,200)
        self.assertEqual(send(1,"456").status_code,429)

    def test_public_profile_shows_no_private_data(self):
        def save(uid,**data):
            return self.client.post("/api/account/profile",json=data,headers=auth_headers(uid)).status_code
        self.assertEqual(save(2,name=""),400)
        self.assertEqual(save(2,name="Ali",role="driver",carBrand="Cobalt",carNumber="01A",bio="Salom",photo="https://x.uz/a.jpg"),200)
        order=self.submit(1).json["order"]["id"]
        with db.get_conn() as conn:conn.execute("UPDATE ride_orders SET status='done',driver_phone='456' WHERE id=?",(order,))
        db.rate_order(order,"123",5,["clean"])
        r=self.client.get("/api/profiles/456",headers=auth_headers(1));p=r.json["profile"]
        self.assertEqual((p["name"],p["role"],p["car_brand"],p["trips"],p["rating"],p["reviews"][0]["tags"]),("Ali","driver","Cobalt",1,5.0,["clean"]))
        self.assertNotIn("123",r.get_data(as_text=True).replace(str(p["since"]),"").replace(str(p["reviews"][0]["ts"]),""))   # who rated stays unknown
        for bad in ("javascript:alert(1)","https://x.uz/a.jpg');x","data:text/html;base64,AAAA"):
            save(2,name="Ali",photo=bad)
            self.assertEqual(social.people(["456"])["456"]["photo"],"")
        self.assertEqual(self.client.get("/api/profiles/999",headers=auth_headers(1)).status_code,404)
        self.assertEqual(self.client.get("/api/profiles/456").status_code,401)

    def test_bot_understands_requests(self):
        now=datetime(2026,12,22,10,0,tzinfo=bot.UZT)   # Tuesday
        def read(text):
            d=bot.parse(text,now)
            for k in ("at","day"):
                if k in d:d[k]=d[k].isoformat()
            at=bot.when(d,now)
            return d.get("from"),d.get("to"),at and at.strftime("%d %H:%M"),d.get("people"),d.get("price")
        for text,want in {
            "Samarqandga 2 kishi, soat 8 da":(None,"Samarqand","22 20:00",2,None),
            "Ingichkadan Samarqandga ertaga soat 8 da 2 kishi 50 ming":("Ingichka","Samarqand","23 08:00",2,50000),
            "Ингичкадан Самарқандга эртага соат 9:30 да икки киши":("Ingichka","Samarqand","23 09:30",2,None),
            "Salom, menga taksi kerak Kattaqo‘rg‘ondan Toshkentga ertalab 7 da uch kishi 120 000 so‘m":("Kattaqo‘rg‘on","Toshkent","23 07:00",3,120000),
            "Yangi hayotdan Buxoroga hozir":("Yangi Hayot","Buxoro","22 10:15",None,None),
            "Ingichka - Samarqand 14:30 4 ta":("Ingichka","Samarqand","22 14:30",4,None),
            "Chiroqqa ingichkadan 25-dekabr kuni soat 3 da":("Ingichka","Chiroq","25 15:00",None,None),
            "Jumadan Navoiyga juma kuni 8 yarimda":("Juma","Navoiy","25 08:30",None,None),
            "Samarqandga 2 soatdan keyin":(None,"Samarqand","22 12:00",None,None),
            "Samarqandga kechqurun soat 7 da":(None,"Samarqand","22 19:00",None,None),
            "Samarqanddan Ingichkaga 26.12 soat 18.00 da 1 kishi":("Samarqand","Ingichka","26 18:00",1,None),
            "rahmat":(None,None,None,None,None)}.items():
            with self.subTest(text=text):self.assertEqual(read(text),want)

    def bot(self,update,secret=None):
        return self.client.post("/api/bot/webhook",json=update,headers={"X-Telegram-Bot-Api-Secret-Token":bot.secret() if secret is None else secret})

    def say(self,text,uid=1,chat="private"):
        return self.bot({"message":{"chat":{"id":uid,"type":chat},"from":{"id":uid},"text":text}}).json

    def press(self,data,uid=1):
        return self.bot({"callback_query":{"id":"q","data":data,"from":{"id":uid},"message":{"chat":{"id":uid},"message_id":5}}}).json

    def test_bot_order_needs_confirmation(self):
        self.assertEqual(self.bot({},"wrong").status_code,403)
        self.assertEqual(self.say("Samarqandga",chat="group"),{})
        self.assertIn("raqamingizni ulashing",self.say("Samarqandga",uid=50)["text"])
        self.assertIn("Masalan",self.say("/start")["text"])
        self.assertEqual(self.say("Samarqandga 2 kishi")["text"],"Qayerdan ketasiz?")
        self.assertIn("Soat nechada",self.say("Ingichka")["text"])
        old=self.say("ertaga 8")   # not a time on its own
        first=self.say("ertaga soat 8 da")
        self.assertIn("Ingichka → Samarqand",first["text"]);self.assertIn("ertaga, 08:00",first["text"]);self.assertIn("2 kishi",first["text"])
        changed=self.say("ertaga soat 9 da, 60 ming")
        self.assertIn("ertaga, 09:00",changed["text"])
        ok=changed["reply_markup"]["inline_keyboard"][0][0]["callback_data"]
        self.assertEqual(db.list_orders(phone="123",role="client"),[])
        self.assertIn("eskirgan",self.press(first["reply_markup"]["inline_keyboard"][0][0]["callback_data"])["text"])
        self.assertIn("eskirgan",self.press(ok,uid=2)["text"])   # somebody else's button
        with patch.object(smart,"announce_order") as announce:
            self.assertIn("Buyurtma yuborildi",self.press(ok)["text"])
            self.assertIn("eskirgan",self.press(ok)["text"])   # pressed twice
            self.assertEqual(announce.call_count,1)
        order,=db.list_orders(phone="123",role="client")
        self.assertEqual((order["from"],order["to"],order["people_count"],order["desired_price"],order["ride_time"][-5:]),("Ingichka","Samarqand",2,"60000","09:00"))
        self.assertIn("Posilka",self.say("posilka bor")["text"])
        self.assertEqual(self.bot({"message":{"chat":{"type":"private"},"from":{"id":1},"text":"x"}}).status_code,200)

    def test_bot_switch_is_for_admins(self):
        self.assertEqual(self.client.post("/api/admin/bot",json={"enabled":True},headers=auth_headers(1)).status_code,403)
        calls=[]
        def telegram(method,data=None):
            calls.append((method,data));return {"getMe":{"username":"x"},"getWebhookInfo":{"url":"https://other.example"}}.get(method,True)
        with patch.object(bot,"telegram",telegram):
            self.assertTrue(self.client.get("/api/admin/bot",headers=auth_headers(10)).json["other"])
            self.client.post("/api/admin/bot",json={"enabled":False},headers=auth_headers(10))
            self.assertNotIn("deleteWebhook",[c[0] for c in calls])   # another program's webhook stays
            self.client.post("/api/admin/bot",json={"enabled":True},headers=auth_headers(10))
        self.assertTrue(dict(calls)["setWebhook"]["url"].endswith("/api/bot/webhook"))

    def test_donations_count_only_after_an_admin_confirms(self):
        def admin(data=None,url="donate",uid=10):
            return self.client.open("/api/admin/"+url,method="GET" if data is None else "POST",json=data,headers=auth_headers(uid))
        def give(uid=1,**data):return self.client.post("/api/donate",json={"amount":20000,**data},headers=auth_headers(uid))
        def see(uid=1):return self.client.get("/api/donate",headers=auth_headers(uid)).json
        self.assertEqual((give().status_code,see()["card"]),(400,None))   # no card yet
        card={"card":"8600 0000 0000 0000","holder":"ALI VALIYEV","goal":100000}
        self.assertEqual(admin(card,uid=1).status_code,403)
        for bad in ({"card":"8600"},{"holder":""},{"goal":-1},{"goal":"x"}):
            with self.subTest(bad=bad):self.assertEqual(admin({**card,**bad}).status_code,400)
        self.assertEqual(admin(card).status_code,200)
        self.assertEqual(see()["card"],{"card":"8600000000000000","holder":"ALI VALIYEV","goal":100000})
        for bad in (999,"20000",None,True,1.5,10**9+1):
            with self.subTest(amount=bad):self.assertEqual(give(amount=bad).status_code,400)
        with patch.object(smart,"deliver") as deliver:self.assertEqual(give(message="Omad",phone="456").status_code,200)
        self.assertEqual(deliver.call_args.args[0],["10"])
        self.assertEqual([give(amount=5000).status_code,give(hidden=True).status_code,give().status_code],[200,200,409])
        claims=admin().json["claims"]
        self.assertEqual({(c["phone"],c["amount"],c["message"]) for c in claims},{("123",20000,"Omad"),("123",5000,""),("123",20000,"")})
        self.assertEqual((see()["month"],see()["top"],db.monetization_overview()["donations_total"]),(0,[],0))
        first=next(c["id"] for c in claims if c["message"]);small=next(c["id"] for c in claims if c["amount"]==5000)
        hidden=next(c["id"] for c in claims if c["id"] not in (first,small))
        self.assertEqual(admin({"confirmed":True},"donate/"+first,uid=1).status_code,403)
        self.assertEqual([admin({"confirmed":ok},"donate/"+i).status_code for i,ok in ((first,True),(first,True),(first,False),(small,False),(hidden,True),("no",True),(hidden,"x"))],
                         [200,409,409,200,200,409,400])
        seen=see(2)
        self.assertEqual((seen["month"],[(d["total"],d["me"]) for d in seen["top"]],seen["mine"],db.monetization_overview()["donations_total"]),(40000,[(20000,False)],[],40000.0))
        self.assertNotIn("phone",json.dumps(seen["top"]))   # other people's numbers stay private
        self.assertEqual(sorted(m["status"] for m in see()["mine"]),["confirmed","confirmed","rejected"])
        self.assertEqual([admin({"card":""}).status_code,see()["card"],give().status_code],[200,None,400])
        import donate
        from datetime import timedelta,timezone
        for now in (1700000000,1798740000,1798743600):
            start=datetime.fromtimestamp(donate.month_start(now),timezone(timedelta(hours=5)))
            self.assertEqual((start.day,start.hour,start.minute,start.second,start.month),(1,0,0,0,datetime.fromtimestamp(now,start.tzinfo).month))

    def test_news_pictures_likes_and_banner(self):
        photo="data:image/png;base64,iVBORw0KGgo="
        def admin(method,url,data=None,uid=10):return getattr(self.client,method)("/api/admin/"+url,json=data,headers=auth_headers(uid))
        def read(uid=1):return self.client.get("/api/news",headers=auth_headers(uid)).json["news"]
        self.assertEqual(admin("post","news",{"title":"t","body":"b"},uid=1).status_code,403)
        for bad in ("https://x.uz/a.png","data:image/svg+xml;base64,AAAA","data:image/png;base64,AAA","data:image/png;base64,"+"A"*1_500_000):
            with self.subTest(bad=bad[:30]):
                self.assertEqual(admin("post","news",{"title":"t","body":"b","image":bad}).status_code,400)
                self.assertEqual(admin("post","banner",{"image":bad}).status_code,400)
        news_id=admin("post","news",{"title":"Yangi yo‘l","body":"matn","image":photo}).json["id"]
        item,=read()
        self.assertEqual((item["title"],item["likes"],item["liked"]),("Yangi yo‘l",0,False))
        picture=self.client.get("/api/media/"+item["image"])   # an <img> sends no signature
        self.assertEqual((picture.status_code,picture.mimetype,picture.data[:4]),(200,"image/png",b"\x89PNG"))
        self.assertIn("immutable",picture.headers["Cache-Control"]);self.assertEqual(self.client.get("/api/media/x").headers["Cache-Control"],"no-store")
        def like(uid,liked,target=news_id):return self.client.post(f"/api/news/{target}/like",json={"liked":liked},headers=auth_headers(uid))
        self.assertEqual([like(1,True).json["likes"],like(1,True).json["likes"],like(2,True).json["likes"],like(1,False).json["likes"]],[1,1,2,1])
        self.assertEqual([read(1)[0]["liked"],read(2)[0]["liked"]],[False,True])
        self.assertEqual([like(1,"x").status_code,like(1,True,"no").status_code],[400,404])
        self.assertEqual([admin("delete","news/"+news_id).status_code,admin("delete","news/"+news_id).status_code,read()],[200,404,[]])
        self.assertEqual(self.client.get("/api/media/"+item["image"]).status_code,404)
        def banner():return self.client.get("/api/banner",headers=auth_headers(1)).json["image"]
        self.assertEqual(banner(),"")
        first=admin("post","banner",{"image":photo}).json["image"];second=admin("post","banner",{"image":photo}).json["image"]
        self.assertEqual((banner(),self.client.get("/api/media/"+first).status_code,self.client.get("/api/media/"+second).status_code),(second,404,200))
        self.assertEqual((admin("post","banner",{"image":""}).status_code,banner()),(200,""))

    def test_parcels(self):
        good={"from":"Ingichka","to":"Samarqand","ride_time":"2030-01-01T10:00","size":"small","item":"Hujjat","recipient_name":"Vali",
              "recipient_phone":"+998901112233","consent":True,"price":"20000","photo":"data:image/jpeg;base64,AAAA","note":"maxfiy"}
        def send(**change):return self.client.post("/api/parcels",json={**good,**change},headers=auth_headers(1))
        for bad in ({"size":"x"},{"item":""},{"recipient_phone":"1"},{"consent":False},{"price":"-1"},{"photo":"https://x.uz/a.jpg"},{"to":"ingichka"},{"ride_time":"x"}):
            with self.subTest(bad=bad):self.assertEqual(send(**bad).status_code,400)
        smart.set_notify("2",True,True)
        with patch.object(smart,"deliver") as deliver:order=send().json["order"]["id"]
        self.assertEqual((deliver.call_args.args[0],deliver.call_args.args[2]),(["2"],"parcels"))
        self.assertIn("Yangi posilka",deliver.call_args.args[1]);self.assertNotIn("Vali",deliver.call_args.args[1])
        r=self.client.get("/api/parcels",headers=auth_headers(2));item,=r.json["parcels"]
        self.assertEqual((item["parcel"]["item"],item["parcel"]["photo"],item["client_phone"]),("Hujjat",good["photo"],""))
        for private in ("Vali","998901112233","maxfiy"):self.assertNotIn(private,r.get_data(as_text=True))
        other=self.client.get("/api/parcels",headers=auth_headers(3))   # everybody may take an open parcel, without the recipient
        self.assertEqual([o["id"] for o in other.json["parcels"]],[order]);self.assertNotIn("Vali",other.get_data(as_text=True))
        own=self.client.post("/api/parcels",json=good,headers=auth_headers(2)).json["order"]["id"]   # a driver sends one too
        rows=self.client.get("/api/parcels",headers=auth_headers(2)).json["parcels"]
        self.assertEqual({o["id"]:o["client_phone"] for o in rows},{own:"456",order:""})
        self.assertIsNone(smart.ride_data(order,"456"))
        with patch.object(smart,"deliver") as deliver:
            self.assertEqual(self.post(f"/api/orders/{order}/respond",{"driver_phone":"456","action":"accept","offer_price":"25000"}).status_code,200)
        self.assertIn("Posilka bo‘limida",deliver.call_args.args[1])
        self.assertNotIn(order,[o["id"] for o in self.client.get("/api/parcels",headers=auth_headers(3)).json["parcels"]])   # taken
        self.post(f"/api/orders/{order}/offer",{"client_phone":"123","accept":True})
        self.assertIn("Vali, +998901112233",smart.ride_data(order,"456")["details"])
        def seen(uid):return {o["id"]:o for o in self.client.get("/api/parcels",headers=auth_headers(uid)).json["parcels"]}
        self.assertEqual([seen(1)[order]["recipient"],seen(2)[order]["recipient"]],["Vali, +998901112233"]*2)
        # A parcel is handed over without a code.
        self.assertEqual([("pin" in smart.ride_data(order,"123")),smart.ride_data(order,"456")["pin_required"]],[False,False])
        for state in ("on_the_way","done"):
            self.assertEqual(self.post(f"/api/orders/{order}/status",{"actor_phone":"456","status":state}).status_code,200)
        titles=[n["title"] for n in self.client.get("/api/notifications?user_phone=123",headers=auth_headers(1)).json["notifications"]]
        self.assertTrue({"Posilka yo‘lda","Posilka topshirildi"}<=set(titles))
        # The name and the time are optional; requests whose time has passed leave other people's lists.
        anytime,late,soon=(send(**kw).json["order"]["id"] for kw in ({"recipient_name":"","ride_time":""},
            {"ride_time":db.local_time(db.now_ts()-4*3600)},{"ride_time":db.local_time(db.now_ts()-3600)}))
        self.assertEqual({anytime,late,soon}&seen(2).keys(),{anytime,soon});self.assertIn(late,seen(1))
        self.assertNotIn("recipient",seen(2)[anytime]);self.assertEqual(seen(1)[anytime]["recipient"],"+998901112233")
        with db.get_conn() as conn:conn.execute("UPDATE ride_orders SET created_at=created_at-? WHERE id=?",(4*86400,anytime))
        self.assertNotIn(anytime,seen(2))
        self.assertEqual(self.client.post(f"/api/orders/{soon}/cancel",json={"actor_phone":"123"},headers=auth_headers(1)).status_code,200)   # no reason needed
        self.assertNotIn(soon,seen(2))
        self.assertEqual(self.client.delete("/api/notifications",headers=auth_headers(1)).status_code,200)
        notes=lambda uid,phone:self.client.get("/api/notifications?user_phone="+phone,headers=auth_headers(uid)).json["notifications"]
        self.assertEqual((notes(1,"123"),bool(notes(2,"456"))),([],True))   # only one's own

    def test_profile_extras(self):
        save=lambda uid,**kw:self.client.post("/api/account/profile",json={"name":"Ali",**kw},headers=auth_headers(uid)).status_code
        photos=lambda uid,p:self.client.post("/api/account/car-photos",json={"photos":p},headers=auth_headers(uid)).status_code
        seen=lambda phone:self.client.get("/api/profiles/"+phone,headers=auth_headers(1)).json["profile"]
        self.assertIs(seen("456")["saved"],False)
        self.assertEqual(save(2,role="driver",cover="rose",features=["mail","ac","hack"]),200)
        pic="data:image/jpeg;base64,AAAA"
        self.assertEqual(photos(2,[pic,pic]),200)
        p=seen("456");self.assertEqual((p["saved"],p["cover"],p["features"],p["car_photos"]),(True,"rose",["ac","mail"],[pic,pic]))
        save(2,role="driver",cover="<x>")   # nothing usable sent: what was stored stays
        self.assertEqual((seen("456")["cover"],seen("456")["features"]),("rose",["ac","mail"]))
        for bad in ("x",[pic]*5,["https://x.uz/a.jpg"],[1],None):self.assertEqual(photos(2,bad),400,bad)
        save(2,role="client")   # a passenger shows no car
        self.assertEqual((seen("456")["features"],seen("456")["car_photos"]),([],[]))
        save(2,role="driver");self.assertEqual(photos(2,[]),200);self.assertEqual(seen("456")["car_photos"],[])
        self.assertEqual(self.client.post("/api/account/car-photos",json={"photos":[]}).status_code,401)

    def test_one_like_per_person(self):
        db.insert_ad({"id":"liked","role":"driver","name":"T","phone":"456","from":"A","to":"B","type":"now","price":"1000","seats":0,"mail":True,"created_at":db.now_ts()})
        like=lambda uid:self.client.post("/api/ads/liked/like",json={},headers=auth_headers(uid)).json
        self.assertEqual([(r["added"],r["points"]) for r in (like(1),like(1),like(2),like(3))],[(True,1),(False,1),(False,1),(True,2)])
        self.assertIs(self.client.get("/api/ads",headers=auth_headers(1)).json[0]["mail"],True)

    def test_timetable(self):
        good={"from":"Ingichka","to":"Samarqand","depart":"07:30","days":[5,1,1],"price":25000,"seats":4}
        def add(uid=2,**change):return self.client.post("/api/schedules",json={**good,**change},headers=auth_headers(uid)).status_code
        for bad in ({"depart":"25:00"},{"days":[]},{"days":[8]},{"price":0},{"seats":9},{"from":""}):
            with self.subTest(bad=bad):self.assertEqual(add(**bad),400)
        self.assertEqual([add(depart="09:00"),add()],[200,200])
        rows=self.client.get("/api/schedules",headers=auth_headers(1)).json["schedules"]
        self.assertEqual([(r["depart"],r["days"]) for r in rows],[("07:30",[1,5]),("09:00",[1,5])])
        url="/api/schedules/"+rows[0]["id"]
        self.assertEqual(self.client.delete(url,headers=auth_headers(1)).status_code,404)   # not the owner
        self.assertEqual(self.client.delete(url,headers=auth_headers(2)).status_code,200)
        for _ in range(9):add()
        self.assertEqual(add(),409)
        with db.get_conn() as conn:conn.execute("UPDATE account_bindings SET driver_allowed=0 WHERE phone='456'")
        self.assertEqual(add(),403)
        self.assertEqual(self.client.get("/api/schedules",headers=auth_headers(1)).json["schedules"],[])
