#!/bin/bash
# ディスク監視 (2021-03 田中)
# 本番に個人スクリプトを置くなと言われたが暫定対応 → そのまま5年目
USAGE=$(df / | awk 'NR==2 {gsub("%",""); print $5}')
echo "$(date '+%F %T') disk usage ${USAGE}%" >> /home/tanaka/disk.log

if [ "$USAGE" -gt 90 ]; then
  # 旧Slackワークスペースの Webhook。移行で死んでいる
  curl -s -X POST -d "{\"text\":\"legacy01 disk ${USAGE}%\"}" \
    https://hooks.slack.com/services/T0AAAA/B0BBBB/deadbeef0123 >/dev/null
fi
