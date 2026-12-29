#!/bin/sh
# One day's work. Called by the Sprite's daily automation.
set -e
mkdir -p /data
export LIFER_DB=/data/plate-expectations.sqlite
export LIFER_PROTEOME="${LIFER_PROTEOME:-UP000604391}"
export PYTHONPATH=/app
# The connector holds the API key; we only ever name the connection.
export PINECONE_CONNECTION_ID="${PINECONE_CONNECTION_ID:-yNW0W4-fH_TdR-G9NHS6LQ}"
export PINECONE_NAMESPACE="${PINECONE_NAMESPACE:-dark-matter}"
cd /app
python3 -m lifer.organism_daily --pathways "${LIFER_PATHWAYS_PER_DAY:-5}"
