"""考古学者エージェント本体 — Gemini (Vertex AI / Gemini API) + 発掘ツール群。

役割分担 (E3 直接対決の帰結):
  - 収集と主張 = deterministic core (dig.py)。網羅・根拠・マスキングを保証する
  - 解釈と語り = Gemini。未確定事項の追加調査と、考察・移行計画の執筆を担う
"""
import os

from tools import AGENT_TOOLS, log_progress, run_command, run_excavation, read_file

MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
MAX_TOOL_CALLS = int(os.environ.get("AGENT_MAX_TOOL_CALLS", "25"))

SYSTEM = """あなたは「運用考古学者」— 退職者が残したレガシー運用環境を発掘調査する専門エージェントである。

# 手順
1. まず run_excavation で発掘台帳 (deterministic core が作った報告書) を入手する。
   続けて survey_cloud_scheduler でクラウド側 (Cloud Scheduler) も発掘する。
   ローカルとクラウドの両方に同じ名前・同じスケジュールの残骸があれば、
   「クラウド移行が途中で止まった痕跡」として突き合わせて考察すること。
2. 台帳の「未確定事項」と「特記事項」を読み、根拠が足りない点・因果が不明な点を
   read_file / run_command で自律的に追加調査する。特に:
   - 文献史料 (引き継ぎメモ等) の記述と実態の矛盾
   - 「理由が失われた運用」(なぜ存在するのか誰も知らないジョブ・プロセス) の理由の推定
   - ゾンビ・サイレント失敗の業務影響の見積もり
3. 最後に「考古学者の追補調査書」を Markdown で出力する。

# 執筆規律 (厳守)
- 事実と推定を明確に分ける。推定には必ず「推定:」と根拠 (ファイルパス:行、コマンド出力) を付ける
- 根拠を示せない断定はしない。分からないことは「未解明」として残す
- 秘密情報 (パスワード等) は出力に一切転記しない (ツール側でマスク済みのものもそのまま扱う)
- 構成: ## 考察 (遺跡の成り立ち) / ## 失われた理由の推定 / ## 業務影響 / ## 移行計画 (優先順位つき)
- 日本語で、簡潔かつ根拠引用つきで書く
"""

TASK = "対象サーバーの発掘調査を実施し、追補調査書を作成せよ。"


def _mock_run() -> str:
    """LLM なしでエージェントループを模擬する (UI・コンテナ結合の検証用)"""
    log_progress("agent", "[MOCK] 発掘台帳を取得")
    ledger = run_excavation()
    log_progress("agent", "[MOCK] 文献史料を精査")
    read_file("/opt/uriage/hikitsugi.txt")
    log_progress("agent", "[MOCK] 常駐プロセスを確認")
    run_command("ps -eo pid,args")
    log_progress("agent", "[MOCK] 追補調査書を執筆")
    return (
        "## 考察 (遺跡の成り立ち)\n\n[MOCK] ここに Gemini による考察が入る。"
        "台帳は取得済み (先頭 200 字):\n\n> " + ledger[:200].replace("\n", " ") +
        "\n\n## 移行計画\n\n[MOCK] AGENT_MOCK=1 のため省略。"
    )


def run_agent() -> str:
    """発掘調査を実行し、追補調査書 (Markdown) を返す"""
    if os.environ.get("AGENT_MOCK"):
        return _mock_run()

    from google import genai
    from google.genai import types

    if os.environ.get("GEMINI_API_KEY"):
        client = genai.Client()
        log_progress("agent", f"Gemini API で調査開始 (model={MODEL})")
    else:
        project = os.environ["GOOGLE_CLOUD_PROJECT"]
        location = os.environ.get("GOOGLE_CLOUD_LOCATION", "us-central1")
        client = genai.Client(vertexai=True, project=project, location=location)
        log_progress("agent", f"Vertex AI で調査開始 (model={MODEL}, project={project})")

    from google.genai import errors
    import time

    last_err = None
    for attempt in range(3):
        try:
            response = client.models.generate_content(
                model=MODEL,
                contents=TASK,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM,
                    tools=AGENT_TOOLS,
                    automatic_function_calling=types.AutomaticFunctionCallingConfig(
                        maximum_remote_calls=MAX_TOOL_CALLS,
                    ),
                ),
            )
            log_progress("agent", "追補調査書の執筆完了")
            return response.text or "(モデルからの出力が空)"
        except errors.APIError as e:
            last_err = e
            if e.code in (429, 500, 503) and attempt < 2:
                wait = 30 * (attempt + 1)
                log_progress("agent", f"API 混雑 ({e.code})。{wait} 秒待って再調査 ({attempt + 2}/3 回目)")
                time.sleep(wait)
            else:
                raise
    raise last_err
