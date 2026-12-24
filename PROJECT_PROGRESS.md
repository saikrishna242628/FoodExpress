# FoodExpress
Audit • 23 December 2026

Python 3.12.4, Flask 3.1.3, local DynamoDB reachable. Existing registration, session, profile, health and admin guards. Baseline 11 passed, 0 failed, 0 skipped. Three tables, 20 dishes, starter homepage only. No Git metadata found.

Commerce routes, CLI, rate limiting and local/cloud separation implemented. 19 isolated tests passed including checkout and lifecycle. Seed inserted 40, skipped 20. Storefront, language dictionaries and admin views connected. Edge isolated customer/admin journey passed, seven widths checked. Startup smoke returned 60 and corrected shutdown freed port 5000. Combined 23 tests passed. Deployment files prepared. Previous phase • final verification and submission docs. 

## Local demonstration milestone
Standard pytest 22 passed, expanded Playwright 1 passed, zero failures or skips. Browser tested customer order placement, admin confirmation and food creation. See TESTING_REPORT.md. Setup, database, API, report, AWS guide and 50 viva answers saved. IAM JSON parsed.

## Prior local audit

34 passed, 0 failed, 0 skipped in 78.27 seconds. This includes 33 backend checks and one expanded Edge journey. See TESTING_REPORT.md and FINAL_AUDIT.md. Verified cold startup, active UserOrdersIndex, 60 foods in 26 categories and 11 distinct live local media URLs. The demonstration server was left running at http://127.0.0.1:5000/.

Added a customer account overview, ten-second visible order polling, focused order refresh, combined search and filters, clearer admin empty results, input and image validation, explicit WebP and SVG types, more translations, startup schema checks and opt-in trusted proxy support. The expanded browser test covered order delivery and admin dish creation, editing and deactivation.

## Pending at the local audit

Native-language review, physical-device testing, accessibility review, performance tests, durable notification retry and cloud verification are outstanding. First private administrator creation is an owner action. EC2, DynamoDB, IAM, SNS and HTTPS are prepared for review only. No AWS resources were created and billing was untouched.

## Storefront update

37 checks passed, zero failed or skipped. Verified all 60 live images, with ten original licensed photographs and 50 generated illustrations. See MISSING_ASSETS.md. Self-hosted Fraunces and DM Sans include license files. Add and favorite interactions respect reduced motion and begin after API success. Password length is 8 to 128 characters for registration, changes and CLI provisioning. Existing hashes are unchanged.

## Laptop cloud connection

The separate `.\start_cloud.ps1` launcher selects the `foodexpress-dev` profile in `ap-south-2`. Local mode remains on port 5000, cloud mode uses port 5001, and neither launcher enables SNS. EC2 production continues to use SDK credential discovery.

All ten read-only checks passed. The three tables and UserOrdersIndex matched the expected schema. Flask returned FOOD001 through FOOD060 and the FOOD001 detail. The key-only reads, limited count scans and index query succeeded. Edge rendered all 60 tiles and decoded all 60 menu images with no horizontal overflow at widths 360 and 1366. Login and registration forms opened without submissions.

Seven isolated configuration tests passed. A separate offline Flask exercise intercepted 17 SDK requests for registration, login, cart, checkout, order history and tracking. Live AWS writes remain untested. The profile was denied the optional IAM policy simulation. No users, orders or resources were created, and the local database checksum was unchanged.
