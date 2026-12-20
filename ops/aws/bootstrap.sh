#!/bin/sh
# First-boot setup of the worker server (Amazon Linux 2023). Pass this file as the instance's user data, or run it
# once as root. Safe to run again. It installs the code from GitHub main, but does NOT start the worker unless the
# secrets already exist in Parameter Store (the unit fails at fetch-env.sh until they do, and retries every 10 s).
#
# After it runs:  sudo systemctl status kirana-worker   and   journalctl -u kirana-worker -f
set -eu

REPO_URL=${KIRANA_REPO_URL:-https://github.com/VeryVarg/paytm_hackathon.git}
HOME_DIR=/opt/kirana
APP=$HOME_DIR/app

dnf install -y git python3.12 >/dev/null

id kirana >/dev/null 2>&1 || useradd --system --create-home --home-dir "$HOME_DIR" kirana

if [ ! -d "$APP/.git" ]; then
  sudo -u kirana git clone --quiet "$REPO_URL" "$APP"
else
  sudo -u kirana git -C "$APP" pull --quiet --ff-only
fi

[ -d "$APP/.venv" ] || sudo -u kirana python3.12 -m venv "$APP/.venv"
sudo -u kirana "$APP/.venv/bin/pip" install --quiet --upgrade pip
sudo -u kirana "$APP/.venv/bin/pip" install --quiet -r "$APP/requirements.txt"
sudo -u kirana mkdir -p "$APP/data/cache"

chmod 755 "$APP/ops/aws/fetch-env.sh" "$APP/ops/aws/deploy.sh"
install -m 644 "$APP/ops/aws/kirana-worker.service" /etc/systemd/system/kirana-worker.service
systemctl daemon-reload
systemctl enable --now kirana-worker
echo "kirana-worker installed and enabled"
