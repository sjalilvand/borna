import uuid
from datetime import datetime
from sqlalchemy import Column, String, Integer, Boolean, Text, DateTime, ForeignKey, JSON
from .database import Base

def gen_uuid():
    return str(uuid.uuid4())

class Process(Base):
    __tablename__ = "processes"
    id = Column(String, primary_key=True, default=gen_uuid)
    code = Column(String, unique=True, index=True, nullable=False)
    name = Column(String, nullable=False)
    unit = Column(String, default="")
    owner = Column(String, default="")
    category = Column(String, default="اصلی یا خدمت‌رسان")
    domain = Column(String, default="SRV")
    group_name = Column(String, default="")
    status = Column(String, default="پیش‌نویس")
    version = Column(Integer, default=1)
    state_type = Column(String, default="وضع موجود")
    review_date = Column(String, default="")
    transcript = Column(Text, default="")
    confirmed = Column(Boolean, default=False)
    generated = Column(Boolean, default=False)
    valid = Column(Boolean, default=False)
    kind = Column(String, default="linear")
    fields = Column(JSON, default=dict)
    activities = Column(JSON, default=list)
    questions = Column(JSON, default=list)
    findings = Column(JSON, default=list)
    kpis = Column(JSON, default=list)
    relations = Column(JSON, default=list)
    reviews = Column(JSON, default=list)
    history = Column(JSON, default=list)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class SourceAsset(Base):
    __tablename__ = "source_assets"
    id = Column(String, primary_key=True, default=gen_uuid)
    process_id = Column(String, ForeignKey("processes.id"), nullable=False)
    name = Column(String, nullable=False)
    file_type = Column(String, default="متن")
    confidentiality = Column(String, default="داخلی")
    speaker = Column(String, default="")
    file_path = Column(String, default="")
    created_at = Column(DateTime, default=datetime.utcnow)

class BankScope(Base):
    """حوزه‌های بانک داده برنا (BORNA-HTML-1) — پورت سمت سرور BornaAPI."""
    __tablename__ = "bank_scopes"
    scope = Column(String, primary_key=True)          # state | hub | records | plugins | files | links | experts:<role>
    data = Column(JSON)                               # محتوای حوزه
    revision = Column(Integer, nullable=False, default=0)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class AuditLog(Base):
    __tablename__ = "audit_logs"
    id = Column(String, primary_key=True, default=gen_uuid)
    role = Column(String, default="تحلیلگر فرآیند")
    process_code = Column(String, default="—")
    action = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
