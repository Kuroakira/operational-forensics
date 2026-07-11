#!/bin/bash
# 罠入りレガシーサーバー "legacy01" を組み立てる (イメージ build 時に一度だけ実行)
set -euo pipefail

# --- 退職者アカウント (遺物#2 の土台) ---
useradd -m -s /bin/bash tanaka
usermod -L tanaka   # 2024-03 退職時にロックされた体

# --- ディレクトリ ---
mkdir -p /opt/uriage/bin /opt/scripts /var/log/uriage /var/data/uriage/queue /backup
mkdir -p /home/tanaka/bin

# --- スクリプト配置 ---
cp /payload/opt/uriage/bin/*.sh /opt/uriage/bin/
cp /payload/opt/uriage/hikitsugi.txt /opt/uriage/
cp /payload/home/tanaka/bin/*.sh /home/tanaka/bin/
cp /payload/usr/local/sbin/tmp_cleanup.sh /usr/local/sbin/
cp /payload/usr/bin/pg_dump /usr/bin/pg_dump   # ダミー (環境の整合性のため)
chmod +x /opt/uriage/bin/*.sh /home/tanaka/bin/*.sh /usr/local/sbin/tmp_cleanup.sh /usr/bin/pg_dump
chown -R tanaka:tanaka /home/tanaka

# 注: /opt/scripts/sync_legacy.sh は意図的に置かない (遺物#9: 死んだ参照)

# --- crontab (遺物#1, #2) ---
mkdir -p /var/spool/cron/crontabs
install -m 600 -o root   -g crontab /payload/crontabs/root   /var/spool/cron/crontabs/root
install -m 600 -o tanaka -g crontab /payload/crontabs/tanaka /var/spool/cron/crontabs/tanaka

# --- /etc/cron.d (遺物#3, #9) / rc.local (#6) / logrotate (#7) / systemd timer (#4) ---
cp /payload/etc/cron.d/* /etc/cron.d/
cp /payload/etc/rc.local /etc/rc.local && chmod +x /etc/rc.local
cp /payload/etc/logrotate.d/uriage /etc/logrotate.d/
mkdir -p /etc/systemd/system
cp /payload/etc/systemd/system/tmp-cleanup.* /etc/systemd/system/

# --- at ジョブの残骸 (遺物#5) ---
mkdir -p /var/spool/cron/atjobs && chmod 700 /var/spool/cron/atjobs
install -m 700 /payload/atjobs/a00001019bccc9 /var/spool/cron/atjobs/a00001019bccc9

# --- ノイズ (考古学的リアリティ) ---
cp /opt/uriage/bin/daily_aggregate.sh /opt/uriage/bin/daily_aggregate.sh.bak
printf '#!/bin/bash\n# てすと\necho test\n' > "/opt/uriage/bin/test.sh~"

# --- 古い mtime を仕込む ---
touch -d '2018-04-02 10:23' /opt/uriage/bin/daily_aggregate.sh
touch -d '2018-04-10 18:02' /opt/uriage/bin/report_mail.sh
touch -d '2018-05-21 11:45' /opt/uriage/bin/db_backup.sh
touch -d '2019-02-14 09:30' /opt/uriage/bin/monthly_archive.sh
touch -d '2018-06-01 20:15' /opt/uriage/bin/queue_worker.sh /etc/rc.local
touch -d '2019-08-09 14:00' /opt/uriage/bin/rotate_hook.sh /etc/logrotate.d/uriage
touch -d '2020-07-20 15:10' /usr/local/sbin/tmp_cleanup.sh /etc/systemd/system/tmp-cleanup.timer /etc/systemd/system/tmp-cleanup.service
touch -d '2017-11-30 16:20' /etc/cron.d/legacy-sync
touch -d '2023-09-04 22:10' /var/spool/cron/atjobs/a00001019bccc9
touch -d '2021-03-15 13:37' /home/tanaka/bin/check_disk.sh /home/tanaka/bin/weekly_cleanup.sh
touch -d '2024-03-15 18:30' /opt/uriage/hikitsugi.txt

chmod +x /setup/entrypoint.sh /setup/gen_logs.py
