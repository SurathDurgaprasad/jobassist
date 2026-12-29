#!/usr/bin/env bash
# Deploys jobassist (python -m jobassist serve-cloud) to Google Cloud Run in Mumbai.
#
# Run it yourself, after `gcloud auth login`, from the repository root:
#   PROJECT_ID=your-project ./deploy/cloudrun.sh
# It stops before each step that creates something and asks you to press Enter.
# The service keeps no data: the tracker is off on the hosted site until accounts exist.
set -euo pipefail

: "${PROJECT_ID:?set PROJECT_ID}"
REGION="${REGION:-asia-south1}"          # Mumbai
SERVICE="${SERVICE:-jobassist}"
WITH_AI="${WITH_AI:-0}"                  # 1 = use the anthropic-api-key and jobassist-pro-code secrets

step() { echo; echo "== $1"; read -r -p "Press Enter to run this step (Ctrl+C to stop) "; }

gcloud config set project "$PROJECT_ID"

step "Enable Cloud Run, Cloud Build, Artifact Registry and Secret Manager APIs"
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com \
  secretmanager.googleapis.com

SECRETS=()
if [ "$WITH_AI" = "1" ]; then
  step "Store the Anthropic API key and the Pro access code in Secret Manager (you type them; not shown)"
  for name in anthropic-api-key jobassist-pro-code; do
    if ! gcloud secrets describe "$name" >/dev/null 2>&1; then
      read -r -s -p "Value for $name: " VAL; echo
      printf '%s' "$VAL" | gcloud secrets create "$name" --data-file=- --replication-policy=automatic
      unset VAL
    fi
  done
  PROJECT_NUMBER=$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')
  for name in anthropic-api-key jobassist-pro-code; do
    gcloud secrets add-iam-policy-binding "$name" \
      --member="serviceAccount:${PROJECT_NUMBER}-compute@developer.gserviceaccount.com" \
      --role=roles/secretmanager.secretAccessor >/dev/null
  done
  SECRETS=(--set-secrets "ANTHROPIC_API_KEY=anthropic-api-key:latest,JOBASSIST_PRO_ACCESS_CODE=jobassist-pro-code:latest")
fi

step "Build from source and deploy $SERVICE (scales to zero when idle, at most 2 instances)"
gcloud run deploy "$SERVICE" --source . --region "$REGION" --allow-unauthenticated \
  --cpu 1 --memory 512Mi --concurrency 40 --min-instances 0 --max-instances 2 --timeout 120 \
  ${SECRETS[@]+"${SECRETS[@]}"}

URL=$(gcloud run services describe "$SERVICE" --region "$REGION" --format='value(status.url)')
echo
echo "Deployed: $URL"
curl -fsS "$URL/api/health" && echo "  <- health check"
