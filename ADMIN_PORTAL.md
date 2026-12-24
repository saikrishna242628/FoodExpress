# FoodExpress administrator portal

Use a separate browser profile for administration. The storefront and portal share one session per origin. Signing in replaces the current session. Registration cannot grant administrator access.

## Local setup on Windows

Use the existing virtual environment and backend environment file. In PowerShell run

~~~powershell
Set-Location -LiteralPath 'D:\chatttttgpt\FoodExpress'
$env:SMS_ENABLED = 'false'
.\start_project.ps1
.\backend\.venv\Scripts\python.exe -B .\backend\first_admin.py --local check
~~~

If the local check finds no administrator, run once in an interactive terminal

~~~powershell
.\backend\.venv\Scripts\python.exe -B .\backend\first_admin.py --local create
~~~

Enter a name, an unused email, an Indian mobile number and a unique password twice. Password entry is hidden. The existing user service hashes passwords with scrypt. The command refuses to create another account when it finds an administrator. Run only one setup session at a time. The scan and account creation are separate operations.

Open [local login](http://127.0.0.1:5000/admin/login). Do not seed existing tables.

## Laptop with live AWS tables

The profile foodexpress-dev in ap-south-2 uses the existing Users table. Local accounts do not transfer. From the project root check first

~~~powershell
.\backend\.venv\Scripts\python.exe -B .\backend\first_admin.py --cloud check
~~~

Only if you intend to create the first real administrator and the check finds none, run

~~~powershell
.\backend\.venv\Scripts\python.exe -B .\backend\first_admin.py --cloud create
~~~

This writes one real Users record. Use the same interactive prompts as above. To start the application run

~~~powershell
$env:SMS_ENABLED = 'false'
.\start_cloud.ps1
~~~

Open [cloud-mode login](http://127.0.0.1:5001/admin/login). Changes here affect real records. Order actions may trigger existing email notifications. Use the offline runner for tests. EC2 continues to use its instance role. The portal will only be available on EC2 after a future deployment.

## Working in the portal

- Open an order to see the permitted next action. The normal sequence is Pending, Confirmed, Preparing, Out for Delivery and Delivered. Cancellation and delivery require confirmation.
- Search customers and open order history to use UserOrdersIndex. Recent writes may take a moment to appear in the index.
- In the menu editor, select an existing category or type a new one. Choose a packaged photo, set price and availability, and save. Archive hides a dish and clears featured and available flags. Restore makes it available again.
- Analytics uses inclusive IST dates. Status counts and popular quantities use order creation dates. Popular quantities exclude cancellations. Revenue uses the final update date for delivered orders with collected payment and includes delivery fees. Category totals use item subtotals and fall back to current categories for older items. Customer count is all-time.
- Profile allows password changes and sign-out. Sign in again after changing your password.

## Offline verification

With Java, DynamoDB Local in the sibling DynamoDBLocal directory (or DYNAMODB_HOME), development dependencies and Microsoft Edge installed, run from the project root

~~~powershell
.\backend\.venv\Scripts\python.exe -B .\backend\run_offline_tests.py
~~~

The runner uses a temporary working copy, an in-memory database on a free loopback port and mocked notification services. It blocks non-loopback boto3 requests. It excludes deployment packaging.

## Operations and permissions

The repository policy [application.json](deployment/iam/application.json) covers table reads, scans, conditional writes and UserOrdersIndex queries. No additional IAM grant or table is required relative to that policy. The setup command needs Users Scan and PutItem. Review actual role grants independently.

Dashboard aggregation and search read paginated DynamoDB results and process them in Flask before serving ten-row list pages. Read cost grows with table size. Login attempts share a ten-per-minute IP limit across both login paths within each Flask worker. Counters reset on restart and are independent between workers. Keep the existing HTTPS reverse proxy in production.
