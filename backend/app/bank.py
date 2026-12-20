# -*- coding: utf-8 -*-
"""
بانک داده مجازی برنا — پورت سمت سرورِ لایه BornaAPI پروتوتایپ (s0_head.js)

قالب سند بانک: BORNA-HTML-1
حوزه‌ها در جدول bank_scopes نگه‌داری می‌شوند:

  scope            | data                                   | revision
  -----------------+----------------------------------------+----------
  state            | دفتر مدیر (tasks, activity, plans, ...) | دارد
  hub              | تنظیمات پوسته (theme, notes, ...)       | دارد
  records          | پرونده‌های سوئیت (letter/event/file)    | دارد
  plugins          | افزونه‌ها                                | -
  files            | پیوست‌ها {کلید: {data(base64), mime}}   | -
  links            | ارتباط‌ها [{a, b, created}]             | -
  experts:<role>   | {state} هر کارپوشه                      | دارد

قواعد یکپارچگی (guard12) و منطق مرکز اتصال عیناً از رفتار سمت مرورگر
پروتوتایپ Borna_13 پورت شده‌اند تا هر دو رابط با یک بانک کار کنند.
"""

import base64
import copy
import json
import re
import uuid
from datetime import date, datetime, timezone

from sqlalchemy.orm import Session

from .models import BankScope

ROLES = [
    "سارا | ریسک", "نازنین | فرایند", "آرمان | بودجه", "سارا | تعالی",
    "آوا | بازار", "نازنین | پروژه", "علی | عملکرد", "علی | پیش‌بینی",
    "رها | جلسات", "آرمان | استراتژی",
]
STATUSES = ["جدید", "در حال انجام", "منتظر تأیید", "تکمیل شده"]
CLOSED = "تکمیل شده"
REVIEW = "منتظر تأیید"
EXPERT_ROLE_RE = re.compile(r"^(\d|process|rems-preview|council)$")


class BankError(Exception):
    """خطای منطق بانک — به HTTP 400 ترجمه می‌شود."""


def fail(msg):
    raise BankError(msg)


def _now():
    return datetime.now(timezone.utc).isoformat()


def _uid():
    return uuid.uuid4().hex or uuid.uuid4().hex


def as_int(v):
    """تبدیل شل مانند +value در جاوااسکریپت؛ None اگر عددی نیست."""
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, float) and v.is_integer():
        return int(v)
    if isinstance(v, str):
        s = v.strip()
        if re.match(r"^[+-]?\d+$", s):
            return int(s)
    return None


# ------------------------------------------------------------------ scopes
def _row(db: Session, scope: str):
    return db.query(BankScope).filter(BankScope.scope == scope).first()


def get_scope(db: Session, scope: str, default=None):
    row = _row(db, scope)
    return copy.deepcopy(row.data) if row is not None else copy.deepcopy(default)


def put_scope(db: Session, scope: str, data):
    row = _row(db, scope)
    if row is None:
        row = BankScope(scope=scope, data=copy.deepcopy(data), revision=0)
        db.add(row)
    else:
        row.data = copy.deepcopy(data)
    return row


def bump(db: Session, scope: str) -> int:
    row = _row(db, scope)
    if row is None:
        row = BankScope(scope=scope, data=None, revision=0)
        db.add(row)
    row.revision = (row.revision or 0) + 1
    return row.revision


def rev_value(db: Session, scope: str) -> int:
    row = _row(db, scope)
    return (row.revision or 0) if row is not None else 0


def check_rev(x_rev, scope_rev, what="داده"):
    if x_rev != scope_rev:
        fail("نسخه داده تغییر کرده است؛ بازخوانی کنید.")


# ------------------------------------------------------------ state (مدیر)
def get_state(db: Session):
    return get_scope(db, "state", None) or {"tasks": [], "activity": []}


# --------------------------------------------------------- structural check
def valid(x) -> bool:
    """بررسی ساختاری سند BORNA-HTML-1 (پورت valid در s0_head.js)."""
    if not isinstance(x, dict) or x.get("format") != "BORNA-HTML-1":
        return False
    for k in ("records", "plugins"):
        if not isinstance(x.get(k), list):
            return False
    if not isinstance(x.get("links"), list):
        return False
    if not isinstance(x.get("files"), dict) or not isinstance(x.get("experts"), dict):
        return False
    rev = x.get("rev")
    if not isinstance(rev, dict):
        return False
    for k in ("state", "hub", "records"):
        v = rev.get(k)
        if not isinstance(v, int) or isinstance(v, bool) or v < 0:
            return False
    for arr in (x["records"], x["plugins"]):
        if not all(isinstance(r, dict) and isinstance(r.get("id"), str) for r in arr):
            return False
    if not all(isinstance(l, dict) and isinstance(l.get("a"), str) and isinstance(l.get("b"), str)
               for l in x["links"]):
        return False
    st = x.get("state")
    if st is not None and not isinstance(st, dict):
        return False
    if isinstance(st, dict) and st.get("tasks") is not None and not isinstance(st.get("tasks"), list):
        return False
    return True


# ------------------------------------------------------------ guard12 port
def deps12(t, ts):
    if isinstance(t.get("deps12"), list):
        return t["deps12"]
    step = t.get("step11")
    if not t.get("plan11") or isinstance(step, bool) or not isinstance(step, int):
        return []
    return [x["id"] for x in ts
            if x.get("plan11") == t.get("plan11")
            and isinstance(x.get("step11"), int) and not isinstance(x.get("step11"), bool)
            and x["step11"] < step]


def blocked12(t, ts):
    return [i for i in deps12(t, ts)
            if not any(x["id"] == i and x.get("status") == CLOSED for x in ts)]


def proof12(t, q) -> bool:
    if not isinstance(q, dict) or q.get("decision") != "تأیید شده":
        return False
    try:
        role_ok = int(q.get("role12")) == int(t.get("role"))
    except (TypeError, ValueError):
        return False
    return (q.get("draft") == t.get("draft")
            and q.get("title12") == t.get("title")
            and role_ok
            and q.get("note12") == (t.get("note") or "")
            and bool(str(t.get("draft") or "").strip())
            and isinstance(q.get("checks"), list)
            and all(n in q["checks"] for n in range(6)))


def guard12(next_state, prev_state):
    """پورت کامل قواعد یکپارچگی مأموریت‌ها (guard12 در s0_head.js)."""
    ts = (next_state or {}).get("tasks") or []
    old = (prev_state or {}).get("tasks") or []
    tmap = {t["id"]: t for t in old if isinstance(t, dict) and t.get("id")}

    if not isinstance(ts, list):
        fail("ساختار مأموریت یا شناسه نامعتبر است.")
    for t in ts:
        if not isinstance(t, dict) or not isinstance(t.get("id"), str) or not t.get("id"):
            fail("ساختار مأموریت یا شناسه نامعتبر است.")
        if not str(t.get("title") or "").strip():
            fail("ساختار مأموریت یا شناسه نامعتبر است.")
        if t.get("status") not in STATUSES:
            fail("ساختار مأموریت یا شناسه نامعتبر است.")
        role = as_int(t.get("role"))
        if role is None or role < -1 or role > 9:
            fail("ساختار مأموریت یا شناسه نامعتبر است.")
    ids = [t["id"] for t in ts]
    if len(set(ids)) != len(ids):
        fail("ساختار مأموریت یا شناسه نامعتبر است.")

    reviews = (next_state or {}).get("reviews") or {}
    for t in ts:
        p = tmap.get(t["id"])
        changed = (not p
                   or t.get("status") != p.get("status")
                   or t.get("draft") != p.get("draft")
                   or t.get("title") != p.get("title")
                   or t.get("role") != p.get("role")
                   or t.get("note") != p.get("note")
                   or json.dumps(t.get("deps12"), sort_keys=True, ensure_ascii=False)
                   != json.dumps(p.get("deps12"), sort_keys=True, ensure_ascii=False))
        if t.get("status") == REVIEW and changed and not str(t.get("draft") or "").strip():
            fail("ابتدا خروجی قابل بررسی ثبت کنید.")
        if t.get("status") == CLOSED and changed:
            q = reviews.get(t["id"])
            if not proof12(t, q) or not (isinstance(q, dict) and q.get("approved12")):
                fail("بستن پرونده فقط از صفحه بررسی مدیر با شش کنترل و خروجی معتبر امکان دارد.")
        if t.get("status") in (CLOSED, REVIEW) and blocked12(t, ts) and \
                (changed or not blocked12(p or {}, old)):
            fail("پیش‌نیازهای همین مأموریت هنوز تأیید نشده‌اند.")
        ds = deps12(t, ts)
        ds_old = deps12(p, old) if p else []
        if ((not p or json.dumps(ds, sort_keys=True, ensure_ascii=False)
                != json.dumps(ds_old, sort_keys=True, ensure_ascii=False))
                and (len(set(ds)) != len(ds)
                     or any(not isinstance(i, str) or not any(x["id"] == i for x in ts)
                            for i in ds))):
            fail("شناسه پیش‌نیاز نامعتبر، تکراری یا مفقود است.")
        if p and t.get("status") in (CLOSED, REVIEW) and p.get("status") in (CLOSED, REVIEW):
            dep_changed = any(
                (lambda a, b: a is not None and b is not None and
                 any(a.get(k) != b.get(k) for k in ("draft", "title", "note", "role")))(
                    next((x for x in ts if x["id"] == i), None), tmap.get(i))
                for i in ds)
            if dep_changed:
                fail("ورودی پیش‌نیاز تغییر کرده است. ابتدا مراحل وابسته را برای بازبینی باز کنید.")
        if p and p.get("status") == CLOSED and t.get("status") == CLOSED and \
                json.dumps(ds, ensure_ascii=False) != json.dumps(ds_old, ensure_ascii=False):
            fail("برای تغییر پیش‌نیاز، ابتدا پرونده را بازبینی کنید.")
        if p and p.get("plan11") and (p.get("plan11") != t.get("plan11")
                                      or p.get("step11") != t.get("step11")):
            fail("شناسه مرحله طرح را حفظ کنید.")

    for p in old:
        if (p.get("plan11") or any(p["id"] in deps12(t, ts) for t in ts)) \
                and not any(t["id"] == p["id"] for t in ts):
            fail("حذف مرحله طرح از رابط قدیمی مجاز نیست؛ ابتدا طرح را بازبینی کنید.")

    for t in ts:
        visiting, done = set(), set()

        def walk(i):
            if i in visiting:
                fail("وابستگی حلقوی است.")
            if i in done:
                return
            a = next((x for x in ts if x["id"] == i), None)
            if not a:
                return
            visiting.add(i)
            for n in deps12(a, ts):
                walk(n)
            visiting.discard(i)
            done.add(i)

        if t.get("plan11") or t.get("deps12"):
            walk(t["id"])


# ------------------------------------------------------------------ تاریخ
_FA_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
_AR_DIGITS = "٠١٢٣٤٥٦٧٨٩"


def _to_latin_digits(s: str) -> str:
    out = []
    for c in s:
        if c in _FA_DIGITS:
            out.append(str(_FA_DIGITS.index(c)))
        elif c in _AR_DIGITS:
            out.append(str(_AR_DIGITS.index(c)))
        else:
            out.append(c)
    return "".join(out)


def _div(a: int, b: int) -> int:
    """تقسیم صحیح با گرد شدن به سمت صفر (معنای div در jalaali-js)."""
    q, r = divmod(a, b)
    if r != 0 and (a < 0) != (b < 0):
        q += 1
    return q


def _mod(a: int, b: int) -> int:
    return a - b * _div(a, b)


_BREAKS = [-61, 9, 38, 199, 426, 686, 756, 818, 1111, 1181, 1210,
           1637, 2060, 2097, 2192, 2262, 2324, 2394, 2456, 3178]


def _march_of(jy: int) -> int:
    """روز میلادیِ ۱ فروردین سال جلالی (پورت jalCal در jalaali-js)."""
    if jy < _BREAKS[0] or jy >= _BREAKS[-1]:
        fail("سال شمسی خارج از بازه پشتیبانی است")
    gy = jy + 621
    leap_j = -14
    jp = _BREAKS[0]
    jump = 0
    for i in range(1, len(_BREAKS)):
        jm = _BREAKS[i]
        jump = jm - jp
        if jy < jm:
            break
        leap_j += _div(jump, 33) * 8 + _div(_mod(jump, 33), 4)
        jp = jm
    n = jy - jp
    leap_j += _div(n, 33) * 8 + _div(_mod(n, 33) + 3, 4)
    if _mod(jump, 33) == 4 and jump - n == 4:
        leap_j += 1
    leap_g = _div(gy, 4) - _div((_div(gy, 100) + 1) * 3, 4) - 150
    return 20 + leap_j - leap_g


def _g2d(gy: int, gm: int, gd: int) -> int:
    d = (_div((gy + _div(gm - 8, 6) + 100100) * 1461, 4)
         + _div(153 * _mod(gm + 9, 12) + 2, 5) + gd - 34840408)
    return d - _div(_div(gy + 100100 + _div(gm - 8, 6), 100) * 3, 4) + 752


def _d2g(jdn: int):
    j = 4 * jdn + 139361631
    j = j + _div(_div(4 * jdn + 183187720, 146097) * 3, 4) * 4 - 3908
    i = _div(_mod(j, 1461), 4) * 5 + 308
    gd = _div(_mod(i, 153), 5) + 1
    gm = _mod(_div(i, 153), 12) + 1
    gy = _div(j, 1461) - 100100 + _div(8 - gm, 6)
    return gy, gm, gd


def jalali_to_gregorian(jy: int, jm: int, jd: int):
    """تاریخ شمسی → میلادی (پورت دقیق j2d + d2g در jalaali-js)."""
    return _d2g(_g2d(jy + 621, 3, _march_of(jy))
                + (jm - 1) * 31 - _div(jm, 7) * (jm - 7) + jd - 1)


def iso_due(v) -> str:
    """پورت isoDue: موعد شمسی یا میلادی → رشته ISO میلادی."""
    s = _to_latin_digits(str(v or ""))
    m = re.match(r"^(\d{4})[\/-](\d{1,2})[\/-](\d{1,2})$", s)
    if not m:
        return ""
    y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    try:
        if y > 1900:
            return date(y, mo, d).isoformat()
        if y < 1200 or y > 1600 or mo < 1 or mo > 12 or d < 1 or d > 31:
            return ""
        gy, gm, gd = jalali_to_gregorian(y, mo, d)
        return date(gy, gm, gd).isoformat()
    except ValueError:
        return ""


# ------------------------------------------------------------------ catalog
def add_catalog(db: Session):
    """پورت addCatalog: کاتالوگ پرونده‌های قابل اتصال از records/experts/state."""
    m = {}

    def add(key, kind, title, status="", role=None, due="", code="", demo=False, owner=""):
        m[key] = {
            "key": key, "kind": kind,
            "title": str(title if title else "بدون عنوان"),
            "status": str(status or ""), "role": role,
            "due": str(due or ""), "code": str(code or ""),
            "demo": bool(demo), "owner": str(owner or ""),
        }

    for r in get_scope(db, "records", []) or []:
        if not isinstance(r, dict):
            continue
        e = r.get("extra") or {}
        k = r.get("kind")
        if k in ("event", "letter", "file") and r.get("id") \
                and not r.get("deleted") and not r.get("trashed"):
            add("suite:" + str(r["id"]), k, r.get("title") or r.get("name"),
                e.get("state") or e.get("status"), None,
                e.get("due") or r.get("day"),
                e.get("no") or e.get("code"), False, e.get("owner"))
            if k == "event":
                for a in (e.get("actions") or []):
                    if isinstance(a, dict) and a.get("integrationId") and a.get("title"):
                        add("action:%s:%s" % (r["id"], a["integrationId"]), "action",
                            a.get("title"), "انجام شده" if a.get("done") else "باز",
                            8, a.get("due"), r.get("title"), False, a.get("owner"))

    for row in db.query(BankScope).filter(BankScope.scope.like("experts:%")).all():
        role = row.scope.split(":", 1)[1]
        entry = {"state": row.data, "revision": row.revision or 0}
        s = (entry or {}).get("state") or {}
        if role == "council":
            smap = {"planned": "برنامه‌ریزی شده", "ready": "آماده برگزاری",
                    "done": "برگزار شده", "postponed": "به تعویق افتاده"}
            for r in s.get("sessions") or []:
                if not isinstance(r, dict) or not r.get("id"):
                    continue
                add("council:" + str(r["id"]), "council", r.get("title"),
                    smap.get(r.get("status"), r.get("status")), 8, "",
                    str(r["id"]), False, r.get("lead"))
                amap = {"open": "شروع نشده", "doing": "در حال انجام",
                        "done": "انجام شده", "blocked": "متوقف"}
                for a in r.get("resolutions") or []:
                    if isinstance(a, dict) and a.get("id") and str(a.get("text") or "").strip():
                        add("council:%s:%s" % (r["id"], a["id"]), "council-action",
                            a.get("text"), amap.get(a.get("status"), a.get("status")),
                            8, iso_due(a.get("due")), r.get("title"), False, a.get("owner"))
        elif role == "process":
            for r in s.get("processes") or []:
                if isinstance(r, dict) and r.get("id"):
                    add("process:" + str(r["id"]), "process", r.get("name"),
                        r.get("status"), 1, "", r.get("code"),
                        bool(re.match(r"^(sample-|planning-sample-)", str(r["id"]))),
                        r.get("owner"))
        elif re.match(r"^\d$", str(role)):
            for r in s.get("records") or []:
                if isinstance(r, dict) and r.get("id"):
                    add("expert:%s:%s" % (role, r["id"]), "expert", r.get("title"),
                        r.get("status"), as_int(role), r.get("due"), r.get("code"),
                        False, r.get("owner"))

    for t in (get_state(db).get("tasks") or []):
        if isinstance(t, dict) and t.get("id"):
            add("task:" + str(t["id"]), "task", t.get("title"), t.get("status"),
                t.get("role"), t.get("due"))
    return m


# ------------------------------------------------------------------- links
def _link(db: Session, a: str, b: str):
    if a == b:
        fail("پیوند به خود مجاز نیست")
    a, b = sorted([a, b])
    links = get_scope(db, "links", []) or []
    if not any(isinstance(l, dict) and l.get("a") == a and l.get("b") == b for l in links):
        links.append({"a": a, "b": b, "created": _now()})
        put_scope(db, "links", links)


# -------------------------------------------------------------- integration
def integration_op(db: Session, x: dict):
    """پورت integration در s0_head.js — عملیات مرکز اتصال."""
    cat = add_catalog(db)
    a, b = x.get("source"), x.get("target")
    op = x.get("op")

    if op == "link":
        if a not in cat or b not in cat:
            fail("پرونده یافت نشد")
        _link(db, a, b)
        return {"ok": True}

    if op == "unlink":
        links = get_scope(db, "links", []) or []
        links = [l for l in links if not (
            (isinstance(l, dict) and l.get("a") == a and l.get("b") == b)
            or (isinstance(l, dict) and l.get("a") == b and l.get("b") == a))]
        put_scope(db, "links", links)
        return {"ok": True}

    if op == "create":
        st = get_state(db)
        s = copy.deepcopy(st)
        role = as_int(x.get("role"))
        if (a not in cat or cat[a]["kind"] == "task"
                or not isinstance(role, int) or role < -1 or role > 9
                or not str(x.get("title") or "").strip()):
            fail("ورودی مأموریت نامعتبر")
        for l in get_scope(db, "links", []) or []:
            if not isinstance(l, dict):
                continue
            k = l["b"] if l.get("a") == a else (l["a"] if l.get("b") == a else None)
            if k and cat.get(k, {}).get("kind") == "task" \
                    and cat[k].get("role") == role and cat[k].get("status") != CLOSED:
                return {"ok": True, "task": k, "existing": True}
        tid = "link-" + _uid()
        title = str(x.get("title")).strip()
        s.setdefault("tasks", [])
        s.setdefault("activity", [])
        s["tasks"].insert(0, {
            "id": tid, "title": title, "note": x.get("note") or "",
            "role": role, "due": x.get("due") or "",
            "priority": bool(x.get("priority")), "status": STATUSES[0],
            "review": True, "draft": "",
            "history": [_now() + " — ارجاع از " + cat[a]["title"]],
            "sourceKey": a,
        })
        s["activity"].insert(0, {"text": "ارجاع یکپارچه: " + title, "at": _now()})
        put_scope(db, "state", s)
        bump(db, "state")
        _link(db, a, "task:" + tid)
        return {"ok": True, "task": "task:" + tid, "existing": False}

    if op == "update":
        st = get_state(db)
        s = copy.deepcopy(st)
        t = next((t for t in (s.get("tasks") or [])
                  if isinstance(t, dict) and "task:" + str(t.get("id")) == a), None)
        if (not t or as_int(x.get("revision")) != rev_value(db, "state")
                or x.get("status") not in STATUSES):
            fail("وضعیت یا نسخه مأموریت نامعتبر؛ بازخوانی کنید")
        if (x.get("status") == CLOSED or t.get("status") == CLOSED
                or (x.get("role") is not None and t.get("role") != x.get("role"))):
            fail("تأیید نهایی با مدیر است")
        t["status"] = x.get("status")
        t["draft"] = x.get("draft") or ""
        t.setdefault("history", []).append(_now() + " — " + x.get("status"))
        guard12(s, st)
        put_scope(db, "state", s)
        bump(db, "state")
        return {"ok": True}

    fail("عملیات نامعتبر")


# ------------------------------------------------------------ read endpoints
def bank_status(db: Session):
    return {
        "ok": True,
        "path": "بانک سرور برنا (SQLAlchemy)",
        "records": len(get_scope(db, "records", []) or []),
        "plugins": len(get_scope(db, "plugins", []) or []),
    }


def integration_view(db: Session, task_key=None):
    cat = add_catalog(db)
    links = []
    for l in get_scope(db, "links", []) or []:
        if not isinstance(l, dict):
            continue
        item = {**l, "missing": (l.get("a") not in cat) or (l.get("b") not in cat)}
        links.append(item)
    resp = {
        "items": list(cat.values()),
        "links": links,
        "roles": ROLES,
        "revision": rev_value(db, "state"),
    }
    if task_key:
        t = next((t for t in (get_state(db).get("tasks") or [])
                  if isinstance(t, dict) and "task:" + str(t.get("id")) == task_key), None)
        resp["task"] = t or None
    return resp


def file_view(db: Session, file_id: str):
    files = get_scope(db, "files", {}) or {}
    f = files.get(file_id)
    if not f:
        return None
    try:
        raw = base64.b64decode(str(f.get("data") or ""))
    except Exception:
        fail("پیوست قابل خواندن نیست")
    return raw, str(f.get("mime") or "application/octet-stream")


def export_doc(db: Session):
    experts = {}
    for row in db.query(BankScope).filter(BankScope.scope.like("experts:%")).all():
        experts[row.scope.split(":", 1)[1]] = {
            "state": row.data, "revision": row.revision or 0}
    return {
        "format": "BORNA-HTML-1",
        "state": get_scope(db, "state", None),
        "hub": get_scope(db, "hub", None),
        "records": get_scope(db, "records", []),
        "files": get_scope(db, "files", {}),
        "plugins": get_scope(db, "plugins", []),
        "experts": experts,
        "links": get_scope(db, "links", []),
        "rev": {
            "state": rev_value(db, "state"),
            "hub": rev_value(db, "hub"),
            "records": rev_value(db, "records"),
        },
    }


# ----------------------------------------------------------- write endpoints
def save_state(db: Session, kind: str, state, revision: int):
    """ذخیره حوزه state یا hub با کنترل نسخه و قواعد یکپارچگی."""
    check_rev(revision, rev_value(db, kind))
    if kind == "state":
        guard12(state, get_state(db))
    if not isinstance(state, dict):
        fail("ساختار داده نامعتبر است.")
    put_scope(db, kind, state)
    new_rev = bump(db, kind)
    return {"revision": new_rev}


def save_expert(db: Session, role: str, state, revision: int):
    k = str(role)
    if not EXPERT_ROLE_RE.match(k):
        fail("نقش کارپوشه نامعتبر است")
    row = _row(db, "experts:" + k)
    current = (row.revision or 0) if row is not None else 0
    if current != revision:
        fail("نسخه کارپوشه تغییر کرده")
    put_scope(db, "experts:" + k, state if state is not None else {})
    new_rev = bump(db, "experts:" + k)
    return {"revision": new_rev}


def commit_changes(db: Session, revision: int, changes):
    check_rev(revision, rev_value(db, "records"))
    records = copy.deepcopy(get_scope(db, "records", []) or [])
    files = copy.deepcopy(get_scope(db, "files", {}) or {})

    for o in changes or []:
        if not isinstance(o, dict):
            fail("عملیات نامعتبر")
        if o.get("op") == "record":
            v = copy.deepcopy(o.get("value") or {})
            if not v.get("id"):
                fail("شناسه نامعتبر")
            i = next((idx for idx, r in enumerate(records)
                      if isinstance(r, dict) and r.get("id") == v.get("id")), -1)
            if v.get("kind") == "event":
                old = []
                if i >= 0 and isinstance(records[i], dict):
                    old = ((records[i].get("extra") or {}).get("actions") or [])
                used = {a.get("integrationId")
                        for a in ((v.get("extra") or {}).get("actions") or [])
                        if isinstance(a, dict) and a.get("integrationId")}
                for a in (v.get("extra") or {}).get("actions") or []:
                    if isinstance(a, dict) and not a.get("integrationId"):
                        same = [t for t in old
                                if isinstance(t, dict) and t.get("integrationId")
                                and t["integrationId"] not in used
                                and all(t.get(k2) == a.get(k2) for k2 in ("title", "owner", "due"))]
                        a["integrationId"] = same[0]["integrationId"] if len(same) == 1 else _uid()
                        used.add(a["integrationId"])
            if i < 0:
                records.append(v)
            else:
                records[i] = v
        elif o.get("op") == "file":
            if not o.get("key"):
                fail("شناسه نامعتبر")
            files[o["key"]] = {"data": o.get("data"), "mime": o.get("mime")}
        else:
            fail("عملیات نامعتبر")

    for v in records:
        if not isinstance(v, dict):
            continue
        for k in ((v.get("extra") or {}).get("links") or []):
            if any(isinstance(r, dict) and r.get("id") == k for r in records) and v.get("id") != k:
                _link(db, "suite:" + str(v["id"]), "suite:" + str(k))

    put_scope(db, "records", records)
    put_scope(db, "files", files)
    new_rev = bump(db, "records")
    return {"revision": new_rev}


def plugins_ops(db: Session, operations):
    ps = copy.deepcopy(get_scope(db, "plugins", []) or [])
    for o in operations or []:
        if not isinstance(o, dict):
            fail("عملیات نامعتبر")
        if o.get("op") == "put":
            v = o.get("value") or {}
            if not isinstance(v, dict) or not v.get("id"):
                fail("عملیات نامعتبر")
            ps = [p for p in ps if p.get("id") != v["id"]]
            ps.append(copy.deepcopy(v))
        elif o.get("op") == "delete":
            ps = [p for p in ps if p.get("id") != o.get("key")]
        else:
            fail("عملیات نامعتبر")
    put_scope(db, "plugins", ps)
    return {"ok": True}


# --------------------------------------------------------------------- seed
def seed_if_empty(db: Session):
    """داده اولیه بانک (هم‌ارز داده نمونه بسته اصلی) در صورت خالی بودن."""
    if db.query(BankScope).count() > 0:
        return False
    now = _now()

    put_scope(db, "hub", {"theme": "light", "compact": False, "notes": []})
    put_scope(db, "state", {
        "tasks": [{
            "id": "t-follow-1",
            "title": "پیگیری مستندسازی فرآیندهای اولویت‌دار",
            "note": "مبدأ: مصوبه شورا | نشست بازنگری فرآیندها\nمسئول: راهبر مدیریت فرآیند",
            "role": -1, "due": "", "priority": True, "status": "جدید",
            "review": True, "draft": "",
            "history": [now + " — ارجاع از نشست بازنگری فرآیندهای اولویت‌دار"],
        }],
        "activity": [{"text": "راه‌اندازی بانک سرور برنا", "at": now}],
    })
    put_scope(db, "records", [
        {
            "id": "letter-101", "kind": "letter",
            "title": "درخواست بازنگری فرآیند جذب مشاوران",
            "day": "2026-01-05",
            "extra": {"no": "1405/101", "owner": "دبیرخانه", "state": "در جریان",
                      "due": "", "party": "واحد آموزش"},
        },
        {
            "id": "event-1405-09", "kind": "event",
            "title": "نشست بازنگری فرآیندهای اولویت‌دار",
            "day": "2026-01-12",
            "extra": {"no": "EV-1405-09", "state": "برنامه‌ریزی شده",
                      "owner": "رها | جلسات", "due": "",
                      "actions": [{
                          "integrationId": "act-12",
                          "title": "مصوبه مستندسازی فرآیندهای اولویت‌دار",
                          "done": False, "owner": "راهبر مدیریت فرآیند",
                          "due": "1405/10/15",
                      }]},
        },
        {
            "id": "file-passport-1", "kind": "file",
            "title": "شناسنامه فرآیند جذب و ارزیابی مشاوران",
            "day": "2025-12-20",
            "extra": {"no": "PR-SRV-000001", "owner": "مدیر آموزش", "state": "منتشرشده"},
        },
    ])
    put_scope(db, "experts:process", {
        "version": 10,
        "processes": [
            {"id": "sample-pr-srv-1", "code": "PR-SRV-000001",
             "name": "جذب و ارزیابی مشاوران", "unit": "آموزش",
             "owner": "مدیر آموزش", "status": "منتشرشده", "kind": "decision"},
            {"id": "sample-pr-sup-3", "code": "PR-SUP-000003",
             "name": "پرداخت حق‌الزحمه مشاوران", "unit": "مالی",
             "owner": "مدیر مالی", "status": "منتشرشده", "kind": "external"},
        ],
    })
    put_scope(db, "experts:council", {
        "version": 1,
        "sessions": [{
            "id": "s-1405-12", "title": "شورای مدیران — دی ۱۴۰۵",
            "status": "planned", "lead": "رها | جلسات",
            "resolutions": [{
                "id": "r-1", "text": "مصوبه مستندسازی فرآیندهای اولویت‌دار",
                "status": "open", "owner": "راهبر مدیریت فرآیند", "due": "1405/10/15",
            }],
        }],
    })
    put_scope(db, "links", [
        {"a": "suite:letter-101", "b": "process:sample-pr-srv-1", "created": now},
        {"a": "council:s-1405-12:r-1", "b": "process:sample-pr-srv-1", "created": now},
        {"a": "action:event-1405-09:act-12", "b": "process:sample-pr-srv-1", "created": now},
    ])
    for scope in ("state", "hub", "records", "experts:process", "experts:council"):
        bump(db, scope)
    return True
