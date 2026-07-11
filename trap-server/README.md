# trap-server: 罠入りレガシーサーバー "legacy01"

運用考古学エージェントのデモ・評価環境。退職者「田中さん」が残した売上バッチサーバーを再現し、
発掘すべき遺物 12 種を仕込んである。遺物の正解リストは `ground-truth.yaml`(直接対決ハーネスの採点基準を兼ねる)。

認証情報・Webhook・ホスト名はすべて架空。

## 起動

```sh
docker compose up -d --build
```

起動のたびに `setup/gen_logs.py` が「今」を基準に過去ログを捏造し直すので、日付は常に新鮮。

## E2 スパイク (動的観測) を回す

```sh
docker compose exec legacy01 python3 /spike/dig_dynamic.py
```

cron 設定と syslog・アプリログを突き合わせて、各ジョブを
稼働中 / 毎回失敗 / ゾンビ / 参照切れ に機械判定する。

## 中を歩き回る

```sh
docker compose exec legacy01 bash
```

## 構成

- `payload/` — サーバーに置かれるファイル一式 (スクリプト・crontab・設定)
- `setup/plant.sh` — build 時に遺物を配置 (ユーザー作成・権限・古い mtime)
- `setup/gen_logs.py` — 起動時に syslog とアプリログを捏造
- `ground-truth.yaml` — 遺物 12 種の答え合わせ台帳
