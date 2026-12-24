# FoodExpress final local audit

23 December 2026 · Windows · D:\chatttttgpt\FoodExpress

## Subsequent storefront update

This report preserves the original assessment. The photography score and fallback count below describe the earlier audit. The updated demo uses 10 licensed photos and 50 clearly credited AI-generated illustrations. All 60 menu images are distinct and served locally. The latest run passed 37 tests. See TESTING_REPORT.md and MISSING_ASSETS.md for current evidence.

## Scope and evidence

The starting progress log recorded 22 standard tests, one browser test and 50 missing photos. The baseline rerun passed all 23. The final combined run passed 34 tests, with zero failures and zero skips. Detailed evidence appears in [TESTING_REPORT.md](TESTING_REPORT.md). Development uses Python 3.12.4, Flask 3.1.3 and an existing DynamoDB Local process. No cloud provisioning, customer data cleanup, permanent admin creation or billing action was performed. No Git repository was detected, so this audit describes files on disk without a commit comparison.

## Frontend estimate

The following score is an engineering estimate against the original scope. It measures the demonstrated user experience. Automated test coverage and AWS readiness are separate.

| Area | Points | Evidence and deductions |
|---|---:|---|
| Catalogue and browsing | 19/20 | Home, search, filters, sorting, details, suggestions and recent views exist. Menu filtering loads the whole catalogue. |
| Account and ordering | 24/25 | Registration, profile, favorites, saved address, cart, COD, history and tracking. One saved address and no guest cart. |
| Admin | 14/15 | Dashboard, customer drill-down, order controls and dish maintenance. Sales visualization is a basic daily meter. |
| Layout and accessibility | 8/10 | All seven requested homepage widths plus selected phone and admin views. No exhaustive keyboard, screen-reader or multi-browser certification. |
| Localization | 8/10 | English, Telugu and Hindi UI strings, persistence and feedback. English catalogue content and some browser or fallback messages remain. |
| Photography | 2.5/15 | 10 matching photo mappings out of 60. Placeholders receive no photography points. |
| Navigation and feedback | 4/5 | Hash routing, visible focus, toast, loading and retry states. Some actions redraw the page and lose focus or scroll position. |
| Total | 79.5/100 | About 80%. Weights are judgment calls, with a substantial penalty for missing food photography. |

## Backend, data and permissions

- The factory in backend/app.py serves /, /api and /api/health plus Blueprints. The store uses same-origin requests and signed HttpOnly, SameSite=Lax session cookies. Production sets Secure. The configured lifetime is two hours. Actual wall-clock expiry was not observed.
- Registration normalizes email, derives a stable account key and conditionally inserts a customer with a scrypt password hash. Login rotates the CSRF token and server session ID. One login is active per account. Logout and password changes invalidate that session. Admin creation is a trusted CLI operation. The role and order owner are checked server-side.
- The startup script and local database inspection verified FoodItems.food_id, Users.user_id and Orders.order_id with string keys. UserOrdersIndex is ACTIVE on user_id and created_at with ALL projection. The local menu contained 60 available dishes in 26 categories with 8 featured. No existing record had to be replaced for this audit.
- Users embeds a versioned cart and favorite IDs. A nonempty cart costs ₹30 for delivery. Quantity is 1–20 per dish with up to 40 distinct dishes. The server recalculates Decimal totals, checks prices and availability, then writes snapshots and clears the same cart version transactionally. Checkout uses a retry key. Cash on delivery is the only payment option. Delivered marks payment collected as a staff action. There is no independent cash reconciliation.
- Customers can cancel Pending orders. Admins may also cancel Confirmed orders. Valid progress is Pending → Confirmed → Preparing → Out for Delivery → Delivered. The visible order detail polls at ten-second intervals until a terminal status. A refresh button remains available. History uses an eventually consistent secondary index.
- The new #account view links recent and active orders, saved dishes, cart and profile. #profile edits the account and one delivery address. #admin aggregates live counts, category totals, recent orders and delivered/collected revenue per UTC day. Customer drill-down filters admin orders. Search matches the order ID.
- The admin URL uses the same credentials form as customer login. A customer cannot acquire admin rights by visiting #admin. No privileged login is stored in the frontend.

## Images and UI

Flask resolves legacy image references on read using backend/photos.json. The ten mapped WebPs and the shared SVG each returned HTTP 200 from the live local site. Three other candidate files are excluded from the seed mapping. The list of missing images is in MISSING_ASSETS.md. An administrator can select an existing local file using assets/images/filename.webp or provide an HTTPS URL. Remote availability and usage rights must be verified by the publisher. The original credit links are in frontend/credits.html.

## Operational risks and remaining work

1. Replace 50 placeholder uses with accurately matched licensed images. Review the language dictionaries with native speakers. Browser-generated validation prompts can follow browser locale. The seeded dish names and descriptions are English.
2. Test all pages on real mobile devices and other browsers. Complete screen-reader and keyboard review. Edge checks use headless emulation. Some graphics and optional web fonts depend on asset availability.
3. Admin analytics, customer lists and food filtering use scans with pagination. Large reports and order histories accumulate in memory. Admin edits can overwrite a concurrent menu edit. Load testing and contention testing are outstanding.
4. Login limits are local to a process. The prepared Nginx config adds a proxy limit. Use TRUST_NGINX=true only behind the single configured trusted proxy. The Java listener on port 8000 was bound to a wildcard address. Restrict access with local network controls. Do not expose it publicly. No firewall settings were changed.
5. SNS retries are bounded, and event identifiers help downstream deduplication. There is no durable queue for replay after a publish failure. Monitoring, delivery confirmation, TLS renewal, backups and restore drills remain deployment work.
6. The existing Windows installation passed both warm and cold start checks. Clean installation, long-duration expiration, operational readiness under load and Ubuntu services remain unverified.
7. See AWS_DEPLOYMENT.md for the IAM, EC2, Nginx, systemd and SNS checklist. Template review cannot establish actual permissions or delivery. No AWS account access was attempted. The cloud milestone is open.

## Documentation and deployment evidence

README.md links setup, API documentation, database design, testing, the academic report and 50 viva answers. SETUP_GUIDE.md includes both login routes and private provisioning. MISSING_ASSETS.md enumerates fallback IDs. The deployment directory contains EC2 role trust and application policies, an Ubuntu install script, Gunicorn systemd unit and Nginx TLS template. Both IAM JSON files parsed locally. See AWS_DEPLOYMENT.md for the sequence and official documentation.

The implementation keeps local and cloud credentials separate. Production requires the region and explicit local mode off. The runtime IAM policy covers the three tables, transaction checks, UserOrdersIndex and a placeholder internal SNS topic. The application publishes status and event ID only when enabled. Deployment needs authorized resources, scoped role and topic identifiers, a production secret, DNS, certificates, costs reviewed and live staging verification.
