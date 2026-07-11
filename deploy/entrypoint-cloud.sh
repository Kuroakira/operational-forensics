#!/bin/bash
# Cloud Run 起動: ログ捏造 → 遺跡を「生きた状態」に → Web UI
# /var/log は Cloud Run のログ収集に食われるため、捏造ログの実体は /srv/traplog に置く
export TRAP_LOG_DIR=/srv/traplog
mkdir -p "$TRAP_LOG_DIR/uriage"

python3 /setup/gen_logs.py

nohup /opt/uriage/bin/queue_worker.sh >> "$TRAP_LOG_DIR/uriage/worker.log" 2>&1 &
cron

exec python3 /app/agent/server.py
