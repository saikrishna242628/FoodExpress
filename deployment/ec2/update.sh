#!/usr/bin/env bash
set -Eeuo pipefail
[[ $EUID == 0 ]] || { echo 'Use sudo bash deployment/ec2/update.sh' >&2; exit 1; }
[[ -d /etc/foodexpress && -d /opt/foodexpress/releases ]] ||
    { echo 'Run install.sh first' >&2; exit 1; }
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
exec flock -n /run/foodexpress-release.lock /usr/bin/python3 -I -B "$here/release.py" "$@"
