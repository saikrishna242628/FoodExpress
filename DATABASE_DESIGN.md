# DynamoDB design

All three tables retain string partition keys. Run backend/create_tables.py for missing tables. Existing tables and indexes are preserved. The setup script checks string key types and the active index definition. A custom_image flag preserves an explicit image choice during legacy filename resolution. Inspect any conflicting schema before migration. Orders needs an ALL projection UserOrdersIndex on user_id (string partition) and created_at (string sort). A missing index on an existing table requires a separate approved additive index change. No table replacement is necessary.

| Table | Partition | Data and access |
|---|---|---|
| Users | user_id | SHA-256 of normalized email. Conditional registration, scrypt password_hash, profile, role, created_at and current session_id. New optional cart map, cart_version and favorites string set are created on demand |
| FoodItems | food_id | Name, category, description, price in INR, sample rating, image_url, vegetarian flag, availability, creation/update time and optional featured flag. Lookup by ID, scan for the small catalogue |
| Orders | order_id | Deterministic digest of user ID and retry key, customer ID, address, immutable line snapshots, subtotal, delivery_fee, total_amount, COD payment state, order_status, UTC ISO timestamps and status_history list |

The cart accepts up to 40 distinct IDs and 1–20 of each. Each mutation checks the session and old cart version. Checkout reads authoritative prices and adds ₹30 to a nonempty cart. One transaction checks each food's price, name and availability, conditionally inserts the order and clears the matching cart. A competing checkout cannot spend the same version. Retry a conflict by reading the current state. Customer history uses the eventually consistent index. Individual order reads are strongly consistent. Admin reports aggregate paginated scans and are intended for demonstration volumes.

The seed adds missing IDs with conditional writes. For the first 20 it replaces only an unchanged generated description where the original name still matches, setting featured only if absent. Custom food names, prices, deactivations and accounts persist. No new table is required.

```mermaid
erDiagram
 USERS ||--o{ ORDERS : places
 USERS ||--o{ CART_ENTRY : embeds
 FOOD_ITEMS ||--o{ CART_ENTRY : references
 ORDERS ||--|{ SNAPSHOT : embeds
 FOOD_ITEMS ||--o{ SNAPSHOT : supplies
```

CART_ENTRY and SNAPSHOT are embedded values. Deactivation leaves historical snapshots intact.
