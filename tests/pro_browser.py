"""Run with Flask + Playwright installed and Chromium available.
All API requests use the actual Flask test client and an isolated SQLite file.
No production requests, Telegram or map integrations are made.
"""
import os
import sys
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
import db
import json
from test_auth_helpers import empty_database, signed_contact, signed_data
os.environ["TELEGRAM_BOT_TOKEN"]="test-token"

with tempfile.TemporaryDirectory() as folder:
    db.DB_PATH = str(Path(folder) / "test.db")
    empty_database()
    from app import app
    client = app.test_client()
    with db.get_conn() as conn:
        for uid,phone in [(1,"123"),(2,"456")]:
            conn.execute("INSERT INTO account_bindings VALUES(?,?,?,?,?)",(str(uid),phone,phone,1,db.now_ts()))
    import topics
    T=topics.save({"kind":"route","name":"Ingichka – Samarqand","emoji":"🚗","color":"green","from":"Ingichka","to":"Samarqand"})
    errors = []
    def route(r):
        from urllib.parse import urlsplit
        u = urlsplit(r.request.url)
        if u.hostname == "test.local":
            path = ROOT / "frontend" / (u.path.lstrip("/") or "index.html")
            return r.fulfill(path=str(path))
        if u.path.startswith("/api/"):
            assert u.hostname == "taxi-mini-app.onrender.com", u.hostname
            response = client.open(u.path + ("?"+u.query if u.query else ""), method=r.request.method,
                                   data=r.request.post_data, content_type="application/json",headers={"X-Telegram-Init-Data":r.request.headers.get("x-telegram-init-data","")})
            return r.fulfill(status=response.status_code, body=response.get_data(),
                             headers={"content-type":response.content_type,"access-control-allow-origin":"*"})
        if os.environ.get("SHOTS") and "fluent-emoji" in u.path: return r.continue_()   # the 3D emoji, for looking at
        return r.abort()

    with sync_playwright() as pw:
        args = {"args":["--no-sandbox"]}
        if os.environ.get("CHROMIUM_PATH"):
            args["executable_path"] = os.environ["CHROMIUM_PATH"]
        browser = pw.chromium.launch(**args)
        def page(role, phone):
            p = browser.new_page(viewport={"width":375,"height":812}, service_workers="block",geolocation={"latitude":39.7,"longitude":66.8},permissions=["geolocation"])
            p.on("pageerror", lambda e: errors.append(str(e)))
            p.route("**/*",route)
            uid=1 if phone=="123" else 2
            init=signed_data(uid)
            p.add_init_script("window.WebSocket=class{static OPEN=1;readyState=3;send(){}close(){}}")   # nobody is online
            p.add_init_script(f"window.Telegram={{WebApp:{{initData:{json.dumps(init)},initDataUnsafe:{{user:{{id:{uid}}}}},ready:()=>{{}},expand:()=>{{}},openLink:(u,o)=>{{window.opened=u}},requestWriteAccess:cb=>{{window.writeAsked=(window.writeAsked||0)+1;cb(true)}}}}}};localStorage.role='{role}';localStorage.profile=JSON.stringify({{name:'Test {role}',role:'{role}',phone:'{phone}',telegram_id:'{uid}'}});localStorage.sfx='0';localStorage.introSeen='1'")
            p.goto("https://test.local/")
            p.wait_for_timeout(1000)
            return p
        token=os.environ.pop("TELEGRAM_BOT_TOKEN")
        try:
            unconfigured=page("client","123")
            assert "bot tokeni sozlanmagan" in unconfigured.inner_text("#authMessage")
            assert unconfigured.evaluate("TG_AUTH === null")
        finally:
            os.environ["TELEGRAM_BOT_TOKEN"]=token
        unconfigured.click("#screen-auth button[onclick='startAuthenticatedApp()']")
        unconfigured.wait_for_selector("#navCreate",state="visible",timeout=5000)
        unconfigured.close()
        def shot(p,name):
            if os.environ.get("SHOTS"): p.wait_for_timeout(700); p.screenshot(path=os.path.join(os.environ["SHOTS"],name+("_pg" if os.environ.get("TEST_DATABASE_URL") else "")+".png"))
        driver=page("driver","456")
        passenger=page("client","123")
        assert driver.locator("#tabClients.active").count()==1 and passenger.locator("#tabDrivers.active").count()==1
        assert passenger.locator("#driverHome").is_hidden()
        # Telegram is asked for permission once, and the server knows who works as a driver.
        with db.get_conn() as conn:
            assert {tuple(r) for r in conn.execute("SELECT * FROM telegram_notify")}=={("1",0,1),("2",1,1)}
        assert driver.evaluate("syncTelegramNotify().then(()=>writeAsked)")==1
        driver.click("#navCreate")
        # Nothing but the topics is shown until one is chosen; it fills in the route.
        assert driver.locator("#sendAd").is_hidden() and driver.locator("#ad-price").is_hidden()
        shot(driver,"ad_topics")
        driver.locator("#adTopics .topic",has_text="Ingichka").click()
        assert driver.input_value("#ad-from")=="Ingichka" and driver.input_value("#ad-to")=="Samarqand" and not driver.locator("#ad-to").is_editable()
        driver.fill("#ad-price","25000")
        assert driver.input_value("#ad-phone")=="456"
        driver.fill("#ad-phone","12345")
        driver.check("#seatLayoutEnabled")
        driver.click("#adSeatMap .front")
        driver.click("#adSeatMap .rear_left")
        assert driver.locator("#adSeats button[aria-pressed=true]").inner_text()=="2" and driver.locator("#adSeats button:disabled").count()==4
        driver.click("#sendAd")   # the phone number is too short
        assert driver.locator("#createAdSheet.open").count()==1 and not db.list_ads()
        driver.fill("#ad-phone","+998 90 777 66 55")
        shot(driver,"ad_form")
        driver.click("#sendAd")
        driver.wait_for_timeout(500)
        ad=db.list_ads()[0]
        assert ad["topic_id"]==T and ad["contact_phone"]=="+998907776655"
        # The driver lands in the topic with the new ad, and the number waits for the next one.
        driver.locator("#screen-topic.active #cards .card .action.edit").wait_for()
        driver.click("#navCreate")
        assert driver.input_value("#ad-phone")=="+998 90 777 66 55" and driver.locator("#adTopics .chosen",has_text="Ingichka").count()==1
        driver.keyboard.press("Escape")
        driver.locator("#cards .action.edit").click()
        assert driver.text_content("#adSheetTitle")=="E’lonni tahrirlash" and driver.locator("#adSeatMap .seat-cell[aria-pressed=true]").count()==2
        driver.fill("#ad-comment","Yukxona bo‘sh")
        shot(driver,"ad_edit")
        driver.click("#sendAd")
        driver.locator("#cards .card-note",has_text="Yukxona").wait_for()
        assert db.get_ad(ad["id"])["seat_layout"]==["front","rear_left"] and len(db.list_ads())==1
        shot(driver,"topic_own")
        driver.click("#navHome")
        assert ad["seat_layout"]==["front","rear_left"]
        passenger.evaluate("loadAds()")
        passenger.locator(f"#topicList .topic.live[data-id='{T}']").wait_for()
        assert passenger.locator("#topicList .topic").count()==3 and passenger.locator("#cards .card").count()==0
        shot(passenger,"home_topics")
        passenger.evaluate("openTopic('first-1')")
        assert "Hozircha e’lon yo‘q" in passenger.inner_text("#cards")
        passenger.click("#screen-topic [aria-label=Orqaga]")
        passenger.click(f"#topicList .topic[data-id='{T}']")
        assert passenger.locator("#cards .action.edit").count()==0 and passenger.locator("#topicEdit").is_hidden()
        passenger.click("#cards .card-name")
        passenger.click("#detailBody .primary")
        passenger.click("#bookingSeatMap .front")
        passenger.click("#bookingSheet .time-options button")
        passenger.click("#sendBooking")
        passenger.wait_for_timeout(500)
        assert db.get_ad(ad["id"])["seat_layout"]==["rear_left"]
        assert "Bugun, " in passenger.inner_text("#bookingsList") or "Ertaga, " in passenger.inner_text("#bookingsList")
        assert db.list_bookings()[0]["seat_ids"]==["front"]
        passenger.evaluate("openSheet('placesSheet')")
        passenger.fill("#savedHome","Ingichka")
        passenger.fill("#savedWork","Samarqand")
        passenger.click("#placesSheet button[onclick='savePlaces()']")
        passenger.click("#placesSheet button[onclick='usePlaces(false)']")
        passenger.click("#createOrderSheet .time-options button")
        passenger.fill("#ord-price","24000")
        passenger.select_option("#serviceKind","family")
        passenger.fill("#serviceDetails","Test recipient")
        passenger.check("#recipientConsent")
        passenger.click("#sendOrder")
        passenger.wait_for_timeout(400)
        order=db.list_orders(phone="123",role="client")[0]
        assert order["desired_price"]=="24000"
        driver.evaluate("showActivity('ordersList',true)")
        # The driver's home shows the new order above the ads.
        driver.locator("#homeOrders .home-row",has_text="Ingichka → Samarqand").wait_for()
        driver.evaluate("scrollTo(0,0)")
        shot(driver,"home_driver")
        driver.fill("#offer-"+order["id"],"25000")
        driver.click("#ordersList button[onclick*='respondOrder'][onclick*='accept']")
        driver.wait_for_timeout(300)
        assert db.get_order(order["id"])["status"]=="offered"
        passenger.evaluate("loadOrders()")
        passenger.click("#ordersList button[onclick*='decideOffer'][onclick*='true']")
        passenger.wait_for_timeout(300)
        assert db.get_order(order["id"])["status"]=="accepted"
        driver.evaluate("loadOrders()")
        passenger.evaluate("loadOrders()")
        assert passenger.locator("#ordersList .steps .now").inner_text()=="Tasdiq" and passenger.locator("#ordersList .steps .past").count()==2
        passenger.evaluate("document.querySelector('.steps').scrollIntoView({block:'center'})")
        shot(passenger,"steps")
        passenger.click("#ordersList .smart-hub")
        passenger.locator(".ride-pin").wait_for()
        pin=passenger.inner_text(".ride-pin")
        driver.click("#ordersList .smart-hub")
        driver.locator("#startPin").wait_for()
        driver.fill("#startPin",pin)
        driver.click("#smartPin button")
        driver.wait_for_timeout(400)
        assert db.get_order(order["id"])["status"]=="on_the_way"
        driver.click("#gpsToggle")
        driver.wait_for_timeout(1300)
        import smart
        assert smart.ride_data(order["id"],"123")["location"] is not None
        passenger.evaluate("refreshSmartRide(false)")
        assert "GPS" in passenger.inner_text("#gpsMessage")
        passenger.fill("#sosMessage","Test safety message")
        passenger.click("#smartSOS button")
        passenger.wait_for_timeout(200)
        driver.keyboard.press("Escape")
        driver.wait_for_timeout(300)
        assert smart.ride_data(order["id"],"123")["location"] is None
        passenger.keyboard.press("Escape")
        driver.click("#ordersList button[onclick*='done']")
        driver.wait_for_timeout(300)
        assert db.get_order(order["id"])["status"]=="done"
        # After the ride the passenger gives stars and everyone sees the driver's new average.
        passenger.evaluate("loadOrders()")
        passenger.locator(".ride-stars").wait_for()
        if os.environ.get("SHOT"): passenger.locator(".ride-stars").scroll_into_view_if_needed(); passenger.screenshot(path=os.environ["SHOT"])
        passenger.click(".ride-stars button[aria-label='4 yulduz']")
        passenger.locator(".ride-stars button.on").nth(3).wait_for()
        assert passenger.locator(".ride-stars button.on").count()==4
        assert db.get_user_stats("456")["rating"]==4
        passenger.click(".ride-stars [data-tag=clean]")
        passenger.locator(".ride-stars [data-tag=clean][aria-pressed=true]:enabled").wait_for()
        if os.environ.get("SHOT"): passenger.locator(".ride-stars").scroll_into_view_if_needed(); passenger.screenshot(path=os.environ["SHOT"])
        assert db.get_user_stats("456")["tags"]=={"clean":1}
        passenger.evaluate(f"openTopic('{T}');loadAds()")
        passenger.locator("#cards .badge",has_text="4.0 (1)").wait_for()
        passenger.wait_for_timeout(300)
        passenger.click("#cards .card-name")
        assert "Toza mashina · 1" in passenger.text_content("#detailBody")
        passenger.keyboard.press("Escape")
        # The passenger writes while the driver is not in the app; the driver finds the message later.
        shot(passenger,"topic")
        # Rare actions live behind the three dots.
        passenger.click("#cards .action.more")
        assert passenger.locator("#cardMenu button").count()==6
        shot(passenger,"card_menu")
        passenger.locator("#cardMenu button",has_text="xaritada").click()
        assert "origin=Ingichka" in passenger.evaluate("opened")
        assert passenger.locator(".sheet-wrap.open").count()==0
        passenger.click("#navHome")
        passenger.locator("#homeTiles .quick",has_text="Yana").click()
        shot(passenger,"more")
        passenger.locator("#moreTiles .quick",has_text="Narx radari").click()
        passenger.locator("#radarSheet.open").wait_for()
        passenger.keyboard.press("Escape")
        # Places are picked with one tap each; recent ones come first.
        passenger.click(".where")
        passenger.fill("#matchFrom","")
        passenger.fill("#matchTo","")
        passenger.focus("#matchFrom")
        shot(passenger,"where")
        passenger.locator("#matchSheet .place-row .chip",has_text="Ingichka").click()
        passenger.locator("#matchSheet .place-row .chip",has_text="Samarqand").click()
        assert passenger.input_value("#matchFrom")=="Ingichka" and passenger.input_value("#matchTo")=="Samarqand"
        passenger.click("#matchSheet button[onclick='orderFromMatch()']")
        assert passenger.input_value("#ord-to")=="Samarqand"
        passenger.keyboard.press("Escape")
        # Ads without coordinates are placed by town, also when the name has a typo.
        assert passenger.evaluate("adPosition({from:'Samarkand'})[1]")==66.976 and passenger.evaluate("adPosition({from:'Noma’lum joy'})") is None
        assert passenger.evaluate("adPosition({from:'Ingichka',lat:39.7,lng:66})")==[39.7,66]
        passenger.click("#navMap")   # the map library can't be reached here
        passenger.locator("#mapCards",has_text="Xarita yuklanmadi").wait_for()
        assert passenger.locator("#mapCards button",has_text="Qayta urinish").count()==1
        passenger.click("#navHome")
        assert passenger.evaluate("friendlyTime('2020-03-05T09:18')")=="5-mart 2020, 09:18"
        passenger.click(f"#topicList .topic[data-id='{T}']")
        passenger.click("#cards .action.msg")
        passenger.locator("#chatRoom .empty").wait_for()
        passenger.fill("#chatInput","Salom, <b>joy</b> bormi?")
        passenger.press("#chatInput","Enter")
        passenger.locator(".bubble.mine[data-state=sent]").wait_for()
        offline=lambda r:r.abort()
        passenger.route("**/api/chat/messages",offline)
        passenger.fill("#chatInput","Ikkinchi")
        passenger.click(".send-btn")
        passenger.locator(".bubble[data-state=failed]").wait_for()
        passenger.unroute("**/api/chat/messages",offline)
        passenger.click(".bubble[data-state=failed]")   # one tap sends it again
        passenger.wait_for_function("document.querySelectorAll('.bubble[data-state=sent]').length===2")
        driver.evaluate("refreshThreads()")
        driver.locator("#chatsBtn.has-unread[data-unread='2']").wait_for()
        driver.click("#chatsBtn")
        driver.locator(".thread .count",has_text="2").wait_for()
        shot(driver,"chats")
        driver.click(".thread")
        driver.locator(".bubble").nth(1).wait_for()
        assert "Salom, <b>joy</b> bormi?" in driver.inner_text("#chatRoom")
        driver.fill("#chatInput","Bor, ikkita joy")
        driver.click(".send-btn")
        driver.locator(".bubble.mine[data-state=sent]").wait_for()
        passenger.evaluate("syncChat()")
        passenger.locator(".bubble:not(.mine)",has_text="Bor, ikkita joy").wait_for()
        assert passenger.locator(".bubble[data-state=read]").count()==2 and passenger.locator(".bubble").count()==3
        passenger.evaluate("handleWs({type:'typing',from:'456'})")
        shot(passenger,"chat")
        # The chat header opens the driver's public profile.
        driver.evaluate("setProfile({...getProfile(),name:'Ali Valiyev',carBrand:'Cobalt',carNumber:'01 A 777 AA',bio:'10 yillik haydovchiman',photo:(()=>{const c=document.createElement('canvas');c.width=720;c.height=540;c.getContext('2d').fillRect(0,0,720,540);return c.toDataURL('image/png')})()})")
        driver.wait_for_timeout(400)
        passenger.click(".chat-who")
        passenger.locator("#publicProfileBody .face.xl").wait_for()
        about=passenger.inner_text("#publicProfileBody")
        assert all(x in about for x in ("Ali Valiyev","01 A 777 AA","10 yillik haydovchiman","Toza mashina","1 baho")),about
        import social
        assert social.people(["456"])["456"]["photo"].startswith("data:image/jpeg;base64,")   # a small copy
        shot(passenger,"profile")
        for width in (320,390):
            passenger.set_viewport_size({"width":width,"height":750})
            assert passenger.evaluate("document.documentElement.scrollWidth")==width
            assert passenger.evaluate("()=>{const e=document.querySelector('.open .sheet-body');return e.scrollWidth<=e.clientWidth+1}")
            assert passenger.evaluate("()=>{const e=document.querySelector('.topbar');return e.scrollWidth<=e.clientWidth}"),width
        passenger.set_viewport_size({"width":375,"height":812})
        passenger.wait_for_timeout(600)
        grip=passenger.locator("#publicProfileSheet .sheet-grip").bounding_box()
        passenger.mouse.move(187,grip["y"]+2);passenger.mouse.down()
        passenger.mouse.move(187,grip["y"]+90,steps=4);passenger.mouse.move(187,grip["y"]+220,steps=4);passenger.mouse.up()
        assert passenger.locator("#publicProfileSheet.open").count()==0   # pulled down
        passenger.click(".chat-head .icon-btn")
        passenger.locator("#screen-topic.active").wait_for()   # back where the chat was opened
        passenger.click("#cards .card-avatar")
        passenger.locator("#publicProfileSheet.open .face.xl").wait_for()
        passenger.keyboard.press("Escape")
        passenger.click("#themeBtn")
        passenger.wait_for_timeout(700)
        shot(passenger,"topic_light")
        passenger.click("#navHome")
        shot(passenger,"home_light")
        passenger.click("#themeBtn")
        # The button under a Telegram message about a chat leads straight to the conversations.
        passenger.goto("https://test.local/?open=chats")
        passenger.locator("#screen-chats.active .thread").wait_for()
        passenger.click("#navHome")
        passenger.click(f"#topicList .topic[data-id='{T}']")
        passenger.locator("#cards .card-name").wait_for()
        driver.click(".chat-head .icon-btn")
        driver.locator("#screen-chats.active").wait_for()
        # Telegram can't open tel: links, so the call starts from a page in the phone's browser.
        passenger.click("#cards .action.call")
        passenger.locator("#callNumber:visible",has_text="+998907776655").wait_for()
        shot(passenger,"call")
        passenger.click("#callStart")
        assert passenger.evaluate("opened")=="https://test.local/call.html#+998907776655"
        passenger.keyboard.press("Escape")
        passenger.click("#navHome")
        page_call=browser.new_page(service_workers="block");page_call.route("**/*",route);page_call.set_default_timeout(10000)
        page_call.add_init_script("window.dest=[];navigation.addEventListener('navigate',e=>{if(e.destination.url.startsWith('tel:')){dest.push(e.destination.url);e.preventDefault()}})")   # no real call
        page_call.goto("https://test.local/call.html#+998901112233")
        page_call.wait_for_function("dest[0]==='tel:+998901112233'")   # starts by itself
        page_call.click("#call")
        assert page_call.evaluate("dest.length")==2
        page_call.goto("about:blank");page_call.goto("https://test.local/call.html#javascript:alert(1)")
        assert page_call.locator("#call").count()==0
        page_call.close()
        assert passenger.evaluate("getComputedStyle(qs('cards')).touchAction")=="manipulation"
        # Timetable: the driver adds a regular trip and the passenger finds it.
        driver.evaluate("openSchedule()")
        driver.click("#addSchedule")
        for field,value in (("from","Ingichka"),("to","Samarqand"),("time","07:30"),("price","25 000")): driver.fill("#sch-"+field,value)
        shot(driver,"schedule_form")
        driver.click("#saveSchedule")
        driver.locator("#scheduleList .table-row [aria-label='Qatnovni o‘chirish']").wait_for()
        passenger.locator("#homeTiles .quick",has_text="Jadval").click()
        passenger.locator("#scheduleList .table-row",has_text="07:30").wait_for()
        passenger.click("#scheduleDays button:nth-child(2)")
        passenger.fill("#scheduleSearch","samarq")
        assert "Ali Valiyev" in passenger.inner_text("#scheduleList") and "25 000" in passenger.inner_text("#scheduleList")
        assert passenger.locator("#addSchedule").is_hidden()
        shot(passenger,"schedule")
        passenger.fill("#scheduleSearch","Buxoro")
        assert passenger.locator("#scheduleList .table-row").count()==0
        # Parcel with a photo: the driver sees the photo but not the recipient, and makes an offer.
        passenger.evaluate("openParcels()")
        passenger.click("#screen-parcels .btn.primary")
        passenger.click("#parSizes button:nth-child(2)")
        for field,value in (("from","Ingichka"),("to","Samarqand"),("item","Kitoblar"),("phone","+998 90 111 22 33"),("price","20 000")): passenger.fill("#par-"+field,value)
        assert passenger.locator("#par-note").is_hidden()   # the rest is optional and folded away
        shot(passenger,"parcel_short")
        passenger.click("#parMore summary")
        passenger.fill("#par-name","Vali")
        passenger.click("#parcelSheet .time-options button")
        import base64
        passenger.set_input_files("#par-photo",{"name":"a.png","mimeType":"image/png","buffer":base64.b64decode(passenger.evaluate("(()=>{const c=document.createElement('canvas');c.width=c.height=600;const x=c.getContext('2d');x.fillStyle='#b5763a';x.fillRect(0,0,600,600);x.fillStyle='#e8c08a';x.fillRect(250,0,100,600);return c.toDataURL().split(',')[1]})()"))})
        shot(passenger,"parcel_form")
        passenger.click("#sendParcel")
        passenger.locator("#parcelList .card",has_text="Kitoblar").wait_for()
        driver.evaluate("openParcels()")
        parcel=driver.locator("#parcelList .card",has_text="Kitoblar")
        parcel.locator("button.parcel-photo").wait_for()
        assert "Vali" not in parcel.inner_text() and "O‘rta" in parcel.inner_text()
        shot(driver,"parcels")
        # Someone with the passenger role on sees it too, and can offer a price or take it as it is.
        driver.evaluate("const p=getProfile();p.role='client';localStorage.profile=JSON.stringify(p);loadParcels()")
        parcel.locator("input[id^=offer]").fill("25 000")
        assert "20 000" in parcel.locator(".take-parcel").inner_text() and passenger.locator("#parcelList .take-parcel").count()==0
        parcel.locator(".take-parcel").click()
        driver.locator("#parcelList .badge",has_text="Taklif").first.wait_for()
        passenger.evaluate("loadParcels()")
        assert "20 000" in passenger.inner_text("#parcelList .card")
        driver.evaluate("const q=getProfile();q.role='driver';localStorage.profile=JSON.stringify(q)")
        passenger.click("#parcelList button[onclick*='decideOffer'][onclick*='true']")
        # Two taps and no code: taken, handed over. The recipient is on the card.
        driver.evaluate("loadParcels()")
        driver.locator("#parcelList .parcel-to",has_text="Vali+998 90 111 22 33").wait_for()
        shot(driver,"parcel_taken")
        driver.locator("#parcelList button",has_text="Posilkani oldim").click()
        driver.locator("#parcelList button",has_text="Topshirdim").click()
        driver.locator("#parcelList .badge",has_text="Topshirildi").wait_for()
        # A request the sender takes back disappears at once.
        passenger.evaluate("postJson('/api/parcels',{from:'A',to:'B',size:'small',item:'Kalit',recipient_phone:'+998901112233',consent:true}).then(loadParcels)")
        key=passenger.locator("#parcelList .card",has_text="Kalit");key.wait_for()
        assert "Istalgan vaqtda" in key.inner_text()
        passenger.once("dialog",lambda d:d.accept())
        key.locator("button",has_text="chirish").click()
        key.wait_for(state="detached")
        passenger.click("#navHome")
        passenger.locator("#topicList .topic").first.wait_for()
        assert passenger.locator("#ordersList .card",has_text="Kitoblar").count()==0
        driver.click("#navProfile")
        driver.wait_for_timeout(450)
        assert "45 000" in driver.inner_text("#driverMetrics")
        assert driver.inner_text("#pv-rating")=="4.0" and driver.inner_text("#pv-tags")=="Toza mashina · 1"
        driver.fill("#driverExpense","10000")
        driver.locator("#driverExpense").press("Tab")
        assert "35 000" in driver.inner_text("#driverNet")
        # A driver fills in the profile; a passenger sees it.
        assert driver.inner_text("#pv-trips")=="2"
        driver.evaluate("scrollTo(0,0)");shot(driver,"me")
        driver.locator("#pv-medals").scroll_into_view_if_needed();shot(driver,"me_more")
        driver.click(".me-actions button")
        driver.fill("#ep-car-number","");driver.locator("#ep-car-number").press_sequentially("01b123cc")
        assert driver.input_value("#ep-car-number")=="01 B 123 CC"
        driver.locator("#epCars button",has_text="Gentra").click()
        driver.locator("#epFeatures button",has_text="Konditsioner").click()
        driver.click("#epCovers [data-cover='rose']")
        shot(driver,"me_edit")
        picture=base64.b64decode(driver.evaluate("(()=>{const c=document.createElement('canvas');c.width=900;c.height=600;const x=c.getContext('2d');x.fillStyle='#27a';x.fillRect(0,0,450,600);x.fillStyle='#c33';x.fillRect(450,0,450,600);return c.toDataURL().split(',')[1]})()"))
        driver.set_input_files("#ep-photo-file",{"name":"me.png","mimeType":"image/png","buffer":picture})
        driver.locator("#epCrop").wait_for()
        middle=lambda:driver.evaluate("[...qs('epCanvas').getContext('2d').getImageData(100,320,1,1).data].slice(0,3)")
        assert all(abs(a-b)<6 for a,b in zip(middle(),(34,119,170))),middle()
        box=driver.locator("#epCanvas").bounding_box()
        driver.mouse.move(box["x"]+250,box["y"]+150);driver.mouse.down();driver.mouse.move(box["x"]+20,box["y"]+150,steps=4);driver.mouse.up()
        shot(driver,"me_crop")
        driver.locator("#epZoom").fill("2")
        assert driver.evaluate("crop.zoom")==2
        driver.locator("#epCrop button",has_text="Tayyor").click()
        assert driver.evaluate("edit.photo").startswith("data:image/jpeg")
        driver.locator(".save-bar button").click()
        driver.locator("#pv-features",has_text="Konditsioner").wait_for()
        assert "01 B 123 CC" in driver.inner_text("#pv-car") and driver.get_attribute("#pv-cover","data-cover")=="rose"
        seen=lambda:social.public_profile("456")
        driver.wait_for_timeout(300)
        assert (seen()["car_brand"],seen()["cover"],seen()["features"],seen()["car_photos"])==("Gentra","rose",["ac"],[])
        # Car pictures stay on the phone until the driver shows them; each can be removed.
        driver.set_input_files("#carPhotoFiles",[{"name":f"{n}.png","mimeType":"image/png","buffer":picture} for n in "ab"])
        driver.locator("#carGallery .car-photo").nth(1).wait_for()
        driver.wait_for_timeout(300)
        assert seen()["car_photos"]==[]
        driver.locator("#carPanel .switch").click()
        driver.locator(".toast",has_text="ko‘radi").wait_for()
        assert len(seen()["car_photos"])==2
        driver.locator("#carPanel").scroll_into_view_if_needed();shot(driver,"me_car")
        passenger.evaluate("openProfile('456')")
        passenger.locator("#publicProfileBody .car-strip button").first.wait_for()
        assert "Konditsioner" in passenger.inner_text("#publicProfileBody")
        shot(passenger,"profile_new")
        passenger.keyboard.press("Escape")
        driver.once("dialog",lambda d:d.accept())
        driver.locator("#carGallery .car-photo button").first.click()
        driver.wait_for_timeout(500)
        assert len(seen()["car_photos"])==1
        # The role is changed on the spot, without leaving the profile.
        driver.click("#roleSwitch [data-role='client']")
        driver.locator("#carPanel").wait_for(state="hidden")
        assert driver.evaluate("document.body.dataset.screen")=="screen-profile-view" and driver.evaluate("getProfile().role")=="client"
        driver.click("#roleSwitch [data-role='driver']")
        driver.locator("#carPanel").wait_for()
        # Settings: theme, less motion.
        driver.click("#pv-cover .icon-btn")
        shot(driver,"settings")
        driver.click("#themeSwitch [data-theme='light']")
        driver.wait_for_timeout(700)
        assert driver.get_attribute("html","data-theme")=="light"
        shot(driver,"settings_light")
        driver.locator("#settingsSheet label.list-row",has_text="Kam harakat").click()
        assert driver.evaluate("calmMotion.matches") and driver.get_attribute("html","data-calm")=="on"
        driver.locator("#settingsSheet label.list-row",has_text="Kam harakat").click()
        driver.keyboard.press("Escape")
        driver.evaluate("scrollTo(0,0)");shot(driver,"me_light")
        driver.evaluate("setTheme('dark')")
        # A new phone: the profile comes back by itself.
        driver.evaluate("localStorage.removeItem('profile');localStorage.removeItem('role');startAuthenticatedApp()")
        driver.locator("#screen-home.active").wait_for()
        assert driver.evaluate("[getProfile().name,getProfile().role,getProfile().carNumber,getProfile().cover]")==["Ali Valiyev","driver","01 B 123 CC","rose"]
        passenger.evaluate("openSheet('matchSheet')")
        passenger.fill("#matchFrom","Ingichka")
        passenger.fill("#matchTo","Samarqand")
        passenger.fill("#matchPrice","30000")
        passenger.click("#matchSheet button[onclick='searchSmartMatch()']")
        passenger.wait_for_timeout(200)
        assert "25 000" in passenger.inner_text("#matchResults")
        passenger.evaluate("openSheet('radarSheet')")
        passenger.fill("#radarFrom","Ingichka")
        passenger.fill("#radarTo","Samarqand")
        passenger.fill("#radarPrice","30000")
        passenger.click("#radarSheet button[onclick='saveRadar()']")
        assert "25 000" in passenger.inner_text("#radarResults")
        passenger.keyboard.press("Escape")
        for width in (320,375,390,430,768):
            passenger.set_viewport_size({"width":width,"height":750})
            for sheet in ("createAdSheet","radarSheet","placesSheet","createOrderSheet","bookingSheet","matchSheet","smartRideSheet","callSheet","parcelSheet","scheduleSheet","moreSheet","cardMenuSheet","introSheet","topicSheet","donateSheet","editProfileSheet","settingsSheet"):
                passenger.evaluate("id=>openSheet(id)",sheet)
                passenger.wait_for_timeout(120)
                assert passenger.evaluate("document.documentElement.scrollWidth") == width
                assert passenger.evaluate("()=>{const e=document.querySelector('.open .sheet-body');return e.scrollWidth<=e.clientWidth+1}"), (width,sheet)
            passenger.keyboard.press("Escape")
            for screen in ("openSchedule()","openParcels()","nav('map')","nav('profile')",f"openTopic('{T}')","nav('home')"):
                passenger.evaluate(screen);passenger.wait_for_timeout(300)
                assert passenger.evaluate("document.documentElement.scrollWidth")==width,(width,screen)
        # A new passenger signs in by sharing the Telegram contact, with no admin involved.
        fresh=browser.new_page(viewport={"width":375,"height":812},service_workers="block")
        fresh.on("pageerror", lambda e: errors.append(str(e)))
        fresh.route("**/*",route)
        fresh.add_init_script(f"window.Telegram={{WebApp:{{initData:{json.dumps(signed_data(7))},ready:()=>{{}},expand:()=>{{}},requestContact:cb=>window.declined?cb(true,{{response:{json.dumps(signed_contact(7,'998901234567'))}}}):(window.declined=true,cb(false,{{}}))}}}};localStorage.sfx='0'")
        fresh.goto("https://test.local/")
        fresh.locator("#contactShare").wait_for()
        fresh.click("#contactShare")   # first answer: user declines
        fresh.wait_for_timeout(300)
        assert smart.binding("7") is None
        fresh.click("#contactShare")   # second answer: shared
        fresh.locator("#screen-role.active").wait_for()
        assert smart.binding("7")["phone"]=="+998901234567"
        fresh.click("#screen-role button[onclick*='client']")
        fresh.click("#screen-profile button[onclick='saveProfile()']")
        fresh.locator("#screen-home.active").wait_for()
        # The guide opens by itself once, on the first visit.
        fresh.locator("#introSheet.open").wait_for()
        shot(fresh,"intro")
        for _ in range(2):
            fresh.click("#introNext")
            fresh.wait_for_timeout(700)
        shot(fresh,"intro3")
        assert fresh.inner_text("#introNext")=="Boshlash"
        fresh.click("#introNext")
        fresh.evaluate("nav('home')")
        assert fresh.locator(".sheet-wrap.open").count()==0
        # A passenger's own ad is visible right after publishing.
        fresh.click("#navCreate")
        assert fresh.text_content("#adSeatsLabel")=="Necha kishi"
        fresh.click("#adTopics [data-id='first-1']")
        assert fresh.locator("#ad-phone").is_hidden()
        fresh.fill("#ad-price","25,000")
        fresh.click("#sendAd")   # people count is missing
        fresh.wait_for_timeout(200)
        assert fresh.locator("#createAdSheet.open").count()==1
        fresh.click("#adSeats [data-n='2']")
        fresh.click("#adTypes [data-type='20']")
        assert fresh.text_content("#tkInfo")=="20 daqiqada · 2 kishi" and "25 000" in fresh.text_content("#tkPrice")
        fresh.click("#sendAd")
        fresh.locator(".ad-done",has_text="E’lon joylandi").wait_for()
        fresh.locator("#cards .card",has_text="Toshkent").wait_for()
        assert "25 000" in fresh.inner_text("#cards") and "2 kishi" in fresh.inner_text("#cards")
        # The owner changes the price, then deletes the ad.
        fresh.click("#cards .action.edit")
        fresh.fill("#ad-price","30 000")
        fresh.click("#sendAd")
        fresh.locator("#cards .card-price",has_text="30 000").wait_for()
        fresh.evaluate("renderMyAds();openSheet('myAdsSheet')")
        fresh.locator("#myAdsList .action.edit").wait_for()
        shot(fresh,"my_ads")
        fresh.once("dialog",lambda d:d.dismiss())
        fresh.click("#myAdsList .action.remove")
        assert len(db.list_ads())==2
        # A deleted ad is off the screen before the server answers, and a slow older answer does not bring it back.
        fresh.evaluate("realFetch=apiFetch;apiFetch=(u,o)=>o?.method==='DELETE'?new Promise(done=>release=()=>done(realFetch(u,o))):realFetch(u,o);0")
        fresh.once("dialog",lambda d:d.accept())
        fresh.click("#myAdsList .action.remove")
        assert len(db.list_ads())==2 and fresh.locator("#myAdsList [data-key]").count()==0 and fresh.locator("#cards [data-key]").count()==0
        fresh.evaluate("Promise.all([loadAds(),renderMyAds()])")
        assert len(db.list_ads())==2 and fresh.locator("#myAdsList [data-key]").count()==0 and fresh.locator("#cards [data-key]").count()==0
        fresh.evaluate("release()")
        fresh.locator(".toast",has_text="chirildi").wait_for()
        fresh.locator("#myAdsList .empty").wait_for()
        assert len(db.list_ads())==1
        fresh.evaluate("apiFetch=realFetch;0")
        # Mail alone is enough for an ad; people are optional then.
        fresh.keyboard.press("Escape")
        fresh.click("#navCreate")
        if not fresh.locator("#adDetails").is_visible(): fresh.click("#adTopics [data-id='first-1']")
        fresh.fill("#ad-price","15 000")
        fresh.click("#adMail")
        assert fresh.text_content("#adMailText")=="Pochtam bor" and "pochta" in fresh.text_content("#tkInfo")
        fresh.click("#adSeats [data-n='1']");fresh.click("#adSeats [data-n='1']")   # chosen, then taken back
        fresh.locator("#adMail").scroll_into_view_if_needed();shot(fresh,"ad_mail")
        fresh.click("#sendAd")
        fresh.locator("#cards .badge.mail",has_text="Pochtasi bor").wait_for()
        assert "kishi" not in fresh.inner_text("#cards .card")
        shot(fresh,"ad_mail_card")
        mail=next(a for a in db.list_ads() if a["mail"]);assert mail["seats"]==0
        fresh.once("dialog",lambda d:d.accept())
        fresh.click("#cards .action.remove")
        fresh.locator(".toast",has_text="chirildi").first.wait_for()
        assert len(db.list_ads())==1
        fresh.keyboard.press("Escape")
        # Switching to driver needs no approval and asks for the car details.
        fresh.evaluate("selectRole('driver')")
        assert fresh.evaluate("getProfile().role")=="driver"
        fresh.locator("#editProfileSheet.open").wait_for()
        fresh.evaluate("closeSheet('editProfileSheet')")
        assert fresh.evaluate("qs('driverRequestRow').hidden")
        # If an admin closed the role, the user can still ask for it.
        fresh.evaluate("TG_AUTH.binding.driver_allowed=0")
        fresh.evaluate("requestDriverApproval()")
        assert fresh.locator("#contactShare").is_hidden() and fresh.locator("#bindingSubmit").is_visible()
        fresh.click("#bindingSubmit")
        fresh.wait_for_timeout(300)
        assert smart.requests_list()[0]["telegram_id"]=="7"
        # If the server forgets the account, the app offers to share the number again.
        with db.get_conn() as conn: conn.execute("DELETE FROM account_bindings WHERE telegram_id='7'")
        fresh.evaluate("startAuthenticatedApp()")
        fresh.click("#contactShare")
        fresh.locator("#screen-home.active").wait_for()
        with db.get_conn() as conn: conn.execute("DELETE FROM account_bindings WHERE telegram_id='7'")
        fresh.evaluate("loadAds()")
        fresh.locator("#contactShare").wait_for()
        # An admin opens a price topic; there the publisher types the address and the price is fixed.
        os.environ["ADMIN_TELEGRAM_IDS"]="2"
        admin=page("driver","456")
        admin.evaluate("nav('admin')")
        # The panel opens on its numbers; every section is one tap away and "back" returns here.
        admin.locator("#adminStats .admin-stat").nth(3).wait_for()
        assert admin.locator("#adminTopics").is_hidden()
        assert "yo‘q" in admin.inner_text("#adminTodo") or "kutmoqda" in admin.inner_text("#adminTodo")
        shot(admin,"admin_home")
        for section in ("accounts","tickets","verify","bot","news","banner","vip","boost","promo","deal","donate","topics"):
            admin.click(f"#adminMenu [data-id={section}]")
            assert admin.locator("#screen-admin [data-admin]:not([hidden])").count()==1 and admin.locator("#adminHome").is_hidden()
            for width in (320,375):
                admin.set_viewport_size({"width":width,"height":812});assert admin.evaluate("document.documentElement.scrollWidth")==width,(width,section)
            if section in ("accounts","vip"): shot(admin,"admin_"+section)
            admin.click("#screen-admin [aria-label=Orqaga]")
            assert admin.locator("#adminHome").is_visible()
        for width in (320,375):
            admin.set_viewport_size({"width":width,"height":812});assert admin.evaluate("document.documentElement.scrollWidth")==width,width
        # News with a picture reaches a passenger, who likes it; the banner greets them for three seconds.
        image=lambda color,w,h:{"name":"a.png","mimeType":"image/png","buffer":base64.b64decode(admin.evaluate("([a,w,h])=>{const c=document.createElement('canvas');c.width=w;c.height=h;const x=c.getContext('2d');const g=x.createLinearGradient(0,0,w,h);g.addColorStop(0,a);g.addColorStop(1,'#ffc21a');x.fillStyle=g;x.fillRect(0,0,w,h);return c.toDataURL().split(',')[1]}",[color,w,h]))}
        admin.click("#adminMenu [data-id=news]")
        admin.fill("#adminNewsTitle","Yangi yo‘nalish ochildi");admin.fill("#adminNewsBody","Endi Ingichkadan Buxoroga ham qatnov bor.\nHar kuni ertalab.")
        admin.set_input_files("#adminNewsPhoto",image("#2563eb",1600,1000))
        admin.click("#adminNewsSend")
        admin.locator("#adminNewsList .news-card img").wait_for()
        shot(admin,"admin_news")
        admin.click("#screen-admin [aria-label=Orqaga]")
        admin.click("#adminMenu [data-id=banner]")
        admin.set_input_files("#adminBannerPhoto",image("#8b5cf6",900,1400))
        admin.click("#adminBannerSend")
        admin.locator("#adminBannerNow img").wait_for()
        shot(admin,"admin_banner")
        admin.click("#screen-admin [aria-label=Orqaga]")
        reader=browser.new_page(viewport={"width":375,"height":812},service_workers="block");reader.route("**/*",route);reader.on("pageerror",lambda e:errors.append(str(e)))
        reader.add_init_script(f"window.WebSocket=class{{static OPEN=1;readyState=3;send(){{}}close(){{}}}};window.Telegram={{WebApp:{{initData:{json.dumps(signed_data(1))},ready(){{}},expand(){{}}}}}};localStorage.profile=JSON.stringify({{name:'Ali',role:'client',phone:'123',telegram_id:'1'}});localStorage.introSeen='1'")
        reader.goto("https://test.local/")
        reader.locator("#banner.open").wait_for()
        opened=reader.evaluate("performance.now()")
        shot(reader,"banner")
        reader.wait_for_function("!document.querySelector('#banner.open')")
        assert 2000<reader.evaluate("performance.now()")-opened<4500
        like=reader.locator("#homeNewsList .news-like")
        like.click()
        reader.locator("#homeNewsList .news-like[aria-pressed=true]",has_text="1").wait_for()
        reader.locator("#homeNews").scroll_into_view_if_needed();shot(reader,"home_news")
        reader.evaluate("openNews()")
        reader.locator("#newsList .news-like[aria-pressed=true]",has_text="1").wait_for()
        assert reader.evaluate("document.querySelector('#newsList img').decode().then(()=>document.documentElement.scrollWidth)")==375
        shot(reader,"news")
        reader.locator("#newsList .news-like").click()
        reader.locator("#newsList .news-like[aria-pressed=false]",has_text="0").wait_for()
        # Donations open once an admin enters a card, and count when the admin has seen the money.
        reader.evaluate("openDonate()")
        reader.locator("#donateState",has_text="ochilmagan").wait_for()
        assert reader.locator("#donateForm").is_hidden() and reader.locator("#donateState button").count()==0
        reader.keyboard.press("Escape")
        admin.click("#adminMenu [data-id=donate]")
        admin.locator("#donCard").press_sequentially("8600000000000000")
        assert admin.input_value("#donCard")=="8600 0000 0000 0000"
        admin.fill("#donHolder","ALI VALIYEV");admin.fill("#donGoal","100 000")
        admin.click("#donSave");admin.locator(".toast",has_text="Karta saqlandi").first.wait_for()
        reader.evaluate("openDonate()")
        reader.locator("#donateCard",has_text="8600 0000 0000 0000").wait_for()
        shot(reader,"donate")
        for width in (320,375):
            reader.set_viewport_size({"width":width,"height":812})
            assert reader.evaluate("()=>{const e=document.querySelector('.open .sheet-body'),c=qs('donateCard');return e.scrollWidth<=e.clientWidth+1&&c.scrollWidth<=c.clientWidth+1}"),width
        reader.fill("#donateCustom","35 000")
        assert "35 000" in reader.inner_text("#donateHint") and reader.locator("#donateAmounts [aria-pressed=true]").count()==0
        reader.click("#donateAmounts [data-amount='50000']")
        assert reader.input_value("#donateCustom")=="" and "50 000" in reader.inner_text("#donateHint")
        reader.fill("#donateMessage","Omad!")
        reader.once("dialog",lambda d:d.accept());reader.click("#sendDonate")
        reader.locator("#donateMineList .badge.warn").wait_for()
        assert reader.locator("#donateTop").is_hidden()
        admin.click("#adminReload");admin.locator("#adminMenu [data-id=donate] em",has_text="1").wait_for()
        assert "1 ta donat" in admin.inner_text("#adminTodo")
        admin.click("#adminMenu [data-id=donate]");admin.locator("#adminClaims .claim",has_text="Omad!").wait_for()
        shot(admin,"admin_donate")
        admin.once("dialog",lambda d:d.accept());admin.click("#adminClaims .btn.primary")
        admin.locator("#adminClaims .empty").wait_for()
        admin.click("#screen-admin [aria-label=Orqaga]")
        reader.evaluate("loadDonate()")
        reader.locator("#donateMineList .badge.ok").wait_for()
        assert "50%" in reader.inner_text("#donateGoal") and "(siz)" in reader.inner_text("#donateTopList")
        reader.locator("#donateTop").scroll_into_view_if_needed();shot(reader,"donate_done")
        reader.close()
        admin.click("#adminMenu [data-id=topics]")
        admin.locator("#adminTopics .topic-row").nth(2).wait_for()
        admin.click("button[onclick='openTopicEditor()']")
        shot(admin,"topic_editor")
        admin.click("#saveTopicBtn")   # no route yet
        assert admin.locator("#topicSheet.open").count()==1
        admin.click("#topKinds [data-kind=price]")
        admin.fill("#top-price","50 000")
        admin.locator("#topEmoji [data-emoji='💎']").click()
        admin.click("#topColors .violet")
        assert "50 000 so‘mlik" in admin.inner_text("#topPreview") and admin.locator("#topPreview .topic.violet").count()==1
        shot(admin,"topic_editor_price")
        admin.click("#saveTopicBtn")
        admin.locator("#adminTopics .topic-row.violet",has_text="50 000").wait_for()
        admin.evaluate("qs('adminTopics').scrollIntoView({block:'start'})")
        shot(admin,"admin_topics")
        admin.click("#navHome")
        admin.locator("#priceTopicList .topic").click()
        shot(admin,"topic_price")
        admin.click("#navCreate")
        assert admin.input_value("#ad-price")=="50 000" and not admin.locator("#ad-price").is_editable() and admin.input_value("#ad-from")==""
        assert admin.locator("#adPrices").is_hidden()
        admin.fill("#ad-from","Ingichka, bozor");admin.fill("#ad-to","Navoiy, vokzal")
        shot(admin,"ad_form_price")
        admin.click("#adSeats [data-n='3']")
        admin.click("#sendAd")
        admin.locator("#cards .card",has_text="Navoiy, vokzal").wait_for()
        assert [a["price"] for a in db.list_ads() if a["to"]=="Navoiy, vokzal"]==["50000"]
        # Renaming from the topic itself, then removing it: its ad stays reachable.
        admin.click("#topicEdit")
        admin.fill("#top-name","Tezkor 50")
        admin.click("#saveTopicBtn")
        admin.locator("#topicTitle",has_text="Tezkor 50").wait_for()
        admin.evaluate("nav('admin')")
        admin.click("#adminMenu [data-id=topics]")
        admin.once("dialog",lambda d:d.accept())
        admin.locator("#adminTopics .topic-row",has_text="Tezkor 50").locator("[aria-label*='chirish']").click()
        admin.wait_for_function("document.querySelectorAll('#adminTopics .topic-row').length===3")
        admin.click("#navHome")
        admin.locator("#topicList .topic",has_text="Boshqa e’lonlar").click()
        admin.locator("#cards .card",has_text="Navoiy, vokzal").wait_for()
        assert not errors,errors
        print("SMART browser integration passed")
        browser.close()
