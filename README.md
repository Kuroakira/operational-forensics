# 運用考古学エージェント ⛏️

**退職者が残したレガシー運用環境を「発掘」し、根拠つきの発掘調査報告書を出す AI エージェント。**

DevOps × AI Agent Hackathon 提出作品。

🔗 **デモ**: https://unyou-koukogaku-191628866902.asia-northeast1.run.app
(「発掘調査を開始する」を押すと、エージェントの調査が進行ログで流れ、3〜5 分で報告書が出ます)

## 何をするものか

退職者「田中さん」が 2018 年から継ぎ足したバッチサーバー。crontab は 3 系統に散らばり、
月次アーカイブはロックファイル事故で 2 年間サイレント停止、レポートメールは毎晩失敗し続け、
引き継ぎメモには「月次アーカイブも動いている (はず)」と書かれている——

**探索対象は「勝手に動き続けている定期実行ジョブ」とその痕跡**です:

- 🖥 **サーバー内の定期実行 7 箇所** — 全ユーザーの crontab / /etc/cron.d / cron.daily 等 / systemd timer / at / rc.local / logrotate フック
- 📜 **実行の痕跡** — syslog・アプリログ・プロセス・ロックファイル・成果物。「設定がある」と「本当に動いている」は別物なので突き合わせる
- 📝 **スクリプト本文** — 平文の秘密情報、ファイル経由の隠れ依存、引き継ぎメモとの矛盾
- ☁️ **クラウド (GCP)** — Cloud Scheduler / Pub/Sub / BigQuery 定期クエリ + Cloud Logging の実行履歴

これらを**掘り漏らしなく調査**し、以下を出力します:

- **遺物目録** — 全定期実行機構 (crontab 全ユーザー / cron.d / systemd timer / at / rc.local / logrotate フック) の台帳
- **生死判定** — 設定 × 実行ログの突き合わせで「🧟 ゾンビ (起動はするが2年間仕事をしていない)」「⚠️ サイレント失敗」を根拠つきで判定
- **考古学者の追補調査書** — Gemini が未確定事項を自律調査し、「失われた理由」の推定と移行計画を執筆
- **クラウド発掘** — GCP の時間キック機構 3 面を同じ枠組みで発掘: Cloud Scheduler (「クラウドの crontab」)、Pub/Sub (**🕳️ 購読者ゼロのトピックへの虚空 publish** を検出)、BigQuery 定期クエリ (**消えたテーブルを参照し続ける「分析者の遺産」**を検出)

## アーキテクチャ

```mermaid
flowchart LR
    subgraph CR["Cloud Run (1コンテナに同居)"]
        UI["Web UI<br/>(Flask)"] --> AG["考古学者エージェント<br/>Gemini (Vertex AI)<br/>function calling loop"]
        AG -->|tool| CORE["発掘コア dig.py<br/>(deterministic)"]
        AG -->|tool| GCPD["クラウド発掘 dig_gcp.py"]
        AG -->|tool| RO["read_file / run_command<br/>(read-only + マスキング)"]
        CORE --> TRAP["罠入りレガシー環境 legacy01<br/>(遺物12種 + 捏造ログ)"]
        RO --> TRAP
    end
    GCPD --> SCH["Cloud Scheduler<br/>(移行残骸ジョブ)"]
    GCPD --> PS["Pub/Sub<br/>(虚空 publish)"]
    GCPD --> BQ["BigQuery 定期クエリ<br/>(分析者の遺産)"]
    GCPD --> LOG["Cloud Logging"]
```

**役割分担が設計の核心です**:

| 層 | 担当 | 理由 |
|---|---|---|
| deterministic core (`excavator/dig.py`) | 収集と主張。網羅チェックリスト・根拠引用・秘密マスキング | 「保証」は決定的コードでしか作れない |
| Gemini (`agent/archaeologist.py`) | 解釈と語り。未確定事項の自律調査・失われた理由の推定・移行計画 | 深い推論はモデルの勝ち (実測) |

## なぜこの役割分担か — 直接対決の実測

同じ罠環境 (遺物 12 種) を素の Claude Code と発掘させて採点した結果 (`harness/scorecard.md`):

|  | naive (sonnet) | naive (opus) | 本エージェント |
|---|---|---|---|
| 発見率 | 11/12 | 10/12 | 12/12 |
| 秘密情報 | **平文で報告書に転記** | 転記せず (運) | **必ずマスク (保証)** |
| 見逃し | at ジョブを黙って見逃し | at + systemd timer を見逃し | カバレッジ表で開示 |
| 再現性 | 毎回変わる | 毎回変わる | 決定的 (台帳になる) |

**発見率はもうモデルの実力。製品が作るのは「保証」** — 掘り漏らさない・検証できる・漏らさない・台帳になる。

## 使用技術 (ハッカソン要件)

- **実行基盤**: Cloud Run (罠環境 + エージェント同居のオールインワンコンテナ)
- **AI**: Vertex AI Gemini API (`gemini-2.5-flash`, function calling / 自律ツールループ)
- ほか: Cloud Scheduler / Pub/Sub / BigQuery Data Transfer Service + Cloud Logging (クラウド発掘の対象), Cloud Build

## ローカルで動かす

```sh
# 罠環境 + モックエージェント (LLM なし)
docker build -t koukogaku .
docker run -d -e AGENT_MOCK=1 -p 8080:8080 koukogaku
open http://localhost:8080

# 罠環境単体 + 発掘コアだけ試す
cd trap-server && docker compose up -d --build
docker compose exec legacy01 python3 /excavator/dig.py /out
```

デプロイは `deploy/deploy.sh <PROJECT_ID>`。Cloud Scheduler の罠は `gcp-traps/setup_traps.sh <PROJECT_ID>`。

## リポジトリ構成

```
trap-server/   罠入りレガシーサーバー (遺物12種 + ground-truth.yaml 採点台帳)
excavator/     発掘コア dig.py (deterministic) + dig_gcp.py (Cloud Scheduler 版)
agent/         考古学者エージェント (Gemini) + Web UI + ツール/マスキング層
harness/       直接対決ハーネス (素の Claude Code との実測比較)
deploy/        Cloud Run デプロイ
gcp-traps/     Cloud Scheduler の罠セットアップ
claudedocs/    プロダクトディスカバリー一式 (アイデア発散 → 前提検証 → 実験結果)
```

## 探索対象について (デモ構成の正直な注記)

- **サーバー発掘**: デモでは罠環境をエージェントと同じコンテナに同居させており、エージェントは**自分のいる環境**を掘ります (審査員が URL を開くだけで安全に動かせる構成)。実運用像は、ツール層 (`agent/tools.py` の `run_command` / `read_file`) を SSH 経由に差し替えて任意のサーバーを掘る形です — 直接対決実験 (`harness/`) では実際に `docker exec` 越しの別環境を掘っており、同じ理屈で拡張できます
- **クラウド発掘**: 環境変数で指定した GCP プロジェクトの Cloud Scheduler / Pub/Sub / BigQuery 定期クエリを read-only の API で発掘します (こちらは本物)

## 安全設計

- エージェントのシェルは **read-only 許可リスト制** (メタ文字拒否) — 何があっても対象環境を変更できない
- 秘密情報 (パスワード・Webhook) は **LLM に渡る前に**決定的にマスク
- 全ての主張に根拠 (`ファイル:行` / ログ行) を引用。根拠のない記述は「未確定事項」へ隔離

※ 罠環境の認証情報・ホスト名はすべて架空です。
