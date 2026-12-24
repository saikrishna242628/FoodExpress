# HTTP contract

Paths below are relative to /api. GET / serves HTML at the origin, GET /api returns API status, GET /api/health returns application and environment. JSON replies normally include success, message and optional data. DynamoDB Decimal values serialize as strings. Treat quantity and monetary fields as numbers for display. Monetary decisions belong to the server.

Use a same-origin cookie jar. GET /auth/csrf returns data.csrf_token. Send it in X-CSRF-Token on POST, PUT and DELETE with application/json. Use the replacement token from login and fetch a new one after logout or password change. Invalid input normally returns 400, missing authentication 401, forbidden or CSRF 403, missing resource 404, stale state or duplicate registration 409, throttling 429 and database failure 503.

| Verb and path | Access and contract |
|---|---|
| GET /auth/session | Public. false or safe account fields |
| POST /auth/register | Public. name, email, phone, password, confirm_password. Returns 201 |
| POST /auth/login | Public. email and password |
| POST /auth/logout | Removes matching server session and clears cookie |
| GET /users/profile | Signed in. Own profile |
| PUT /users/profile | Any subset of name, phone and complete address |
| PUT /users/password | current_password, password, confirm_password. Ends session |
| GET /foods | Public. q, category, is_vegetarian, availability, featured, min_price, max_price, sort (rating, price_asc, price_desc), page and limit (1–100). count is total matches |
| GET /foods/{id} | Public. Includes availability |
| POST /foods | Admin. name, category, description, price, is_vegetarian. Optional featured, availability and image_url (HTTPS or local asset) |
| PUT or DELETE /foods/{id} | Admin. Partial edit or soft deactivation |
| GET /favorites | Signed in. Food IDs |
| PUT or DELETE /favorites/{id} | Save or remove a favorite |
| GET or DELETE /cart | Own cart quote or clear |
| POST /cart/items | food_id and optional integer quantity, default 1 |
| PUT or DELETE /cart/items/{id} | Replace quantity or remove |
| POST /orders | Signed in. Idempotency-Key header, 8–100 alphanumeric, underscore or dash characters. Use cart version for retries. Returns 201 or original order on replay |
| GET /orders | Signed in. Own history newest first |
| GET /orders/{id} | Owner or admin |
| POST /orders/{id}/cancel | Owner while Pending. Admin through Confirmed |
| PUT /orders/{id}/status | Admin. status is the next stage or allowed cancellation |
| GET /admin/dashboard | Counts, daily collected revenue, dish categories, recent orders |
| GET /admin/orders | Admin. All orders sorted by creation time |
| GET /admin/customers | Admin. Customer IDs, names and emails |

Example checkout body. The UI also sends version and total_amount from GET /cart to detect stale quotes. Omit delivery_address to use a complete saved address.

```json
{"payment_method":"COD","delivery_address":{"house_number":"12","street":"Park Road","city":"Tirupati","state":"Andhra Pradesh","pincode":"517501"}}
```

Local image_url values are relative to /static/. The API resolves older seed image names using backend/photos.json or a local fallback. Admin-supplied local filenames must exist. Invalid page, limit, sort and boolean filters return 400. Oversize JSON bodies return 413.

GET /foods?q=biryani&is_vegetarian=true&sort=price_asc demonstrates a filtered read. The storefront also filters its loaded catalogue locally.
