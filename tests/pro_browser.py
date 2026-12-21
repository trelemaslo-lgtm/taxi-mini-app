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

with tempfile.TemporaryDirectory() as folder:
    db.DB_PATH = str(Path(folder) / "test.db")
    from app import app
    client = app.test_client()
    errors = []
    def route(r):
        from urllib.parse import urlsplit
        u = urlsplit(r.request.url)
        if u.hostname == "test.local":
            path = ROOT / "frontend" / (u.path.lstrip("/") or "index.html")
            return r.fulfill(path=str(path))
        if u.path.startswith("/api/"):
            response = client.open(u.path + ("?"+u.query if u.query else ""), method=r.request.method,
                                   data=r.request.post_data, content_type="application/json")
            return r.fulfill(status=response.status_code, body=response.get_data(),
                             headers={"content-type":"application/json","access-control-allow-origin":"*"})
        return r.abort()

    with sync_playwright() as pw:
        args = {"args":["--no-sandbox"]}
        if os.environ.get("CHROMIUM_PATH"):
            args["executable_path"] = os.environ["CHROMIUM_PATH"]
        browser = pw.chromium.launch(**args)
        def page(role, phone):
            p = browser.new_page(viewport={"width":375,"height":812}, service_workers="block")
            p.on("pageerror", lambda e: errors.append(str(e)))
            p.route("**/*",route)
            p.add_init_script(f"localStorage.role='{role}';localStorage.profile=JSON.stringify({{name:'Test {role}',role:'{role}',phone:'{phone}'}});localStorage.sfx='0'")
            p.goto("http://test.local/")
            p.wait_for_timeout(1000)
            return p
        driver=page("driver","456")
        passenger=page("client","123")
        driver.click("#navCreate")
        driver.fill("#ad-from","Ingichka")
        driver.fill("#ad-to","Samarqand")
        driver.fill("#ad-price","25000")
        driver.check("#seatLayoutEnabled")
        driver.click("#adSeatMap .front")
        driver.click("#adSeatMap .rear_left")
        driver.click("#sendAd")
        driver.wait_for_timeout(500)
        ad=db.list_ads()[0]
        assert ad["seat_layout"]==["front","rear_left"]
        passenger.evaluate("loadAds()")
        passenger.click("#cards .card-name")
        passenger.click("#detailBody .primary")
        passenger.click("#bookingSeatMap .front")
        passenger.click("#bookingSheet .time-options button")
        passenger.click("#sendBooking")
        passenger.wait_for_timeout(500)
        assert db.get_ad(ad["id"])["seat_layout"]==["rear_left"]
        assert db.list_bookings()[0]["seat_ids"]==["front"]
        passenger.evaluate("openSheet('placesSheet')")
        passenger.fill("#savedHome","Ingichka")
        passenger.fill("#savedWork","Samarqand")
        passenger.click("#placesSheet button[onclick='savePlaces()']")
        passenger.click("#placesSheet button[onclick='usePlaces(false)']")
        passenger.click("#createOrderSheet .time-options button")
        passenger.fill("#ord-price","24000")
        passenger.click("#sendOrder")
        passenger.wait_for_timeout(400)
        order=db.list_orders(phone="123",role="client")[0]
        assert order["desired_price"]=="24000"
        driver.evaluate("showActivity('ordersList',true)")
        driver.fill("#offer-"+order["id"],"25000")
        driver.click("#ordersList button[onclick*='respondOrder'][onclick*='accept']")
        driver.wait_for_timeout(300)
        assert db.get_order(order["id"])["status"]=="offered"
        passenger.evaluate("loadOrders()")
        passenger.click("#ordersList button[onclick*='decideOffer'][onclick*='true']")
        passenger.wait_for_timeout(300)
        assert db.get_order(order["id"])["status"]=="accepted"
        driver.evaluate("loadOrders()")
        driver.click("#ordersList button[onclick*='on_the_way']")
        driver.wait_for_timeout(300)
        driver.click("#ordersList button[onclick*='done']")
        driver.wait_for_timeout(300)
        assert db.get_order(order["id"])["status"]=="done"
        driver.click("#navProfile")
        driver.wait_for_timeout(450)
        assert "25 000" in driver.inner_text("#driverMetrics")
        driver.fill("#driverExpense","10000")
        driver.locator("#driverExpense").press("Tab")
        assert "15 000" in driver.inner_text("#driverNet")
        passenger.evaluate("openSheet('radarSheet')")
        passenger.fill("#radarFrom","Ingichka")
        passenger.fill("#radarTo","Samarqand")
        passenger.fill("#radarPrice","30000")
        passenger.click("#radarSheet button[onclick='saveRadar()']")
        assert "25 000" in passenger.inner_text("#radarResults")
        passenger.keyboard.press("Escape")
        for width in (320,375,390,430,768):
            passenger.set_viewport_size({"width":width,"height":750})
            for sheet in ("radarSheet","placesSheet","createOrderSheet","bookingSheet"):
                passenger.evaluate("id=>openSheet(id)",sheet)
                passenger.wait_for_timeout(400)
                assert passenger.evaluate("document.documentElement.scrollWidth") == width
                assert passenger.evaluate("()=>{const e=document.querySelector('.open .sheet-body');return e.scrollWidth<=e.clientWidth+1}"), (width,sheet)
            passenger.keyboard.press("Escape")
        assert not errors,errors
        print("PRO browser integration passed")
        browser.close()
