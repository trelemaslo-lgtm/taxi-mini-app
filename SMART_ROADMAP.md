# Ingichka Taksi 4.0 SMART

## Implemented
- REST requests require Telegram-signed init data. All ordinary API operations require a unique approved phone binding. Actor identity and private query/path parameters are checked against that binding. Driver operations require driver approval. Admin APIs independently verify signed admin identity.
- Phone onboarding: the user submits a request with the exact phone key. An administrator independently checks ownership (and driver eligibility if requested); only then they approve in Admin Panel 2.0. A canonical digit key prevents duplicate bindings for differently formatted numbers. Existing phone-keyed data is preserved. For legacy users, approve their **exact existing database phone key** after verifying identity. Do not approve a claimed phone without verification. No automatic binding based on an unverified Telegram contact claim.
- Chat: REST issues a 120-second HMAC ticket, sent as the first WebSocket message rather than URL query. The server rejects unsigned/replayed tickets, derives sender from the verified ticket, restricts messages/typing to the chosen recipient, limits frame processing and stops sessions after 30 minutes. Messages are stored by the backend (`/api/chat/messages`, 30 days), so the recipient may be offline; the socket only announces them and shows typing. An unread conversation is announced once in Telegram. One WS process is required for in-memory replay tracking and routing. Legacy unauthenticated server entry point delegates to authenticated service.
- Live GPS: driver explicitly starts sharing in an accepted/active ride, only ride participants can fetch the latest coordinate, accuracy and timestamp. The interface stops on closing the ride sheet or hiding the app; server responses hide fixes older than 45 seconds, and terminal states remove them. Old fixes are pruned when new fixes are written. This is foreground location sharing, not background tracking or road ETA. Leaflet base map tiles require network access; coordinates are shown if Leaflet is unavailable.
- In-app Dynamic Island/status indicator polls while home is visible; no OS-level live activity.
- Smart Match deterministically filters real driver ads by origin, destination, seats and max price. It sorts by price; no AI claims.
- Family Mode and Delivery: request types and consent-confirmed recipient details. Matched driver sees details only after acceptance; pending requests redact private phone and notes. Both reuse negotiated-price and ride workflow, no automatic recipient dispatch or courier insurance, independent recipient delivery confirmation remains future work.
- PIN: six-digit random code for new requests, visible to authenticated requester only. Driver must submit it before starting. Five incorrect attempts lock the code; requester may regenerate while accepted. Existing accepted legacy rides without a SMART record retain their original flow.
- In-app safety alert: active ride participant can submit a message to the admin queue; other participant receives in-app notification; admin can acknowledge. One alert per participant/ride/minute. No emergency dispatch, SMS, live monitoring promise or automatic emergency contact; users must contact emergency services directly in emergencies.
- Transactional ride notifications and read state, in-app unread badge. No background Telegram push sender.
- Verified Driver: badge uses a bound, approved driver and admin verification, not a self-declared account. Admin must independently check driver documents; no automated document verification.
- Liquid Glass surfaces, small-screen layouts, authenticated admin account review and safety queue.

## Deployment (must be coordinated)
1. Back up SQLite before startup; migrations are additive. Set DATABASE_URL on the backend to a Postgres connection string (Supabase: Connect → Session pooler); without it the app uses a local SQLite file, which free hosting erases on every restart. Keep the existing exact phone identifiers for legacy data. API/Frontend/WS versions must be deployed together; old clients are intentionally denied.
2. Backend secrets: TELEGRAM_BOT_TOKEN, ADMIN_TELEGRAM_IDS (comma-separated verified Telegram IDs). The WS service needs no secret: it asks the backend (BACKEND_URL, optional) to check each chat ticket. Do not commit any secret. Missing config fails closed. Keep TELEGRAM_INITDATA_MAX_AGE consistent with intended session lifetime. Telegram users must reopen the app after signed data expires.
3. Deploy ws-server/app.py using Uvicorn, one worker (e.g. app:app, with ws max size 16384). Use TLS/HTTPS/WSS and proxy request/body limits. The legacy backend/ws_server.py delegates to this implementation if the full repository is deployed.
4. Approve accounts after out-of-band phone ownership checks. Admin can use the signed Telegram app before their own phone binding. Existing role/phone profiles are isolated by verified identity. For admins, verification badge is a separate action after checking documents.
5. Test Telegram on real devices, GPS permissions, map tile service, chat and cold-start behavior in staging before production. Enable operational monitoring, retention/purge policies and backup schedules. Review legacy data quality and admin process. No production deployment or merge was performed.

## Still external or operational
Taxi AI, routing ETA, background tracking, payments, emergency-service integration and automated identity verification are not enabled. Donations are card transfers that an admin confirms by hand; no payment service is connected. Admin-only bot/notification endpoints require signed admin context; a future worker should use a separately scoped machine credential. REST API auth/authorization and chat sender checks are covered by tests, but the system is not a comprehensive production security audit; persistent distributed rate limiting, multi-worker chat, token revocation, automated identity proof and monitoring are future work. The safety feature is an in-app message queue, not a substitute for emergency services.

## Tests
From repo root (backend dependencies plus httpx and Playwright):
- `python -m unittest discover -s backend -v`
- `node --check frontend/app.js && node --check frontend/pro.js && node --check frontend/smart.js && node --check frontend/map.js && node --check frontend/home.js && node --check frontend/topics.js && node --check frontend/sw.js`
- `python tests/pro_browser.py` (Chromium; optional CHROMIUM_PATH)
The browser test uses signed test Telegram init data, a real Flask test client and isolated SQLite, with simulated device GPS. It does not contact production or deliver actual alerts outside the test database. WebSocket authentication/routing is tested against the actual ASGI application. Map tiles and Telegram SDK networking are excluded.

## Bot orders, parcels and timetable

- Bot orders (`backend/bot.py`): Telegram posts messages to `/api/bot/webhook`, checked with a secret derived from the bot token. An admin switches this on in the admin panel; it takes the bot away from any other program that reads its messages. A person confirms every order with a button.
- Parcels (`backend/travel.py`): delivery orders with size, photo and recipient. The recipient is shown only to the driver whose offer was accepted.
- Timetable: drivers' weekly trips, at most 10 each, shown until the driver deletes them.
- Calls: Telegram's window can't open `tel:` links, so `frontend/call.html` opens in the phone's browser.

## Home, cards and map
- `frontend/home.js`: home by role (passengers see drivers, drivers see open orders, parcels and today's trips), tiles, the menu behind the three dots on an ad, order steps, readable dates and the three-page guide shown on the first visit.
- `frontend/map.js`: town names offered as buttons under route fields, and the map of ads. Leaflet is loaded when a map is first opened, with a second address as a fallback. An ad without coordinates is placed at the town it leaves from; ads whose town is unknown are counted and stay in the list.

## Topics
- `backend/topics.py`, `frontend/topics.js`: every ad belongs to a topic and is listed only inside it. An admin creates, renames and removes topics (name, emoji, colour) in the admin panel. A new database starts with Samarqand – Toshkent and back.
- A "route" topic fixes the ad's route; a "price" topic fixes its price and the publisher types the address. The server enforces both.
- Ads of a removed topic appear under "Boshqa e’lonlar" until they expire.
- Owners edit and delete their ads. An edit names the free seats the owner saw, so it never overwrites a booking made meanwhile; people who booked are notified.
- `contact_phone` is the number a driver wants to be called on. It is kept on the device for the next ad; the account's own number still identifies the owner.
