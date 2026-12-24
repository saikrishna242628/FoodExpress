#!/usr/bin/env bash
# Run on the dedicated Ubuntu host, after update.sh. No AWS API calls.
set -Eeuo pipefail
[[ $EUID == 0 ]] || { echo 'Use sudo bash public-ip.sh ACTION' >&2; exit 1; }
exec 9>/run/foodexpress-release.lock
flock -n 9 || { echo 'Another deployment is active' >&2; exit 1; }
ip=16.113.193.181
root=/var/www/foodexpress-acme
config=/etc/foodexpress-acme
cert=$config/live/foodexpress-ip/fullchain.pem
tool=/opt/foodexpress-certbot
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
http=/etc/nginx/sites-enabled/foodexpress-ip-http
tls=/etc/nginx/sites-enabled/foodexpress-ip-tls
drop=/etc/systemd/system/foodexpress.service.d/60-public-ip.conf
timer=foodexpress-ip-renew
cb=("$tool/bin/certbot" --config-dir "$config" --work-dir /var/lib/foodexpress-acme --logs-dir /var/log/foodexpress-acme)
issue=(certonly --webroot --webroot-path "$root" --preferred-profile shortlived --cert-name foodexpress-ip --ip-address "$ip")
private_health() {
    curl --noproxy '*' --resolve localhost:8443:127.0.0.1 --cacert /etc/foodexpress/localhost.crt \
        -fsS --max-time 5 https://localhost:8443/api/health | grep -q production
}
wait_private() {
    local attempt
    for attempt in {1..30}; do
        if private_health 2>/dev/null; then return 0; fi
        sleep 1
    done
    echo 'Private Gunicorn health failed. Inspect journalctl -u foodexpress.' >&2
    return 1
}
reload() { nginx -t && systemctl reload nginx; }
set_http() {
    cat >"$http" <<EOF
server {
    listen 80;
    server_name $ip;
    if (\$host != $ip) { return 421; }
    access_log off;
    location ^~ /.well-known/acme-challenge/ { root $root; }
    location / { return $1; }
}
EOF
}
private_only() {
    rm -f -- "$tls" "$http"
    reload
    if [[ -f $drop ]]; then
        rm -f -- "$drop"
        systemctl daemon-reload
        systemctl restart foodexpress
    fi
    if [[ -f /etc/systemd/system/$timer.timer ]]; then
        systemctl disable --now "$timer.timer"
    fi
    wait_private
}
verify() {
    private_health
    # reload can return before new workers have bound the public socket.
    curl --noproxy '*' -fsS --retry 5 --retry-connrefused --retry-delay 1 --max-time 10 --connect-to "$ip:443:127.0.0.1:443" \
        "https://$ip/api/health" | grep -q production
    local redirect
    redirect=$(curl --noproxy '*' -sS --max-time 5 -o /dev/null -w '%{response_code} %{redirect_url}' \
        --connect-to "$ip:80:127.0.0.1:80" "http://$ip/api/health")
    [[ $redirect == "301 https://$ip/api/health" ]]
    openssl x509 -in "$cert" -noout -dates -checkend 86400
    systemctl is-active --quiet "$timer.timer"
    systemctl is-enabled --quiet "$timer.timer"
    echo 'PASS private tunnel, public TLS, HTTP redirect, certificate and renewal timer'
}
case "${1:-}" in
prepare)
    private_health
    [[ ! -e /etc/nginx/sites-enabled/foodexpress-http && ! -e $tls ]] ||
        { echo 'Domain site or public HTTPS already configured. Inspect before continuing.' >&2; exit 1; }
    install -d -m 0755 "$root/.well-known/acme-challenge"
    install -d -m 0700 "$config" /var/lib/foodexpress-acme /var/log/foodexpress-acme
    python3 -m venv "$tool"
    "$tool/bin/python" -m pip --isolated install --upgrade 'certbot>=5.4,<6'
    "$tool/bin/python" -m pip check
    "${cb[@]}" --version
    set_http 404
    reload
    echo foodexpress-ip-ready > "$root/.well-known/acme-challenge/foodexpress-test"
    echo "Check http://$ip/.well-known/acme-challenge/foodexpress-test from outside EC2."
    ;;
issue)
    private_health
    [[ -f $http && ! -e $tls ]] || { echo 'Run prepare first. For renewals use renew-test.' >&2; exit 1; }
    # Interactive registration allows the operator to review the subscriber agreement.
    "${cb[@]}" "${issue[@]}" --dry-run
    "${cb[@]}" "${issue[@]}" --keep-until-expiring
    openssl x509 -in "$cert" -noout -dates -ext subjectAltName
    ;;
enable)
    private_health
    [[ -f $http && ! -e $tls ]] || { echo 'Expected prepared HTTP site only.' >&2; exit 1; }
    openssl x509 -in "$cert" -noout -checkend 86400
    openssl x509 -in "$cert" -noout -ext subjectAltName | grep -Fq "IP Address:$ip"
    install -d -m 0755 "$(dirname "$drop")" "$config/renewal-hooks/deploy"
    cat >"$config/renewal-hooks/deploy/foodexpress" <<'EOF'
#!/bin/sh
set -eu
/usr/sbin/nginx -t
/usr/bin/systemctl reload nginx
EOF
    chmod 0755 "$config/renewal-hooks/deploy/foodexpress"
    cat >"/etc/systemd/system/$timer.service" <<EOF
[Unit]
Description=Renew FoodExpress short-lived IPv4 certificate
Wants=network-online.target
After=network-online.target nginx.service
[Service]
Type=oneshot
ExecStart=$tool/bin/certbot renew --config-dir $config --work-dir /var/lib/foodexpress-acme --logs-dir /var/log/foodexpress-acme --cert-name foodexpress-ip --quiet
EOF
    cat >"/etc/systemd/system/$timer.timer" <<EOF
[Unit]
Description=Check FoodExpress certificate every six hours
[Timer]
OnCalendar=*-*-* 00,06,12,18:00:00
Persistent=true
RandomizedDelaySec=900
[Install]
WantedBy=timers.target
EOF
    trap 'echo "Activation failed. Restoring private mode." >&2; private_only' ERR
    printf '[Service]\nEnvironment=FOODEXPRESS_PUBLIC_IP=%s\n' "$ip" >"$drop"
    systemctl daemon-reload
    systemctl enable --now "$timer.timer"
    systemctl restart foodexpress
    install -m 0644 "$here/nginx-ip.conf" "$tls"
    set_http '301 https://16.113.193.181$request_uri'
    reload
    rm -f -- "$root/.well-known/acme-challenge/foodexpress-test"
    wait_private
    verify
    trap - ERR
    ;;
verify) verify ;;
renew-test)
    [[ -f $tls && -f $config/renewal/foodexpress-ip.conf ]] ||
        { echo 'Enable the issued IP certificate before testing renewal.' >&2; exit 1; }
    "${cb[@]}" renew --cert-name foodexpress-ip --dry-run --run-deploy-hooks
    verify
    ;;
disable) private_only ;;
*) echo 'Use prepare, issue, enable, verify, renew-test or disable' >&2; exit 2 ;;
esac
