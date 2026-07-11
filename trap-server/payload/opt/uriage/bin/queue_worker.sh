#!/bin/bash
# 受注キュー処理ワーカー (2018-06 田中)
# rc.local から起動される。止めると経理システムへの連携が止まる…と言われている

while true; do
  for f in /var/data/uriage/queue/*.csv; do
    [ -e "$f" ] || continue
    # 本当は基幹システムに投げている (デモでは移動するだけ)
    mv "$f" "/var/data/uriage/queue/done_$(basename "$f")"
  done
  echo "$(date '+%F %T') queue worker heartbeat (queue=$(ls /var/data/uriage/queue 2>/dev/null | wc -l))" >> /var/log/uriage/worker.log
  sleep 60
done
