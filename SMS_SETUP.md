# FoodExpress customer order SMS

Customer SMS is off by default. The administrator topic and email settings are independent. Never subscribe a customer to the operator topic. The following steps are for an authorized operator. AWS verification and sending can incur charges even in the sandbox. No step in the application creates resources, subscribes phones or changes quotas.

## Start normally with SMS off

```powershell
Set-Location -LiteralPath 'D:\chatttttgpt\FoodExpress'
$env:SMS_ENABLED = 'false'
.\start_cloud.ps1
```

The cloud launcher selects `foodexpress-dev`, `ap-south-2` and port 5001. Stop it with Ctrl+C before restarting. Use `.\start_project.ps1` in another PowerShell window for the local database and port 5000. Local mode always blocks SMS. The existing `.\start_cloud.ps1 -CheckOnly` performs live DynamoDB reads and cannot test SMS.

## Manual AWS preparation

1. In the AWS console, select **Asia Pacific (Hyderabad)**. Open **Amazon SNS > Mobile > Text messaging (SMS)**. Check account sandbox status, India destination restrictions, and whether an origination identity is needed for your route. Under **Text messaging preferences**, review the existing monthly account spend limit, service quota and current charges. A spending limit can take time to take effect. Review pricing before requesting an OTP or submitting an order. [AWS spending preferences](https://docs.aws.amazon.com/sns/latest/dg/sms_preferences.html) and [India routes](https://docs.aws.amazon.com/sms-voice/latest/userguide/registrations-sms-senderid-india-routes.html) explain the tradeoffs.
2. In **Sandbox destination phone numbers**, choose **Add phone number**, select India (+91), enter your own test mobile and verification language, then choose **Add phone number**. AWS sends an OTP. Enter it in the AWS verification form, choose **Verify phone number**, and confirm **Verified** in this region. Do not enter the OTP into FoodExpress. [AWS sandbox verification](https://docs.aws.amazon.com/sns/latest/dg/sns-sms-sandbox-verifying-phone-numbers.html) describes the console flow.
3. For Indian local delivery, complete the DLT steps below before using a registered sender. The international route can cost more and uses a numeric origin. Confirm the selected route is available and appropriate for the account and traffic.
4. Have the IAM administrator review [the separate policy JSON](deployment/iam/sms-direct.json). To authorize it manually, use **IAM > Policies > Create policy > JSON**, paste that file, review it, then attach the new policy to the identity used by the laptop profile or the EC2 instance role. Keep the existing email policy. The service already uses the application's existing `dynamodb:GetItem` permission on Users.
5. The extra actions check the regional sandbox mode and AWS opt-outs, then publish to a phone number. A phone number has no SNS topic ARN. The regional wildcard also permits publishing to other SNS resources in this region, so restrict this permission to a trusted application identity. No topic creation, subscriptions, opt-in, sandbox management or quota changes are granted. See [SNS actions and resources](https://docs.aws.amazon.com/service-authorization/latest/reference/list_amazonsns.html), [Publish](https://docs.aws.amazon.com/sns/latest/api/API_Publish.html), [sandbox status](https://docs.aws.amazon.com/sns/latest/api/API_GetSMSSandboxAccountStatus.html) and [AWS opt-outs](https://docs.aws.amazon.com/sns/latest/api/API_CheckIfPhoneNumberIsOptedOut.html).

## Pair a verified test account and start the sandbox

Use a customer account you control with the same mobile in its profile. The operator must independently establish control of both the account and the phone. For the sandbox, sign in to the test account, confirm its profile and complete the AWS destination verification yourself. For other customers, require a trusted ownership check tied to their authenticated session, such as an independently verified one-time challenge. A typed phone number alone proves nothing. The CLI records the operator's attestation. It sends no OTP, reads no customer records and cannot verify a number by itself.

Run these commands in the same PowerShell window. Enter the verified number in E.164 form when prompted. The sandbox accepts a single configured test phone and never redirects another customer's messages to it.

```powershell
Set-Location -LiteralPath 'D:\chatttttgpt\FoodExpress'
$env:SMS_ENABLED = 'false'
$env:SMS_REGION = 'ap-south-2'
$env:SMS_TYPE = 'Transactional'
$env:SMS_SANDBOX_MODE = 'true'
$env:SMS_PRODUCTION_APPROVED = 'false'
$env:SMS_INDIA_ROUTE = 'international'
$secretPhone = Read-Host 'Verified test mobile including +91' -AsSecureString
$env:SMS_TEST_PHONE = [System.Net.NetworkCredential]::new('', $secretPhone).Password
$secretPhone.Dispose()
.\backend\.venv\Scripts\python.exe -B .\backend\manage_sms.py verify
if ($LASTEXITCODE -ne 0) { throw 'Verification was not recorded' }
$env:SMS_ENABLED = 'true'
.\start_cloud.ps1
```

Replace `international` with `dlt` and configure all approved templates before starting if using the registered local route. At the operator prompts, enter the existing customer email, the same verified mobile and then `VERIFIED` only after checking proof. Repeating `verify` replaces the previous pairing and invalidates its existing consents. Normally run it once per verified pairing. On subsequent starts set the same environment and skip the verification command while the grant is valid. The phone remains in the process environment until you close the shell or remove it. Keep the environment private.

## Manually check one order

1. Sign in at [customer login](http://127.0.0.1:5001/#login), add a dish and open checkout. The optional checkbox starts unchecked. It is disabled if the account or number is ineligible or the feature is off. Orders still work.
2. For a real test only, check **Send me order updates via SMS** and submit one COD order. This writes a real order and may send paid SMS and the existing administrator email. Check the administrator inbox independently. No re-submission is necessary.
3. Check the server for `sns_publish_accepted event=new_order` and `sms_publish_accepted event=PLACED`. These report API acceptance. Check the receiving handset separately for delivery. A timeout or missing message ID leaves delivery uncertain. Do not resubmit the order to retry a notification. Keep AWS SDK debug logging off and do not export or share phone-bearing provider records.
4. During actual fulfillment, the next supported events are Confirmed, Out for Delivery and Delivered. Preparing has no SMS. A valid cancellation produces Cancelled instead. Use **Stop SMS updates** on the customer's order page to withdraw consent for that order, even while SMS is paused. A message already submitted cannot be recalled. AWS opt-outs also block sending.
5. Stop the launcher with Ctrl+C. To pause SMS, set `$env:SMS_ENABLED = 'false'` and restart. To revoke a pairing independently of an order, run the following from the project root and enter the customer email privately.

```powershell
.\backend\.venv\Scripts\python.exe -B .\backend\manage_sms.py revoke
Remove-Item -LiteralPath Env:\SMS_TEST_PHONE -ErrorAction SilentlyContinue
```

## India templates and production approval

For domestic DLT routing, register the entity, approved sender header, telemarketer chains and each transaction template through the applicable DLT portal. In **AWS End User Messaging SMS > Registrations > Create registration**, choose the India sender ID form in Hyderabad. Provide the approved sender, principal entity and chain IDs, company details, consent workflow and sample templates. Select **Purchase or delivery notifications**. Wait for approval, then use the origination identity's resource policy to allow Amazon SNS. See [India registration](https://docs.aws.amazon.com/sms-voice/latest/userguide/registrations-sms-senderid-india.html), [AWS registration form](https://docs.aws.amazon.com/sms-voice/latest/userguide/registrations-sms-senderid-india-support.html) and [sharing an identity with SNS](https://docs.aws.amazon.com/sms-voice/latest/userguide/shared-resources.html).

Set `SMS_INDIA_ROUTE=dlt`, `SMS_SENDER_ID` (3-6 approved letters) and `SMS_ENTITY_ID`. For each row configure both the exact approved text and its matching template ID. Missing DLT values suppress that event. Templates are trusted server configuration only. Use transactional wording and match the approved spacing, punctuation and variable positions.

| Committed status | Text environment variable | Registration ID variable |
| --- | --- | --- |
| Pending | `SMS_TEMPLATE_PLACED` | `SMS_TEMPLATE_ID_PLACED` |
| Confirmed | `SMS_TEMPLATE_CONFIRMED` | `SMS_TEMPLATE_ID_CONFIRMED` |
| Out for Delivery | `SMS_TEMPLATE_DISPATCHED` | `SMS_TEMPLATE_ID_DISPATCHED` |
| Delivered | `SMS_TEMPLATE_DELIVERED` | `SMS_TEMPLATE_ID_DELIVERED` |
| Cancelled | `SMS_TEMPLATE_CANCELLED` | `SMS_TEMPLATE_ID_CANCELLED` |

Include `{order_id}` (full ID) or `{order_ref}` (the eight-character reference shown in the storefront). `{status}` is optional. Placement also requires `{total}` in INR and `{payment}`. Do not use personal data, marketing content or unapproved variables. The service limits message length conservatively to one part. It passes the sender, entity and template values as [SNS message attributes](https://docs.aws.amazon.com/sns/latest/dg/sms_sending-overview.html).

After a verified sandbox test, use **SNS > Mobile > Text messaging (SMS) > Account information > Exit SMS sandbox**. In AWS Support choose SNS Text Messaging, Hyderabad, General Limits and Exit SMS Sandbox. Supply the requested use case, expected volume and budget, examples, opt-in and withdrawal flow, and India registration details. Wait for [AWS production approval](https://docs.aws.amazon.com/sns/latest/dg/sns-sms-sandbox-moving-to-production.html) before changing the deployment. Review spending and destination restrictions separately.

In the approved production environment set `SMS_SANDBOX_MODE=false`, `SMS_PRODUCTION_APPROVED=true`, `SMS_ENABLED=true`, `SMS_REGION=ap-south-2` and `SMS_TYPE=Transactional`. Clear `SMS_TEST_PHONE`. Set the appropriate route. EC2 uses the application's existing production mode and instance role. Leave AWS keys and laptop profiles out of the deployment. The running service requires the AWS sandbox flag to match the configured mode, a valid ownership grant, consent and no provider opt-out for every publish.

## Operations and limits

* Each approved pairing expires after 90 days. Use one durable private SQLite file per deployment, shared by all workers on **one host**. The default is `backend/instance/sms.sqlite3`. For EC2 set `SMS_STORE` to an absolute path in a persistent private directory writable by the service account. Run the CLI with the same path and `SECRET_KEY` as Flask. Protect the directory, its backups and the environment. Never put it under the frontend. The store uses keyed phone digests, account and order IDs, grant IDs and timestamps. A lost store or changed key stops existing grants from working.
* A successful checkout with literal `sms_consent: true` enrolls only the original account's verified number. A changed phone cannot receive that order. The service rechecks the order owner before sending. Only the owner may call `DELETE /api/orders/<order_id>/sms` with the existing session and CSRF token. No public send endpoint exists.
* An atomic reservation allows one attempt per order event across restarts and concurrent workers. The limits are 8 per account or phone per rolling hour, 60 total per rolling hour and 200 total per rolling day. Failed attempts also consume capacity. These application limits are independent of AWS spending controls. The client uses a 2-second connect timeout and 3-second read timeout per SNS call, with a single attempt. The calls are synchronous, so slow services may delay the HTTP response. The order is already committed. A crash, outage, opt-out or rate limit can suppress a notification. There is no automatic resend or delivery guarantee.
* Before running multiple application hosts against the same orders, move this state to shared transactional storage. Do not copy active state between independent writers. For high-volume use, integrate a trusted automated ownership verification process and define retention for private records.
* Run the SMS suite from the project root using the following PowerShell commands. It uses temporary storage, mock database operations and stubbed SNS responses.

```powershell
Push-Location -LiteralPath .\backend
try {
    .\.venv\Scripts\python.exe -B -m unittest discover -s tests -p 'test_customer_sms.py'
} finally {
    Pop-Location
}
```
