#!/usr/bin/env bash
# 서버에 sudo 비밀번호 프롬프트가 뜰 수 있음(-t로 TTY 할당);
# 이 스크립트는 원격의 기본 브랜치를 배포하므로 실행 전 main에 머지·푸시 필요.
set -euo pipefail
ssh -t alienware bash -s <<'EOF'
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
