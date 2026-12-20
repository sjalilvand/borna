#!/usr/bin/env bash
# برنا — راه‌انداز سریع (لینوکس / مک)
# اپ روی http://127.0.0.1:8765 با ذخیره خودکار بانک داده اجرا می‌شود.
set -e
cd "$(dirname "$0")"
exec python3 server/borna_server.py "$@"
