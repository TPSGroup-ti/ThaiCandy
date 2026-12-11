import hashlib

from fastapi import FastAPI
from fastapi.testclient import TestClient

from corporate_control import create_corporate_router
from company_onboarding import create_onboarding_router


def make_client(tmp_path):
    key = "test-admin-key-that-is-long-enough-123"
    digest = hashlib.sha256(key.encode()).hexdigest()
    db_path = str(tmp_path / "corporate.sqlite3")
    app = FastAPI()
    app.include_router(create_corporate_router(db_path, digest))
    app.include_router(create_onboarding_router(db_path, digest))
    return TestClient(app), key


def application_payload(**overrides):
    payload = {
        "company_kind": "affiliate",
        "name": "บริษัทสมัครใหม่ จำกัด",
        "registration_number": "0105555000001",
        "company_type": "บริษัทจำกัด",
        "address": "กรุงเทพมหานคร",
        "website": "https://example.co.th",
        "email": "contact@example.co.th",
        "phone": "020000000",
        "contact_name": "ผู้ประสานงาน",
        "consent": True,
    }
    payload.update(overrides)
    return payload


def test_public_application_waits_for_owner_approval_before_company_creation(tmp_path):
    client, key = make_client(tmp_path)
    submitted = client.post("/api/onboarding/applications", json=application_payload())
    assert submitted.status_code == 201
    application = submitted.json()
    assert application["status"] == "pending_review"
    assert application["company_kind"] == "affiliate"

    assert client.get("/api/corporate/companies", headers={"X-Admin-Key": key}).json()["total"] == 0
    assert client.get("/api/onboarding/applications").status_code == 401

    queue = client.get("/api/onboarding/applications", headers={"X-Admin-Key": key})
    assert queue.status_code == 200
    assert queue.json()["total"] == 1

    approved = client.post(
        f"/api/onboarding/applications/{application['id']}/approve",
        headers={"X-Admin-Key": key},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"
    assert approved.json()["company"]["status"] == "active"
    assert client.get("/api/corporate/companies", headers={"X-Admin-Key": key}).json()["total"] == 1


def test_public_onboarding_accepts_external_partner_companies(tmp_path):
    client, _ = make_client(tmp_path)
    response = client.post(
        "/api/onboarding/applications",
        json=application_payload(company_kind="partner", registration_number="0105555000002"),
    )
    assert response.status_code == 201
    assert response.json()["company_kind"] == "partner"
    assert response.json()["status"] == "pending_review"


def test_onboarding_rejects_invalid_consent_and_duplicate_registration(tmp_path):
    client, _ = make_client(tmp_path)
    no_consent = client.post(
        "/api/onboarding/applications",
        json=application_payload(consent=False),
    )
    assert no_consent.status_code == 422

    first = client.post("/api/onboarding/applications", json=application_payload())
    assert first.status_code == 201
    duplicate = client.post(
        "/api/onboarding/applications",
        json=application_payload(name="บริษัทชื่ออื่น จำกัด"),
    )
    assert duplicate.status_code == 409


def test_owner_can_reject_application_and_decision_is_final(tmp_path):
    client, key = make_client(tmp_path)
    submitted = client.post("/api/onboarding/applications", json=application_payload())
    app_id = submitted.json()["id"]
    rejected = client.post(
        f"/api/onboarding/applications/{app_id}/reject",
        headers={"X-Admin-Key": key},
        json={"reason": "ข้อมูลไม่ครบ"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "rejected"
    assert client.post(
        f"/api/onboarding/applications/{app_id}/approve",
        headers={"X-Admin-Key": key},
    ).status_code == 409
