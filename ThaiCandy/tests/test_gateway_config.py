import hashlib
import json

import pytest

from thaicandy_gateway import load_api_keys


def _entry(key="K" * 48, client_id="system-a", scopes=None):
    return {
        "key": key,
        "client_id": client_id,
        "scopes": scopes if scopes is not None else ["data:read", "data:write"],
    }


def test_load_api_keys_keeps_only_hashes(monkeypatch):
    raw_key = "K" * 48
    monkeypatch.setenv("THAICANDY_API_KEYS", json.dumps([_entry(key=raw_key)]))

    configured = load_api_keys()

    assert list(configured) == [hashlib.sha256(raw_key.encode()).hexdigest()]
    assert configured[list(configured)[0]] == {
        "client_id": "system-a",
        "scopes": ["data:read", "data:write"],
    }
    assert raw_key not in repr(configured)


@pytest.mark.parametrize("raw", ["{not-json", "{}", "null", "[null]", "[1]", '[{"key":"short","client_id":"x","scopes":["data:read"]}]'])
def test_load_api_keys_rejects_malformed_or_weak_configuration(monkeypatch, raw):
    monkeypatch.setenv("THAICANDY_API_KEYS", raw)

    with pytest.raises(RuntimeError):
        load_api_keys()


def test_load_api_keys_rejects_unknown_scopes(monkeypatch):
    monkeypatch.setenv(
        "THAICANDY_API_KEYS",
        json.dumps([_entry(scopes=["data:write", "admin:*"])]),
    )

    with pytest.raises(RuntimeError, match="scope"):
        load_api_keys()


def test_load_api_keys_rejects_duplicate_client_keys(monkeypatch):
    key = "D" * 48
    monkeypatch.setenv(
        "THAICANDY_API_KEYS",
        json.dumps([_entry(key=key), _entry(key=key, client_id="system-b")]),
    )

    with pytest.raises(RuntimeError, match="(?i)duplicate"):
        load_api_keys()


def test_load_api_keys_rejects_blank_client_id_and_non_list_scopes(monkeypatch):
    monkeypatch.setenv(
        "THAICANDY_API_KEYS",
        json.dumps([_entry(client_id="   ")]),
    )
    with pytest.raises(RuntimeError):
        load_api_keys()

    monkeypatch.setenv(
        "THAICANDY_API_KEYS",
        json.dumps([_entry(scopes="data:read")]),
    )
    with pytest.raises(RuntimeError):
        load_api_keys()
