#!/bin/sh
# The page. Registered with the Sprite as an HTTP service on 8080.
export LIFER_DB=/data/plate-expectations.sqlite
export PYTHONPATH=/app
exec python3 /app/web/plan_page.py
