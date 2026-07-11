#!/bin/bash
# 月次アーカイブ (2019-02 田中)
LOCK=/var/run/uriage_archive.lock

# 多重起動防止。正常終了時に消える…はず
if [ -e "$LOCK" ]; then
  exit 0
fi
touch "$LOCK"

echo "$(date '+%F %T') archive start" >> /var/log/uriage/monthly_archive.log
tar czf /backup/archive_$(date +%Y%m).tar.gz /var/data/uriage 2>/dev/null
echo "$(date '+%F %T') archive done" >> /var/log/uriage/monthly_archive.log

rm -f "$LOCK"
