import hashlib

from fastapi import FastAPI
from fastapi.testclient import TestClient

from corporate_control import create_corporate_router


def make_client(tmp_path):
    app = FastAPI()
    key = "test-admin-key-that-is-long-enough-123"
    app.include_router(create_corporate_router(str(tmp_path / "corporate.sqlite3"), hashlib.sha256(key.encode()).hexdigest()))
    return TestClient(app), key


def test_company_crud_requires_owner_key(tmp_path):
    client, key = make_client(tmp_path)
    assert client.get("/api/corporate/companies").status_code == 401
    created = client.post("/api/corporate/companies", headers={"X-Admin-Key": key}, json={
        "name": "บริษัทตัวอย่าง จำกัด", "registration_number": "DEMO-0001", "status": "prospect"
    })
    assert created.status_code == 201
    company = created.json()
    assert company["name"] == "บริษัทตัวอย่าง จำกัด"
    listed = client.get("/api/corporate/companies", headers={"X-Admin-Key": key})
    assert listed.json()["total"] == 1
    updated = client.patch(f"/api/corporate/companies/{company['id']}", headers={"X-Admin-Key": key}, json={"status": "active"})
    assert updated.status_code == 200
    assert updated.json()["status"] == "active"


def test_contact_log_and_task_are_attached_to_company(tmp_path):
    client, key = make_client(tmp_path)
    headers = {"X-Admin-Key": key}
    company = client.post("/api/corporate/companies", headers=headers, json={"name": "Demo Co"}).json()
    contact = client.post(f"/api/corporate/companies/{company['id']}/contacts", headers=headers, json={
        "channel": "email", "direction": "outbound", "subject": "แนะนำโครงการ", "notes": "บันทึกทดสอบ"
    })
    assert contact.status_code == 201
    task = client.post(f"/api/corporate/companies/{company['id']}/tasks", headers=headers, json={
        "title": "ตรวจสอบเอกสาร", "status": "open"
    })
    assert task.status_code == 201
    detail = client.get(f"/api/corporate/companies/{company['id']}", headers=headers).json()
    assert len(detail["contacts"]) == 1
    assert len(detail["tasks"]) == 1


def test_invalid_company_status_is_rejected(tmp_path):
    client, key = make_client(tmp_path)
    response = client.post("/api/corporate/companies", headers={"X-Admin-Key": key}, json={
        "name": "Demo", "status": "online"
    })
    assert response.status_code == 422
