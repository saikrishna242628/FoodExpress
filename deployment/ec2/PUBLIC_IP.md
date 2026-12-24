# Public HTTPS at 16.113.193.181

Use this procedure on the existing private deployment. Do not run the domain-only `--acme` or `--https` options. Keep an SSH session open. No DNS record, Elastic IP or AWS CLI profile is needed. Check the EC2 console before proceeding. The instance's current public IPv4 **must** still be 16.113.193.181. An auto-assigned address can [change on stop/start](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/Stop_Start.html). If it changes, disable this site, update the address in the configuration, scripts and tests, then obtain a new matching certificate. Avoid publishing an address you no longer control.

[Let's Encrypt IP certificates](https://letsencrypt.org/2026/03/11/shorter-certs-certbot) last about six days. This procedure uses Certbot 5.4 or newer, HTTP-01 webroot validation and the shortlived profile. It retains the existing localhost certificate, port 8443 tunnel, environment file, IAM role, data and administrator notifications. SMS remains off. A new public origin requires a fresh sign-in. Existing account session rules still apply. Public users can create real orders and trigger real notification and traffic charges. No billing changes are included.

## 1. Upload the new ZIP

In PowerShell, use the already prepared ZIP. Run `.\deployment\package_ec2.ps1` first only if rebuilding from the project source.

```powershell
Set-Location -LiteralPath 'D:\chatttttgpt\FoodExpress'
$Key = Read-Host 'Full path to your EC2 PEM file'
$Target = 'ubuntu@16.113.193.181'
(Get-FileHash .\FoodExpress-EC2.zip -Algorithm SHA256).Hash.ToLowerInvariant()
scp.exe -i "$Key" .\FoodExpress-EC2.zip "$($Target):FoodExpress-IP.zip"
if ($LASTEXITCODE -ne 0) { throw 'Upload failed' }
ssh.exe -i "$Key" $Target
```

Verify the SSH host key. The existing tunnel can remain open in its own window.

## 2. Update privately and prepare the HTTP challenge

Use the hash printed in PowerShell. The update stages a release, keeps the previous one for rollback and briefly restarts Gunicorn. Use the existing server's update workflow. No reinstall, migration or secret change is necessary.

```bash
set -e
cd "$HOME"
read -r -p 'SHA-256 from PowerShell: ' expected
printf '%s  %s\n' "$expected" FoodExpress-IP.zip | sha256sum --check -
stage=$(mktemp -d "$HOME/foodexpress-ip.XXXXXXXX")
python3 -m zipfile -e FoodExpress-IP.zip "$stage"
cd "$stage"
sha256sum --check --quiet deployment/ec2/SHA256SUMS
sudo bash deployment/ec2/update.sh
sudo bash /opt/foodexpress/deployment/ec2/verify.sh
sudo bash /opt/foodexpress/deployment/ec2/public-ip.sh prepare
sudo ufw status
```

If UFW is active, preserve your SSH rule and allow `sudo ufw allow 80/tcp` and `sudo ufw allow 443/tcp`. Leave inactive UFW inactive. Check for other services using 80 or 443 with `sudo ss -ltnp`. This setup expects the dedicated FoodExpress server and default IPv4 TLS listener, since IP clients can omit SNI.

## 3. Security group and reachability

In the Hyderabad console open **EC2 → Instances → your instance → Security**. Review all attached security groups. Choose the appropriate existing group and open **Inbound rules → Edit inbound rules**. Confirm it is not shared with unrelated instances before widening access. Keep TCP 22 restricted to your trusted source IP. Add HTTP TCP 80 and HTTPS TCP 443, each from **Anywhere-IPv4** (`0.0.0.0/0`). Save. No public rules for 5000, 5001, 8000 or 8443 are needed. No IPv6 or extra outbound rules are needed if the existing group allows outbound DNS and HTTPS. [AWS security group rules](https://docs.aws.amazon.com/vpc/latest/userguide/security-group-rules.html) apply across attached groups.

From a separate Windows PowerShell window run the following. Expect only `foodexpress-ip-ready`. Do not proceed on timeout or a different response. Check the current IP, security group, routing, network ACL and firewall.

```powershell
curl.exe --noproxy "*" -fsS http://16.113.193.181/.well-known/acme-challenge/foodexpress-test
```

## 4. Issue, activate and test

On Ubuntu run each command after the preceding one succeeds. Issuance contacts Let's Encrypt and may request a contact email and agreement to its terms. The helper runs staging validation before the production request. Do not repeatedly request new certificates when diagnosing errors.

```bash
sudo bash /opt/foodexpress/deployment/ec2/public-ip.sh issue
sudo bash /opt/foodexpress/deployment/ec2/public-ip.sh enable
sudo bash /opt/foodexpress/deployment/ec2/public-ip.sh renew-test
sudo bash /opt/foodexpress/deployment/ec2/public-ip.sh verify
sudo systemctl list-timers foodexpress-ip-renew.timer
```

From Windows confirm the public IP is reachable without a tunnel or certificate warning. Verify a 301 redirect to the same path, production health and the original private storefront. Do not bypass TLS errors.

```powershell
curl.exe --noproxy "*" -I http://16.113.193.181/api/health
curl.exe --noproxy "*" -fsS https://16.113.193.181/api/health
curl.exe --noproxy "*" -I https://16.113.193.181/
```

Public login is at [FoodExpress login](https://16.113.193.181/#login). The existing tunnel continues at [private HTTPS](https://localhost:8443/). Host-only Secure, HttpOnly, SameSite=Lax cookies and CSRF checks remain in effect on both origins. Only the ACME path bypasses the HTTP redirect. Keep port 80 open for renewals.

## 5. Renewal and recovery

The isolated Certbot environment lives under `/opt/foodexpress-certbot`. Its private state is in `/etc/foodexpress-acme`, separate from Ubuntu's older Certbot installation. The systemd timer checks every six hours with up to 15 minutes of jitter and catches up after downtime. Certbot only renews when due. A successful renewal tests Nginx configuration and reloads the certificate. The [Certbot renewal test](https://eff-certbot.readthedocs.io/en/stable/using.html#renewing-certificates) uses staging and exercises the deploy hook. Monitor the actual served certificate and the journal daily. The first successful real renewal must be observed separately.

```bash
sudo journalctl -u foodexpress-ip-renew.service -n 60 --no-pager
sudo nginx -t
sudo systemctl status foodexpress-ip-renew.timer --no-pager
sudo openssl x509 -in /etc/foodexpress-acme/live/foodexpress-ip/fullchain.pem -noout -dates -ext subjectAltName
sudo bash /opt/foodexpress/deployment/ec2/public-ip.sh verify
```

If validation fails, check public HTTP reachability, system time, the current public IP and `sudo nginx -T` locally. Do not publish logs or keys. For future updates keep the IP-capable code and run both verification scripts. To return to private access, run the following **before** rolling back to an older release.

```bash
sudo bash /opt/foodexpress/deployment/ec2/public-ip.sh disable
sudo bash /opt/foodexpress/deployment/ec2/verify.sh
```

This removes only the dedicated public site and IP service override, stops its timer and retains the certificate files. Close the added 80/443 security group rules if no longer needed. If you also need to revert the software, use `sudo bash /opt/foodexpress/deployment/ec2/update.sh --rollback`. The rollback requires a previous successful release.
