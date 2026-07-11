#!/bin/bash
# 起動のたびにログを「今」基準で捏造し直してから cron を回す
python3 /setup/gen_logs.py

# rc.local が boot 時にワーカーを上げた体 (遺物#6 が生きている状態を再現)
nohup /opt/uriage/bin/queue_worker.sh >> /var/log/uriage/worker.log 2>&1 &

exec cron -f
