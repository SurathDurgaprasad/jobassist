"""Web app over the Python engine: API, static UI, tracker, bring-your-own-key AI. No network beyond 127.0.0.1."""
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
    assert call(local, "/api/health") == (200, {"ok": True, "server_key": False, "tracker": True})
    code, s = call(local, "/api/sample")
    assert code == 200 and s["resume"] == RESUME and s["job"] == JOB
    code, page = call(local, "/")
    assert code == 200 and b'<script src="app.js"></script>' in page and b"engine.js" not in page
    for f in ("app.js", "config.js", "styles.css", "privacy.html"):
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
    assert code == 200 and d["source"] == "rules" and d["notice"] is None
    assert d["guard"]["tailored_resume"]["ok"] and d["guard"]["cover_letter"]["ok"]
    assert 120 <= d["letter_words"] <= 250 and d["resume_md"].startswith("#")
    doc = docx.Document(io.BytesIO(base64.b64decode(d["docx_b64"])))
    assert any(p.text for p in doc.paragraphs) and d["docx_name"].endswith(".docx")


def test_ai_without_a_key_falls_back_to_template_mode(local):
    code, d = call(local, "/api/generate", {"resume": RESUME, "job": JOB, "llm": True})
    assert code == 200 and d["source"] == "rules" and d["notice"].startswith("Template mode")
    assert d["guard"]["tailored_resume"]["ok"]


KEY = "sk-ant-api03-visitor-key-for-tests-only"


@pytest.fixture
def byok(loopback):
    """A hosted-style app (no tracker, no server key) whose rewriter records the key it was built with."""
    seen, fake = [], FakeRewriter()

    def key_rewriter(key):
        seen.append(key)
        return fake

    app = App(None, None, rate_limit=RateLimit(limit=3, period=60), samples_dir=SAMPLES, key_rewriter=key_rewriter)
    srv, base = start(app)
    yield base, seen, fake
    srv.shutdown()


def test_visitor_key_header_is_used_for_that_request_only(byok):
    base, seen, fake = byok
    assert call(base, "/api/health")[1] == {"ok": True, "server_key": False, "tracker": False}
    body = {"resume": RESUME, "job": JOB, "llm": True}
    code, d = call(base, "/api/generate", body, headers={"X-Anthropic-Key": KEY})
    assert code == 200 and d["source"] == "llm" and d["notice"] is None and fake.calls >= 2
    assert seen == [KEY]
    # The next request without the header does not reuse the earlier key.
    code, d = call(base, "/api/generate", body)
    assert code == 200 and d["source"] == "rules" and seen == [KEY]
    # Rule drafts never build a client, even with a key sent.
    call(base, "/api/generate", {"resume": RESUME, "job": JOB}, headers={"X-Anthropic-Key": KEY})
    assert seen == [KEY]


def test_visitor_key_drafts_still_pass_the_fact_guard_and_rate_limit(byok):
    base, seen, fake = byok
    body, h = {"resume": RESUME, "job": JOB, "llm": True}, {"X-Anthropic-Key": KEY}
    assert call(base, "/api/generate", body, headers=h)[0] == 200
    fake.add = " Led a team of 40 engineers at Globex Corporation with Kubernetes."
    code, d = call(base, "/api/generate", body, headers=h)
    assert code == 422 and d["unsupported"] and "resume_md" not in d
    fake.add = ""
    assert call(base, "/api/generate", body, headers=h)[0] == 200
    assert call(base, "/api/generate", body, headers=h)[0] == 429
    assert call(base, "/api/generate", {"resume": RESUME, "job": JOB})[0] == 200  # rule drafts: no limit
    assert call(base, "/api/tracker")[0] == 403


def test_bad_key_header_is_refused_without_echoing_it(byok):
    base, seen, _ = byok
    bad = "sk-ant-" + "x" * 400
    code, d = call(base, "/api/generate", {"resume": RESUME, "job": JOB, "llm": True}, headers={"X-Anthropic-Key": bad})
    assert code == 400 and bad not in json.dumps(d) and seen == []


class Boom(Exception):
    def __init__(self, status_code):
        super().__init__(f"upstream said no to key {KEY}")
        self.status_code = status_code


@pytest.mark.parametrize("status,expected", [(401, 401), (429, 429), (500, 502)])
def test_claude_errors_never_echo_the_key(loopback, status, expected):
    class Failing:
        def rewrite(self, text, purpose, job_keywords):
            raise Boom(status)

    srv, base = start(App(None, None, samples_dir=SAMPLES, key_rewriter=lambda key: Failing()))
    try:
        code, d = call(base, "/api/generate", {"resume": RESUME, "job": JOB, "llm": True}, headers={"X-Anthropic-Key": KEY})
        assert code == expected and KEY not in json.dumps(d) and "upstream" not in json.dumps(d)
    finally:
        srv.shutdown()


def test_key_never_appears_in_logs_or_responses(byok, monkeypatch, capsys):
    base, seen, _ = byok
    monkeypatch.setenv("JOBASSIST_ACCESS_LOG", "1")
    replies = []
    for body in ({"resume": RESUME, "job": JOB, "llm": True}, {"resume": "short", "job": JOB, "llm": True}):
        replies.append(call(base, "/api/generate", body, headers={"X-Anthropic-Key": KEY}))
    replies.append(call(base, "/api/nope", {}, headers={"X-Anthropic-Key": KEY}))
    out = capsys.readouterr()
    assert "POST /api/generate" in out.err  # the access log ran
    assert KEY not in out.out and KEY not in out.err
    for code, d in replies:
        assert KEY not in (json.dumps(d) if isinstance(d, dict) else d.decode())


def test_cors_allows_the_pages_site_and_localhost_with_the_key_header(byok):
    base = byok[0]

    def preflight(origin):
        req = urllib.request.Request(base + "/api/generate", method="OPTIONS",
                                     headers={"Origin": origin, "Access-Control-Request-Method": "POST",
                                              "Access-Control-Request-Headers": "content-type, x-anthropic-key"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.headers

    for origin in ("https://surathdurgaprasad.github.io", "http://localhost:8000", "http://127.0.0.1:5500"):
        code, h = preflight(origin)
        assert code == 204 and h["Access-Control-Allow-Origin"] == origin
        assert "X-Anthropic-Key" in h["Access-Control-Allow-Headers"]
    code, h = preflight("https://evil.example")
    assert code == 204 and h.get("Access-Control-Allow-Origin") is None
    req = urllib.request.Request(base + "/api/health", headers={"Origin": "https://surathdurgaprasad.github.io"})
    with urllib.request.urlopen(req, timeout=30) as r:
        assert r.headers["Access-Control-Allow-Origin"] == "https://surathdurgaprasad.github.io"


def test_server_key_when_the_host_opted_in(loopback):
    fake = FakeRewriter()
    srv, base = start(App(None, lambda: fake, samples_dir=SAMPLES, key_rewriter=lambda key: pytest.fail("no visitor key")))
    try:
        code, d = call(base, "/api/generate", {"resume": RESUME, "job": JOB, "llm": True})
        assert code == 200 and d["source"] == "llm" and fake.calls >= 2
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


def test_hosted_server_ignores_the_server_key_unless_opted_in(monkeypatch, tmp_path):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    monkeypatch.delenv("USE_SERVER_KEY", raising=False)
    assert App.from_env(hosted=True).health() == {"ok": True, "server_key": False, "tracker": False}
    monkeypatch.setenv("USE_SERVER_KEY", "1")
    assert App.from_env(hosted=True).health()["server_key"] is True
    monkeypatch.setenv("USE_SERVER_KEY", "0")
    monkeypatch.setenv("JOBASSIST_DB", str(tmp_path / "t.db"))
    local = App.from_env(hosted=False).health()
    assert local["tracker"] is True and local["server_key"] is True  # self-hosting on your own computer
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    assert App.from_env(hosted=False).health()["server_key"] is False


def test_extra_cors_origins_from_env(monkeypatch):
    monkeypatch.setenv("JOBASSIST_CORS_ORIGINS", "https://example.org/, https://jobs.example.net")
    app = App.from_env(hosted=True)
    assert app.cors_allowed("https://example.org") and app.cors_allowed("https://jobs.example.net")
    assert not app.cors_allowed("https://example.com") and not app.cors_allowed("")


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
