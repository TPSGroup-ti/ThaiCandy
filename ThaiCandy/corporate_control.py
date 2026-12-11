"""ThaiCandy Corporate Control Center: owner-authenticated company registry and activity log."""
from __future__ import annotations

import hashlib
import hmac
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

COMPANY_STATUSES = {"prospect", "active", "paused", "closed", "under_review"}
CONTACT_CHANNELS = {"email", "phone", "meeting", "other"}
TASK_STATUSES = {"open", "in_progress", "done", "cancelled"}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class CompanyInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=2, max_length=200)
    registration_number: str | None = Field(default=None, max_length=64)
    company_type: str | None = Field(default=None, max_length=100)
    status: str = "prospect"
    address: str | None = Field(default=None, max_length=1000)
    website: str | None = Field(default=None, max_length=300)
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=64)
    notes: str | None = Field(default=None, max_length=5000)

    @field_validator("status")
    @classmethod
    def valid_status(cls, value: str) -> str:
        if value not in COMPANY_STATUSES:
            raise ValueError("unsupported company status")
        return value


class CompanyPatch(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str | None = Field(default=None, min_length=2, max_length=200)
    registration_number: str | None = Field(default=None, max_length=64)
    company_type: str | None = Field(default=None, max_length=100)
    status: str | None = None
    address: str | None = Field(default=None, max_length=1000)
    website: str | None = Field(default=None, max_length=300)
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=64)
    notes: str | None = Field(default=None, max_length=5000)

    @field_validator("status")
    @classmethod
    def valid_status(cls, value: str | None) -> str | None:
        if value is not None and value not in COMPANY_STATUSES:
            raise ValueError("unsupported company status")
        return value


class ContactInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    channel: str
    direction: str = "outbound"
    subject: str = Field(min_length=1, max_length=200)
    notes: str = Field(default="", max_length=5000)
    contact_person: str | None = Field(default=None, max_length=200)

    @field_validator("channel")
    @classmethod
    def valid_channel(cls, value: str) -> str:
        if value not in CONTACT_CHANNELS:
            raise ValueError("unsupported contact channel")
        return value

    @field_validator("direction")
    @classmethod
    def valid_direction(cls, value: str) -> str:
        if value not in {"inbound", "outbound"}:
            raise ValueError("direction must be inbound or outbound")
        return value


class TaskInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=2, max_length=200)
    description: str = Field(default="", max_length=3000)
    status: str = "open"
    due_date: str | None = Field(default=None, max_length=40)
    assignee: str | None = Field(default=None, max_length=200)

    @field_validator("status")
    @classmethod
    def valid_status(cls, value: str) -> str:
        if value not in TASK_STATUSES:
            raise ValueError("unsupported task status")
        return value


class TaskPatch(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=3000)
    status: str | None = None
    due_date: str | None = Field(default=None, max_length=40)
    assignee: str | None = Field(default=None, max_length=200)

    @field_validator("status")
    @classmethod
    def valid_status(cls, value: str | None) -> str | None:
        if value is not None and value not in TASK_STATUSES:
            raise ValueError("unsupported task status")
        return value


class CorporateStore:
    def __init__(self, path: str):
        self.path = path
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS companies (
                    id TEXT PRIMARY KEY, name TEXT NOT NULL, registration_number TEXT,
                    company_type TEXT, status TEXT NOT NULL, address TEXT, website TEXT,
                    email TEXT, phone TEXT, notes TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE UNIQUE INDEX IF NOT EXISTS idx_company_registration
                    ON companies(registration_number) WHERE registration_number IS NOT NULL AND registration_number <> '';
                CREATE TABLE IF NOT EXISTS contacts (
                    id TEXT PRIMARY KEY, company_id TEXT NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
                    channel TEXT NOT NULL, direction TEXT NOT NULL, subject TEXT NOT NULL,
                    notes TEXT NOT NULL, contact_person TEXT, created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS tasks (
                    id TEXT PRIMARY KEY, company_id TEXT NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
                    title TEXT NOT NULL, description TEXT NOT NULL, status TEXT NOT NULL,
                    due_date TEXT, assignee TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS audit_log (
                    id TEXT PRIMARY KEY, action TEXT NOT NULL, entity_id TEXT NOT NULL,
                    summary TEXT NOT NULL, created_at TEXT NOT NULL
                );
            """)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def audit(self, db, action: str, entity_id: str, summary: str):
        db.execute("INSERT INTO audit_log VALUES (?, ?, ?, ?, ?)",
                   (str(uuid.uuid4()), action, entity_id, summary[:500], now_iso()))

    @staticmethod
    def as_dict(row):
        return dict(row) if row else None


def create_corporate_router(db_path: str, admin_key_hash: str) -> APIRouter:
    router = APIRouter(tags=["ThaiCandy Corporate Control Center"])
    store = CorporateStore(db_path)

    def owner_auth(x_admin_key: str | None = Header(default=None, alias="X-Admin-Key")):
        if not x_admin_key or not hmac.compare_digest(
            hashlib.sha256(x_admin_key.encode("utf-8")).hexdigest(), admin_key_hash
        ):
            raise HTTPException(status_code=401, detail="Owner authentication required")
        return True

    def require_company(db, company_id: str):
        row = db.execute("SELECT * FROM companies WHERE id=?", (company_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Company not found")
        return dict(row)

    @router.get("/api/corporate/summary", dependencies=[Depends(owner_auth)])
    def summary():
        with store.connect() as db:
            companies = db.execute("SELECT status, COUNT(*) AS n FROM companies GROUP BY status").fetchall()
            tasks = db.execute("SELECT status, COUNT(*) AS n FROM tasks GROUP BY status").fetchall()
            contacts = db.execute("SELECT COUNT(*) FROM contacts").fetchone()[0]
        return {"companies_by_status": {r["status"]: r["n"] for r in companies},
                "tasks_by_status": {r["status"]: r["n"] for r in tasks}, "contact_logs": contacts}

    @router.get("/api/corporate/companies", dependencies=[Depends(owner_auth)])
    def list_companies(status: str | None = None, q: str | None = None):
        if status and status not in COMPANY_STATUSES:
            raise HTTPException(status_code=422, detail="Unsupported company status")
        sql = "SELECT * FROM companies"
        clauses, params = [], []
        if status:
            clauses.append("status=?"); params.append(status)
        if q:
            clauses.append("(name LIKE ? OR registration_number LIKE ?)")
            params.extend([f"%{q[:100]}%", f"%{q[:100]}%"])
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY name COLLATE NOCASE"
        with store.connect() as db:
            rows = [dict(r) for r in db.execute(sql, params).fetchall()]
        return {"total": len(rows), "companies": rows}

    @router.post("/api/corporate/companies", status_code=201, dependencies=[Depends(owner_auth)])
    def create_company(data: CompanyInput):
        company_id, stamp = "co_" + uuid.uuid4().hex[:16], now_iso()
        values = data.model_dump()
        try:
            with store.connect() as db:
                db.execute("""INSERT INTO companies
                    (id,name,registration_number,company_type,status,address,website,email,phone,notes,created_at,updated_at)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (company_id, values["name"], values["registration_number"], values["company_type"],
                     values["status"], values["address"], values["website"], values["email"],
                     values["phone"], values["notes"], stamp, stamp))
                store.audit(db, "company.created", company_id, values["name"])
                row = db.execute("SELECT * FROM companies WHERE id=?", (company_id,)).fetchone()
            return dict(row)
        except sqlite3.IntegrityError:
            raise HTTPException(status_code=409, detail="Registration number already exists") from None

    @router.get("/api/corporate/companies/{company_id}", dependencies=[Depends(owner_auth)])
    def company_detail(company_id: str):
        with store.connect() as db:
            company = require_company(db, company_id)
            company["contacts"] = [dict(r) for r in db.execute(
                "SELECT * FROM contacts WHERE company_id=? ORDER BY created_at DESC", (company_id,)).fetchall()]
            company["tasks"] = [dict(r) for r in db.execute(
                "SELECT * FROM tasks WHERE company_id=? ORDER BY created_at DESC", (company_id,)).fetchall()]
            return company

    @router.patch("/api/corporate/companies/{company_id}", dependencies=[Depends(owner_auth)])
    def update_company(company_id: str, data: CompanyPatch):
        changes = data.model_dump(exclude_unset=True)
        if not changes:
            raise HTTPException(status_code=400, detail="No fields supplied")
        with store.connect() as db:
            require_company(db, company_id)
            assignments = ", ".join(f"{key}=?" for key in changes)
            try:
                db.execute(f"UPDATE companies SET {assignments}, updated_at=? WHERE id=?",
                           [*changes.values(), now_iso(), company_id])
            except sqlite3.IntegrityError:
                raise HTTPException(status_code=409, detail="Registration number already exists") from None
            store.audit(db, "company.updated", company_id, ",".join(changes.keys()))
            return require_company(db, company_id)

    @router.delete("/api/corporate/companies/{company_id}", dependencies=[Depends(owner_auth)])
    def delete_company(company_id: str):
        with store.connect() as db:
            company = require_company(db, company_id)
            store.audit(db, "company.archived", company_id, company["name"])
            db.execute("UPDATE companies SET status='closed', updated_at=? WHERE id=?", (now_iso(), company_id))
        return {"ok": True, "status": "closed", "id": company_id}

    @router.post("/api/corporate/companies/{company_id}/contacts", status_code=201, dependencies=[Depends(owner_auth)])
    def add_contact(company_id: str, data: ContactInput):
        contact_id, stamp = "ct_" + uuid.uuid4().hex[:16], now_iso()
        with store.connect() as db:
            require_company(db, company_id)
            db.execute("INSERT INTO contacts VALUES (?,?,?,?,?,?,?,?,?)",
                (contact_id, company_id, data.channel, data.direction, data.subject,
                 data.notes, data.contact_person, stamp))
            store.audit(db, "contact.logged", company_id, data.subject)
            return dict(db.execute("SELECT * FROM contacts WHERE id=?", (contact_id,)).fetchone())

    @router.post("/api/corporate/companies/{company_id}/tasks", status_code=201, dependencies=[Depends(owner_auth)])
    def add_task(company_id: str, data: TaskInput):
        task_id, stamp = "tk_" + uuid.uuid4().hex[:16], now_iso()
        with store.connect() as db:
            require_company(db, company_id)
            db.execute("INSERT INTO tasks VALUES (?,?,?,?,?,?,?,?,?)",
                (task_id, company_id, data.title, data.description, data.status,
                 data.due_date, data.assignee, stamp, stamp))
            store.audit(db, "task.created", company_id, data.title)
            return dict(db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone())

    @router.patch("/api/corporate/tasks/{task_id}", dependencies=[Depends(owner_auth)])
    def update_task(task_id: str, data: TaskPatch):
        changes = data.model_dump(exclude_unset=True)
        if not changes:
            raise HTTPException(status_code=400, detail="No fields supplied")
        with store.connect() as db:
            row = db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Task not found")
            assignments = ", ".join(f"{key}=?" for key in changes)
            db.execute(f"UPDATE tasks SET {assignments}, updated_at=? WHERE id=?",
                       [*changes.values(), now_iso(), task_id])
            store.audit(db, "task.updated", row["company_id"], ",".join(changes.keys()))
            return dict(db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone())

    @router.get("/api/corporate/audit", dependencies=[Depends(owner_auth)])
    def audit_log(limit: int = 50):
        with store.connect() as db:
            rows = db.execute("SELECT * FROM audit_log ORDER BY created_at DESC LIMIT ?",
                              (max(1, min(limit, 200)),)).fetchall()
        return {"items": [dict(r) for r in rows]}

    @router.get("/corporate", response_class=HTMLResponse)
    def corporate_dashboard():
        return HTMLResponse(CORPORATE_HTML)

    return router


CORPORATE_HTML = """<!doctype html>
<html lang="th"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ThaiCandy Corporate Control Center</title>
<style>
:root{color-scheme:dark;--bg:#10151d;--panel:#192330;--line:#2b3a4b;--text:#edf3fa;--muted:#9eafc1;--accent:#e8b75b}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:15px system-ui,sans-serif}
main{max-width:1100px;margin:auto;padding:28px 18px}.top{display:flex;justify-content:space-between;gap:16px;align-items:center;flex-wrap:wrap}
h1{margin:0;font-size:26px}.muted{color:var(--muted)}.panel{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:18px;margin:18px 0}
input,select,textarea,button{font:inherit;border-radius:8px;border:1px solid var(--line);padding:10px;background:#111a25;color:var(--text);max-width:100%}
button{cursor:pointer;background:var(--accent);color:#20180a;border:0;font-weight:700}form{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px}.card{background:#111a25;border:1px solid var(--line);padding:14px;border-radius:10px}
.company{padding:14px 0;border-bottom:1px solid var(--line)}.company:last-child{border:0}.tag{color:var(--accent);font-size:12px}
</style></head><body><main>
<div class="top"><div><h1>🍬 ThaiCandy Corporate Control Center</h1><div class="muted">ทะเบียนบริษัท · การติดต่อ · งานติดตาม</div></div>
<div><input id="key" type="password" placeholder="Owner Admin Key" autocomplete="off"><button onclick="connect()">เชื่อมต่อ</button></div></div>
<section class="cards" id="summary"></section>
<section class="panel"><h2>เพิ่มบริษัท</h2><form id="companyForm">
<input name="name" placeholder="ชื่อบริษัท *" required><input name="registration_number" placeholder="เลขทะเบียน (ถ้ามี)">
<select name="status"><option value="prospect">Prospect</option><option value="active">Active</option><option value="under_review">Under review</option><option value="paused">Paused</option><option value="closed">Closed</option></select>
<input name="website" placeholder="เว็บไซต์"><input name="email" placeholder="อีเมล"><input name="phone" placeholder="โทรศัพท์">
<input name="address" placeholder="ที่อยู่"><input name="company_type" placeholder="ประเภทธุรกิจ"><textarea name="notes" placeholder="หมายเหตุ"></textarea><button>บันทึกบริษัท</button>
</form></section>
<section class="panel"><div class="top"><h2>บริษัทในทะเบียน</h2><input id="search" placeholder="ค้นหาชื่อหรือเลขทะเบียน" oninput="loadCompanies()"></div><div id="companies" class="muted">กรุณาเชื่อมต่อด้วย Owner Admin Key</div></section>
<p class="muted">รุ่นเริ่มต้น: บันทึกการติดต่อและงานผ่าน API; ยังไม่ส่งอีเมล/โทรออก และยังไม่เชื่อมทะเบียนนิติบุคคลภายนอก</p>
</main><script>
let adminKey='';
async function api(path,options={}){const r=await fetch(path,{...options,headers:{'Content-Type':'application/json','X-Admin-Key':adminKey,...(options.headers||{})}});if(!r.ok)throw new Error((await r.json()).detail||r.statusText);return r.json()}
async function connect(){adminKey=document.getElementById('key').value;if(!adminKey)return alert('กรุณากรอก Admin Key');try{await loadSummary();await loadCompanies()}catch(e){adminKey='';alert(e.message)}}
async function loadSummary(){const d=await api('/api/corporate/summary');document.getElementById('summary').innerHTML=[['บริษัททั้งหมด',Object.values(d.companies_by_status).reduce((a,b)=>a+b,0)],['Active',d.companies_by_status.active||0],['งานเปิด',d.tasks_by_status.open||0],['บันทึกติดต่อ',d.contact_logs]].map(x=>'<div class="card"><div class="muted">'+x[0]+'</div><strong style="font-size:25px">'+x[1]+'</strong></div>').join('')}
async function loadCompanies(){if(!adminKey)return;try{const q=document.getElementById('search').value;const d=await api('/api/corporate/companies?q='+encodeURIComponent(q));document.getElementById('companies').innerHTML=d.companies.map(c=>'<div class="company"><strong>'+esc(c.name)+'</strong> <span class="tag">'+esc(c.status)+'</span><div class="muted">'+esc(c.registration_number||'ยังไม่มีเลขทะเบียน')+' · '+esc(c.email||'')+' · '+esc(c.phone||'')+'</div><div class="muted">'+esc(c.website||'')+'</div></div>').join('')||'ยังไม่มีบริษัทในทะเบียน';}catch(e){document.getElementById('companies').textContent=e.message}}
function esc(v){return String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
document.getElementById('companyForm').addEventListener('submit',async e=>{e.preventDefault();try{const d=Object.fromEntries(new FormData(e.target));Object.keys(d).forEach(k=>{if(!d[k])d[k]=null});await api('/api/corporate/companies',{method:'POST',body:JSON.stringify(d)});e.target.reset();await loadSummary();await loadCompanies()}catch(err){alert(err.message)}})
</script></body></html>"""
