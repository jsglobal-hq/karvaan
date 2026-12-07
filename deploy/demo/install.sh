#!/bin/bash
# Install the Karvaan public demo on an Ubuntu / Debian server that already runs Caddy.
#   sudo bash install.sh demo.example.com
# Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).
set -euo pipefail
NAME=${1:?give the web address, e.g. demo.example.com}
HERE=$(cd "$(dirname "$0")" && pwd)
command -v git >/dev/null || apt-get install -y -q git
id karvaan >/dev/null 2>&1 || useradd --system --home-dir /opt/karvaan --shell /usr/sbin/nologin karvaan
install -d -o karvaan -g karvaan /opt/karvaan
if [ -d /opt/karvaan/app/.git ]; then runuser -u karvaan -- git -C /opt/karvaan/app pull -q --ff-only
else runuser -u karvaan -- git clone -q --depth 50 https://github.com/jsglobal-hq/karvaan.git /opt/karvaan/app; fi
install -m 644 "$HERE"/karvaan-demo.service "$HERE"/karvaan-demo-refresh.service "$HERE"/karvaan-demo-refresh.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now karvaan-demo.service karvaan-demo-refresh.timer
C=/etc/caddy/Caddyfile
if ! grep -q "^$NAME {" $C; then
  cp $C $C.before-karvaan
  sed "s/demo.example.com/$NAME/" "$HERE"/Caddyfile.example | grep -v '^#' >> $C
  if caddy validate --config $C --adapter caddyfile >/dev/null 2>&1; then systemctl reload caddy
  else cp $C.before-karvaan $C; echo "Caddy did not accept the new block; the old file is back"; exit 1; fi
fi
sleep 3
echo "demo: $(systemctl is-active karvaan-demo) | local page: $(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8711/)"
