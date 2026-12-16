from fastapi.testclient import TestClient

from app.main import app


def test_health():
    assert TestClient(app).get("/api/health").json() == {"ok": True}


def test_no_docs():
    client = TestClient(app)
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404


def test_internal_health_asks_for_the_token_once_one_is_set(client, monkeypatch):
    assert client.get("/internal/health").status_code == 200
    monkeypatch.setenv("VESSEL_HEALTH_TOKEN", "s3cret")
    for headers in ({}, {"Authorization": "Bearer wrong"}, {"Authorization": "s3cret"}, {"Authorization": "Bearer "},
                    {"Authorization": "Bearer s3cret\u00e9"}, {"X-Health-Token": "s3cret"}):
        answer = client.get("/internal/health", headers={k: v.encode() for k, v in headers.items()})
        nowhere = client.get("/internal/nowhere")
        assert (answer.status_code, answer.content) == (404, nowhere.content), headers
    answer = client.get("/internal/health", headers={"Authorization": "Bearer s3cret"})
    assert answer.status_code == 200 and "worker_age" in answer.json()
    # the public one is as it was
    assert client.get("/api/health").json() == {"ok": True}


def test_health_warn_sends_the_token_from_its_file(tmp_path, monkeypatch):
    import importlib.util
    from pathlib import Path

    spec = importlib.util.spec_from_file_location("health_warn_token", Path(__file__).parents[2] / "deploy" / "health_warn.py")
    health_warn = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(health_warn)
    seen = []

    class Answer:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, *a):
            return b"{}"

    def urlopen(req, timeout):
        seen.append(req.get_header("Authorization"))
        return Answer()

    monkeypatch.setattr(health_warn.urllib.request, "urlopen", urlopen)
    assert health_warn.fetch() == {}
    token = tmp_path / "token"
    token.write_text("s3cret\n")
    monkeypatch.setattr(health_warn, "TOKEN_FILE", str(token))
    assert health_warn.fetch() == {}
    assert seen == [None, "Bearer s3cret"]
    # a file that is not there is a backend that did not answer, not a crash
    monkeypatch.setattr(health_warn, "TOKEN_FILE", str(tmp_path / "none"))
    assert isinstance(health_warn.fetch(), str)


def test_requests_without_the_header_nginx_sets_share_one_count(client):
    from app import auth

    class Request:
        def __init__(self, headers):
            self.headers = headers

    assert auth.client_key(Request({"cf-connecting-ip": "203.0.113.7"})) == "203.0.113.7"
    assert auth.client_key(Request({})) == "-"
