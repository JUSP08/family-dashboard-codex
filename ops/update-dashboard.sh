#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

for command_name in git npm curl ss python3 systemctl; do
  command -v "$command_name" >/dev/null 2>&1 || {
    echo "Missing required command: $command_name" >&2
    exit 1
  }
done

if [ "$(git branch --show-current)" != main ]; then
  echo "Deploy from main only." >&2
  exit 1
fi

if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
  echo "Tracked source files have local changes. Commit or review them before updating:" >&2
  git status --short
  exit 1
fi

echo "Fetching the latest dashboard source..."
git fetch --prune origin

if ! git merge-base --is-ancestor HEAD origin/main; then
  echo "This checkout cannot fast-forward to origin/main." >&2
  echo "Use docs/UBUNTU_DEPLOY.md for the one-time history-rewrite procedure." >&2
  exit 1
fi

test -s "$HOME/.config/family-dashboard-school-email/dashboard-settings.json" || {
  echo "Missing private dashboard settings" >&2
  exit 1
}
unit=family-dashboard.service
systemctl --user is-active --quiet "$unit" || { echo "Managed dashboard must be active"; exit 1; }
owner=$(systemctl --user show -p MainPID --value "$unit")
[[ "$owner" =~ ^[1-9][0-9]*$ ]] || exit 1
ss -ltnp 'sport = :8099' | grep -Fq "pid=$owner," || { echo "Dashboard owner mismatch"; exit 1; }
python3 - <<'PY'
import json, urllib.request, datetime, zoneinfo
now=datetime.datetime.now(zoneinfo.ZoneInfo("America/New_York"))
if now.weekday()<5 and 445 <= now.hour*60+now.minute < 455:
    raise SystemExit("Morning briefing window")
with urllib.request.urlopen('http://127.0.0.1:8099/api/bus-alerts',timeout=4) as r:
    state=json.load(r)
if not state.get('connected') or 'active' not in state or state['active'] or state.get('warnings'):
    raise SystemExit('Bus monitor is busy or uncertain')
PY
systemctl --user stop "$unit"
trap 'systemctl --user start "$unit"' EXIT

timestamp="$(date +%Y%m%d-%H%M%S)"
backup_dir="$HOME/family-dashboard-backups/$timestamp"
mkdir -p "$backup_dir"

live_db=backend/backend/data/family_dashboard.db
test -s "$live_db" || { echo "Expected live DB missing"; exit 1; }
backend/.venv/bin/python - "$live_db" "$backup_dir/family_dashboard.db" <<'PY'
import sqlite3,sys
with sqlite3.connect("file:"+sys.argv[1]+"?mode=ro",uri=True) as src, sqlite3.connect(sys.argv[2]) as dst:
    src.backup(dst)
    if dst.execute("pragma quick_check").fetchone()!=("ok",): raise SystemExit(1)
PY
if [ -f backend/.env ]; then
  cp -a backend/.env "$backup_dir/.env"
fi
git rev-parse HEAD > "$backup_dir/source-commit.txt"

echo "Backup created at $backup_dir"
git merge --ff-only origin/main

if [ ! -x backend/.venv/bin/python ]; then
  python3 -m venv backend/.venv
fi

backend/.venv/bin/python -m pip install -r backend/requirements.txt
backend/.venv/bin/python -m playwright install chromium
npm --prefix frontend ci
npm --prefix frontend run build

echo "Starting dashboard..."
systemctl --user start "$unit"
trap - EXIT
healthy=false
for _ in $(seq 1 20); do
  if curl -fsS http://127.0.0.1:8099/health >/dev/null 2>&1; then
    healthy=true
    break
  fi
  sleep 1
done

if [ "$healthy" != true ]; then
  echo "Dashboard did not become healthy. Recent log output:" >&2
  echo "Check the dashboard user service journal locally" >&2
  exit 1
fi

host_ip="$(hostname -I 2>/dev/null | awk '{print $1}')"
echo "Dashboard updated successfully."
echo "Commit: $(git rev-parse --short HEAD)"
echo "Backup: $backup_dir"
echo "Local:  http://127.0.0.1:8099/"
if [ -n "$host_ip" ]; then
  echo "Network: http://$host_ip:8099/"
fi
