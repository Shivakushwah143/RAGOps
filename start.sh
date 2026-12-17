#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
[[ -f .env ]] || cp .env.example .env
[[ -x .venv/bin/python ]] || python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
npm --prefix frontend install --no-audit --no-fund
npm --prefix frontend run build
printf 'Open http://127.0.0.1:8000. Edit .env for Groq and restart.\n'
exec .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
