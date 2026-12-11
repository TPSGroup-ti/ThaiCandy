import hashlib
import json

from fastapi import FastAPI
from fastapi.testclient import TestClient

from corporate_hub import create_corporate_hub_router
from corporate_control import create_corporate_router


def make_client(tmp_path):
    key = "test-admin-key-that-is-long-enough-123"
    digest = hashlib.sha256(key.encode()).hexdigest()
    app = FastAPI()
    app.include_router(create_corporate_router(str(tmp_path / "corporate.sqlite3"), digest))
    app.include_router(create_corporate_hub_router(str(tmp_path / "corporate.sqlite3"), digest))
    return TestClient(app), key


def headers(key):
    return {"X-Admin-Key": key}


def create_company(client, key):
    response = client.post("/api/corporate/companies", headers=headers(key),
                           json={"name": "บริษัททดสอบ จำกัด", "registration_number": "0100000000001"})
    assert response.status_code == 201
    return response.json()["id"]


def test_company_import_preview_then_commit_and_detect_duplicates(tmp_path):
    client, key = make_client(tmp_path)
    rows = [
        {"name": "บริษัทนำเข้า จำกัด", "registration_number": "0100000000002"},
        {"name": "บริษัทนำเข้า จำกัด", "registration_number": "0100000000002"},
        {"name": ""},
    ]
    preview = client.post("/api/hub/companies/import", headers=headers(key),
                          json={"rows": rows, "dry_run": True})
    assert preview.status_code == 200
    assert preview.json()["created"] == 0
    assert preview.json()["valid_rows"] == 1
    assert preview.json()["rejected_rows"] == 2
    commit = client.post("/api/hub/companies/import", headers=headers(key),
                         json={"rows": rows[:1], "dry_run": False})
    assert commit.status_code == 200
    assert commit.json()["created"] == 1


def test_company_integration_starts_pending_and_never_accepts_raw_credentials(tmp_path):
    client, key = make_client(tmp_path)
    company_id = create_company(client, key)
    created = client.post(f"/api/hub/companies/{company_id}/integrations", headers=headers(key), json={
        "provider": "Accounting Cloud", "system_type": "accounting",
        "base_url": "https://accounting.example/api", "modules": ["invoices", "ledger"],
        "secret_ref": "vault://thaicandy/company-1/accounting"
    })
    assert created.status_code == 201
    assert created.json()["status"] == "pending"
    assert "secret_ref" in created.json()
    rejected = client.post(f"/api/hub/companies/{company_id}/integrations", headers=headers(key), json={
        "provider": "Bad", "system_type": "custom", "api_key": "plaintext-secret"
    })
    assert rejected.status_code == 422
    bad_ref = client.post(f"/api/hub/companies/{company_id}/integrations", headers=headers(key), json={
        "provider": "Bad ref", "system_type": "custom", "secret_ref": "https://plain-secret.example/token"
    })
    assert bad_ref.status_code == 422


def test_finance_documents_and_registry_records_are_company_scoped(tmp_path):
    client, key = make_client(tmp_path)
    company_id = create_company(client, key)
    finance = client.post(f"/api/hub/companies/{company_id}/finance/entries", headers=headers(key), json={
        "direction": "expense", "amount": "1250.50", "currency": "THB",
        "description": "ค่าใช้จ่ายทดสอบ", "reference": "INV-001", "occurred_on": "2026-12-10"
    })
    assert finance.status_code == 201
    assert finance.json()["status"] == "draft"
    doc = client.post(f"/api/hub/companies/{company_id}/documents", headers=headers(key), json={
        "document_type": "contract", "title": "สัญญาตัวอย่าง", "storage_ref": "s3://private/contracts/1"
    })
    assert doc.status_code == 201
    registry = client.post(f"/api/hub/companies/{company_id}/registries", headers=headers(key), json={
        "registry_type": "juristic_person", "authority": "DBD", "registration_number": "0100000000001"
    })
    assert registry.status_code == 201
    assert registry.json()["verification_status"] == "unverified"
    other = client.get("/api/hub/companies/unknown/finance/entries", headers=headers(key))
    assert other.status_code == 404


def test_hub_endpoints_require_owner_auth(tmp_path):
    client, _ = make_client(tmp_path)
    assert client.get("/api/hub/summary").status_code == 401
