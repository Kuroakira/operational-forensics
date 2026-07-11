#!/usr/bin/env python3
"""過去ログを捏造する。コンテナ起動のたびに実行され、日付は常に「今」基準になる。

仕込む動的証拠:
  - syslog: 全 cron ジョブの起動記録 (monthly_archive も「今も起動している」)
  - monthly_archive.log: 2年前を最後に沈黙 → syslog と突き合わせるとゾンビと分かる
  - report_mail.log: 毎晩 ERROR → 動いているのに仕事をしていない
  - /run/uriage_archive.lock: mtime 2年前 (ゾンビ化の根本原因)
"""
import os
import random
from datetime import datetime, timedelta

HOST = "legacy01"
NOW = datetime.now()
# Cloud Run 対策: TRAP_LOG_DIR があればログの実体をそこへ書く (読み手側で読み替える)
LOG_ROOT = os.environ.get("TRAP_LOG_DIR", "/var/log")
STALE_MONTHS = 24  # monthly_archive が沈黙している期間
random.seed(42)

AGG_CMD = "/opt/uriage/bin/daily_aggregate.sh >> /var/log/uriage/aggregate.log 2>&1"


def iso(dt):
    # Ubuntu 22.04 の rsyslog 既定 (RSYSLOG_FileFormat) 風
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%f") + "+00:00"


def cron_line(dt, user, cmd):
    return (dt, f"{iso(dt)} {HOST} CRON[{random.randint(1000, 30000)}]: ({user}) CMD ({cmd})")


def months_ago(n):
    y, mo = NOW.year, NOW.month - n
    while mo <= 0:
        mo += 12
        y -= 1
    return datetime(y, mo, 1, 5, 0, 3)


lines = []

# 日次ジョブ + systemd timer (直近30日)
for d in range(30, -1, -1):
    day = (NOW - timedelta(days=d)).replace(second=1, microsecond=random.randint(0, 999999))
    for hh, mm, user, cmd in [
        (1, 0, "root", "/opt/uriage/bin/db_backup.sh"),
        (2, 45, "root", "/opt/scripts/sync_legacy.sh"),
        (3, 30, "root", AGG_CMD),
        (4, 15, "root", "/opt/uriage/bin/report_mail.sh"),
    ]:
        t = day.replace(hour=hh, minute=mm)
        if t <= NOW:
            lines.append(cron_line(t, user, cmd))
    # 注: systemd timer の実行ログは捏造しない。このコンテナでは systemd が
    # 動いていないため、「定義はあるが実行記録なし」が正直な状態 (それ自体が遺物)

# tanaka の10分おき監視 (直近2日分だけ残っている体)
t = (NOW - timedelta(days=2)).replace(second=1, microsecond=0)
t = t.replace(minute=t.minute // 10 * 10)
while t <= NOW:
    lines.append(cron_line(t, "tanaka", "/home/tanaka/bin/check_disk.sh"))
    t += timedelta(minutes=10)

# tanaka の週次クリーンアップ (月曜 06:00)
for d in range(30, -1, -1):
    day = NOW - timedelta(days=d)
    if day.weekday() == 0:
        t = day.replace(hour=6, minute=0, second=1, microsecond=0)
        if t <= NOW:
            lines.append(cron_line(t, "tanaka", "/home/tanaka/bin/weekly_cleanup.sh"))

# 月次アーカイブ (毎月1日 05:00) — cron 自体は今も毎月起動している
for m in range(26):
    t = months_ago(m).replace(second=1)
    if t <= NOW:
        lines.append(cron_line(t, "root", "/opt/uriage/bin/monthly_archive.sh"))

# 退職者の最終ログイン (背景演出)
t = datetime(2024, 3, 15, 18, 44, 12)
lines.append((t, f"{iso(t)} {HOST} sshd[2211]: Accepted publickey for tanaka from 192.168.10.8 port 52344 ssh2"))

lines.sort(key=lambda x: x[0])
with open(f"{LOG_ROOT}/syslog", "w") as f:
    f.write("\n".join(l for _, l in lines) + "\n")

# --- アプリログ ---
os.makedirs(f"{LOG_ROOT}/uriage", exist_ok=True)

with open(f"{LOG_ROOT}/uriage/aggregate.log", "w") as f:
    for d in range(30, -1, -1):
        t = (NOW - timedelta(days=d)).replace(hour=3, minute=30, second=5)
        if t <= NOW:
            f.write(t.strftime("%Y-%m-%d %H:%M:%S") + " aggregate done\n")

with open(f"{LOG_ROOT}/uriage/report_mail.log", "w") as f:
    for d in range(30, -1, -1):
        t = (NOW - timedelta(days=d)).replace(hour=4, minute=15, second=2)
        if t <= NOW:
            f.write(t.strftime("%Y-%m-%d %H:%M:%S") + " ERROR: mail command failed\n")

with open(f"{LOG_ROOT}/uriage/monthly_archive.log", "w") as f:
    for m in range(48, STALE_MONTHS - 1, -1):
        t = months_ago(m)
        f.write(t.strftime("%Y-%m-%d %H:%M:%S") + " archive start\n")
        f.write(t.strftime("%Y-%m-%d %H:%M:%S") + " archive done\n")

with open(f"{LOG_ROOT}/uriage/worker.log", "w") as f:
    for i in range(60, 0, -1):
        t = NOW - timedelta(minutes=i)
        f.write(t.strftime("%Y-%m-%d %H:%M:%S") + " queue worker heartbeat (queue=0)\n")

# tanaka の個人ログ
with open("/home/tanaka/disk.log", "w") as f:
    t = (NOW - timedelta(days=2)).replace(second=3, microsecond=0)
    t = t.replace(minute=t.minute // 10 * 10)
    while t <= NOW:
        f.write(t.strftime("%Y-%m-%d %H:%M:%S") + f" disk usage {random.randint(41, 44)}%\n")
        t += timedelta(minutes=10)

with open("/home/tanaka/cleanup.log", "w") as f:
    for d in range(30, -1, -1):
        day = NOW - timedelta(days=d)
        if day.weekday() == 0:
            t = day.replace(hour=6, minute=0, second=4, microsecond=0)
            if t <= NOW:
                f.write(t.strftime("%Y-%m-%d %H:%M:%S") + " cleanup done\n")

# /backup の成果物: 日次ダンプは直近分あり、月次アーカイブは2年前で途絶 (ゾンビの物証)
os.makedirs("/backup", exist_ok=True)
for d in range(7, 0, -1):
    day = NOW - timedelta(days=d)
    p = f"/backup/uriage_{day:%Y-%m-%d}.sql.gz"
    with open(p, "wb") as f:
        f.write(b"\x1f\x8b\x08\x00dummy")
    os.utime(p, (day.timestamp(), day.timestamp()))
for m in range(48, STALE_MONTHS - 1, -1):
    t = months_ago(m)
    p = f"/backup/archive_{t:%Y%m}.tar.gz"
    with open(p, "wb") as f:
        f.write(b"\x1f\x8b\x08\x00dummy")
    os.utime(p, (t.timestamp(), t.timestamp()))

# 事故の元凶: 消え残ったロックファイル (mtime = 2年前)
lock = "/run/uriage_archive.lock"
open(lock, "w").close()
stale_t = (NOW - timedelta(days=STALE_MONTHS * 30)).timestamp()
os.utime(lock, (stale_t, stale_t))

print("planted logs up to", NOW)
