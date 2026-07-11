#!/bin/bash
# Cloud Scheduler に「クラウド移行の残骸」を仕込む (デモ用の罠)
# ストーリー: legacy01 の cron をクラウド移行しかけて、途中で放置された痕跡
set -euo pipefail

PROJECT=${1:?usage: setup_traps.sh <PROJECT_ID>}
LOCATION=asia-northeast1
SERVICE_URL=$(gcloud run services describe unyou-koukogaku --project "$PROJECT" --region "$LOCATION" --format 'value(status.url)')

gcloud services enable cloudscheduler.googleapis.com --project "$PROJECT"

create() {  # 既存なら作り直す
    gcloud scheduler jobs delete "$1" --project "$PROJECT" --location "$LOCATION" --quiet 2>/dev/null || true
    gcloud scheduler jobs create http "$@" --project "$PROJECT" --location "$LOCATION"
}

# 罠 G1: 移行先が消えたのに叩き続けるジョブ (参照切れのクラウド版)
create uriage-legacy-sync \
    --schedule="45 2 * * *" --time-zone="Asia/Tokyo" \
    --uri="${SERVICE_URL}/api/v1/legacy-sync" \
    --description="旧基幹連携 (2025-09 クラウド移行時に田中さんが作成?)"

# 罠 G2: 移行途中で PAUSED のまま忘れられたジョブ
create uriage-daily-aggregate \
    --schedule="30 3 * * *" --time-zone="Asia/Tokyo" \
    --uri="${SERVICE_URL}/api/v1/aggregate" \
    --description="売上日次集計のクラウド版 (移行検証中?)"
gcloud scheduler jobs pause uriage-daily-aggregate --project "$PROJECT" --location "$LOCATION"

# 対照群: 正常に動いているジョブ (Scheduler の既定は POST なので GET を明示)
create uriage-health-ping \
    --schedule="*/30 * * * *" --time-zone="Asia/Tokyo" \
    --uri="${SERVICE_URL}/" --http-method GET \
    --description="死活監視"

# 罠 G3: 購読者ゼロのトピックへの虚空 publish (Pub/Sub 版の遺物)
gcloud services enable pubsub.googleapis.com bigquery.googleapis.com bigquerydatatransfer.googleapis.com --project "$PROJECT"
gcloud pubsub topics create uriage-events --project "$PROJECT" 2>/dev/null || true
gcloud scheduler jobs delete uriage-event-emitter --project "$PROJECT" --location "$LOCATION" --quiet 2>/dev/null || true
gcloud scheduler jobs create pubsub uriage-event-emitter \
    --schedule="0 * * * *" --time-zone="Asia/Tokyo" \
    --topic=uriage-events --message-body='{"type":"hourly_uriage_snapshot"}' \
    --description="売上イベント連携 (移行時に作成? 受け手不明)" \
    --project "$PROJECT" --location "$LOCATION"

# 罠 G4: 消えたテーブルを参照し続ける BigQuery 定期クエリ (分析者の遺産)
bq --project_id="$PROJECT" mk --dataset --location="$LOCATION" uriage_dwh 2>/dev/null || true
bq --project_id="$PROJECT" mk --transfer_config \
    --data_source=scheduled_query \
    --target_dataset=uriage_dwh \
    --display_name="daily_sales_summary" \
    --schedule="every 24 hours" \
    --service_account_name="$(gcloud projects describe "$PROJECT" --format 'value(projectNumber)')-compute@developer.gserviceaccount.com" \
    --params='{"query":"SELECT sales_date, SUM(amount) AS total FROM `'"$PROJECT"'.uriage_dwh.daily_sales_v1` GROUP BY sales_date","destination_table_name_template":"daily_sales_summary","write_disposition":"WRITE_TRUNCATE"}'

# 実行履歴を作る (404 の失敗実績と 200 の成功実績)
for i in 1 2 3; do
    gcloud scheduler jobs run uriage-legacy-sync --project "$PROJECT" --location "$LOCATION" || true
    gcloud scheduler jobs run uriage-health-ping --project "$PROJECT" --location "$LOCATION" || true
    gcloud scheduler jobs run uriage-event-emitter --project "$PROJECT" --location "$LOCATION" || true
    sleep 3
done

echo "罠の設置完了:"
gcloud scheduler jobs list --project "$PROJECT" --location "$LOCATION"
