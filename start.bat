@echo off
rem برنا — راه‌انداز سریع (ویندوز)
rem اپ روی http://127.0.0.1:8765 با ذخیره خودکار بانک داده اجرا می‌شود.
chcp 65001 >nul
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 server\borna_server.py %*
) else (
  python server\borna_server.py %*
)
pause
