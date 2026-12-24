# Windows setup

Use PowerShell in D:\chatttttgpt\FoodExpress. The existing installation already has a virtual environment and local database. Run `.\start_project.ps1` there. Use http://127.0.0.1:5000/ consistently for cookies. The API status URLs are /api and /api/health.

## Laptop with AWS DynamoDB

Start in the project folder. The first command after changing folders runs read-only checks and exits. The second starts Flask in the foreground.

```powershell
Set-Location -LiteralPath 'D:\chatttttgpt\FoodExpress'
.\start_cloud.ps1 -CheckOnly
.\start_cloud.ps1
```

Open [the AWS-backed storefront](http://127.0.0.1:5001/). [Health](http://127.0.0.1:5001/api/health) should show `cloud`. Stop with Ctrl+C. The launcher selects the existing `foodexpress-dev` profile in `ap-south-2` for this process. It ignores local endpoints and uses verified HTTPS with Windows trusted CAs or an explicit `AWS_CA_BUNDLE`. Keep credentials in the AWS profile. Debugging stays off. Local mode and `-CheckOnly` disable SNS.

### Administrator order email

Set `SNS_TOPIC_ARN` in `backend/.env` to the existing standard topic ARN for `FoodOrderNotifications` in `ap-south-2`. Keep `SNS_ENABLED=false` for local use. A normal `.\start_cloud.ps1` launch sets `SNS_ENABLED=true` for its Python process. Leave `SNS_STATUS_TOPIC_ARN` empty unless a different topic should receive legacy status events.

1. Restart the cloud server and look for `SNS on`. Sign in at [customer login](http://127.0.0.1:5001/#login).
2. For a live test, add dishes, review the quantities, address and totals, select Cash on Delivery and place one order. This writes a real AWS order and can send a real email.
3. Check for HTTP 201 on `POST /api/orders` and `sns_publish_accepted event=new_order` in the server console. Verify **FoodExpress - New Order Received** in the subscribed inbox. Compare the ID, items, quantities, INR amounts, payment method, status and IST time. The email excludes customer contact and delivery details.
4. Reopen order history. Viewing the order, replaying the same checkout key or changing status does not send another new-order email.

The app attempts one publish after the order transaction succeeds. An accepted publish confirms submission to SNS. Inbox delivery must be verified separately. A failed transaction sends nothing. `sns_publish_failed error=...` leaves a committed order intact. There is no automatic resend.

The check validates the three active tables and `UserOrdersIndex`, checks all 60 original IDs through Flask, and probes table and index reads without requesting customer details. A normal start only needs the menu to be readable and allows the catalogue to change. Normal app actions, including registration, login, cart edits and checkout, can write to AWS. Accounts, sessions and data stay separate from local mode. The launcher never provisions tables, seeds food or migrates users.

For future EC2 use the production settings in [the deployment guide](AWS_DEPLOYMENT.md) and the instance role. The laptop launcher is only for a loopback development server.

### Optional customer SMS

Customer order SMS is disabled by default. The [customer SMS setup guide](SMS_SETUP.md) covers verification, opt-in, spending controls, IAM, India templates and cloud startup. The administrator email topic remains separate.

## Existing local database

```powershell
Set-Location -LiteralPath 'D:\chatttttgpt\FoodExpress'
.\start_project.ps1
```

Use [the local storefront](http://127.0.0.1:5000/). Stop local processes with `.\stop_project.ps1`. Plain startup checks the existing schema and leaves the catalogue unchanged.

## Fresh local installation

For a fresh machine install Python 3.12 with the py launcher, Java 21 and [DynamoDB Local](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/DynamoDBLocal.DownloadingAndRunning.html). Extract the jar and DynamoDBLocal_lib in a DynamoDBLocal folder alongside FoodExpress or set DYNAMODB_HOME. Keep the same working directory and -sharedDb mode for persistence. Keep local database ports private.

```powershell
.\setup_project.ps1
.\start_project.ps1 -Seed
```

Setup creates a private random secret only if backend/.env is missing. If an existing key is missing or too short, set a new securely generated secret privately. Rotating it ends existing sessions. No system execution policy change is needed on the tested machine. Start checks ports, reuses a running local database and verifies key types and UserOrdersIndex. Only the explicit -Seed option invokes local table creation and seeding. Skip it for the existing installation. If port 5000 is occupied check which server is running. Stop the project using `.\stop_project.ps1`. A pre-existing database is left running. If this is your own manually started Flask server use Ctrl+C in that console.

## Browser routes

- [Home](http://127.0.0.1:5000/) and [registration](http://127.0.0.1:5000/#register)
- [Shared login for customers and administrators](http://127.0.0.1:5000/#login)
- [Customer overview](http://127.0.0.1:5000/#account) and [profile](http://127.0.0.1:5000/#profile)
- [Administrator dashboard](http://127.0.0.1:5000/#admin)

After login, a customer lands on the menu. Open Account for history, favorites, cart and profile. An administrator lands on the dashboard. These URLs use hash navigation. The HTTP paths /login and /admin are not login pages.

## First administrator

Keep DynamoDB Local running. Use the local development settings in backend/.env.example with a private secret. Check that no production environment variables override them. In another terminal from the project root run

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m flask --app app create-admin
```

Enter a new name, unused email, ten-digit mobile beginning 6–9 and a private 8–128 character password twice. Input is hidden. An existing email cannot be promoted. Use the ordinary login page with the new account. For simultaneous demonstrations use two browser profiles and different accounts. One account has one active session.

Tests are described in TESTING_REPORT.md. The server should run on loopback only. No Live Server or separate frontend process is required.
