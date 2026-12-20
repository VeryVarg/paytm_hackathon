#!/bin/sh
# Updates the worker on the server to the latest main and restarts it. Run on the server as root:
#
#   sudo /opt/kirana/app/ops/aws/deploy.sh
#
# Always restarts: a running Python process keeps its old code in memory, and a stale worker overwrites good
# rows with old text. Safe to run when nothing changed.
set -eu

APP=/opt/kirana/app
RUN_AS="sudo -u kirana"

cd "$APP"
$RUN_AS git fetch --quiet origin
before=$($RUN_AS git rev-parse --short HEAD)
$RUN_AS git merge --ff-only origin/main
after=$($RUN_AS git rev-parse --short HEAD)
$RUN_AS "$APP/.venv/bin/pip" install --quiet -r requirements.txt

# The unit file lives in the repo; pick up a changed one.
install -m 644 "$APP/ops/aws/kirana-worker.service" /etc/systemd/system/kirana-worker.service
systemctl daemon-reload
systemctl restart kirana-worker
sleep 3
systemctl --no-pager --lines=5 status kirana-worker || true
echo "deployed $before -> $after"
