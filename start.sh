#!/usr/bin/env bash
# برنا — اجرای محلی بک‌اند FastAPI (بدون داکر)
# اپ روی http://127.0.0.1:8000 در دسترس است؛ مستندات: /docs
set -e
cd "$(dirname "$0")/backend"
PY=python3
if [ ! -d .venv ]; then
  "$PY" -m venv .venv
  .venv/bin/pip install -q -r requirements.txt
fi
exec .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 "$@"
