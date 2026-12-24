# Next-Gen Online Food Delivery Platform Powered by Python Flask and AWS Cloud Services

## Abstract and introduction

FoodExpress demonstrates how a browser, a Flask API and a DynamoDB data model can coordinate a cash-on-delivery order. It supports customer and administrator sessions, a multilingual storefront and a transaction that preserves what the customer ordered. Development runs locally. The proposed EC2 environment is documented separately.

## Problem and objectives

The starting system linked a static homepage to missing pages. Its backend could register users and retrieve food. A user could not turn a selection into a persistent order or check its progress. The objectives were to preserve existing records, enforce access rules, keep calculations consistent and provide a repeatable demonstration without cloud access.

## Proposed system

HTML5 and CSS provide responsive views. Vanilla JavaScript uses hash navigation and a centralized fetch helper. Flask Blueprints separate authentication, profile, menu, commerce and reporting. Boto3 reads DynamoDB Local. Python Decimal arithmetic avoids binary rounding in prices. On Windows this project uses Python 3.12.4, Flask 3.1.3, Java 21, PowerShell and Edge. A practical development target is a 64-bit laptop with 8 GB RAM and 2 GB free disk beyond installed tools. These are planning figures, not measured minimums.

```mermaid
flowchart LR
 Browser -->|Same origin| Flask
 Flask --> Static[HTML CSS JS]
 Flask --> Auth[CSRF and role checks]
 Auth --> Shop[Cart and orders]
 Auth --> Admin[Menu and reports]
 Shop --> DynamoDB
 Admin --> DynamoDB
 Shop -. optional .-> SNS
```

## Modules and demonstration

```mermaid
flowchart LR
 Register --> Login --> Menu --> Details --> Cart --> Checkout --> History
 History --> Tracking
 Admin --> Tracking
```

Customers can store one delivery address, edit it during checkout, save favorites, inspect totals and cancel a pending order. The administrator can deactivate dishes and move orders through allowed stages. Collected revenue includes delivery fees. The sales view groups delivered orders by UTC update day. Category counts describe the catalogue.

```mermaid
sequenceDiagram
 participant B as Browser
 participant F as Flask
 participant U as Users
 B->>F: Request CSRF token
 F-->>B: Signed cookie and token
 B->>F: Login with token and credentials
 F->>U: Read normalized account
 F->>F: Verify password
 F->>U: Save fresh session identifier
 F-->>B: New signed cookie and CSRF token
 B->>F: Protected request
 F->>U: Compare session and read current role
```

Cookies are signed and HttpOnly. Production requires HTTPS. Logout and password change invalidate the stored session. A CLI provisions administrators. The profile update allowlist excludes role. Customer routes use the session owner. Login throttling is per process, with an additional Nginx limit in deployment.

```mermaid
flowchart TD
 Cart --> Quote[Read current items and calculate total]
 Quote --> Validate{Address and stock valid?}
 Validate -->|No| Review[Review cart]
 Validate -->|Yes| Commit[Conditionally write order and clear cart]
 Commit -->|Conflict| Review
 Commit -->|Success| Pending
 Pending --> Confirmed --> Preparing --> Out[Out for Delivery] --> Delivered
 Pending --> Cancelled
 Confirmed -->|Admin| Cancelled
```

Delivered marks COD collected by operational convention. Status history records each update. No gateway processes money. A duplicate retry reads the original order. An optional SNS publisher sends a status and opaque event ID after the write. A notification outage leaves the order intact.

## Evaluation and conclusion

See [database relationships](DATABASE_DESIGN.md), [REST contract](API_DOCUMENTATION.md), [test evidence](TESTING_REPORT.md) and [AWS architecture](AWS_DEPLOYMENT.md). EC2 would host Gunicorn behind Nginx, IAM would grant table and topic access, DynamoDB would hold application state and SNS would inform internal operators.

The demonstration establishes an end-to-end local ordering workflow with reproducible tests. The principal advantages are preserved historical prices, explicit authorization and independence from cloud credentials during development. Limitations include AI illustrations for 50 menu items, translation gaps, ten-second status polling, eventual index consistency and scan-based analytics. Future work should add a durable notification outbox, scalable reporting, professionally reviewed translations, photographs of actual servings and authorized AWS staging tests.
