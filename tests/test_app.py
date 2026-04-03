"""
tests/test_app.py
pytest integration tests for the Flask app routes.
Run: pytest tests/ -v
"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
import app as app_module
from app import app as flask_app


@pytest.fixture
def client():
    flask_app.config["TESTING"] = True
    flask_app.config["WTF_CSRF_ENABLED"] = False
    with flask_app.test_client() as c:
        yield c


# ── GET / ──────────────────────────────────────────────────────────────────────

def test_index_returns_200(client):
    resp = client.get("/")
    assert resp.status_code == 200


def test_index_returns_html(client):
    resp = client.get("/")
    assert b"Job Tailor" in resp.data or b"job-tailor" in resp.data.lower()


# ── GET /api/status ───────────────────────────────────────────────────────────

def test_status_returns_ok(client):
    resp = client.get("/api/status")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["ok"] is True


def test_status_has_required_fields(client):
    data = client.get("/api/status").get_json()
    for field in ("ok", "claude", "pdfplumber", "sessions"):
        assert field in data, f"Missing field: {field}"


def test_status_sessions_is_int(client):
    data = client.get("/api/status").get_json()
    assert isinstance(data["sessions"], int)


# ── POST /api/score ───────────────────────────────────────────────────────────

def test_score_with_valid_jd(client):
    resp = client.post("/api/score",
                       data=json.dumps({"jd": "Python MATLAB signal processing CFD"}),
                       content_type="application/json")
    assert resp.status_code == 200
    data = resp.get_json()
    assert "score" in data
    assert "grade" in data
    assert isinstance(data["score"], int)


def test_score_without_jd_returns_400(client):
    resp = client.post("/api/score",
                       data=json.dumps({}),
                       content_type="application/json")
    assert resp.status_code == 400


def test_score_range(client):
    resp = client.post("/api/score",
                       data=json.dumps({"jd": "Python data science machine learning"}),
                       content_type="application/json")
    data = resp.get_json()
    assert 0 <= data["score"] <= 100


# ── POST /api/upload ──────────────────────────────────────────────────────────

def test_upload_without_files_returns_sid(client):
    resp = client.post("/api/upload", data={})
    assert resp.status_code == 200
    data = resp.get_json()
    assert "sid" in data
    assert isinstance(data["sid"], str)
    assert len(data["sid"]) > 0


def test_upload_creates_consistent_sid(client):
    """Uploading with an existing sid returns the same sid."""
    resp1 = client.post("/api/upload", data={})
    sid = resp1.get_json()["sid"]
    resp2 = client.post("/api/upload", data={"sid": sid})
    assert resp2.get_json()["sid"] == sid


# ── POST /api/revise ──────────────────────────────────────────────────────────

def test_revise_without_sid_returns_400(client):
    resp = client.post("/api/revise",
                       data=json.dumps({"feedback": "Make it better"}),
                       content_type="application/json")
    assert resp.status_code == 400


def test_revise_without_feedback_returns_400(client):
    resp = client.post("/api/revise",
                       data=json.dumps({"sid": "test-sid-123"}),
                       content_type="application/json")
    assert resp.status_code == 400


# ── Session store ─────────────────────────────────────────────────────────────

def test_store_get_creates_session():
    from app import store_get, _STORE
    sid = "test-session-abc"
    sess = store_get(sid)
    assert sid in _STORE
    assert "ts" in sess


def test_store_purge_removes_stale():
    import time
    from app import store_get, store_purge, _STORE, _LOCK, SESSION_TTL
    sid = "stale-session-xyz"
    store_get(sid)
    # Force the timestamp to be old
    with _LOCK:
        _STORE[sid]["ts"] = time.time() - SESSION_TTL - 1
    store_purge()
    assert sid not in _STORE
