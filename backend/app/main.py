import os
import re
import uuid
import xml.sax.saxutils as sax
from datetime import datetime
from typing import Optional, List, Any
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Form, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session
from contextlib import asynccontextmanager
from .database import Base, engine, get_db
from .models import Process, SourceAsset, AuditLog
from . import bank
from .bank import BankError

Base.metadata.create_all(bind=engine)


@asynccontextmanager
async def lifespan(app: FastAPI):
    db = next(get_db())
    try:
        bank.seed_if_empty(db)
        seed_data(db)
        db.commit()
    finally:
        db.close()
    yield


app = FastAPI(title="Borna & Rose Process Management API", version="1.0.0", lifespan=lifespan)

from fastapi.responses import HTMLResponse, FileResponse

EMBEDDED_DIR = os.path.join(os.path.dirname(__file__), "embedded")

def _serve_html(filename: str):
    path = os.path.join(EMBEDDED_DIR, filename)
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail=f"{filename} یافت نشد")
    return FileResponse(path, media_type="text/html; charset=utf-8")

@app.get("/", response_class=HTMLResponse)
def serve_borna_shell():
    return _serve_html("Borna_13.html")

@app.get("/borna-13", response_class=HTMLResponse)
def serve_borna_13():
    return _serve_html("Borna_13.html")

@app.get("/manager", response_class=HTMLResponse)
@app.get("/manager.html", response_class=HTMLResponse)
def serve_manager():
    return _serve_html("manager.html")

@app.get("/suite", response_class=HTMLResponse)
@app.get("/suite.html", response_class=HTMLResponse)
def serve_suite():
    return _serve_html("suite.html")

@app.get("/integration.html", response_class=HTMLResponse)
def serve_integration_html():
    return _serve_html("integration.html")

@app.get("/experts/{page_name}", response_class=HTMLResponse)
def serve_expert_page(page_name: str):
    safe = os.path.basename(page_name)
    fname = f"experts_{safe}" if not safe.startswith("experts_") else safe
    return _serve_html(fname)


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

STORAGE_DIR = os.getenv("STORAGE_DIR", "./storage")
os.makedirs(STORAGE_DIR, exist_ok=True)

BASE_FIELDS = [
    "هدف", "دامنه", "محرک", "ورودی", "خروجی", "قواعد",
    "ابزارها", "ارتباطات", "کنترل", "ریسک", "عملکرد", "بهبود", "منابع", "تأیید"
]

def default_fields():
    return {k: {"value": "", "status": "نامشخص", "source": ""} for k in BASE_FIELDS}

def log_audit(db: Session, role: str, code: str, action: str):
    db.add(AuditLog(role=role, process_code=code, action=action))

def seed_data(db: Session):
    if db.query(Process).count() == 0:
        samples = [
            ("PR-SRV-000001", "جذب و ارزیابی مشاوران", "آموزش", "مدیر آموزش", "اصلی یا خدمت‌رسان", "SRV", "decision", "پیش‌نویس"),
            ("PR-SRV-000002", "رسیدگی به درخواست مشاوره", "نظارت", "مدیر نظارت", "اصلی یا خدمت‌رسان", "SRV", "linear", "منتشرشده"),
            ("PR-SUP-000003", "پرداخت حق‌الزحمه مشاوران", "مالی", "مدیر مالی", "پشتیبان", "SUP", "external", "منتشرشده"),
            ("PR-MGT-000004", "تدوین برنامه آموزشی", "آموزش", "مدیر آموزش", "راهبری و مدیریتی", "MGT", "parallel", "نیازمند تکمیل"),
        ]
        for code, name, unit, owner, cat, dom, kind, status in samples:
            fields = default_fields()
            fields["محرک"] = {"value": f"دریافت درخواست {name}", "status": "صریح در منبع", "source": "داده اولیه"}
            fields["خروجی"] = {"value": f"ثبت نتیجه {name}", "status": "صریح در منبع", "source": "داده اولیه"}
            p = Process(
                code=code, name=name, unit=unit, owner=owner,
                category=cat, domain=dom, kind=kind, status=status,
                fields=fields,
                activities=[
                    {"id": "a1", "name": "دریافت درخواست", "role": f"کارشناس {unit}", "evidence": "داده نمونه", "status": "تأییدشده توسط کاربر"},
                    {"id": "a2", "name": "بررسی مدارک و کنترل", "role": f"کارشناس {unit}", "evidence": "داده نمونه", "status": "تأییدشده توسط کاربر"},
                    {"id": "a3", "name": "تأیید و ثبت نتیجه", "role": owner, "evidence": "داده نمونه", "status": "تأییدشده توسط کاربر"},
                ],
                questions=[],
                generated=True,
                valid=(status == "منتشرشده"),
                confirmed=True,
                transcript=f"فرآیند «{name}» با دریافت درخواست آغاز می‌شود.\nکارشناس {unit} مدارک را بررسی می‌کند.\nدر پایان {owner} نتیجه را تأیید و ثبت می‌کند."
            )
            db.add(p)
        db.commit()



# --- Schemas ---
class ProcessCreate(BaseModel):
    name: str
    unit: str = ""
    owner: str = ""
    category: str = "اصلی یا خدمت‌رسان"
    domain: str = "SRV"
    group_name: str = ""
    state_type: str = "وضع موجود"
    kind: str = "linear"
    transcript: str = ""

class TranscriptUpdate(BaseModel):
    transcript: str
    confirmed: bool = False
    role: str = "تحلیلگر فرآیند"

class PassportUpdate(BaseModel):
    name: Optional[str] = None
    owner: Optional[str] = None
    unit: Optional[str] = None
    category: Optional[str] = None
    domain: Optional[str] = None
    review_date: Optional[str] = None
    fields: Optional[dict] = None
    activities: Optional[list] = None
    kind: Optional[str] = None
    role: str = "تحلیلگر فرآیند"

class AnswerRequest(BaseModel):
    question_id: str
    answer: str
    role: str = "کارشناس فرآیند"

class ReviewRequest(BaseModel):
    decision: str
    note: str = ""
    role: str = "مالک فرآیند"

class IntegrationAction(BaseModel):
    op: str
    source: str
    target: Optional[str] = None
    role: Optional[int] = -1
    title: Optional[str] = None
    due: Optional[str] = ""
    note: Optional[str] = ""
    priority: Optional[bool] = False
    status: Optional[str] = None
    draft: Optional[str] = None
    revision: Optional[int] = None

# --- Health ---
@app.get("/api/v1/health")
def health():
    return {"status": "ok", "service": "borna-rose-api", "version": "1.0.0"}

# --- Processes ---
@app.get("/api/v1/processes")
def list_processes(q: str = "", db: Session = Depends(get_db)):
    items = db.query(Process).order_by(Process.created_at.desc()).all()
    if q:
        qn = q.strip().lower()
        items = [p for p in items if qn in f"{p.name} {p.code} {p.unit} {p.owner} {p.status}".lower()]
    return [serialize_process(p) for p in items]

def serialize_process(p: Process):
    return {
        "id": p.id, "code": p.code, "name": p.name, "unit": p.unit,
        "owner": p.owner, "category": p.category, "domain": p.domain,
        "group_name": p.group_name, "status": p.status, "version": p.version,
        "state_type": p.state_type, "review_date": p.review_date,
        "transcript": p.transcript, "confirmed": p.confirmed,
        "generated": p.generated, "valid": p.valid, "kind": p.kind,
        "fields": p.fields or default_fields(),
        "activities": p.activities or [],
        "questions": p.questions or [],
        "findings": p.findings or [],
        "kpis": p.kpis or [],
        "relations": p.relations or [],
        "reviews": p.reviews or [],
        "history": p.history or [],
    }

@app.post("/api/v1/processes")
def create_process(payload: ProcessCreate, db: Session = Depends(get_db)):
    seq = db.query(Process).count() + 1
    dom = (payload.domain or "SRV").upper()[:4]
    code = f"PR-{dom}-{seq:06d}"
    p = Process(
        code=code, name=payload.name.strip(), unit=payload.unit,
        owner=payload.owner, category=payload.category, domain=dom,
        group_name=payload.group_name, state_type=payload.state_type,
        kind=payload.kind, transcript=payload.transcript,
        fields=default_fields(), activities=[], questions=[]
    )
    db.add(p)
    log_audit(db, "تحلیلگر فرآیند", code, "ایجاد فرآیند جدید")
    db.commit()
    db.refresh(p)
    return serialize_process(p)

@app.get("/api/v1/processes/{pid}")
def get_process(pid: str, db: Session = Depends(get_db)):
    p = db.query(Process).filter(Process.id == pid).first()
    if not p:
        raise HTTPException(status_code=404, detail="فرآیند یافت نشد")
    return serialize_process(p)

@app.post("/api/v1/processes/{pid}/sources")
async def upload_source(
    pid: str,
    file: UploadFile = File(...),
    confidentiality: str = Form("داخلی"),
    speaker: str = Form(""),
    db: Session = Depends(get_db),
):
    p = db.query(Process).filter(Process.id == pid).first()
    if not p:
        raise HTTPException(status_code=404, detail="فرآیند یافت نشد")
    safe_name = f"{uuid.uuid4().hex}_{os.path.basename(file.filename)}"
    dest = os.path.join(STORAGE_DIR, safe_name)
    content = await file.read()
    with open(dest, "wb") as f:
        f.write(content)
    asset = SourceAsset(
        process_id=pid, name=file.filename,
        file_type=file.content_type or "فایل",
        confidentiality=confidentiality, speaker=speaker, file_path=dest
    )
    db.add(asset)
    log_audit(db, "کارشناس فرآیند", p.code, f"بارگذاری منبع: {file.filename}")
    db.commit()
    return {"id": asset.id, "name": asset.name, "size": len(content)}

@app.patch("/api/v1/processes/{pid}/transcript")
def update_transcript(pid: str, payload: TranscriptUpdate, db: Session = Depends(get_db)):
    p = db.query(Process).filter(Process.id == pid).first()
    if not p:
        raise HTTPException(status_code=404, detail="فرآیند یافت نشد")
    p.transcript = payload.transcript
    p.confirmed = payload.confirmed
    if not payload.confirmed:
        p.valid = False
    log_audit(db, payload.role, p.code, "تأیید متن" if payload.confirmed else "ویرایش متن")
    db.commit()
    db.refresh(p)
    return serialize_process(p)

@app.post("/api/v1/processes/{pid}/extract")
def extract_model(pid: str, db: Session = Depends(get_db)):
    p = db.query(Process).filter(Process.id == pid).first()
    if not p:
        raise HTTPException(status_code=404, detail="فرآیند یافت نشد")
    text = (p.transcript or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="متن منبع خالی است")

    parts = [s.strip() for s in re.split(r"[\n؛.!؟]+", text) if s.strip()]
    activities = []
    for i, part in enumerate(parts):
        m = re.match(r"^(کارشناس|مدیر|مسئول|سرپرست|واحد)\s+\S+", part)
        role = m.group(0) if m else (p.owner or f"کارشناس {p.unit or 'فرآیند'}")
        activities.append({
            "id": f"a{i+1}", "name": part[:120],
            "role": role, "evidence": part, "status": "استنباطی"
        })

    questions = [
        {"id": "owner", "field": "مالک", "text": "مالک و واحد متولی فرآیند چه کسی است؟", "blocking": True, "answer": p.owner, "done": bool(p.owner)},
        {"id": "start", "field": "محرک", "text": "نقطه شروع دقیق فرآیند چیست؟", "blocking": True, "answer": (p.fields or {}).get("محرک", {}).get("value", ""), "done": bool((p.fields or {}).get("محرک", {}).get("value"))},
        {"id": "end", "field": "خروجی", "text": "خروجی نهایی و دریافت‌کننده چیست؟", "blocking": True, "answer": (p.fields or {}).get("خروجی", {}).get("value", ""), "done": bool((p.fields or {}).get("خروجی", {}).get("value"))},
    ]
    if any(w in text for w in ["اگر", "در صورت", "نقص", "رد", "شرط"]):
        questions.append({"id": "decision", "field": "قواعد", "text": "در صورت نقص مدارک یا رد درخواست، مسیر جایگزین چیست؟", "blocking": True, "answer": "", "done": False})

    p.activities = activities
    p.questions = questions
    p.generated = True
    p.status = "نیازمند تکمیل" if any(q["blocking"] and not q["done"] for q in questions) else "آماده بررسی"
    p.kpis = [
        {"name": "زمان چرخه", "formula": "زمان پایان − زمان شروع", "unit": "ساعت", "target": "نامشخص", "status": "پیشنهادی"},
        {"name": "نرخ بازگشت برای اصلاح", "formula": "پرونده‌های برگشتی ÷ بررسی‌شده × ۱۰۰", "unit": "درصد", "target": "نامشخص", "status": "پیشنهادی"},
    ]
    p.findings = [
        {"title": "بازبینی نقاط تصمیم و تحویل بین نقش‌ها", "type": "ابهام / دوباره‌کاری", "basis": "فرضیه ساختاری", "proposal": "شرط تصمیم‌ها و مسئول هر مرحله را نهایی کنید.", "status": "پیشنهادی"}
    ]
    log_audit(db, "تحلیلگر فرآیند", p.code, "استخراج مدل ساختاریافته از متن")
    db.commit()
    db.refresh(p)
    return serialize_process(p)

@app.post("/api/v1/processes/{pid}/answers")
def submit_answer(pid: str, payload: AnswerRequest, db: Session = Depends(get_db)):
    p = db.query(Process).filter(Process.id == pid).first()
    if not p:
        raise HTTPException(status_code=404, detail="فرآیند یافت نشد")
    qs = list(p.questions or [])
    fields = dict(p.fields or default_fields())
    for q in qs:
        if q["id"] == payload.question_id:
            q["answer"] = payload.answer.strip()
            q["done"] = bool(payload.answer.strip())
            if q["id"] == "owner":
                p.owner = payload.answer.strip()
            elif q.get("field") in fields:
                fields[q["field"]] = {"value": payload.answer.strip(), "status": "تأییدشده توسط کاربر", "source": q["text"]}
    p.questions = qs
    p.fields = fields
    p.status = "نیازمند تکمیل" if any(q["blocking"] and not q["done"] for q in qs) else "آماده بررسی"
    log_audit(db, payload.role, p.code, f"ثبت پاسخ به پرسش {payload.question_id}")
    db.commit()
    db.refresh(p)
    return serialize_process(p)

@app.patch("/api/v1/processes/{pid}/passport")
def update_passport(pid: str, payload: PassportUpdate, db: Session = Depends(get_db)):
    p = db.query(Process).filter(Process.id == pid).first()
    if not p:
        raise HTTPException(status_code=404, detail="فرآیند یافت نشد")
    if p.status == "منتشرشده":
        raise HTTPException(status_code=409, detail="نسخه منتشرشده قفل است؛ نسخه جدید ایجاد کنید.")
    if payload.name is not None: p.name = payload.name
    if payload.owner is not None: p.owner = payload.owner
    if payload.unit is not None: p.unit = payload.unit
    if payload.category is not None: p.category = payload.category
    if payload.domain is not None: p.domain = payload.domain
    if payload.review_date is not None: p.review_date = payload.review_date
    if payload.fields is not None: p.fields = payload.fields
    if payload.activities is not None: p.activities = payload.activities
    if payload.kind is not None: p.kind = payload.kind
    p.valid = True
    log_audit(db, payload.role, p.code, "به‌روزرسانی شناسنامه فرآیند")
    db.commit()
    db.refresh(p)
    return serialize_process(p)

@app.post("/api/v1/processes/{pid}/publish")
def publish_process(pid: str, payload: ReviewRequest, db: Session = Depends(get_db)):
    p = db.query(Process).filter(Process.id == pid).first()
    if not p:
        raise HTTPException(status_code=404, detail="فرآیند یافت نشد")
    blocking = [q for q in (p.questions or []) if q.get("blocking") and not q.get("done")]
    if blocking:
        raise HTTPException(status_code=400, detail="پرسش‌های مسدودکننده هنوز بدون پاسخ هستند.")
    reviews = list(p.reviews or [])
    reviews.append({
        "role": payload.role, "decision": payload.decision,
        "note": payload.note, "time": datetime.utcnow().isoformat()
    })
    p.reviews = reviews
    if payload.decision == "انتشار":
        p.status = "منتشرشده"
        p.valid = True
    elif payload.decision == "برگشت":
        p.status = "برگشت برای اصلاح"
        p.valid = False
    log_audit(db, payload.role, p.code, f"تصمیم بررسی: {payload.decision}")
    db.commit()
    db.refresh(p)
    return serialize_process(p)

@app.get("/api/v1/processes/{pid}/exports/bpmn")
def export_bpmn(pid: str, db: Session = Depends(get_db)):
    p = db.query(Process).filter(Process.id == pid).first()
    if not p:
        raise HTTPException(status_code=404, detail="فرآیند یافت نشد")
    acts = p.activities or []
    esc = sax.escape
    nodes_xml = f'<bpmn:startEvent id="start" name="شروع"/>'
    flows_xml = ""
    prev = "start"
    for i, a in enumerate(acts):
        nid = a.get("id", f"a{i+1}")
        nodes_xml += f'<bpmn:task id="{esc(nid)}" name="{esc(a.get("name", ""))}"/>'
        flows_xml += f'<bpmn:sequenceFlow id="f{i+1}" sourceRef="{esc(prev)}" targetRef="{esc(nid)}"/>'
        prev = nid
    nodes_xml += f'<bpmn:endEvent id="end" name="پایان"/>'
    flows_xml += f'<bpmn:sequenceFlow id="f_end" sourceRef="{esc(prev)}" targetRef="end"/>'

    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL" id="def_{esc(p.code)}" targetNamespace="urn:borna:rose">
  <bpmn:process id="proc_{esc(p.code)}" name="{esc(p.name)}" isExecutable="false">
    {nodes_xml}
    {flows_xml}
  </bpmn:process>
</bpmn:definitions>"""
    return Response(content=xml, media_type="application/xml", headers={
        "Content-Disposition": f'attachment; filename="{p.code}.bpmn"'
    })

@app.get("/api/v1/audit")
def list_audit(db: Session = Depends(get_db)):
    logs = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(200).all()
    return [{"id": l.id, "role": l.role, "process": l.process_code, "action": l.action, "time": l.created_at.isoformat()} for l in logs]

# --- Borna Virtual Disk (بانک داده مجازی برنا) ---
# پورت سمت سرورِ لایه BornaAPI پروتوتایپ؛ صفحات مستقل و پوسته هر دو به این
# مسیرها متصل می‌شوند. خطای منطق بانک به شکل {"error": "..."} برگردانده می‌شود
# تا پیام‌های فارسی رابط کاربری دست‌نخورده باقی بماند.

def _disk(db: Session, fn, *args, **kwargs):
    try:
        result = fn(db, *args, **kwargs)
        db.commit()
        return JSONResponse(content=result)
    except BankError as e:
        db.rollback()
        return JSONResponse(status_code=400, content={"error": str(e)})
    except Exception as e:  # خطای غیرمنتظره — تراکنش حفظ یکپارچگی بازگردانی می‌شود
        db.rollback()
        return JSONResponse(status_code=500, content={"error": "خطای سرور بانک: " + str(e)})


@app.get("/disk/status")
def disk_status(db: Session = Depends(get_db)):
    return _disk(db, bank.bank_status)


@app.get("/disk/state")
@app.get("/disk/hub")
def disk_get_scope(request: Request, db: Session = Depends(get_db)):
    kind = request.url.path.rstrip("/").rsplit("/", 1)[1]

    def _read(db):
        row = db.query(bank.BankScope).filter(bank.BankScope.scope == kind).first()
        if row is None:
            return {"state": None, "revision": 0}
        return {"state": row.data, "revision": row.revision or 0}
    return _disk(db, _read)


class ScopeSave(BaseModel):
    state: Any = None
    revision: int


@app.post("/disk/state")
def disk_save_state(payload: ScopeSave, db: Session = Depends(get_db)):
    return _disk(db, bank.save_state, "state", payload.state, payload.revision)


@app.post("/disk/hub")
def disk_save_hub(payload: ScopeSave, db: Session = Depends(get_db)):
    return _disk(db, bank.save_state, "hub", payload.state, payload.revision)


@app.get("/disk/records")
def disk_records(db: Session = Depends(get_db)):
    def _read(db):
        return {
            "records": bank.get_scope(db, "records", []),
            "revision": bank.rev_value(db, "records"),
        }
    return _disk(db, _read)


@app.get("/disk/plugins")
def disk_plugins(db: Session = Depends(get_db)):
    def _read(db):
        return {"plugins": bank.get_scope(db, "plugins", [])}
    return _disk(db, _read)


@app.get("/disk/expert")
def disk_get_expert(role: Optional[str] = None, db: Session = Depends(get_db)):
    def _read(db):
        row = db.query(bank.BankScope).filter(
            bank.BankScope.scope == "experts:" + str(role or "")).first()
        if row is None:
            return {"state": None, "revision": 0}
        return {"state": row.data, "revision": row.revision or 0}
    return _disk(db, _read)


class ExpertSave(BaseModel):
    role: str
    state: Any = None
    revision: int


@app.post("/disk/expert")
def disk_save_expert(payload: ExpertSave, db: Session = Depends(get_db)):
    return _disk(db, bank.save_expert, payload.role, payload.state, payload.revision)


class CommitRequest(BaseModel):
    revision: int
    changes: List[dict] = []


@app.post("/disk/commit")
def disk_commit(payload: CommitRequest, db: Session = Depends(get_db)):
    return _disk(db, bank.commit_changes, payload.revision, payload.changes)


@app.post("/disk/plugins")
def disk_plugins_ops(payload: dict, db: Session = Depends(get_db)):
    return _disk(db, bank.plugins_ops, payload.get("operations"))


@app.get("/disk/integration")
def disk_integration(task: Optional[str] = None, db: Session = Depends(get_db)):
    return _disk(db, bank.integration_view, task)


@app.post("/disk/integration")
def disk_integration_mutate(payload: IntegrationAction, db: Session = Depends(get_db)):
    return _disk(db, bank.integration_op, payload.model_dump())


@app.get("/disk/export")
def disk_export(db: Session = Depends(get_db)):
    return _disk(db, bank.export_doc, )


@app.get("/disk/file")
def disk_file(id: Optional[str] = None, db: Session = Depends(get_db)):
    try:
        found = bank.file_view(db, id or "")
    except BankError as e:
        return JSONResponse(status_code=400, content={"error": str(e)})
    if not found:
        return JSONResponse(status_code=404, content={"error": "پیوست موجود نیست"})
    raw, mime = found
    return Response(content=raw, media_type=mime)


# --- پل هوش مصنوعی (در این نسخه غیرفعال؛ پاسخ شفاف به رابط کاربری) ---
@app.get("/madar-api/probe")
@app.post("/madar-api/probe")
def madar_probe():
    return JSONResponse(status_code=200, content={
        "ok": True, "model": "—", "mode": "offline", "ready": False,
        "detail": "سرویس مدل هوش مصنوعی روی این سرور فعال نیست؛ انتقال دستی به چت در دسترس است.",
    })


@app.post("/madar-api/chat")
@app.get("/madar-api/chat")
@app.get("/madar-api/status")
def madar_offline():
    return JSONResponse(status_code=503, content={
        "ok": False,
        "error": "رابط مدل در این نسخه فعال نیست؛ از انتقال دستی به چت استفاده کنید.",
    })


# --- پوسته راهبر React (اختیاری) ---
# در استقرار بدون داکر، خروجی build پوسته (frontend/dist) از همین سرور روی /shell
# سرو می‌شود تا همه‌چیز روی یک پورت در دسترس باشد. این مونت در انتهای فایل تعریف
# شده تا مسیرهای API و صفحات برنا همیشه اولویت داشته باشند.
FRONTEND_DIST = os.getenv(
    "FRONTEND_DIST",
    os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "dist")),
)
if os.path.isdir(FRONTEND_DIST):
    from fastapi.staticfiles import StaticFiles

    app.mount("/shell", StaticFiles(directory=FRONTEND_DIST, html=True), name="shell")
