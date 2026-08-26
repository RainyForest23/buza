#!/usr/bin/env bash
set -euo pipefail
ssh alienware bash -s <<'EOF'
set -euo pipefail
command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh
if [ ! -d ~/buza ]; then git clone https://github.com/RainyForest23/buza.git ~/buza; fi
cd ~/buza && git pull
~/.local/bin/uv python install 3.12
~/.local/bin/uv sync
sudo cp deploy/buza-daily.service deploy/buza-daily.timer deploy/buza-dashboard.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now buza-daily.timer buza-dashboard.service
systemctl list-timers buza-daily.timer --no-pager
EOF
