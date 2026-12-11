"""Company-scoped operations hub for integrations, finance metadata and records."""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator

from corporate_control import CompanyInput, now_iso


def _id(prefix: str) -> str:
    return prefix + "_" + uuid.uuid4().hex[:16]


class ImportPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rows: list[dict] = Field(min_length=1, max_length=500)
    dry_run: bool = True


class IntegrationInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    provider: str = Field(min_length=2, max_length=120)
    system_type: Literal["erp", "accounting", "crm", "hrms", "banking", "document", "registry", "website", "custom"]
    base_url: str | None = Field(default=None, max_length=500)
    modules: list[str] = Field(default_factory=list, max_length=30)
    secret_ref: str | None = Field(default=None, max_length=300)

    @field_validator("base_url")
    @classmethod
    def safe_https_url(cls, value: str | None) -> str | None:
        if value is None:
            return value
        parsed = urlparse(value)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("integration base_url must be an HTTPS URL without embedded credentials")
        return value.rstrip("/")

    @field_validator("modules")
    @classmethod
    def clean_modules(cls, values: list[str]) -> list[str]:
        cleaned = [v.strip().lower() for v in values]
        if any(not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,39}", v) for v in cleaned):
            raise ValueError("invalid integration module name")
        if len(set(cleaned)) != len(cleaned):
            raise ValueError("duplicate integration modules")
        return cleaned

    @field_validator("secret_ref")
    @classmethod
    def reference_only(cls, value: str | None) -> str | None:
        allowed = ("vault://", "aws-sm://", "gcp-sm://", "azure-kv://", "doppler://")
        if value is not None and (not value.startswith(allowed) or len(value) < 10):
            raise ValueError("secret_ref must use an approved secret-manager URI scheme")
        return value


class FinanceEntryInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    direction: Literal["income", "expense"]
    amount: Decimal = Field(gt=0, max_digits=18, decimal_places=2)
    currency: str = Field(default="THB", min_length=3, max_length=3)
    description: str = Field(min_length=2, max_length=500)
    reference: str | None = Field(default=None, max_length=120)
    occurred_on: str
    status: Literal["draft"] = "draft"

    @field_validator("currency")
    @classmethod
    def currency_code(cls, value: str) -> str:
        if not value.isalpha() or not value.isupper():
            raise ValueError("currency must be a three-letter uppercase code")
        return value

    @field_validator("occurred_on")
    @classmethod
    def valid_date(cls, value: str) -> str:
        datetime.strptime(value, "%Y-%m-%d")
        return value


class DocumentInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    document_type: str = Field(min_length=2, max_length=80)
    title: str = Field(min_length=2, max_length=240)
    reference: str | None = Field(default=None, max_length=120)
    issued_on: str | None = None
    expires_on: str | None = None
    storage_ref: str | None = Field(default=None, max_length=500)

    @field_validator("issued_on", "expires_on")
    @classmethod
    def valid_optional_date(cls, value: str | None) -> str | None:
        if value:
            datetime.strptime(value, "%Y-%m-%d")
        return value


class RegistryInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    registry_type: str = Field(min_length=2, max_length=80)
    authority: str = Field(min_length=2, max_length=120)
    registration_number: str = Field(min_length=2, max_length=120)
    issued_on: str | None = None
    expires_on: str | None = None
    verification_status: Literal["unverified"] = "unverified"

    @field_validator("issued_on", "expires_on")
    @classmethod
    def valid_optional_date(cls, value: str | None) -> str | None:
        if value:
            datetime.strptime(value, "%Y-%m-%d")
        return value


class CorporateHubStore:
    def __init__(self, path: str):
        self.path = path
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS company_integrations (
                    id TEXT PRIMARY KEY, company_id TEXT NOT NULL REFERENCES companies(id),
                    provider TEXT NOT NULL, system_type TEXT NOT NULL, base_url TEXT,
                    modules_json TEXT NOT NULL, secret_ref TEXT, status TEXT NOT NULL,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS finance_entries (
                    id TEXT PRIMARY KEY, company_id TEXT NOT NULL REFERENCES companies(id),
                    direction TEXT NOT NULL, amount TEXT NOT NULL, currency TEXT NOT NULL,
                    description TEXT NOT NULL, reference TEXT, occurred_on TEXT NOT NULL,
                    status TEXT NOT NULL, created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS company_documents (
                    id TEXT PRIMARY KEY, company_id TEXT NOT NULL REFERENCES companies(id),
                    document_type TEXT NOT NULL, title TEXT NOT NULL, reference TEXT,
                    issued_on TEXT, expires_on TEXT, storage_ref TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS company_registries (
                    id TEXT PRIMARY KEY, company_id TEXT NOT NULL REFERENCES companies(id),
                    registry_type TEXT NOT NULL, authority TEXT NOT NULL,
                    registration_number TEXT NOT NULL, issued_on TEXT, expires_on TEXT,
                    verification_status TEXT NOT NULL, created_at TEXT NOT NULL
                );
            """)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db


def create_corporate_hub_router(db_path: str, admin_key_hash: str) -> APIRouter:
    router = APIRouter(tags=["ThaiCandy Corporate Hub"])
    store = CorporateHubStore(db_path)

    def owner_auth(x_admin_key: str | None = Header(default=None, alias="X-Admin-Key")):
        if not x_admin_key or not hmac.compare_digest(
            hashlib.sha256(x_admin_key.encode("utf-8")).hexdigest(), admin_key_hash
        ):
            raise HTTPException(status_code=401, detail="Owner authentication required")

    def require_company(db, company_id: str):
        row = db.execute("SELECT id,name,status FROM companies WHERE id=?", (company_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Company not found")
        return dict(row)

    def list_for_company(table: str, company_id: str):
        with store.connect() as db:
            require_company(db, company_id)
            rows = db.execute(f"SELECT * FROM {table} WHERE company_id=? ORDER BY created_at DESC",
                              (company_id,)).fetchall()
            result = [dict(row) for row in rows]
            for row in result:
                if "modules_json" in row:
                    row["modules"] = json.loads(row.pop("modules_json"))
            return {"total": len(result), "items": result}

    @router.get("/api/hub/summary", dependencies=[Depends(owner_auth)])
    def summary():
        with store.connect() as db:
            return {
                "companies": db.execute("SELECT COUNT(*) FROM companies").fetchone()[0],
                "integrations": db.execute("SELECT COUNT(*) FROM company_integrations").fetchone()[0],
                "pending_integrations": db.execute("SELECT COUNT(*) FROM company_integrations WHERE status='pending'").fetchone()[0],
                "finance_entries": db.execute("SELECT COUNT(*) FROM finance_entries").fetchone()[0],
                "documents": db.execute("SELECT COUNT(*) FROM company_documents").fetchone()[0],
                "registry_records": db.execute("SELECT COUNT(*) FROM company_registries").fetchone()[0],
            }

    @router.post("/api/hub/companies/import", dependencies=[Depends(owner_auth)])
    def import_companies(payload: ImportPayload):
        accepted, rejected, seen = [], [], set()
        with store.connect() as db:
            existing = {r[0] for r in db.execute(
                "SELECT registration_number FROM companies WHERE registration_number IS NOT NULL AND registration_number<>''"
            ).fetchall()}
            for index, raw in enumerate(payload.rows, start=1):
                try:
                    company = CompanyInput.model_validate(raw)
                    reg = (company.registration_number or "").strip()
                    if reg and (reg in existing or reg in seen):
                        raise ValueError("duplicate registration_number")
                    if reg:
                        seen.add(reg)
                    accepted.append((index, company))
                except Exception as exc:
                    message = str(exc).splitlines()[-1][:240]
                    rejected.append({"row": index, "reason": message})
            created = []
            if not payload.dry_run:
                for index, company in accepted:
                    values, stamp = company.model_dump(), now_iso()
                    company_id = _id("co")
                    db.execute("""INSERT INTO companies
                        (id,name,registration_number,company_type,status,address,website,email,phone,notes,created_at,updated_at)
                        VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (company_id, values["name"], values["registration_number"], values["company_type"],
                         values["status"], values["address"], values["website"], values["email"],
                         values["phone"], values["notes"], stamp, stamp))
                    db.execute("INSERT INTO audit_log VALUES (?,?,?,?,?)",
                               (_id("au"), "company.imported", company_id, f"import row {index}: {values['name']}", stamp))
                    created.append(company_id)
        return {"dry_run": payload.dry_run, "valid_rows": len(accepted),
                "rejected_rows": len(rejected), "created": len(created), "created_ids": created,
                "errors": rejected}

    @router.post("/api/hub/companies/{company_id}/integrations", status_code=201,
                 dependencies=[Depends(owner_auth)])
    def add_integration(company_id: str, data: IntegrationInput):
        integration_id, stamp = _id("int"), now_iso()
        with store.connect() as db:
            require_company(db, company_id)
            db.execute("""INSERT INTO company_integrations
                VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (integration_id, company_id, data.provider, data.system_type, data.base_url,
                 json.dumps(data.modules), data.secret_ref, "pending", stamp, stamp))
            db.execute("INSERT INTO audit_log VALUES (?,?,?,?,?)",
                       (_id("au"), "integration.created", integration_id, data.provider, stamp))
            row = dict(db.execute("SELECT * FROM company_integrations WHERE id=?", (integration_id,)).fetchone())
        row["modules"] = json.loads(row.pop("modules_json"))
        return row

    @router.get("/api/hub/companies/{company_id}/integrations", dependencies=[Depends(owner_auth)])
    def list_integrations(company_id: str):
        return list_for_company("company_integrations", company_id)

    @router.post("/api/hub/companies/{company_id}/finance/entries", status_code=201,
                 dependencies=[Depends(owner_auth)])
    def add_finance_entry(company_id: str, data: FinanceEntryInput):
        entry_id, stamp = _id("fin"), now_iso()
        with store.connect() as db:
            require_company(db, company_id)
            db.execute("INSERT INTO finance_entries VALUES (?,?,?,?,?,?,?,?,?,?)",
                       (entry_id, company_id, data.direction, str(data.amount), data.currency,
                        data.description, data.reference, data.occurred_on, data.status, stamp))
            db.execute("INSERT INTO audit_log VALUES (?,?,?,?,?)",
                       (_id("au"), "finance.entry.created", entry_id, data.description, stamp))
            return dict(db.execute("SELECT * FROM finance_entries WHERE id=?", (entry_id,)).fetchone())

    @router.get("/api/hub/companies/{company_id}/finance/entries", dependencies=[Depends(owner_auth)])
    def list_finance_entries(company_id: str):
        return list_for_company("finance_entries", company_id)

    @router.post("/api/hub/companies/{company_id}/documents", status_code=201,
                 dependencies=[Depends(owner_auth)])
    def add_document(company_id: str, data: DocumentInput):
        document_id, stamp = _id("doc"), now_iso()
        with store.connect() as db:
            require_company(db, company_id)
            db.execute("INSERT INTO company_documents VALUES (?,?,?,?,?,?,?,?,?)",
                       (document_id, company_id, data.document_type, data.title, data.reference,
                        data.issued_on, data.expires_on, data.storage_ref, stamp))
            db.execute("INSERT INTO audit_log VALUES (?,?,?,?,?)",
                       (_id("au"), "document.registered", document_id, data.title, stamp))
            return dict(db.execute("SELECT * FROM company_documents WHERE id=?", (document_id,)).fetchone())

    @router.get("/api/hub/companies/{company_id}/documents", dependencies=[Depends(owner_auth)])
    def list_documents(company_id: str):
        return list_for_company("company_documents", company_id)

    @router.post("/api/hub/companies/{company_id}/registries", status_code=201,
                 dependencies=[Depends(owner_auth)])
    def add_registry(company_id: str, data: RegistryInput):
        registry_id, stamp = _id("reg"), now_iso()
        with store.connect() as db:
            require_company(db, company_id)
            db.execute("INSERT INTO company_registries VALUES (?,?,?,?,?,?,?,?,?)",
                       (registry_id, company_id, data.registry_type, data.authority,
                        data.registration_number, data.issued_on, data.expires_on,
                        data.verification_status, stamp))
            db.execute("INSERT INTO audit_log VALUES (?,?,?,?,?)",
                       (_id("au"), "registry.recorded", registry_id, data.authority, stamp))
            return dict(db.execute("SELECT * FROM company_registries WHERE id=?", (registry_id,)).fetchone())

    @router.get("/api/hub/companies/{company_id}/registries", dependencies=[Depends(owner_auth)])
    def list_registries(company_id: str):
        return list_for_company("company_registries", company_id)

    return router
