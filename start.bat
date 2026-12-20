@echo off
rem برنا — اجرای محلی بک‌اند FastAPI (بدون داکر)
rem اپ روی http://127.0.0.1:8000 در دسترس است؛ مستندات: /docs
chcp 65001 >nul
cd /d "%~dp0backend"
where py >nul 2>nul
if %errorlevel%==0 (
  if not exist .venv (
    py -3 -m venv .venv
    .venv\Scripts\pip install -q -r requirements.txt
  )
  .venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 %*
) else (
  if not exist .venv (
    python -m venv .venv
    .venv\Scripts\pip install -q -r requirements.txt
  )
  .venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 %*
)
pause
