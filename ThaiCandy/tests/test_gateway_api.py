import hashlib

from fastapi.testclient import TestClient

from thaicandy_gateway import create_app


def _client(tmp_path, scopes=None):
    key = "A" * 48
    digest = hashlib.sha256(key.encode()).hexdigest()
    app = create_app(
        db_path=str(tmp_path / "gateway.sqlite3"),
        api_keys={digest: {"client_id": "system-a", "scopes": scopes or ["data:read", "data:write"]}},
        admin_key_hash=hashlib.sha256(("Z" * 48).encode()).hexdigest(),
    )
    return TestClient(app), key


def test_ingest_rejects_non_finite_numbers(tmp_path):
    client, key = _client(tmp_path)

    response = client.post(
        "/api/v1/ingest",
        headers={"X-API-Key": key},
        content='{"source":"erp","data_type":"custom.record","payload":{"amount":NaN}}',
        headers={"X-API-Key": key, "Content-Type": "application/json"},
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "Non-finite numbers are not valid JSON values"


def test_ingest_rejects_overlong_idempotency_key_instead_of_truncating(tmp_path):
    client, key = _client(tmp_path)

    response = client.post(
        "/api/v1/ingest",
        headers={"X-API-Key": key, "Idempotency-Key": "x" * 129},
        json={"source": "erp", "data_type": "custom.record", "payload": {"record": "one"}},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Idempotency-Key must be 1 to 128 characters"


def test_api_key_without_read_scope_cannot_read_records(tmp_path):
    client, key = _client(tmp_path, scopes=["data:write"])

    response = client.get("/api/v1/records/does-not-exist", headers={"X-API-Key": key})

    assert response.status_code == 403
