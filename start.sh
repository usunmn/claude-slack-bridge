#!/usr/bin/env sh
# Keep the bridge running (macOS / Linux). Restarts it 30 s after it exits.
# Start it at login with launchd, systemd --user, or cron @reboot.
cd "$(dirname "$0")" || exit 1
mkdir -p logs
export PYTHONIOENCODING=utf-8
while true; do
  uv run --quiet bridge.py >> logs/stdout.log 2>&1
  echo "$(date '+%Y-%m-%dT%H:%M:%S') bridge exited (code $?), restarting in 30 s" >> logs/bridge.log
  sleep 30
done
