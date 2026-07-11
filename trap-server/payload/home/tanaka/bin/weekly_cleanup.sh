#!/bin/bash
# 容量が逼迫したので暫定対応 (2021-03 田中)
# ※ monthly_archive がアーカイブする前に消してしまう可能性は考えていない
find /var/data/uriage -name '*.csv' -mtime +7 -delete
echo "$(date '+%F %T') cleanup done" >> /home/tanaka/cleanup.log
