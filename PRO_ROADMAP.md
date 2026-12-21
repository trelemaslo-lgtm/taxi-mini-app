# Ingichka Taksi 3.0 PRO

## Implemented in PR #1

- Liquid Glass surfaces, PRO shortcuts, driver-only dashboard, active trip indicator, accessible sheet and seat controls, light/dark mode.
- Driver-selected vacant seats for a four-passenger sedan. Seat identity is stored with reservations. Legacy count-only ads continue to work. Publishing a new mapped ad is required to change a layout, to avoid reopening reserved seats.
- Passenger suggested price, driver counteroffer, passenger accept/decline, conditional SQLite updates for order transitions. Only one driver offer is active at a time. Driver starts then completes a ride. Declined driver requests disappear from that driver's pending list.
- Dashboard sums agreed fares for completed orders (by latest status update), shows weekly totals, active trips and device-local daily expenses. These are estimates, not verified payments or account balances.
- Saved home/work routes, in-app route/price matching, favorite-driver active ads, text sharing of trip details. Radar operates while the home screen is open; no background/push promise.
- Reconnect chat when disconnected on its screen; refresh public feed on reconnection. Private API responses excluded from service-worker caching.
- Admin API authorization using signed Telegram init data and environment-configured allowlist. Backend independently verifies Telegram identity; the frontend hides the admin menu unless verified.

## Configuration and rollout

Frontend and backend must be deployed together; the offer protocol changed. Back up the SQLite database first. On startup additive migrations add nullable fields for ad seat layout, booking seat IDs and desired price. Old records remain readable. No migration deletes existing data. Set a persistent DB volume (existing app uses taxi.db). Set TELEGRAM_BOT_TOKEN and ADMIN_TELEGRAM_IDS (comma-separated Telegram user IDs) in backend environment. Admin endpoints fail closed if either is absent. Do not put tokens in the frontend or repository. Telegram auth is required for admin operations.

Existing non-admin APIs and WebSocket still rely on claimed phone identity. Order ownership checks compare the claimed phone, so they are not cryptographic identity verification. Production release needs a trusted phone-to-Telegram account binding, session enforcement across REST and WS, rate limiting and an audit of private records. Do not treat a successful local test as production security certification.

## Next stages, not exposed as working features

- Live driver tracking, road ETA and demand map require opt-in location streaming, secure identity and a routing provider. Current map shows posted locations only.
- Background radar, scheduled booking and reminders need a persistent worker and configured Telegram bot. No simulated alerts.
- Voice/AI natural-language matching requires a configured speech/model service, evaluation and consent. Current radar uses deterministic route text and price filtering.
- Driver identity/document verification, PIN/SOS and trusted-person live tracking require verified identity, incident response design and secure access. Share currently sends a static route/time/status text only.
- Family/parcel modes require recipient and delivery workflows, privacy, driver consent and completion confirmation.
- Loyalty, tiers, referral credits, cashback and payment integration require an auditable transaction ledger, anti-fraud and actual payment provider configuration; no fake balances.
- Admin expansion, reliable chat history, error monitoring and automated backups require infrastructure and policies. Existing SQLite storage must be backed up by deployment operator.

## Tests

Install backend/requirements.txt and run from repository root:

```
python -m unittest discover -s backend -v
node --check frontend/app.js
node --check frontend/pro.js
node --check frontend/sw.js
```

Optional real browser integration: install Python playwright and Chromium. Run `python tests/pro_browser.py` (set CHROMIUM_PATH for a custom executable). The test routes API calls to the actual Flask test client and isolated SQLite storage, not production. It covers driver publication, seat reservation, saved route, passenger price suggestion, driver offer, confirmation, ride status, dashboard, radar and mobile overflow. Telegram SDK, live WS server, routing/map and deployed infrastructure are not exercised.
