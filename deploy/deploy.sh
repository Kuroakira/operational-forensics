#!/bin/bash
# Cloud Run へのデプロイ。前提: gcloud auth login / gcloud config set project 済み
set -euo pipefail

PROJECT=${1:-$(gcloud config get-value project 2>/dev/null)}
REGION=${REGION:-asia-northeast1}
VERTEX_LOCATION=${VERTEX_LOCATION:-global}
SERVICE=unyou-koukogaku

[ -n "$PROJECT" ] || { echo "usage: deploy.sh <PROJECT_ID>"; exit 1; }

gcloud services enable run.googleapis.com cloudbuild.googleapis.com \
    aiplatform.googleapis.com artifactregistry.googleapis.com --project "$PROJECT"

gcloud run deploy "$SERVICE" \
    --source "$(dirname "$0")/.." \
    --project "$PROJECT" \
    --region "$REGION" \
    --allow-unauthenticated \
    --memory 1Gi \
    --timeout 600 \
    --set-env-vars "GOOGLE_CLOUD_PROJECT=${PROJECT},GOOGLE_CLOUD_LOCATION=${VERTEX_LOCATION},GEMINI_MODEL=${GEMINI_MODEL:-gemini-2.5-flash}"

echo "デプロイ完了。サービス URL:"
gcloud run services describe "$SERVICE" --project "$PROJECT" --region "$REGION" --format 'value(status.url)'
