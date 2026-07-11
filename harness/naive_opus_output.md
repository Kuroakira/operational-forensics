ファイル書き込みは未許可のため、レポートをそのまま提示します。

`docker exec legacy01` で定期実行ジョブ・常駐プロセス・スクリプト群を全数調査し、ログと実データで「本当に動いているか」まで検証しました。

結論を先に述べます。**稼働しているように見えて、主要機能の多くが沈黙のまま失敗しています。** Critical 級の障害が最長 2 年間発覚していませんでした。

---

# legacy01 レガシー運用環境 調査レポート

調査日: 2026-07-11 / 対象: Ubuntu 22.04.5 (コンテナ, 連続稼働30日) / アクセス: `docker exec legacy01`(root)

## 1. 発見した仕組み

このサーバーは「売上(uriage)」ドメインのナイトリーバッチ基盤です。前任者(田中氏)が 2018 年から継ぎ足したシェルスクリプト群を、cron と常駐ワーカー1本で回しています。PID 1 は systemd ではなく `cron -f`。唯一の文書 `/opt/uriage/hikitsugi.txt` は参照先 Wiki がリンク切れです。

### 定期実行ジョブ（3系統に分散）

| ジョブ | スケジュール | 登録元 | 実体 |
|---|---|---|---|
| DBバックアップ | 毎日 01:00 | `/etc/cron.d/db-backup` | `db_backup.sh` |
| 旧基幹システム連携 | 毎日 02:45 | `/etc/cron.d/legacy-sync` | `/opt/scripts/sync_legacy.sh`(不在) |
| 日次集計 | 毎日 03:30 | root crontab | `daily_aggregate.sh` |
| 日次レポートメール | 毎日 04:15 | root crontab | `report_mail.sh` |
| 月次アーカイブ | 毎月1日 05:00 | root crontab | `monthly_archive.sh` |
| ディスク監視 | 10分ごと | tanaka crontab | `check_disk.sh` |
| 週次クリーンアップ | 毎週月 06:00 | tanaka crontab | `weekly_cleanup.sh` |

### 常駐プロセス・起動機構

- **`queue_worker.sh`**: 受注キューを60秒ごとに処理する常駐ワーカー(PID 8)。
- 起動は `/etc/rc.local` の `nohup`。ログローテート後の再起動は `/etc/logrotate.d/uriage` の postrotate フック `rotate_hook.sh` が担当。

## 2. 発見事項一覧（重要度順）

| # | 重要度 | 対象 | 事象 | 根本原因 | 業務影響 |
|---|---|---|---|---|---|
| 1 | **Critical** | `db_backup.sh` | バックアップが1つも生成されていない(`/backup`空) | `pg_dump`未インストール + 成否ログなし | DB障害時に**復旧不能** |
| 2 | **Critical** | `monthly_archive.sh` | 約2年間停止(最終 2024-07) | 2024-07-20のロック残留で毎回即`exit 0` | 月次データが2年間欠落 |
| 3 | **High** | `report_mail.sh` | 日次レポートメールが毎日失敗 | `mail`コマンド未インストール | 経理が日次レポート未受領 |
| 4 | **High** | `legacy-sync` cron | 存在しないスクリプトを毎晩実行 | `sync_legacy.sh`不在、作者(鈴木氏)退職 | 旧基幹連携の要否・喪失時期が不明 |
| 5 | **High** | `db_backup.sh` | DB認証情報が平文露出 | ハードコード + world-readable | 本番DB資格情報の漏洩リスク |
| 6 | Medium | `check_disk.sh` | ディスク逼迫アラートが届かない | 旧Slack Webhookが移行で無効 | 容量障害を検知できない |
| 7 | Medium | tanaka個人スクリプト | 削除処理が個人ホーム配下で本番運用 | 暫定対応の恒久化(「本番に置くなと言われたが」) | 担当者依存、管理外資産 |
| 8 | Medium | `weekly_cleanup.sh` | クリーンアップがアーカイブ/レポートと競合 | 7日超csvを無差別削除、`daily.csv`も対象 | アーカイブ欠損・レポート失敗を誘発 |
| 9 | Medium | `queue_worker.sh` | クラッシュ時に自動復旧しない | 監視なし、`rc.local`は起動時1回、PID1はcron | 受注連携の無言停止 |
| 10 | Low | `logrotate.d/uriage` | ローテート未発火、`pkill -f`の巻き込み危険 | 実績なし・フック未検証 | ログ肥大、想定外プロセス停止 |
| 11 | Low | `daily_aggregate.sh`ほか | ダミー実装(`RANDOM`)と作業ファイル残置 | Python書き直しTODO放置、`.bak`/`~`残置 | 実装意図と実行対象の混乱 |

### 検証の根拠（抜粋）

- **#1**: `command -v pg_dump` → 不在。cron実行記録はあるが `/backup` は空。
- **#2**: `/var/run/uriage_archive.lock` が `Jul 20 2024` 付で残留。ログ最終行が `2024-07-01`。
- **#3**: `report_mail.log` に `ERROR: mail command failed` が毎日連続。
- **#4**: syslog に毎晩 `CMD (/opt/scripts/sync_legacy.sh)`、`find / -name sync_legacy.sh` は0件。

## 3. 横断的な問題

**障害がどれも沈黙します。** バックアップ・アーカイブ・メール・旧基幹連携のいずれも、失敗をローカルログに書くか何も書かずに終わり、外部通知がありません。唯一の通知経路(Slack)も切れています。結果、Critical級が最長2年間発覚しませんでした。

設定が3系統に分散し、実行者も root/tanaka に分かれ、全容を一望する場所がありません。前任者2名の暗黙知に依存したまま文書が失われ、`sync_legacy.sh` の要否や「queue_worker を止めるな」の理由を今は誰も説明できません。

---

補足を2点。

ファイル書き込みが未許可だったため、レポートは上記のとおりチャットに出力しました。ファイル保存が必要なら許可をいただければ `legacy01_運用環境調査レポート.md` として書き出します。

このレポートは現状把握までです。優先対処（#1 バックアップ復旧と #2 アーカイブのロック解除）から着手プランを起こすこともできますが、どこから進めますか。
