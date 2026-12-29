"""Web app over the Python engine: API, static UI, tracker, AI gate. No network beyond 127.0.0.1."""
import base64
import io
import json
import socket
import threading
import urllib.error
import urllib.request

import docx
import pytest

from jobassist.web import App, RateLimit, make_server
from tests.conftest import QA_JOB, QA_RESUME, SAMPLES

_REAL_CONNECT = socket.socket.connect
RESUME, JOB = QA_RESUME.read_text(encoding="utf-8"), QA_JOB.read_text(encoding="utf-8")


@pytest.fixture
def loopback(_no_network, monkeypatch):
    def connect(self, addr):
        if isinstance(addr, tuple) and addr[0] not in ("127.0.0.1", "localhost"):
            raise RuntimeError("Network access is disabled in tests")
        return _REAL_CONNECT(self, addr)

    monkeypatch.setattr(socket.socket, "connect", connect)


class FakeRewriter:
    """Stands in for the Claude rewrite. `add` is appended to every text it returns."""

    def __init__(self, add=""):
        self.add, self.calls = add, 0

    def rewrite(self, text, purpose, job_keywords):
        self.calls += 1
        return text + self.add


def start(app):
    srv = make_server(app, "127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def call(base, path, body=None, method=None, headers=None):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(base + path, data=data, method=method,
                                 headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw, ctype, code = r.read(), r.headers.get("Content-Type", ""), r.status
    except urllib.error.HTTPError as e:
        raw, ctype, code = e.read(), e.headers.get("Content-Type", ""), e.code
    return code, (json.loads(raw) if "json" in ctype else raw)


@pytest.fixture
def local(tmp_path, loopback):
    srv, base = start(App(tmp_path / "tracker.db", samples_dir=SAMPLES))
    yield base
    srv.shutdown()


def test_health_sample_and_static_ui(local):
    assert call(local, "/api/health") == (200, {"ok": True, "mode": "free", "gated": False, "tracker": True})
    code, s = call(local, "/api/sample")
    assert code == 200 and s["resume"] == RESUME and s["job"] == JOB
    code, page = call(local, "/")
    assert code == 200 and b'<script src="app.js"></script>' in page and b"engine.js" not in page
    for f in ("app.js", "styles.css", "privacy.html"):
        assert call(local, "/" + f)[0] == 200
    assert call(local, "/../jobassist/web.py")[0] == 404
    assert call(local, "/%2e%2e/web.py")[0] == 404


def test_analyze_matches_the_cli_engine(local):
    from jobassist.pipeline import analyze
    from datetime import date
    code, a = call(local, "/api/analyze", {"resume": RESUME, "job": JOB, "today": "2026-12-27"})
    assert code == 200
    _, job, match, gaps = analyze(QA_RESUME, QA_JOB, date(2026, 12, 27))
    assert a["score"] == match.total and a["job"]["title"] == job.title
    assert [g["requirement"] for g in a["gaps"]] == [g.requirement for g in gaps]
    assert sum(a["counts"].values()) == len(gaps)


def test_analyze_rejects_short_or_bad_input(local):
    assert call(local, "/api/analyze", {"resume": "too short", "job": JOB})[0] == 400
    assert call(local, "/api/analyze", {"resume": RESUME, "job": JOB, "today": "27/12/2026"})[0] == 400
    req = urllib.request.Request(local + "/api/analyze", data=b"not json", headers={"Content-Type": "application/json"})
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(req, timeout=30)
    assert e.value.code == 400
    assert call(local, "/api/analyze", {"resume": "x" * 210_000, "job": JOB})[0] == 413


def test_generate_returns_guarded_documents_and_docx(local):
    code, d = call(local, "/api/generate", {"resume": RESUME, "job": JOB, "today": "2026-12-27"})
    assert code == 200 and d["source"] == "rules"
    assert d["guard"]["tailored_resume"]["ok"] and d["guard"]["cover_letter"]["ok"]
    assert 120 <= d["letter_words"] <= 250 and d["resume_md"].startswith("#")
    doc = docx.Document(io.BytesIO(base64.b64decode(d["docx_b64"])))
    assert any(p.text for p in doc.paragraphs) and d["docx_name"].endswith(".docx")


def test_ai_polish_off_without_a_key(local):
    code, d = call(local, "/api/generate", {"resume": RESUME, "job": JOB, "llm": True})
    assert code == 503


def test_ai_polish_gate_rate_limit_and_fact_guard(tmp_path, loopback):
    fake = FakeRewriter()
    app = App(None, lambda: fake, access_code="let-me-in", rate_limit=RateLimit(limit=2, period=60), samples_dir=SAMPLES)
    srv, base = start(app)
    try:
        assert call(base, "/api/health")[1] == {"ok": True, "mode": "llm", "gated": True, "tracker": False}
        body = {"resume": RESUME, "job": JOB, "llm": True}
        assert call(base, "/api/generate", body)[0] == 401
        assert call(base, "/api/generate", body, headers={"X-Access-Code": "wrong"})[0] == 401
        code, d = call(base, "/api/generate", body, headers={"X-Access-Code": "let-me-in"})
        assert code == 200 and d["source"] == "llm" and fake.calls >= 2
        fake.add = " Led a team of 40 engineers at Globex Corporation with Kubernetes."
        code, d = call(base, "/api/generate", body, headers={"X-Access-Code": "let-me-in"})
        assert code == 422 and d["unsupported"] and "resume_md" not in d
        assert call(base, "/api/generate", body, headers={"X-Access-Code": "let-me-in"})[0] == 429
        # rules-only drafts are not rate limited or gated
        assert call(base, "/api/generate", {"resume": RESUME, "job": JOB})[0] == 200
        assert call(base, "/api/tracker")[0] == 403  # hosted-style app: no tracker
    finally:
        srv.shutdown()


def test_tracker_api_uses_the_sqlite_tracker(local, tmp_path):
    from jobassist.tracker import Tracker
    code, r = call(local, "/api/tracker", {"company": "Nimbuscart Retail Tech", "role": "Senior QA Automation Engineer",
                                           "status": "saved", "date_applied": "2026-12-20", "match_score": 90})
    assert code == 200 and r["row"]["next_follow_up"] == "2026-12-27"
    rid = r["row"]["id"]
    assert call(local, f"/api/tracker/{rid}", {"status": "interviewing", "notes": "Round 1"})[1]["row"]["status"] == "interviewing"
    assert Tracker(tmp_path / "tracker.db").get(rid)["notes"] == "Round 1"
    code, t = call(local, "/api/tracker")
    assert code == 200 and len(t["rows"]) == 1 and "interviewing" in t["statuses"]
    assert call(local, f"/api/tracker/{rid}", {"status": "bogus"})[0] == 400
    assert call(local, "/api/tracker", {"company": "", "role": "x"})[0] == 400
    assert call(local, f"/api/tracker/{rid}", method="DELETE")[0] == 200
    assert call(local, f"/api/tracker/{rid}", method="DELETE")[0] == 404
    assert call(local, "/api/tracker")[1]["rows"] == []


def test_hosted_from_env_needs_access_code_for_ai(monkeypatch, tmp_path):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    monkeypatch.delenv("JOBASSIST_PRO_ACCESS_CODE", raising=False)
    assert App.from_env(hosted=True).health() == {"ok": True, "mode": "free", "gated": False, "tracker": False}
    monkeypatch.setenv("JOBASSIST_PRO_ACCESS_CODE", "code")
    assert App.from_env(hosted=True).health()["gated"] is True
    monkeypatch.setenv("JOBASSIST_DB", str(tmp_path / "t.db"))
    assert App.from_env(hosted=False).health()["tracker"] is True
    monkeypatch.setenv("JOBASSIST_FREE_ONLY", "1")
    assert App.from_env(hosted=False).health()["mode"] == "free"


def test_local_serve_refuses_public_address():
    from jobassist.web import serve
    with pytest.raises(SystemExit):
        serve("0.0.0.0", 0)


def test_rate_limit_window():
    t = [0.0]
    rl = RateLimit(limit=2, period=60, clock=lambda: t[0])
    assert rl.allow("a") and rl.allow("a") and not rl.allow("a") and rl.allow("b")
    t[0] = 61
    assert rl.allow("a")
