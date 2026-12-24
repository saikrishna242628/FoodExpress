#!/usr/bin/env bash
set -Eeuo pipefail
[[ $EUID == 0 ]] || { echo 'Use sudo bash verify.sh' >&2; exit 1; }
base=/opt/foodexpress
python=$base/backend/.venv/bin/python
settings=/etc/foodexpress/production.env
[[ $(stat -c '%U:%G:%a' "$settings") == root:root:600 ]] || { echo 'Expected root:root 0600 production.env' >&2; exit 1; }
nginx -t
for service in nginx foodexpress; do
    systemctl is-enabled --quiet "$service" && systemctl is-active --quiet "$service" ||
        { echo "$service is disabled or inactive" >&2; exit 1; }
done
runuser -u foodexpress -- "$python" -B -m pip check
runuser -u foodexpress -- "$python" -B -c 'import gunicorn, flask, boto3, email_validator, dotenv, tzdata'
systemd-run --quiet --collect --wait --pipe --uid=foodexpress --gid=foodexpress \
    --property="EnvironmentFile=$settings" --property="WorkingDirectory=$base/backend" \
    "$python" -B "$base/deployment/ec2/verify.py"
origin=$(sed -n 's/^FOODEXPRESS_ORIGIN=//p' "$settings")
authority=$(printf '%s' "$origin" | cut -d/ -f3)
curl -fsS --noproxy '*' --max-time 10 -H "Host: $authority" -H 'X-Forwarded-Proto: https' \
    http://127.0.0.1:8000/api/health | grep -q production
echo 'PASS Gunicorn health'
if [[ $origin == https://localhost:8443 ]]; then
    tls=(--resolve localhost:8443:127.0.0.1 --cacert /etc/foodexpress/localhost.crt)
else
    tls=(--resolve "$authority:443:127.0.0.1")
fi
get() { curl --noproxy '*' -fsS --max-time 15 "${tls[@]}" "$origin$1"; }
get /api/health | grep -q production
get / >/dev/null
get /static/js/api.js >/dev/null
get /static/css/shop.css >/dev/null
count=0
while IFS= read -r name; do
    get "/static/assets/images/$name" >/dev/null
    count=$((count+1))
done < <("$python" -B -c 'import json;print("\n".join(json.load(open("/opt/foodexpress/backend/photos.json")).values()))')
[[ $count -eq 60 ]] || { echo 'Expected 60 WebPs' >&2; exit 1; }
echo 'PASS Nginx HTTPS, health, storefront, JS, CSS and 60 WebPs'
echo 'No DynamoDB writes or SNS publishing tested.'
