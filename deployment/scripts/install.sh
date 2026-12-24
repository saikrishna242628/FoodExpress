#!/bin/bash
set -euo pipefail
cd /opt/foodexpress/backend
sudo apt-get update
sudo apt-get install -y python3-venv nginx certbot
id foodexpress >/dev/null 2>&1 || sudo useradd --system --no-create-home --shell /usr/sbin/nologin foodexpress
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt gunicorn
sudo install -m 644 ../deployment/systemd/foodexpress.service /etc/systemd/system/
sudo systemctl daemon-reload
