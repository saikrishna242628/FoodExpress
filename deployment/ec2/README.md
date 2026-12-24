# FoodExpress on Ubuntu 24.04 LTS

This bundle targets a dedicated x86_64 t3.micro in Hyderabad. Complete the private test first. The installer does not launch an instance, attach a role, edit a security group, create tables, seed records, send test email or change AWS billing. The verification commands on EC2 use real STS and DynamoDB reads. The live storefront can write real records and send the existing administrator email when a customer completes checkout.

## Server prerequisites

* Use Ubuntu Server 24.04 LTS, x86_64, user `ubuntu`, encrypted persistent storage and the existing instance profile for `FoodExpress-EC2-Role` in `ap-south-2`. Require IMDSv2. Allow outbound DNS and HTTPS to Ubuntu repositories, PyPI, STS, DynamoDB and SNS. The Ubuntu apt mirrors may also need outbound HTTP. Never copy a laptop profile, access keys, Windows .env, development venv or local database to EC2.
* Use a dedicated server. The installer disables the default Ubuntu site symlink. Review any existing sites or previous installation first. Start with inbound TCP 22 only from your own IP. Keep TCP 5000, 5001, 8000 and 8443 closed to the internet. Verify the SSH host key fingerprint independently at first connection.
* The production role needs the existing data operations on FoodItems, Users and Orders, including the Orders UserOrdersIndex query. Checkout depends on conditional checks of FoodItems, a put on Orders and an update on Users. The runtime also uses reads, scans and the applicable profile, cart and admin writes. The verifier tries DescribeTable on the three tables and warns if denied. It can still test runtime reads without that permission. No table management permissions are needed. Keep `sns:Publish` scoped to the existing `arn:aws:sns:ap-south-2:444117264787:FoodOrderNotifications` topic. No direct SMS permission is needed. Review [instance roles](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/iam-roles-for-amazon-ec2.html) and [transaction permissions](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/transaction-apis-iam.html) with the AWS administrator if access is denied.
* Boto3 uses its default session. Production ignores dotenv, disables shared credential files, rejects explicit profiles or keys and checks for the `iam-role` credential provider. At each service start [STS GetCallerIdentity](https://docs.aws.amazon.com/cli/latest/reference/sts/get-caller-identity.html) must identify the expected role and account. No production AWS CLI installation is required.

## 1. Package and upload from Windows

Use the project checkout. The PowerShell wrapper uses the project's Python or a system Python 3.12 installation. It selects the runtime sources, frontend files and EC2 configuration explicitly. Add any future new runtime filenames to `deployment/ec2/bundle.py`. It normalizes text to LF and verifies the generated ZIP. Keep the SSH key outside the project.

```powershell
Set-Location -LiteralPath 'D:\chatttttgpt\FoodExpress'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\deployment\package_ec2.ps1
if ($LASTEXITCODE -ne 0) { throw 'Packaging failed' }
$Key = Read-Host 'Full path to your EC2 private key file'
$Server = Read-Host 'EC2 public IPv4 or DNS name'
$Target = "ubuntu@$Server"
$Hash = (Get-FileHash -LiteralPath .\FoodExpress-EC2.zip -Algorithm SHA256).Hash.ToLowerInvariant()
Write-Output $Hash
scp.exe -i "$Key" .\FoodExpress-EC2.zip "$($Target):FoodExpress-EC2.zip"
if ($LASTEXITCODE -ne 0) { throw 'Upload failed' }
ssh.exe -i "$Key" -o ExitOnForwardFailure=yes -L 127.0.0.1:8443:127.0.0.1:8443 $Target
```

If you already have the inspected ZIP, start at `$Key`. Retain the local SHA-256 value for the next step. Never upload your private key.

## 2. Verify and install on Ubuntu

At the SSH shell, paste the hash printed by PowerShell when prompted. The ZIP contains `backend/`, `frontend/` and `deployment/` at its root. Extract into a new directory for each release.

```bash
set -e
cd "$HOME"
read -r -p 'Expected SHA-256 from PowerShell: ' expected
printf '%s  %s\n' "$expected" FoodExpress-EC2.zip | sha256sum --check -
stage=$(mktemp -d "$HOME/foodexpress.XXXXXXXX")
python3 -m zipfile -e FoodExpress-EC2.zip "$stage"
cd "$stage"
sha256sum --check --quiet deployment/ec2/SHA256SUMS
sudo bash deployment/ec2/install.sh
sudo bash /opt/foodexpress/deployment/ec2/verify.sh
sudo openssl x509 -in /etc/foodexpress/localhost.crt -noout -fingerprint -sha256
```

Use the standard Ubuntu Server image with Python 3. If Python is absent, first run `sudo apt-get update && sudo apt-get install -y python3`. A failed command with `set -e` can close the SSH session. Reconnect before troubleshooting.

The installer creates a system user `foodexpress`, Nginx, Certbot and a Python virtual environment per release. It uses Linux runtime dependencies, checks them and records the resolved versions in `installed.txt`. The service runs `app:app` from `/opt/foodexpress/backend` with one Gunicorn gthread worker and two threads, bound to `127.0.0.1:8000`. Nginx is the only trusted proxy. systemd enables boot startup and restarts the service after failures.

Paths that must survive updates include the following.

| Path | Purpose |
| --- | --- |
| `/etc/foodexpress/production.env` | Root-only 0600 settings and a random server-generated secret. Back it up securely. Never print or source this file in a shared terminal. |
| `/etc/foodexpress/localhost.key` and `localhost.crt` | Private tunnel TLS material generated once. Only the certificate is public. |
| `/var/lib/foodexpress/` | Service-owned private state. Existing `sms.sqlite3` is preserved. SMS remains disabled. |
| `/opt/foodexpress/releases/` | Root-owned code, venv and manifest per release. |
| `/opt/foodexpress/current` and `previous` | Active and rollback links. The backend, frontend and deployment aliases follow current. |

Do not run the legacy port-5000 installer. If a legacy installation exists, preserve its private configuration and state separately before migrating. The scripts refuse unmanaged application directories or an unexpected legacy secret file. Rerunning the installer creates another checked release while retaining the existing server settings. Use the update procedure for routine changes.

## 3. Private HTTPS test through the SSH tunnel

Keep the SSH session open. Open [the health endpoint](https://localhost:8443/api/health) and [the storefront](https://localhost:8443/). Use exactly `localhost` and port 8443 for the browser origin. If prompted about the self-signed certificate, inspect its SHA-256 fingerprint and compare it with the authenticated SSH output before accepting it for this test site. Stop if the fingerprints differ. Avoid disabling certificate checks globally. A private TLS certificate is valid for 365 days. Public DNS and a public certificate are unnecessary at this stage.

The expected health response includes `environment` set to `production`. Check [sign-in](https://localhost:8443/#login), menu images and static files. Both administrator and customer accounts use this same login page. The server uses a Secure, HttpOnly, SameSite=Lax host-only cookie. It checks the configured host and matching browser origin and requires the existing session CSRF token on mutations. A direct HTTP test cannot exercise secure cookies. The service uses the real AWS database even in tunnel mode.

The verifier checks package integrity, dependency imports, role identity, DynamoDB access, the index, CSRF cookie settings, Gunicorn, Nginx and all 60 menu images. An optional schema warning means the account lacks metadata visibility. Successful verification does not demonstrate write or email permissions. Do not submit orders just to check server health. The normal placement notification still runs after a successful order transaction.

## 4. Optional public HTTPS\n\nFor **16.113.193.181** follow [the IP-only runbook](PUBLIC_IP.md) instead of the domain steps below. The IP workflow keeps the SSH tunnel active.

Only proceed after private verification. Use an existing domain you control and an IPv4 A record pointing at the instance. This configuration listens on IPv4. Do not publish an unsupported AAAA record. Arrange TCP 80 for the HTTP challenge and TCP 443 for public HTTPS. Keep SSH restricted. Confirm DNS and the correct host before requesting a real certificate.

On Ubuntu, start the challenge-only site. It returns 404 outside the challenge path while the app stays private. The second command obtains a certificate through [Certbot webroot](https://eff-certbot.readthedocs.io/en/stable/using.html). Review the terms when prompted. Use the exact same lower-case hostname throughout.

```bash
set -e
read -r -p 'Public hostname without https:// or a path: ' domain
read -r -p 'Certificate contact email: ' contact
sudo bash /opt/foodexpress/deployment/ec2/update.sh --acme "$domain"
sudo certbot certonly --webroot -w /var/www/foodexpress-acme --cert-name "$domain" -d "$domain" --email "$contact"
sudo bash /opt/foodexpress/deployment/ec2/update.sh --https "$domain"
sudo install -d -m 0755 /etc/letsencrypt/renewal-hooks/deploy
printf '%s\n' '#!/bin/sh' 'nginx -t && systemctl reload nginx' | sudo tee /etc/letsencrypt/renewal-hooks/deploy/foodexpress-nginx >/dev/null
sudo chmod 0755 /etc/letsencrypt/renewal-hooks/deploy/foodexpress-nginx
sudo systemctl enable --now certbot.timer
sudo certbot renew --dry-run
sudo bash /opt/foodexpress/deployment/ec2/verify.sh
curl -fsS "https://$domain/api/health"
curl -I "http://$domain/"
```

The switch updates only the origin setting in the production environment, selects the public certificate, replaces the private listener with HTTPS on port 443 and redirects other HTTP requests. It retains the webroot for renewal. Test public DNS, certificate validity, images and the login page from another network. Sign in again on the new origin.

## 5. Routine updates and rollback

Build and upload a fresh ZIP from Windows using step 1. For a public server use `ssh.exe -i "$Key" $Target` without the tunnel. In Ubuntu use a fresh extraction directory again.

```bash
set -e
cd "$HOME"
read -r -p 'Expected SHA-256 from PowerShell: ' expected
printf '%s  %s\n' "$expected" FoodExpress-EC2.zip | sha256sum --check -
stage=$(mktemp -d "$HOME/foodexpress.XXXXXXXX")
python3 -m zipfile -e FoodExpress-EC2.zip "$stage"
cd "$stage"
sha256sum --check --quiet deployment/ec2/SHA256SUMS
sudo bash deployment/ec2/update.sh
sudo bash /opt/foodexpress/deployment/ec2/verify.sh
```

The update stages a separate release and venv first. Activation briefly restarts Gunicorn. An activation error attempts to restore the previous code, unit and proxy configuration. If verification after activation fails, inspect logs and use the following commands to return to the prior successful release. Rollback requires an earlier release and does not undo DynamoDB changes or rotate secrets. It retains the current public or private origin.

```bash
readlink -f /opt/foodexpress/current
readlink -f /opt/foodexpress/previous
sudo bash /opt/foodexpress/deployment/ec2/update.sh --rollback
sudo bash /opt/foodexpress/deployment/ec2/verify.sh
```

Keep sufficient disk space for the current, prior and staged releases. No installer removes old release directories, customer data or private settings. Retain a reviewed previous ZIP and an encrypted configuration backup in case the first installation needs recovery.

## 6. Operation and troubleshooting

```bash
sudo systemctl status foodexpress nginx --no-pager
sudo systemctl is-enabled foodexpress nginx
sudo journalctl -u foodexpress -n 100 --no-pager
sudo journalctl -u foodexpress -f
sudo tail -n 50 /var/log/nginx/error.log
sudo ss -ltnp
free -h
df -h /opt
sudo nginx -t
sudo systemctl restart foodexpress
sudo nginx -t && sudo systemctl reload nginx
sudo bash /opt/foodexpress/deployment/ec2/verify.sh
```

Use Ctrl+C to exit live log following. Keep logs private and redact any customer, request or credential details before sharing.

| Symptom | Check |
| --- | --- |
| SSH fails | Confirm the host, key, ubuntu user, inbound SSH source and outgoing network. If 8443 is already in use, stop the older tunnel and reconnect. |
| 502 or failed service | Inspect the journal. Confirm the release venv, systemd user, port 8000 and role preflight. Do not expose Gunicorn publicly. |
| Instance role unavailable or wrong identity | Confirm the instance profile, expected account and role, IMDSv2 access, DNS, time and regional STS connectivity. Do not add permanent keys. |
| 400 host or 403 origin/CSRF | Use the exact configured HTTPS address via Nginx. Refresh the page and sign in after an origin change. Keep the proxy and cookie protection enabled. |
| 503 or AccessDenied | Check role access, region, table names and UserOrdersIndex. For checkout inspect the sanitized failed action, including ConditionCheckItem on FoodItems. No automatic IAM edits are made. |
| Missing assets or checksum mismatch | Rebuild the ZIP from the source repository, check exact filename case and extract to a fresh directory. Do not edit an active release in place. |
| No administrator email | Confirm the existing topic, confirmed subscription and scoped publish permission. `sns_publish_accepted` records SNS acceptance. Check the inbox separately. Do not replay paid or real orders for diagnostics. |
| TLS issuance or renewal fails | Verify DNS, TCP 80, webroot and certificate name. Run `sudo certbot certificates` and `sudo nginx -t`. |
| Memory pressure | Inspect `free -h` and `sudo journalctl -k --grep='Out of memory'`. Keep one worker until actual load and memory usage are measured. |
