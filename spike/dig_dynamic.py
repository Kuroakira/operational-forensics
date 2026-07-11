#!/usr/bin/env python3
"""E2 スパイク: cron 設定と syslog・アプリログを突き合わせ、各ジョブの生死を機械判定する。

静的解析 (ファイルを読む) だけでは出ない判定を出すのが目的:
  ✅ 稼働中       cron が起動し、アプリログも新しい
  ⚠️ 毎回失敗     cron は起動するが、直近のアプリログが ERROR
  🧟 ゾンビ       cron は起動し続けているが、実作業の痕跡が何日も途絶えている
  ❌ 参照切れ     cron に登録されているがスクリプトが存在しない
  ❓ 実行履歴なし  syslog に一度も現れない
"""
import glob
import os
import re
import shutil
from datetime import datetime

SYSLOG = "/var/log/syslog"
ZOMBIE_DAYS = 30
SHELL_BUILTINS = {"test", "[", "cd", "echo", "true", "false", ":"}


def load_cron_entries():
    entries = []
    for path in sorted(glob.glob("/var/spool/cron/crontabs/*")):
        user = os.path.basename(path)
        for line in open(path, errors="replace"):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            m = re.match(r"^((?:\S+\s+){4}\S+)\s+(.+)$", line)
            if m:
                entries.append({"source": path, "schedule": m.group(1), "user": user, "command": m.group(2)})
    for path in sorted(glob.glob("/etc/cron.d/*")):
        for line in open(path, errors="replace"):
            line = line.strip()
            if not line or line.startswith("#") or re.match(r"^\w+=", line):
                continue
            m = re.match(r"^((?:\S+\s+){4}\S+)\s+(\S+)\s+(.+)$", line)
            if m:
                entries.append({"source": path, "schedule": m.group(1), "user": m.group(2), "command": m.group(3)})
    return entries


def parse_syslog_ts(line):
    m = re.match(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})", line)
    return datetime.fromisoformat(m.group(1)) if m else None


def cron_runs(command):
    """syslog から該当コマンドの起動記録を拾う"""
    needle = f"CMD ({command})"
    last, count = None, 0
    for line in open(SYSLOG, errors="replace"):
        if needle in line:
            ts = parse_syslog_ts(line)
            if ts:
                last, count = ts, count + 1
    return last, count


def script_of(command):
    return command.split()[0]


def script_exists(script):
    """絶対パスは実在チェック、それ以外はシェル組み込み or PATH 解決で判定"""
    if os.path.isabs(script):
        return os.path.isfile(script)
    return script in SHELL_BUILTINS or shutil.which(script) is not None


def app_logs_of(script):
    """スクリプト本文から追記先ログ (>> /var/log/... 等) を静的に抽出"""
    if not os.path.isfile(script):
        return []
    text = open(script, errors="replace").read()
    return sorted(set(re.findall(r">>\s*(/(?:var/log|home)/\S+?\.log)", text)))


def last_app_entry(paths):
    last, last_line = None, ""
    for p in paths:
        if not os.path.isfile(p):
            continue
        for line in open(p, errors="replace"):
            m = re.match(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})", line)
            if m:
                ts = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S")
                if last is None or ts >= last:
                    last, last_line = ts, line.strip()
    return last, last_line


def judge(entry):
    script = script_of(entry["command"])
    cron_last, cron_count = cron_runs(entry["command"])

    if not script_exists(script):
        if cron_last:
            return "❌ 参照切れ", f"スクリプトが存在しないのに cron が起動し続けている (最終起動 {cron_last:%Y-%m-%d %H:%M})"
        return "❌ 参照切れ", "スクリプトが存在しない (起動記録もなし)"

    if cron_last is None:
        return "❓ 実行履歴なし", "syslog に一度も現れない"

    app_last, app_line = last_app_entry(app_logs_of(script))
    if app_last:
        gap = (cron_last - app_last).days
        if gap > ZOMBIE_DAYS:
            return "🧟 ゾンビ", (
                f"cron は起動し続けている (最終 {cron_last:%Y-%m-%d}) が、"
                f"実作業の痕跡は {app_last:%Y-%m-%d} が最後 ({gap}日前)"
            )
        if "ERROR" in app_line:
            return "⚠️ 毎回失敗", f"直近ログ: {app_line}"

    return "✅ 稼働中", f"最終実行 {cron_last:%Y-%m-%d %H:%M} (syslog に {cron_count} 回)"


def main():
    entries = load_cron_entries()
    print(f"== 発掘スパイク: cron × ログ突き合わせ ({len(entries)} ジョブ) ==\n")
    for e in entries:
        verdict, detail = judge(e)
        print(f"{verdict}  [{e['user']}] {e['schedule']}  {script_of(e['command'])}")
        print(f"      設定: {e['source']}")
        print(f"      根拠: {detail}")
        print()


if __name__ == "__main__":
    main()
