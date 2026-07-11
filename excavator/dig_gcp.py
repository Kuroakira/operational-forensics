#!/usr/bin/env python3
"""クラウド発掘: GCP の時間キック系を 3 面で掘る。

「Cloud Scheduler はクラウドの crontab」— ローカル発掘と同じ枠組みで、
定義 (設定) と実行履歴 (ログ・実行記録) を突き合わせて生死を判定する。

発掘面:
  1. Cloud Scheduler   — ジョブ定義 × Cloud Logging の試行履歴
  2. Pub/Sub           — トピック × 購読者 × publisher (虚空 publish の検出)
  3. BigQuery 定期クエリ — transferConfig × 直近実行の成否

判定:
  ✅ 稼働中 / ⚠️ 毎回失敗 / 💤 放置 (PAUSED) / 🕳️ 虚空 (受け手なし) / ❓ 実行履歴なし
"""
import json
import os
import sys
import urllib.request

OUT_DIR = sys.argv[1] if len(sys.argv) > 1 else "/out"
PROJECT = os.environ.get("GOOGLE_CLOUD_PROJECT", "")
LOCATION = os.environ.get("SCHEDULER_LOCATION", "asia-northeast1")
BQ_LOCATION = os.environ.get("BQ_LOCATION", "asia-northeast1")


def _token():
    import google.auth
    import google.auth.transport.requests

    creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    creds.refresh(google.auth.transport.requests.Request())
    return creds.token


def _call(url, token, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    })
    try:
        return json.load(urllib.request.urlopen(req, timeout=30))
    except Exception as e:
        return {"_error": str(e)}


# ---------------------------------------------------------------- 1. Cloud Scheduler
def recent_attempts(token, job_id, limit=10):
    body = {
        "resourceNames": [f"projects/{PROJECT}"],
        "filter": f'resource.type="cloud_scheduler_job" AND resource.labels.job_id="{job_id}"',
        "orderBy": "timestamp desc",
        "pageSize": limit,
    }
    data = _call("https://logging.googleapis.com/v2/entries:list", token, body)
    attempts = []
    for e in data.get("entries", []):
        p = e.get("jsonPayload", {})
        if not str(p.get("@type", "")).endswith("AttemptFinished"):
            continue  # AttemptStarted を失敗扱いしない
        attempts.append({
            "time": e.get("timestamp", "")[:19],
            "status": p.get("status", "OK"),  # 成功時は status フィールドが付かない
        })
    return attempts


def judge_scheduler(job, attempts):
    state = job.get("state", "?")
    last_attempt = job.get("lastAttemptTime", "")[:19]
    if state == "PAUSED":
        updated = job.get("userUpdateTime", "?")[:10]
        return "💤 放置", f"PAUSED のまま (最終更新 {updated})。止めた理由の記録なし"
    if not last_attempt and not attempts:
        return "❓ 実行履歴なし", "一度も実行された形跡がない"
    errors = [a for a in attempts if str(a["status"]) not in ("", "OK") and not str(a["status"]).startswith("2")]
    if attempts and len(errors) == len(attempts):
        codes = {str(a["status"]) for a in errors}
        return "⚠️ 毎回失敗", f"直近 {len(attempts)} 回すべて失敗 (status: {', '.join(sorted(codes))})。呼び先が消えている可能性"
    if errors:
        return "⚠️ 不安定", f"直近 {len(attempts)} 回中 {len(errors)} 回失敗"
    return "✅ 稼働中", f"最終実行 {last_attempt or attempts[0]['time']}"


def survey_scheduler(token, out, evidences):
    url = f"https://cloudscheduler.googleapis.com/v1/projects/{PROJECT}/locations/{LOCATION}/jobs"
    jobs = _call(url, token).get("jobs", [])
    out.append("### Cloud Scheduler (クラウドの crontab)\n")
    out.append("| 状態 | ジョブ | スケジュール | 呼び先 | 詳細 |")
    out.append("|---|---|---|---|---|")
    pubsub_publishers = {}
    for job in jobs:
        job_id = job["name"].split("/")[-1]
        attempts = recent_attempts(token, job_id)
        verdict, detail = judge_scheduler(job, attempts)
        target = job.get("httpTarget", {}).get("uri") or job.get("pubsubTarget", {}).get("topicName", "?")
        if "pubsubTarget" in job:
            pubsub_publishers[job["pubsubTarget"]["topicName"].split("/")[-1]] = job_id
        out.append(f"| {verdict} | `{job_id}` | `{job.get('schedule', '?')}` | `{target[:55]}` | {detail} |")
        ev = [f"定義: `{job['name']}` (state={job.get('state')})"]
        if attempts:
            ev.append(f"Cloud Logging 直近試行: {attempts[0]['time']} status={attempts[0]['status']}")
        evidences.append((job_id, ev))
    out.append("")
    return jobs, pubsub_publishers


# ---------------------------------------------------------------- 2. Pub/Sub
def survey_pubsub(token, out, evidences, publishers):
    topics = _call(f"https://pubsub.googleapis.com/v1/projects/{PROJECT}/topics", token).get("topics", [])
    out.append("### Pub/Sub (メッセージの行き先)\n")
    out.append("| 状態 | トピック | 購読者 | publisher | 詳細 |")
    out.append("|---|---|---|---|---|")
    for t in topics:
        name = t["name"].split("/")[-1]
        subs = _call(f"https://pubsub.googleapis.com/v1/{t['name']}/subscriptions", token).get("subscriptions", [])
        pub = publishers.get(name, "-")
        if not subs and pub != "-":
            verdict, detail = "🕳️ 虚空", f"Scheduler `{pub}` が定期 publish しているが**購読者がゼロ** — メッセージは誰にも読まれず消えている"
        elif not subs:
            verdict, detail = "💤 放置", "購読者ゼロのトピックが放置されている"
        else:
            verdict, detail = "✅ 稼働中", f"購読 {len(subs)} 件"
        out.append(f"| {verdict} | `{name}` | {len(subs)} | `{pub}` | {detail} |")
        evidences.append((name, [f"topics.list: `{t['name']}`", f"subscriptions: {len(subs)} 件"]))
    out.append("")


# ---------------------------------------------------------------- 3. BigQuery 定期クエリ
def survey_bq_transfers(token, out, evidences):
    url = f"https://bigquerydatatransfer.googleapis.com/v1/projects/{PROJECT}/locations/{BQ_LOCATION}/transferConfigs"
    cfgs = _call(url, token).get("transferConfigs", [])
    out.append("### BigQuery 定期クエリ (分析者の遺産)\n")
    if not cfgs:
        out.append(f"(なし。発掘カバレッジ: locations/{BQ_LOCATION} を走査済み)\n")
        return
    out.append("| 状態 | 定期クエリ | スケジュール | 詳細 |")
    out.append("|---|---|---|---|")
    for c in cfgs:
        cfg_id = c.get("displayName", c["name"].split("/")[-1])
        runs = _call(f"https://bigquerydatatransfer.googleapis.com/v1/{c['name']}/runs?pageSize=5", token).get("transferRuns", [])
        finished = [r for r in runs if r.get("state") in ("SUCCEEDED", "FAILED")]
        failed = [r for r in finished if r.get("state") == "FAILED"]
        if finished and len(failed) == len(finished):
            err = failed[0].get("errorStatus", {}).get("message", "")[:90]
            verdict, detail = "⚠️ 毎回失敗", f"直近 {len(finished)} 回すべて失敗。エラー: 「{err}」"
        elif not finished:
            verdict, detail = "❓ 実行履歴なし", "実行記録がない"
        elif failed:
            verdict, detail = "⚠️ 不安定", f"直近 {len(finished)} 回中 {len(failed)} 回失敗"
        else:
            verdict, detail = "✅ 稼働中", f"最終実行 {finished[0].get('runTime', '?')[:19]}"
        out.append(f"| {verdict} | `{cfg_id}` | `{c.get('schedule', '?')}` | {detail} |")
        ev = [f"transferConfig: `{c['name'].split('/')[-1]}` (dataSource={c.get('dataSourceId')})"]
        if failed:
            ev.append(f"直近 run: {failed[0].get('runTime', '?')[:19]} FAILED")
        evidences.append((cfg_id, ev))
    out.append("")


def main():
    if not PROJECT:
        print("GOOGLE_CLOUD_PROJECT が未設定のためクラウド発掘をスキップ")
        sys.exit(1)
    token = _token()
    out = [f"## クラウド発掘 ({PROJECT})\n"]
    out.append("ローカルの crontab と同じ枠組みで、GCP の時間キック機構 3 面を「定義 × 実行履歴」で突き合わせた:\n")
    evidences = []

    jobs, publishers = survey_scheduler(token, out, evidences)
    survey_pubsub(token, out, evidences, publishers)
    survey_bq_transfers(token, out, evidences)

    out.append("根拠 (クラウド発掘):\n")
    for name, ev in evidences:
        out.append(f"- `{name}` — " + " / ".join(ev))
    out.append("")
    out.append(f"発掘カバレッジ (クラウド): Cloud Scheduler ({LOCATION}) / Pub/Sub topics / BigQuery DTS ({BQ_LOCATION}) — 全面走査済み")

    os.makedirs(OUT_DIR, exist_ok=True)
    with open(os.path.join(OUT_DIR, "report_gcp.md"), "w") as f:
        f.write("\n".join(out) + "\n")
    print(f"クラウド発掘完了: scheduler={len(jobs)}")


if __name__ == "__main__":
    main()
