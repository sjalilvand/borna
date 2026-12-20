import os
from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

# مسیر پیش‌فرض: فایل borna.db کنار پوشه backend (مستقل از دایرکتوری اجرا)
_DEFAULT = "sqlite:///" + (Path(__file__).resolve().parent.parent / "borna.db").as_posix()
_KNOWN_SCHEMES = ("sqlite", "postgresql", "postgres", "mysql", "mssql", "oracle")

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
if DATABASE_URL.split(":", 1)[0].lower() not in _KNOWN_SCHEMES:
    if DATABASE_URL:
        print(f"[borna] DATABASE_URL نامعتبر نادیده گرفته شد؛ بانک پیش‌فرض استفاده می‌شود: {_DEFAULT}")
    DATABASE_URL = _DEFAULT

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args)
# autoflush فعال است تا کمکی‌های bank.py ردیف‌های تازه‌ی همین نشست را ببینند
SessionLocal = sessionmaker(autocommit=False, autoflush=True, bind=engine)
Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
