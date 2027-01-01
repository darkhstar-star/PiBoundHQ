#!/bin/sh
# Install the locally downloaded, preconfigured agent on a systemd Linux host.
set -eu
cd "$(dirname "$0")"
if [ "$(id -u)" -ne 0 ]; then
  echo "Run: sudo sh install-agent.sh"; exit 1
fi
command -v python3 >/dev/null || { echo "Python 3 is required."; exit 1; }
command -v systemctl >/dev/null || { echo "This installer requires systemd. See AGENT-START.txt for Docker."; exit 1; }
test -f agent.json || { echo "Missing agent.json. Download the bundle from PiBoundHQ."; exit 1; }
if ! id twinhole-agent >/dev/null 2>&1; then
  useradd --system --no-create-home --shell /usr/sbin/nologin twinhole-agent
fi
install -d -m 755 /opt/twinhole-agent
install -m 644 agent.py dnschecks.py LICENSE /opt/twinhole-agent/
install -m 600 -o twinhole-agent agent.json /etc/twinhole-agent.json
cat > /etc/systemd/system/twinhole-agent.service <<'UNIT'
[Unit]
Description=PiBoundHQ monitoring agent
After=network-online.target
Wants=network-online.target

[Service]
User=twinhole-agent
ExecStart=/usr/bin/python3 /opt/twinhole-agent/agent.py /etc/twinhole-agent.json
Restart=always
RestartSec=10
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable --now twinhole-agent
systemctl restart twinhole-agent
systemctl status twinhole-agent --no-pager
