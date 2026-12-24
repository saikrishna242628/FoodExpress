# Local verification • 23 December 2026

## Latest storefront regression

37 passed, 0 failed, 0 skipped in 117.77 seconds using the combined command below. The 36 backend checks include password boundaries for 7, 8 and 129 characters and the admin CLI. The Edge journey registered an eight-character password, decoded 60 distinct menu images, confirmed local font loading, observed the cart and favorite effects and verified the reduced-motion favorite path. A separate loopback check after restarting Flask confirmed 60 unique WebP responses, all HTTP 200 with zero menu placeholders.

## Earlier audit

Windows, Python 3.12.4, Flask 3.1.3, Java 21 and headless Microsoft Edge driven by Playwright. Python dependency check reported no broken requirements.

| Run | Passed | Failed | Skipped |
|---|---:|---:|---:|
| Original baseline before implementation | 11 | 0 | 0 |
| Audit baseline before fixes | 23 | 0 | 0 |
| Expanded backend suite after MIME fix | 33 | 0 | 0 |
| Expanded Edge journey after fixes | 1 | 0 | 0 |
| Final combined regression | 34 | 0 | 0 |

The final combined run took 78.27 seconds. The rows repeat tests. Do not add them together. The Edge journey is one test with multiple assertions. The standard pytest discovery pattern now finds the 36 backend tests. Include browser_check.py explicitly.

## Repeat in PowerShell

Install Java, the DynamoDB Local distribution and Microsoft Edge as described in SETUP_GUIDE.md. From the project root run

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -v tests/browser_check.py tests/test_health.py tests/test_profile.py tests/test_shop.py
```

The audit test harness forces local settings before importing the application. A separate Java process provides an in-memory database on a temporary port. The test accounts, food edits, orders and administrator are disposable. The original 11-test historical run used temporary accounts with fixture cleanup on port 8000. The current suite uses no live SNS calls.

## Backend evidence

- Health, root HTML and API status, 404/405, oversized JSON, registration validation and duplicates, login and logout, CSRF rejection, second-login invalidation, password change, profile address and role checks, CLI provisioning and login throttling.
- Real local table definitions, index verification, food reads and edits, invalid prices and filters, availability, image references, static MIME types, quantity and favorite handling, cart totals and clearing.
- Invalid delivery details, COD-only checkout, stale versions and totals, recalculation, replay protection, ownership checks, cancellation restrictions, stage progression and collected revenue.
- Simulated SNS outage, disabled mode, minimal publish payload using a test double and local proxy-header behavior. No external delivery or hosted services were tested.

## Browser evidence

- Homepage horizontal overflow checked at 360×800, 390×844, 412×915, 768×1024, 1366×768, 1440×900 and 1920×1080. Reviewed preview-360.png and preview-1366.png. Admin menu maintenance checked at widths 360, 768 and 1366. Selected customer views checked at 360.
- Confirmed mobile menu, translated hero action in Telugu, Hindi and English across reloads, registration and login, image decoding, five biryani matches narrowing to three vegetarian dishes, dish details, saving a favorite, account overview, persisted cart on reload, quantity change, COD checkout, history and profile edit.
- A second Edge session confirmed the order. The customer saw confirmation without clicking Refresh. The administrator advanced it through Delivered. The customer saw delivery after a manual refresh and on Account. Checked admin customer drill-down, order filter empty state, food creation, price change, deactivation and customer logout.
- The journey records uncaught page exceptions and HTTP responses with status 400 or higher. External font requests are isolated from the workflow. A passing journey does not certify every console warning, translation, viewport, font, page, keyboard path or screen reader.

## Findings and corrections

The new image check exposed a Windows response with application/octet-stream. Explicit WebP and SVG MIME registrations fixed it. The browser test originally used string evaluation blocked by the content security policy. Image decoding now uses the browser image API. Order Refresh used to reload unrelated data. It now reads the current order alone. The test now follows hash navigation and waits for search results. Both Search and Apply use the current form inputs. Admin filters now report no matching orders instead of offering the customer menu.

The existing Windows install was tested with a running database and with both processes initially stopped. The startup script reused existing tables, verified their key definitions and active index and returned 60 foods. All 11 distinct live local asset paths returned HTTP 200 with image MIME types. Ten dishes have mapped photographs and 50 use the SVG fallback. See FINAL_AUDIT.md for scope limits, including unverified AWS behavior.