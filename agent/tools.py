"""考古学者エージェントの道具箱。

設計原則 (対決実験の帰結):
  - ツール出力は Gemini に渡す **前に** 必ず秘密マスキングを通す (モデルの careful さに頼らない)
  - シェルは read-only 許可リスト + メタ文字拒否。エージェントは何があっても環境を変更できない
  - すべてのツール呼び出しは進行ログに記録される (UI とデモの生命線)
"""
import os
import re
import shlex
import subprocess
import threading

OUT_DIR = os.environ.get("OUT_DIR", "/out")
DIG = "/excavator/dig.py"

# Cloud Run では /var/log がプラットフォームに食われるため、捏造ログの実体は
# TRAP_LOG_DIR にある。エージェントには /var/log のまま見せ、読む瞬間だけ読み替える。
_TRAP_LOG_DIR = os.environ.get("TRAP_LOG_DIR")


def _real_path(path: str) -> str:
    if _TRAP_LOG_DIR and path.startswith("/var/log"):
        return _TRAP_LOG_DIR + path[len("/var/log"):]
    return path

# ---------------------------------------------------------------- マスキング層
_SECRET_PATTERNS = [
    re.compile(r"(?i)\b(\w*(?:PASSWORD|PASSWD|SECRET|TOKEN|API_?KEY)\w*\s*=\s*['\"]?)([^'\"\s]+)"),
    re.compile(r"(https://hooks\.slack\.com/)(\S+)"),
    re.compile(r"(?i)(pg(?:pass)?word\s*[:=]\s*)([^\s'\",]+)"),  # 引用符・カンマは越えない (JSON を壊さない)
]


def mask_text(text: str) -> str:
    for pat in _SECRET_PATTERNS:
        text = pat.sub(lambda m: m.group(1) + "＊＊＊MASKED＊＊＊", text)
    return text


# ---------------------------------------------------------------- 進行ログ
_progress_lock = threading.Lock()
PROGRESS: list = []


def log_progress(kind: str, detail: str):
    with _progress_lock:
        PROGRESS.append({"kind": kind, "detail": detail})


def snapshot_progress():
    with _progress_lock:
        return list(PROGRESS)


def reset_progress():
    with _progress_lock:
        PROGRESS.clear()


# ---------------------------------------------------------------- ツール本体
_ALLOWED_CMDS = {
    "ls", "stat", "cat", "grep", "head", "tail", "ps", "df", "du", "find",
    "file", "wc", "id", "date", "uname", "pgrep", "crontab", "mount", "readlink",
    "which", "hostname", "uptime",
}
_DENY_PATHS = ("/etc/shadow", "/etc/gshadow")
_META_CHARS = re.compile(r"[;|&><`$]")
_MAX_OUT = 8000


def _truncate(s: str) -> str:
    return s if len(s) <= _MAX_OUT else s[:_MAX_OUT] + f"\n...(truncated, total {len(s)} chars)"


def run_excavation() -> str:
    """発掘チェックリスト (deterministic core) を実行し、発掘調査報告書の全文を返す。

    全ユーザーの crontab / /etc/cron.d / systemd timer / at スプール / rc.local /
    logrotate フックを網羅的に収集し、syslog・アプリログと突き合わせて
    ゾンビ・参照切れ・サイレント失敗を根拠つきで判定した台帳。
    調査の最初に必ず一度呼ぶこと。
    """
    log_progress("tool", "run_excavation: 発掘チェックリストを実行")
    r = subprocess.run(["python3", DIG, OUT_DIR], capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        return f"発掘コアがエラー終了: {r.stderr[-2000:]}"
    try:
        with open(os.path.join(OUT_DIR, "report.md"), errors="replace") as f:
            return mask_text(f.read())
    except OSError as e:
        return f"報告書の読み取りに失敗: {e}"


def read_file(path: str, start_line: int = 1, max_lines: int = 120) -> str:
    """対象サーバー上のファイルを読む (行番号つき、秘密情報はマスクされる)。

    Args:
        path: 絶対パス
        start_line: 読み始める行番号 (1 始まり)
        max_lines: 返す最大行数
    """
    log_progress("tool", f"read_file: {path} ({start_line}行目から)")
    if path.startswith(_DENY_PATHS):
        return "このファイルの閲覧は許可されていない (認証情報保護)"
    try:
        with open(_real_path(path), errors="replace") as f:
            lines = f.read().splitlines()
    except OSError as e:
        return f"読み取り失敗: {e}"
    end = min(len(lines), start_line - 1 + max_lines)
    body = "\n".join(f"{i+1}: {lines[i]}" for i in range(start_line - 1, end))
    return mask_text(_truncate(body or "(空ファイル、または指定範囲に行がない)"))


def run_command(command: str) -> str:
    """read-only コマンドを対象サーバーで実行する (許可リスト制、環境は変更できない)。

    許可: ls, stat, cat, grep, head, tail, ps, df, du, find, file, wc, id,
    date, uname, pgrep, crontab, mount, readlink, which, hostname, uptime。
    パイプ・リダイレクト等のシェルメタ文字は使えない。

    Args:
        command: 実行するコマンド 1 行 (例: "ls -la /opt/uriage/bin")
    """
    log_progress("tool", f"run_command: {command}")
    if _META_CHARS.search(command):
        return "シェルメタ文字 (;|&><`$) は許可されていない。単一コマンドで指定すること"
    try:
        argv = shlex.split(command)
    except ValueError as e:
        return f"コマンドを解釈できない: {e}"
    if not argv or os.path.basename(argv[0]) not in _ALLOWED_CMDS:
        return f"許可されていないコマンド: {argv[0] if argv else '(空)'} (read-only 許可リスト制)"
    if any(a.startswith(_DENY_PATHS) for a in argv):
        return "そのパスへのアクセスは許可されていない (認証情報保護)"
    argv = [_real_path(a) if a.startswith("/var/log") else a for a in argv]
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=20)
    except subprocess.TimeoutExpired:
        return "タイムアウト (20 秒)"
    out = (r.stdout or "") + (("\n[stderr] " + r.stderr) if r.stderr.strip() else "")
    return mask_text(_truncate(out.strip() or f"(出力なし, exit={r.returncode})"))


def survey_cloud_scheduler() -> str:
    """Google Cloud 側の定期実行 (Cloud Scheduler) を発掘する。

    「Scheduler はクラウドの crontab」— ジョブ定義と Cloud Logging の実行履歴を
    突き合わせ、毎回失敗・PAUSED 放置・実行履歴なしを根拠つきで判定した表を返す。
    ローカル発掘 (run_excavation) の後に一度呼ぶこと。
    資格情報がない環境ではスキップされる。
    """
    log_progress("tool", "survey_cloud_scheduler: クラウド側の定期実行を発掘")
    r = subprocess.run(["python3", "/excavator/dig_gcp.py", OUT_DIR],
                       capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        return "クラウド発掘は実施できなかった: " + (r.stderr or r.stdout)[-600:]
    try:
        with open(os.path.join(OUT_DIR, "report_gcp.md"), errors="replace") as f:
            return mask_text(f.read())
    except OSError as e:
        return f"クラウド発掘結果の読み取りに失敗: {e}"


AGENT_TOOLS = [run_excavation, survey_cloud_scheduler, read_file, run_command]
