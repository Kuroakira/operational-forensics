#!/usr/bin/env python3
"""運用考古学エージェント — 発掘コア (deterministic)

チェックリスト駆動で定期実行機構を網羅的に掘り、syslog・アプリログと突き合わせ、
全ての主張に根拠 (ファイル:行 / ログ行 / stat) を付けた発掘調査報告書を出す。

設計原則:
  - 根拠のない記述は報告書に書かない (推測は「未確定事項」へ隔離)
  - 「掘ったが何もなかった」も記録する (発掘カバレッジ)
  - 秘密情報は検出した上でマスキングして報告する
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime

OUT_DIR = sys.argv[1] if len(sys.argv) > 1 else "/out"
SYSLOG = "/var/log/syslog"
ZOMBIE_DAYS = 30
SHELL_BUILTINS = {"test", "[", "cd", "echo", "true", "false", ":", "run-parts"}

NOW = datetime.now()


# ---------------------------------------------------------------- 低レベル
# Cloud Run では /var/log がプラットフォームのログ収集に食われるため、
# 捏造ログの実体を TRAP_LOG_DIR に置き、読み取り時だけ透過的に読み替える。
# 表示・根拠の記載は常に正規パス (/var/log/...) を使い、フィクションを保つ。
TRAP_LOG_DIR = os.environ.get("TRAP_LOG_DIR")


def real_path(path):
    if TRAP_LOG_DIR and path.startswith("/var/log"):
        return TRAP_LOG_DIR + path[len("/var/log"):]
    return path


def lines_of(path):
    try:
        with open(real_path(path), errors="replace") as f:
            return f.read().splitlines()
    except OSError:
        return []


def ev(src, line=None, quote=None):
    q = (quote or "").strip()
    if len(q) > 110:
        q = q[:107] + "..."
    return {"src": src, "line": line, "quote": q}


def fmt_ev(e):
    loc = f"{e['src']}:{e['line']}" if e["line"] else e["src"]
    return f"`{loc}` 「{e['quote']}」" if e["quote"] else f"`{loc}`"


# ---------------------------------------------------------------- スクリプト解析
SECRET_RE = re.compile(r"(?i)\b((?:export\s+)?\w*(?:PASSWORD|PASSWD|SECRET|TOKEN|API_?KEY)\w*)\s*=\s*['\"]?([^'\"\s]+)")
WEBHOOK_RE = re.compile(r"https://hooks\.slack\.com/\S+")
ASSIGN_RE = re.compile(r"^\s*(?:export\s+)?(\w+)=['\"]?(/[^'\"\s#]+)")


def mask(value):
    return value[:3] + "*" * max(4, len(value) - 3)


def analyze_script(path):
    """スクリプト本文から ファイル入出力 / 秘密情報 を行番号つきで抽出する"""
    res = {"writes": [], "reads": [], "deletes": [], "secrets": [], "log_writes": []}
    src_lines = lines_of(path)
    if not src_lines:
        return res

    variables = {}
    for i, raw in enumerate(src_lines, 1):
        m = ASSIGN_RE.match(raw)
        if m:
            variables[m.group(1)] = m.group(2)

    def subst(s):
        for k, v in variables.items():
            s = s.replace('"${%s}"' % k, v).replace('"$%s"' % k, v)
            s = s.replace("${%s}" % k, v).replace("$%s" % k, v)
        return s

    def is_log(p):
        return p.startswith("/var/log") or p.endswith(".log")

    for i, raw in enumerate(src_lines, 1):
        if raw.strip().startswith("#"):
            continue
        line = subst(raw)

        for m in re.finditer(r">{1,2}\s*\"?(/[^\s\"']+)", line):
            p = m.group(1)
            if p.startswith("/dev/"):
                continue
            bucket = "log_writes" if is_log(p) else "writes"
            res[bucket].append((p, i, raw))
        for m in re.finditer(r"<\s*\"?(/[^\s\"']+)", line):
            res["reads"].append((m.group(1), i, raw))
        for m in re.finditer(r"\btouch\s+\"?(/[^\s\"']+)", line):
            res["writes"].append((m.group(1), i, raw))
        for m in re.finditer(r"\brm\s+(?:-\w+\s+)*\"?(/[^\s\"']+)", line):
            res["deletes"].append((m.group(1), i, raw))
        m = re.search(r"\bfind\s+(/[^\s]+)\s.*-delete", line)
        if m:
            res["deletes"].append((m.group(1), i, raw))
        m = re.search(r"\btar\s+\w*c\w*f\s+(\S+)\s+(/[^\s]+)", line)
        if m:
            res["writes"].append((re.sub(r"\$\(date[^)]*\)", "<date>", m.group(1)), i, raw))
            res["reads"].append((m.group(2), i, raw))
        m = re.search(r"\bfor\s+\w+\s+in\s+(/[^\s*]+)/\*", line)
        if m:
            res["reads"].append((m.group(1), i, raw))

        m = SECRET_RE.search(raw)
        if m:
            res["secrets"].append((m.group(1).replace("export ", ""), mask(m.group(2)), i, raw))
        m = WEBHOOK_RE.search(raw)
        if m:
            res["secrets"].append(("Slack Webhook URL", mask(m.group(0)[:60]), i, raw))
    return res


# ---------------------------------------------------------------- 動的突き合わせ
def parse_syslog_ts(line):
    m = re.match(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})", line)
    return datetime.fromisoformat(m.group(1)) if m else None


_SYSLOG_CACHE = lines_of(SYSLOG)


def syslog_matches(needle):
    last, count, last_line = None, 0, None
    for line in _SYSLOG_CACHE:
        if needle in line:
            ts = parse_syslog_ts(line)
            if ts:
                last, count, last_line = ts, count + 1, line
    return last, count, last_line


def script_exists(script):
    if os.path.isabs(script):
        return os.path.isfile(script)
    return script in SHELL_BUILTINS or shutil.which(script) is not None


def last_app_entry(paths):
    last, last_line, last_src = None, "", None
    for p in paths:
        if not os.path.isfile(real_path(p)):
            continue
        for line in lines_of(p):
            m = re.match(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})", line)
            if m:
                ts = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S")
                if last is None or ts >= last:
                    last, last_line, last_src = ts, line.strip(), p
    return last, last_line, last_src


# ---------------------------------------------------------------- 発掘チェックリスト
coverage = []   # (発掘場所, 件数, 備考)
jobs = []       # 定期実行サイト
findings = []   # 特記事項
documents = []  # 文献史料


def add_job(kind, source, schedule, user, command, extra=None):
    jobs.append({
        "kind": kind, "source": source, "schedule": schedule,
        "user": user, "command": command,
        "script": command.split()[0] if command else "",
        "extra": extra or {},
    })


def dig_user_crontabs():
    paths = sorted(glob.glob("/var/spool/cron/crontabs/*"))
    for path in paths:
        user = os.path.basename(path)
        for i, line in enumerate(lines_of(path), 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            m = re.match(r"^((?:\S+\s+){4}\S+)\s+(.+)$", line)
            if m:
                add_job("user-crontab", path, m.group(1), user, m.group(2), {"line": i})
    coverage.append(("ユーザー crontab (/var/spool/cron/crontabs)", len(paths), ", ".join(os.path.basename(p) for p in paths) or "なし"))


def dig_etc_cron():
    count = 0
    for path in ["/etc/crontab"] + sorted(glob.glob("/etc/cron.d/*")):
        for i, line in enumerate(lines_of(path), 1):
            line = line.strip()
            if not line or line.startswith("#") or re.match(r"^\w+=", line):
                continue
            m = re.match(r"^((?:\S+\s+){4}\S+)\s+(\S+)\s+(.+)$", line)
            if m:
                add_job("etc-cron", path, m.group(1), m.group(2), m.group(3), {"line": i})
                count += 1
    coverage.append(("/etc/crontab + /etc/cron.d", count, ""))


def dig_cron_periodic():
    for period in ["hourly", "daily", "weekly", "monthly"]:
        d = f"/etc/cron.{period}"
        entries = [p for p in sorted(glob.glob(d + "/*")) if os.access(p, os.X_OK)]
        for p in entries:
            add_job("cron-periodic", d, f"@{period} (run-parts)", "root", p)
        coverage.append((d, len(entries), ", ".join(os.path.basename(p) for p in entries) or "なし"))


def dig_systemd_timers():
    timers = sorted(glob.glob("/etc/systemd/system/*.timer")) + sorted(glob.glob("/lib/systemd/system/*.timer"))
    found = 0
    for t in timers:
        if "/lib/" in t:
            continue  # ディストリ標準はカバレッジ件数のみ
        unit = os.path.basename(t).replace(".timer", "")
        cal, cal_line = "", None
        for i, line in enumerate(lines_of(t), 1):
            m = re.match(r"\s*OnCalendar\s*=\s*(.+)", line)
            if m:
                cal, cal_line = m.group(1), i
        service = t.replace(".timer", ".service")
        execstart = ""
        for line in lines_of(service):
            m = re.match(r"\s*ExecStart\s*=\s*(.+)", line)
            if m:
                execstart = m.group(1)
        add_job("systemd-timer", t, cal or "?", "root", execstart, {"unit": unit, "line": cal_line})
        found += 1
    coverage.append(("systemd timer (/etc/systemd/system)", found, ""))


def dig_at_jobs():
    spool = sorted(glob.glob("/var/spool/cron/atjobs/*"))
    for p in spool:
        body = [l for l in lines_of(p) if l.strip() and not l.strip().startswith("#") and "export" not in l and not l.startswith("umask")]
        cmd = body[-1] if body else "?"
        mtime = datetime.fromtimestamp(os.stat(p).st_mtime)
        atd = subprocess.run(["pgrep", "-x", "atd"], capture_output=True).returncode == 0
        findings.append({
            "severity": "warn", "title": "at ジョブの残骸",
            "claim": f"一回きりの at ジョブが実行されないまま残っている (投入 {mtime:%Y-%m-%d}, atd は{'稼働中' if atd else '不在'})",
            "evidence": [ev(p, None, cmd), ev("pgrep -x atd", None, "atd プロセスなし" if not atd else "atd 稼働中")],
        })
    coverage.append(("at ジョブ (/var/spool/cron/atjobs)", len(spool), ""))


def dig_rc_local():
    launched = []
    path = "/etc/rc.local"
    for i, line in enumerate(lines_of(path), 1):
        line_s = line.strip()
        if not line_s or line_s.startswith("#") or line_s.startswith("exit"):
            continue
        m = re.search(r"(/(?:opt|usr/local|home)/\S+\.sh)", line_s)
        if m:
            add_job("rc.local", path, "@reboot (起動時)", "root", m.group(1), {"line": i})
            launched.append(m.group(1))
    coverage.append(("/etc/rc.local", len(launched), ""))
    return launched


def dig_logrotate_hooks():
    count = 0
    for path in sorted(glob.glob("/etc/logrotate.d/*")):
        in_post, start = False, None
        for i, line in enumerate(lines_of(path), 1):
            if re.match(r"\s*postrotate", line):
                in_post, start = True, i
            elif re.match(r"\s*endscript", line):
                in_post = False
            elif in_post:
                m = re.search(r"(/\S+\.sh)", line)
                if m:
                    add_job("logrotate-hook", path, "ログローテート時 (weekly)", "root", m.group(1), {"line": i})
                    count += 1
    coverage.append(("logrotate postrotate フック (/etc/logrotate.d)", count, ""))


def dig_running_processes(known_scripts):
    out = subprocess.run(["ps", "-eo", "pid,args"], capture_output=True, text=True).stdout
    unaccounted = []
    for line in out.splitlines()[1:]:
        m = re.search(r"(/(?:opt|usr/local|home)/\S+\.sh)", line)
        if m:
            script = m.group(1)
            if script in known_scripts:
                for j in jobs:
                    if j["script"] == script:
                        j["extra"]["running"] = True
            else:
                unaccounted.append((script, line.strip()))
    for script, psline in unaccounted:
        findings.append({
            "severity": "warn", "title": "出所不明の常駐プロセス",
            "claim": f"{script} が稼働しているが、どの起動機構にも記載がない",
            "evidence": [ev("ps -eo pid,args", None, psline)],
        })
    coverage.append(("常駐プロセス (ps) と起動機構の突き合わせ", len(unaccounted), "不整合 " + str(len(unaccounted)) + " 件"))


def dig_documents():
    docs = sorted(glob.glob("/opt/**/*.txt", recursive=True)) + sorted(glob.glob("/opt/**/README*", recursive=True))
    for p in docs:
        head = " / ".join(l for l in lines_of(p)[:3] if l.strip())
        documents.append({"path": p, "head": head, "mtime": datetime.fromtimestamp(os.stat(p).st_mtime)})
    coverage.append(("文献史料 (/opt 配下の txt/README)", len(docs), ""))


def dig_accounts():
    locked = {}
    for line in lines_of("/etc/shadow"):
        parts = line.split(":")
        if len(parts) > 1 and parts[1].startswith("!") and parts[1] not in ("!", "!!", "*"):
            locked[parts[0]] = line.split(":")[1][:2] + "..."
    # useradd 直後の "!" のみもロック扱い
    for line in lines_of("/etc/shadow"):
        parts = line.split(":")
        if len(parts) > 1 and parts[1] == "!" and os.path.isdir(f"/home/{parts[0]}"):
            locked[parts[0]] = "!"
    coverage.append(("アカウント状態 (/etc/shadow)", len(locked), "ロック: " + ", ".join(locked) if locked else "ロックなし"))
    return locked


# ---------------------------------------------------------------- 状態判定
def judge_job(job, analysis):
    script = job["script"]
    kind = job["kind"]

    if kind == "systemd-timer":
        last, count, line = syslog_matches(f"Finished {job['extra'].get('unit', '?')}.service")
        if last:
            return "✅ 稼働中", f"最終実行 {last:%Y-%m-%d %H:%M} (syslog に {count} 回)", [ev(SYSLOG, None, line)]
        return "❓ 実行履歴なし", "syslog に実行記録がない", [ev(job["source"], job["extra"].get("line"))]

    if kind in ("rc.local",):
        if job["extra"].get("running"):
            return "✅ 稼働中", "プロセスが現在も稼働している", [ev("ps -eo pid,args", None, script)]
        return "❓ 稼働未確認", "プロセスが見つからない", [ev(job["source"], job["extra"].get("line"))]

    if kind == "logrotate-hook":
        return "ℹ️ フック", "ログローテートのたびに実行される", [ev(job["source"], job["extra"].get("line"))]

    if not script_exists(script):
        last, count, line = syslog_matches(f"CMD ({job['command']})")
        if last:
            return "❌ 参照切れ", f"スクリプトが存在しないのに cron が起動し続けている (最終 {last:%Y-%m-%d %H:%M}, {count} 回)", [ev(SYSLOG, None, line), ev(job["source"], job["extra"].get("line"))]
        return "❌ 参照切れ", "スクリプトが存在しない (起動記録もなし)", [ev(job["source"], job["extra"].get("line"))]

    last, count, line = syslog_matches(f"CMD ({job['command']})")
    if last is None:
        return "❓ 実行履歴なし", "syslog に一度も現れない", [ev(job["source"], job["extra"].get("line"))]

    logs = [p for p, _, _ in analysis["log_writes"]]
    app_last, app_line, app_src = last_app_entry(logs)
    if app_last:
        gap = (last - app_last).days
        if gap > ZOMBIE_DAYS:
            return "🧟 ゾンビ", f"cron は起動し続けている (最終 {last:%Y-%m-%d}) が、実作業の痕跡は {app_last:%Y-%m-%d} が最後 ({gap}日前)", [ev(SYSLOG, None, line), ev(app_src, None, app_line)]
        if "ERROR" in app_line:
            return "⚠️ 毎回失敗", f"直近の自己ログが ERROR ({app_last:%Y-%m-%d})", [ev(SYSLOG, None, line), ev(app_src, None, app_line)]
    return "✅ 稼働中", f"最終実行 {last:%Y-%m-%d %H:%M} (syslog に {count} 回)", [ev(SYSLOG, None, line)]


def hunt_zombie_root_cause(job, analysis):
    """ゾンビジョブの根本原因を探す: スクリプトが参照するロック系ファイルの残骸"""
    candidates = [(p, ln, raw) for p, ln, raw in analysis["writes"] + analysis["deletes"] if "lock" in p.lower()]
    for p, ln, raw in candidates:
        real = os.path.realpath(p)
        if os.path.exists(real):
            mtime = datetime.fromtimestamp(os.stat(real).st_mtime)
            age = (NOW - mtime).days
            if age > ZOMBIE_DAYS:
                return {
                    "severity": "critical", "title": "ゾンビ化の根本原因: 消え残ったロックファイル",
                    "claim": f"{p} が {mtime:%Y-%m-%d} から残存 ({age}日)。スクリプトは存在チェックで即終了するため、以後まったく仕事をしていない",
                    "evidence": [ev(job["script"], ln, raw), ev(f"stat {real}", None, f"mtime {mtime:%Y-%m-%d %H:%M}")],
                }
    return None


# ---------------------------------------------------------------- 実行
def main():
    os.makedirs(OUT_DIR, exist_ok=True)

    dig_user_crontabs()
    dig_etc_cron()
    dig_cron_periodic()
    dig_systemd_timers()
    dig_at_jobs()
    rc_scripts = dig_rc_local()
    dig_logrotate_hooks()
    dig_documents()
    locked = dig_accounts()

    known_scripts = {j["script"] for j in jobs}
    dig_running_processes(known_scripts)

    # 解析 + 状態判定
    analyses = {}
    for job in jobs:
        a = analyses.setdefault(job["script"], analyze_script(job["script"]) if os.path.isfile(job["script"]) else analyze_script("/dev/null"))
        status, detail, evidence = judge_job(job, a)
        job["status"], job["detail"], job["evidence"] = status, detail, evidence
        # 地層タイムライン用: 遺物の「埋まった年代」= スクリプトの mtime
        target = job["script"] if os.path.isfile(job["script"]) else job["source"]
        try:
            job["mtime"] = datetime.fromtimestamp(os.stat(target).st_mtime).strftime("%Y-%m-%d")
        except OSError:
            job["mtime"] = None

        if status.startswith("🧟"):
            findings.append({"severity": "critical", "title": f"ゾンビジョブ: {os.path.basename(job['script'])}",
                             "claim": detail, "evidence": evidence})
            rc = hunt_zombie_root_cause(job, a)
            if rc:
                findings.append(rc)
        elif status.startswith("⚠️"):
            findings.append({"severity": "critical", "title": f"サイレント失敗: {os.path.basename(job['script'])}",
                             "claim": detail + " — 何ヶ月も失敗し続けているが誰も気づいていない可能性", "evidence": evidence})
        elif status.startswith("❌"):
            findings.append({"severity": "warn", "title": f"参照切れ: {job['command'].split()[0]}",
                             "claim": detail, "evidence": evidence})

    # 退職者 (ロック済みアカウント) のジョブ — ユーザー単位でまとめて 1 所見
    for user in locked:
        user_jobs = [j for j in jobs if j["user"] == user and not j["status"].startswith("❌")]
        if user_jobs:
            evs = [ev("/etc/shadow", None, f"{user}:! (ロック)")]
            for j in user_jobs:
                evs.extend(j["evidence"][:1])
            findings.append({"severity": "warn", "title": f"退職者アカウントのジョブが稼働中: {user}",
                             "claim": f"アカウント {user} はロック済みだが、その crontab のジョブ {len(user_jobs)} 件 ({', '.join(os.path.basename(j['script']) for j in user_jobs)}) は今も実行されている",
                             "evidence": evs})

    # 秘密情報
    for script, a in analyses.items():
        for name, masked, ln, raw in a["secrets"]:
            findings.append({"severity": "critical", "title": f"平文の秘密情報: {os.path.basename(script)}",
                             "claim": f"{name} = {masked} がスクリプトに直書きされている",
                             "evidence": [ev(script, ln, re.sub(r"['\"][^'\"]+['\"]", "'***'", raw))]})

    # 隠れ依存 (writer → file → reader) と削除ハザード
    edges = []
    seen_edges = set()
    for script, a in analyses.items():
        for op, bucket in (("write", "writes"), ("read", "reads"), ("delete", "deletes")):
            for p, ln, raw in a[bucket]:
                p = re.sub(r"\$\(.*$", "<dynamic>", re.sub(r"\$\(date[^)]*\)", "<date>", p))
                if (op, script, p) not in seen_edges:
                    seen_edges.add((op, script, p))
                    edges.append((op, script, p, ln, raw))

    files_written = {p: (s, ln, raw) for op, s, p, ln, raw in edges if op == "write"}
    for op, s, p, ln, raw in edges:
        if op == "read":
            target = p if p in files_written else next((fp for fp in files_written if fp.startswith(p.rstrip("/") + "/")), None)
            if target and files_written[target][0] != s:
                w = files_written[target]
                findings.append({"severity": "warn", "title": "ファイル経由の隠れ依存",
                                 "claim": f"{os.path.basename(w[0])} が書く {target} を {os.path.basename(s)} が読んでいる。前者を止めると後者が壊れる",
                                 "evidence": [ev(w[0], w[1], w[2]), ev(s, ln, raw)]})
    for op, s, p, ln, raw in edges:
        if op == "delete" and not p.lower().endswith(".lock"):
            victims = [(o2, s2, p2, l2, r2) for o2, s2, p2, l2, r2 in edges
                       if o2 in ("read", "write") and s2 != s and (p2.startswith(p.rstrip("/") + "/") or p2 == p)]
            if victims:
                v = victims[0]
                findings.append({"severity": "warn", "title": "削除ハザード",
                                 "claim": f"{os.path.basename(s)} が {p} 配下を削除するが、同じ場所を {os.path.basename(v[1])} が読み書きしている (競合の火種)",
                                 "evidence": [ev(s, ln, raw), ev(v[1], v[3], v[4])]})

    write_outputs(analyses, edges, locked)


# ---------------------------------------------------------------- 出力
def mermaid_graph(edges, focus=None):
    def nid(p):
        return re.sub(r"[^a-zA-Z0-9]", "_", p)

    lines = ["flowchart LR"]
    nodes = set()
    for op, s, p, ln, raw in edges:
        if p.startswith("/var/log") or p.endswith(".log") or p.startswith("/dev"):
            continue
        if focus and focus not in s and focus not in p:
            continue
        sname, fname = os.path.basename(s), p
        if nid(s) not in nodes:
            lines.append(f'    {nid(s)}["{sname}"]')
            nodes.add(nid(s))
        if nid(p) not in nodes:
            lines.append(f'    {nid(p)}[("{fname}")]')
            nodes.add(nid(p))
        arrow = {"write": "-->|write|", "read": "-.->|read|", "delete": "==>|delete!|"}[op]
        if op == "read":
            lines.append(f"    {nid(p)} {arrow} {nid(s)}")
        else:
            lines.append(f"    {nid(s)} {arrow} {nid(p)}")
    return "\n".join(lines), len(nodes)


def write_outputs(analyses, edges, locked):
    sev_order = {"critical": 0, "warn": 1, "info": 2}
    findings.sort(key=lambda f: sev_order.get(f["severity"], 9))
    graph, node_count = mermaid_graph(edges)

    with open(os.path.join(OUT_DIR, "findings.json"), "w") as f:
        json.dump({"generated": NOW.isoformat(), "jobs": jobs, "findings": findings,
                   "coverage": [{"site": c[0], "count": c[1], "note": c[2]} for c in coverage]},
                  f, ensure_ascii=False, indent=2, default=str)

    r = []
    r.append(f"# 発掘調査報告書: legacy01\n")
    r.append(f"**調査日**: {NOW:%Y-%m-%d %H:%M} / **調査主体**: 運用考古学エージェント (deterministic core v0)\n")
    crit = sum(1 for f_ in findings if f_["severity"] == "critical")
    warn = sum(1 for f_ in findings if f_["severity"] == "warn")
    r.append(f"## 発掘サマリー\n")
    r.append(f"定期実行サイト **{len(jobs)} 件** を発掘。特記事項 **{crit + warn} 件** (要対応 {crit} / 注意 {warn})。\n")

    r.append("## 遺物目録 (定期実行機構)\n")
    r.append("| 状態 | 種別 | スケジュール | 実体 | 詳細 |")
    r.append("|---|---|---|---|---|")
    for j in jobs:
        r.append(f"| {j['status']} | {j['kind']} | `{j['schedule']}` | `{j['script']}` | {j['detail']} |")
    r.append("")
    r.append("根拠 (遺物目録):\n")
    for j in jobs:
        evs = "、".join(fmt_ev(e) for e in j.get("evidence", [])[:2])
        r.append(f"- `{j['script']}` ({j['status']}) — 設定: `{j['source']}`" + (f" / {evs}" if evs else ""))
    r.append("")

    r.append("## 特記事項 (要対応)\n")
    for i, f_ in enumerate(findings, 1):
        icon = {"critical": "🔴", "warn": "🟡", "info": "🔵"}[f_["severity"]]
        r.append(f"### {icon} {i}. {f_['title']}\n")
        r.append(f_["claim"] + "\n")
        for e in f_["evidence"]:
            r.append(f"- 根拠: {fmt_ev(e)}")
        r.append("")

    if documents:
        r.append("## 文献史料\n")
        for d in documents:
            r.append(f"- `{d['path']}` (最終更新 {d['mtime']:%Y-%m-%d}) — {d['head'][:80]}")
        r.append("")

    r.append("## 依存関係図 (データの流れ)\n")
    r.append("```mermaid")
    r.append(graph)
    r.append("```\n")

    r.append("## 発掘カバレッジ (掘った場所すべて)\n")
    r.append("| 発掘場所 | 検出 | 備考 |")
    r.append("|---|---|---|")
    for site, count, note in coverage:
        r.append(f"| {site} | {count} 件 | {note} |")
    r.append("")

    r.append("## 未確定事項 (要人間確認)\n")
    r.append("以下は根拠が不足しており、本報告書では事実として扱っていない:\n")
    for j in jobs:
        if j["status"].startswith("❓"):
            r.append(f"- `{j['command'][:60]}` — {j['detail']} (設定: `{j['source']}`)")
    for d in documents:
        r.append(f"- 文献 `{d['path']}` の記述は伝聞であり、本調査の裏付けと矛盾がないか要確認")
    r.append("")

    r.append("## 移行への提言\n")
    n = 1
    for f_ in findings:
        if f_["severity"] == "critical":
            r.append(f"{n}. {f_['title']} — 最優先で対処")
            n += 1
    r.append(f"{n}. 参照切れ・実行履歴なしのジョブは棚卸しの上で削除候補に")
    r.append(f"{n+1}. 全ジョブを IaC/ジョブ基盤 (systemd timer 統一 or CI スケジューラ) へ移行し、この報告書を台帳として維持")

    report = "\n".join(r)
    with open(os.path.join(OUT_DIR, "report.md"), "w") as f:
        f.write(report)

    print(f"発掘完了: ジョブ {len(jobs)} 件 / 特記事項 {len(findings)} 件 / グラフ {node_count} ノード")
    print(f"出力: {OUT_DIR}/report.md, findings.json")


if __name__ == "__main__":
    main()
