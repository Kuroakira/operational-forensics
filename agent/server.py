"""発掘調査の Web UI — Cloud Run で動く最小構成。

エンドポイント:
  GET  /          発掘サイト (page.html — 地層図つきダッシュボード)
  POST /dig       発掘開始 (多重起動は拒否)
  GET  /progress  進行状況 JSON
  GET  /data      構造化データ (findings.json + クラウド発掘 md + 追補) — ダッシュボードの描画元
  GET  /report    合成済み報告書 Markdown (台帳 + 考古学者の追補)
"""
import json
import os
import threading
import traceback

from flask import Flask, jsonify, request, Response

import tools
from archaeologist import run_agent

app = Flask(__name__)

state = {"running": False, "done": False, "error": None, "supplement": ""}
state_lock = threading.Lock()


def _dig_worker():
    try:
        supplement = run_agent()
        with state_lock:
            state["supplement"] = supplement
            state["done"] = True
    except Exception:
        with state_lock:
            state["error"] = traceback.format_exc()[-3000:]
    finally:
        with state_lock:
            state["running"] = False


@app.post("/dig")
def dig():
    with state_lock:
        if state["running"]:
            return jsonify({"ok": False, "reason": "発掘は既に進行中"}), 409
        state.update(running=True, done=False, error=None, supplement="")
    tools.reset_progress()
    tools.log_progress("agent", "発掘調査を開始")
    threading.Thread(target=_dig_worker, daemon=True).start()
    return jsonify({"ok": True})


@app.get("/progress")
def progress():
    with state_lock:
        s = dict(state)
    return jsonify({"log": tools.snapshot_progress(), **{k: s[k] for k in ("running", "done", "error")}})


def _read_out(name):
    path = os.path.join(tools.OUT_DIR, name)
    if os.path.isfile(path):
        with open(path, errors="replace") as f:
            return tools.mask_text(f.read())
    return None


@app.get("/data")
def data():
    findings = _read_out("findings.json")
    with state_lock:
        supplement = state["supplement"]
    return jsonify({
        "findings": json.loads(findings) if findings else None,
        "gcp_md": _read_out("report_gcp.md"),
        "ledger_md": _read_out("report.md"),
        "supplement": supplement or None,
    })


@app.get("/report")
def report():
    parts = []
    for name in ("report.md", "report_gcp.md"):
        path = os.path.join(tools.OUT_DIR, name)
        if os.path.isfile(path):
            with open(path, errors="replace") as f:
                parts.append(tools.mask_text(f.read()))
    with state_lock:
        if state["supplement"]:
            parts.append("\n\n---\n\n# 考古学者の追補調査書 (Gemini)\n\n" + state["supplement"])
    if not parts:
        return Response("まだ発掘されていない。トップページから発掘を開始すること。", mimetype="text/plain")
    return Response("\n".join(parts), mimetype="text/markdown; charset=utf-8")


with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "page.html"), errors="replace") as _f:
    PAGE = _f.read()

@app.get("/")
def index():
    return Response(PAGE, mimetype="text/html; charset=utf-8")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "8080")))
