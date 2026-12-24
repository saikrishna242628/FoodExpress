#!/usr/bin/env bash
set -Eeuo pipefail
[[ $EUID == 0 ]] || { echo 'Use sudo bash deployment/ec2/install.sh' >&2; exit 1; }
source /etc/os-release
[[ $ID == ubuntu && $VERSION_ID == 24.04 && $(uname -m) == x86_64 ]] ||
    { echo 'Expected Ubuntu Server 24.04 x86_64' >&2; exit 1; }
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends ca-certificates curl openssl python3 python3-venv nginx certbot util-linux
if ! id -u foodexpress >/dev/null 2>&1; then
    useradd --system --user-group --home-dir /nonexistent --no-create-home --shell /usr/sbin/nologin foodexpress
fi
[[ $(id -u foodexpress) != 0 && $(id -gn foodexpress) == foodexpress ]] ||
    { echo 'Expected dedicated non-root foodexpress user and group' >&2; exit 1; }
install -d -m 0755 /opt/foodexpress /opt/foodexpress/releases /var/www/foodexpress-acme
install -d -o foodexpress -g foodexpress -m 0700 /var/lib/foodexpress
install -d -o root -g root -m 0700 /etc/foodexpress
# Only disable Ubuntu's stock site symlink, never delete a custom site.
if [[ -L /etc/nginx/sites-enabled/default && $(readlink -f /etc/nginx/sites-enabled/default) == /etc/nginx/sites-available/default ]]; then
    unlink /etc/nginx/sites-enabled/default
fi
if [[ -e /etc/nginx/conf.d/foodexpress.conf ]]; then
    echo 'Review the legacy /etc/nginx/conf.d/foodexpress.conf before installing.' >&2
    exit 1
fi
bash "$here/update.sh" --install
