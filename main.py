# เซลล์นี้พ่อวางได้เลย ไม่ต้องใส่ !
import pathlib

code = r'''import os
import sqlite3
import secrets
import hashlib
from datetime import datetime, timezone
from typing import Optional
from fastapi import FastAPI, Header, HTTPException, Depends
from pydantic import BaseModel, Field

DB_PATH = os.getenv("DB_PATH", "thaicandy.db")
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "CHANGE_ME_PLEASE_12345678901234567890")
app = FastAPI(title="ThaiCandy Company Connector", version="2.0.0")

def now():
    return datetime.now(timezone.utc).isoformat()

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS companies (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            api_key_hash TEXT NOT NULL,
            active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            last_seen TEXT
        );
        CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id TEXT NOT NULL,
            payload TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS commands (
            id TEXT PRIMARY KEY,
            company_id TEXT NOT NULL,
            command_type TEXT NOT NULL,
            payload TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id TEXT,
            event TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """)
init_db()

def key_hash(key: str):
    return hashlib.sha256(key.encode()).hexdigest()

def require_admin(authorization: Optional[str] = Header(default=None)):
    expected = "Bearer " + ADMIN_TOKEN
    if not authorization or not secrets.compare_digest(authorization, expected):
        raise HTTPException(401, "Unauthorized")

def require_company(authorization: Optional[str] = Header(default=None)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Missing company API key")
    raw_key = authorization.removeprefix("Bearer ").strip()
    digest = key_hash(raw_key)
    with db() as con:
        row = con.execute("SELECT id, name FROM companies WHERE api_key_hash=? AND active=1", (digest,)).fetchone()
        if not row:
            raise HTTPException(401, "Invalid or revoked API key")
        con.execute("UPDATE companies SET last_seen=? WHERE id=?", (now(), row["id"]))
        return {"id": row["id"], "name": row["name"]}

class CompanyRegistration(BaseModel):
    company_name: str = Field(min_length=2, max_length=150)
    company_id: str = Field(pattern=r"^[A-Za-z0-9_-]{3,64}$")

class ReportInput(BaseModel):
    report_type: str = Field(min_length=1, max_length=80)
    data: dict

class CommandInput(BaseModel):
    command_type: str = Field(pattern=r"^(sync|refresh_status|generate_report)$")
    payload: dict = {}

@app.get("/health")
def health():
    return {"service": "ThaiCandy Connector", "status": "online"}

@app.post("/api/group/connector/register", dependencies=[Depends(require_admin)])
def register_company(body: CompanyRegistration):
    api_key = "tc_live_" + secrets.token_urlsafe(36)
    with db() as con:
        exists = con.execute("SELECT id FROM companies WHERE id=?", (body.company_id,)).fetchone()
        if exists:
            raise HTTPException(409, "Company ID already exists")
        con.execute("INSERT INTO companies (id, name, api_key_hash, created_at) VALUES (?, ?, ?, ?)", (body.company_id, body.company_name, key_hash(api_key), now()))
        con.execute("INSERT INTO audit_logs(company_id,event,created_at) VALUES(?,?,?)", (body.company_id, "company_registered", now()))
    return {"company_id": body.company_id, "company_name": body.company_name, "api_key": api_key, "warning": "Save this key securely. It cannot be retrieved again."}

@app.get("/api/group/connector/company")
def company_info(company=Depends(require_company)):
    return {"company_id": company["id"], "company_name": company["name"], "connected": True}

@app.post("/api/group/connector/heartbeat")
def heartbeat(company=Depends(require_company)):
    return {"company_id": company["id"], "status": "online", "server_time": now()}

@app.post("/api/group/connector/reports")
def submit_report(body: ReportInput, company=Depends(require_company)):
    import json
    with db() as con:
        con.execute("INSERT INTO reports(company_id,payload,created_at) VALUES(?,?,?)", (company["id"], json.dumps({"report_type": body.report_type, "data": body.data}), now()))
        con.execute("INSERT INTO audit_logs(company_id,event,created_at) VALUES(?,?,?)", (company["id"], "report_submitted", now()))
    return {"status": "accepted"}

@app.post("/api/group/connector/commands", dependencies=[Depends(require_admin)])
def create_command(company_id: str, body: CommandInput):
    import json
    command_id = secrets.token_urlsafe(18)
    with db() as con:
        company = con.execute("SELECT id FROM companies WHERE id=? AND active=1", (company_id,)).fetchone()
        if not company:
            raise HTTPException(404, "Company not found")
        con.execute("INSERT INTO commands (id,company_id,command_type,payload,created_at) VALUES(?,?,?,?,?)", (command_id, company_id, body.command_type, json.dumps(body.payload), now()))
    return {"command_id": command_id, "status": "pending"}

@app.get("/api/group/connector/commands")
def get_commands(company=Depends(require_company)):
    import json
    with db() as con:
        rows = con.execute("SELECT id,command_type,payload FROM commands WHERE company_id=? AND status='pending'", (company["id"],)).fetchall()
        result = []
        for row in rows:
            result.append({"id": row["id"], "command_type": row["command_type"], "payload": json.loads(row["payload"])})
        for r in result:
            con.execute("UPDATE commands SET status='delivered' WHERE id=?", (r["id"],))
    return {"commands": result}

@app.post("/api/group/connector/commands/{command_id}/ack")
def acknowledge_command(command_id: str, company=Depends(require_company)):
    with db() as con:
        result = con.execute("UPDATE commands SET status='completed' WHERE id=? AND company_id=? AND status='delivered'", (command_id, company["id"]))
        if result.rowcount == 0:
            raise HTTPException(404, "Command not found")
    return {"command_id": command_id, "status": "completed"}

@app.post("/api/group/connector/revoke/{company_id}", dependencies=[Depends(require_admin)])
def revoke_company(company_id: str):
    with db() as con:
        result = con.execute("UPDATE companies SET active=0 WHERE id=?", (company_id,))
        if result.rowcount == 0:
            raise HTTPException(404, "Company not found")
        con.execute("INSERT INTO audit_logs(company_id,event,created_at) VALUES(?,?,?)", (company_id, "company_revoked", now()))
    return {"company_id": company_id, "status": "revoked"}
'''

pathlib.Path("thaicandy-scc/app/main.py").write_text(code)
print("สร้างไฟล์เสร็จแล้วค่ะพ่อ!")
