"""Public company application intake with owner-only review and approval."""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from corporate_control import now_iso


class ApplicationInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    company_kind: str
    name: str = Field(min_length=2, max_length=200)
    registration_number: str | None = Field(default=None, max_length=64)
    company_type: str | None = Field(default=None, max_length=100)
    address: str | None = Field(default=None, max_length=1000)
    website: str | None = Field(default=None, max_length=300)
    email: str = Field(min_length=5, max_length=254)
    phone: str | None = Field(default=None, max_length=64)
    contact_name: str = Field(min_length=2, max_length=200)
    consent: bool

    @field_validator("company_kind")
    @classmethod
    def valid_company_kind(cls, value: str) -> str:
        if value not in {"affiliate", "partner"}:
            raise ValueError("company_kind must be affiliate or partner")
        return value

    @field_validator("email")
    @classmethod
    def valid_email(cls, value: str) -> str:
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
            raise ValueError("valid business email is required")
        return value.lower()

    @field_validator("website")
    @classmethod
    def valid_website(cls, value: str | None) -> str | None:
        if value is None:
            return value
        parsed = urlparse(value)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("website must be an HTTPS URL without embedded credentials")
        return value.rstrip("/")

    @field_validator("consent")
    @classmethod
    def require_consent(cls, value: bool) -> bool:
        if value is not True:
            raise ValueError("consent is required")
        return value


class RejectionInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    reason: str = Field(min_length=2, max_length=1000)


def create_onboarding_router(db_path: str, admin_key_hash: str) -> APIRouter:
    router = APIRouter(tags=["ThaiCandy Company Onboarding"])
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)

    def connect():
        db = sqlite3.connect(db_path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    with connect() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS company_applications (
                id TEXT PRIMARY KEY,
                company_kind TEXT NOT NULL,
                name TEXT NOT NULL,
                registration_number TEXT,
                company_type TEXT,
                address TEXT,
                website TEXT,
                email TEXT NOT NULL,
                phone TEXT,
                contact_name TEXT NOT NULL,
                consent_at TEXT NOT NULL,
                status TEXT NOT NULL,
                decision_reason TEXT,
                company_id TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE UNIQUE INDEX IF NOT EXISTS idx_pending_application_registration
                ON company_applications(registration_number)
                WHERE registration_number IS NOT NULL
                  AND registration_number <> ''
                  AND status IN ('pending_review', 'approved');
        """)

    def owner_auth(x_admin_key: str | None = Header(default=None, alias="X-Admin-Key")):
        if not x_admin_key or not hmac.compare_digest(
            hashlib.sha256(x_admin_key.encode("utf-8")).hexdigest(), admin_key_hash
        ):
            raise HTTPException(status_code=401, detail="Owner authentication required")

    def get_application(db, application_id: str):
        row = db.execute("SELECT * FROM company_applications WHERE id=?", (application_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Application not found")
        return dict(row)

    @router.get("/join", response_class=HTMLResponse)
    def join_page():
        return HTMLResponse("""<!doctype html>
<html lang="th"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>สมัครบริษัท | ThaiCandy</title>
<style>body{font-family:system-ui,sans-serif;max-width:720px;margin:32px auto;padding:0 16px;color:#222}
label{display:block;margin:12px 0 4px}input,select{box-sizing:border-box;width:100%;padding:10px;border:1px solid #bbb;border-radius:8px}
button{margin-top:18px;padding:12px 20px;border:0;border-radius:8px;background:#222;color:white}
small{color:#555}#result{margin-top:16px;white-space:pre-wrap}</style>
<h1>สมัครเข้าร่วม ThaiCandy</h1>
<p>สำหรับบริษัทในเครือและบริษัทพันธมิตรภายนอก การส่งใบสมัครยังไม่ถือว่าได้รับอนุมัติ</p>
<form id="application">
<label>ประเภทบริษัท</label><select name="company_kind"><option value="affiliate">บริษัทในเครือ</option><option value="partner">บริษัทภายนอก / พันธมิตร</option></select>
<label>ชื่อบริษัท *</label><input name="name" required minlength="2" maxlength="200">
<label>เลขทะเบียนนิติบุคคล</label><input name="registration_number" maxlength="64">
<label>ประเภทนิติบุคคล</label><input name="company_type" maxlength="100">
<label>ที่อยู่</label><input name="address" maxlength="1000">
<label>เว็บไซต์ (HTTPS)</label><input name="website" type="url" placeholder="https://example.co.th">
<label>อีเมลบริษัท *</label><input name="email" type="email" required>
<label>โทรศัพท์</label><input name="phone" maxlength="64">
<label>ชื่อผู้ประสานงานที่ได้รับมอบหมาย *</label><input name="contact_name" required minlength="2" maxlength="200">
<label><input style="width:auto" name="consent" type="checkbox" required> ยินยอมให้ ThaiCandy ใช้ข้อมูลนี้เพื่อตรวจสอบใบสมัครและติดต่อกลับ</label>
<button type="submit">ส่งใบสมัคร</button></form><p id="result" role="status"></p>
<script>
document.getElementById('application').addEventListener('submit',async e=>{
 e.preventDefault();const f=new FormData(e.target);const data=Object.fromEntries(f.entries());data.consent=f.get('consent')==='on';
 const out=document.getElementById('result');out.textContent='กำลังส่งใบสมัคร...';
 try{const r=await fetch('/api/onboarding/applications',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
 const body=await r.json();if(!r.ok)throw new Error(body.detail?.[0]?.msg||body.detail||'ส่งใบสมัครไม่สำเร็จ');
 out.textContent='รับใบสมัครแล้ว เลขที่ '+body.id+' สถานะ: รอตรวจสอบและอนุมัติโดย ThaiCandy';e.target.reset();
 }catch(err){out.textContent=String(err.message||err);}
});
</script></html>""")

    @router.post("/api/onboarding/applications", status_code=201)
    def submit_application(data: ApplicationInput):
        application_id = "app_" + uuid.uuid4().hex[:16]
        stamp = now_iso()
        values = data.model_dump()
        with connect() as db:
            if values.get("registration_number"):
                reg = values["registration_number"].strip()
                existing_company = db.execute(
                    "SELECT id FROM companies WHERE registration_number=? LIMIT 1", (reg,)
                ).fetchone()
                existing_application = db.execute(
                    """SELECT id FROM company_applications WHERE registration_number=?
                       AND status IN ('pending_review','approved') LIMIT 1""", (reg,)
                ).fetchone()
                if existing_company or existing_application:
                    raise HTTPException(status_code=409, detail="Registration number already exists")
            db.execute("""INSERT INTO company_applications
                (id,company_kind,name,registration_number,company_type,address,website,email,phone,
                 contact_name,consent_at,status,decision_reason,company_id,created_at,updated_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,'pending_review',NULL,NULL,?,?)""",
                (application_id, values["company_kind"], values["name"], values.get("registration_number"),
                 values.get("company_type"), values.get("address"), values.get("website"), values["email"],
                 values.get("phone"), values["contact_name"], stamp, stamp, stamp))
        return {"id": application_id, "company_kind": values["company_kind"],
                "status": "pending_review", "created_at": stamp}

    @router.get("/api/onboarding/applications", dependencies=[Depends(owner_auth)])
    def list_applications(status: str | None = "pending_review"):
        if status not in {None, "pending_review", "approved", "rejected"}:
            raise HTTPException(status_code=422, detail="Unsupported application status")
        with connect() as db:
            if status is None:
                rows = db.execute("SELECT * FROM company_applications ORDER BY created_at DESC").fetchall()
            else:
                rows = db.execute("SELECT * FROM company_applications WHERE status=? ORDER BY created_at DESC",
                                  (status,)).fetchall()
        return {"total": len(rows), "applications": [dict(row) for row in rows]}

    @router.post("/api/onboarding/applications/{application_id}/approve",
                 dependencies=[Depends(owner_auth)])
    def approve_application(application_id: str):
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            application = get_application(db, application_id)
            if application["status"] != "pending_review":
                raise HTTPException(status_code=409, detail="Application has already been decided")
            if application["registration_number"]:
                duplicate = db.execute("SELECT id FROM companies WHERE registration_number=?",
                                       (application["registration_number"],)).fetchone()
                if duplicate:
                    raise HTTPException(status_code=409, detail="Company registration number already exists")
            company_id, stamp = "co_" + uuid.uuid4().hex[:16], now_iso()
            db.execute("""INSERT INTO companies
                (id,name,registration_number,company_type,status,address,website,email,phone,notes,created_at,updated_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (company_id, application["name"], application["registration_number"],
                 application["company_type"], "active", application["address"], application["website"],
                 application["email"], application["phone"],
                 "Onboarded via approved application " + application_id, stamp, stamp))
            db.execute("""UPDATE company_applications SET status='approved',company_id=?,updated_at=?
                          WHERE id=?""", (company_id, stamp, application_id))
            db.execute("INSERT INTO audit_log VALUES (?,?,?,?,?)",
                       (str(uuid.uuid4()), "onboarding.approve", application_id,
                        "Approved company " + company_id, stamp))
            company = dict(db.execute("SELECT * FROM companies WHERE id=?", (company_id,)).fetchone())
        return {"id": application_id, "status": "approved", "company": company}

    @router.post("/api/onboarding/applications/{application_id}/reject",
                 dependencies=[Depends(owner_auth)])
    def reject_application(application_id: str, data: RejectionInput):
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            application = get_application(db, application_id)
            if application["status"] != "pending_review":
                raise HTTPException(status_code=409, detail="Application has already been decided")
            stamp = now_iso()
            db.execute("""UPDATE company_applications SET status='rejected',decision_reason=?,updated_at=?
                          WHERE id=?""", (data.reason, stamp, application_id))
            db.execute("INSERT INTO audit_log VALUES (?,?,?,?,?)",
                       (str(uuid.uuid4()), "onboarding.reject", application_id, data.reason, stamp))
        return {"id": application_id, "status": "rejected", "reason": data.reason}

    return router
