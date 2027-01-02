#!/usr/bin/env bash
# Run the BigQuery check from Google Cloud Shell (already authenticated):
#   curl -s --location https://raw.githubusercontent.com/dioarooj/conversation-emotion-timeline/main/warehouse/bq_cloudshell.sh | bash -s [branch]
set -e
PROJECT="${PROJECT:-$(gcloud config get-value project 2>/dev/null)}"
BRANCH="${1:-main}"
cd ~ && rm -rf cet && git clone -q -b "$BRANCH" https://github.com/dioarooj/conversation-emotion-timeline cet && cd cet
python3 -m venv .v && . .v/bin/activate
pip install -q -r warehouse/requirements.txt google-cloud-bigquery pyarrow db-dtypes > /tmp/pip.log 2>&1
python -m warehouse.pipeline > /tmp/pipeline.log 2>&1
python -m warehouse.bigquery --project "$PROJECT" 2>&1 | tail -40
