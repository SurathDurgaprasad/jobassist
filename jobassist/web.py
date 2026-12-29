"""Web app: the browser UI (jobassist/web/) over the same Python engine as the CLI.

Standard library only. ``python -m jobassist serve`` runs it on 127.0.0.1 with the SQLite
tracker switched on. ``python -m jobassist serve-cloud`` is the hosted mode (container, for
example a free Render web service): it listens on 0.0.0.0:$PORT (default 7860) and keeps no data
(the tracker is only in the local app).

Every feature is free. The optional Claude polish uses the visitor's own Anthropic API key,
sent by the page in the ``X-Anthropic-Key`` header on that request only. The server builds a
client from it for that one request and never stores, logs or returns it. Without the header
the drafts are the rule-based (template) ones. A server-wide ANTHROPIC_API_KEY is used by the
local app; the hosted mode ignores it unless USE_SERVER_KEY=1 is set, so a public demo never
spends the host's money.

API (JSON in and out):

  GET  /api/health                 {"ok", "server_key", "tracker"}
  GET  /api/sample                 the fictional sample resume and job post
  POST /api/analyze                {resume, job, today?} -> score, components, gaps
  POST /api/generate               {resume, job, llm?, today?} -> tailored resume, cover letter,
                                   fact-guard reports, .docx (base64); 422 if the guard blocks.
                                   With llm: true, header X-Anthropic-Key: the visitor's key.
  GET  /api/tracker                rows and statuses (local mode only)
  POST /api/tracker                add a row;  POST /api/tracker/<id> update;  DELETE /api/tracker/<id>

Resume and job text, and API keys, are never written to disk or to the log.
"""
from __future__ import annotations

import base64
import json
import mimetypes
import os
import re
import threading
import time
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path
from typing import Callable
from urllib.parse import unquote, urlparse

from .factguard import FactGuardError
from .llm import DEFAULT_MODEL, AnthropicRewriter, NoOpRewriter, Rewriter, get_rewriter
from .pipeline import analyze_text, build_documents, docx_name
from .tailor import docx_bytes
from .tracker import STATUSES, Tracker

MAX_BODY = 200_000          # characters of resume + job post JSON
MIN_TEXT = 40
LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")
KEY_HEADER = "X-Anthropic-Key"
MAX_KEY = 300
# Pages front end and local development may call the API from another origin.
CORS_ORIGINS = ("https://surathdurgaprasad.github.io",)
CORS_LOCAL = re.compile(r"^https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$")
ROOT = Path(__file__).resolve().parent.parent
SAMPLE_RESUME = "resumes/qa_engineer_meera_kalvani.md"
SAMPLE_JOB = "jobs/senior_qa_automation_nimbuscart.md"


class ApiError(Exception):
    def __init__(self, status: int, message: str, **extra):
        super().__init__(message)
        self.status, self.message, self.extra = status, message, extra


class RateLimit:
    """At most `limit` calls per `period` seconds per key (visitor IP). In memory, per instance."""

    def __init__(self, limit: int = 5, period: float = 60.0, clock: Callable[[], float] = time.monotonic):
        self.limit, self.period, self.clock = limit, period, clock
        self.hits: dict[str, list[float]] = {}
        self.lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = self.clock()
        with self.lock:
            recent = [t for t in self.hits.get(key, []) if now - t < self.period]
            if len(recent) >= self.limit:
                self.hits[key] = recent
                return False
            recent.append(now)
            self.hits[key] = recent
            return True


def _text(body: dict, key: str) -> str:
    v = body.get(key)
    if not isinstance(v, str) or len(v.strip()) < MIN_TEXT:
        raise ApiError(400, f"Paste the {'resume' if key == 'resume' else 'job post'} as text (at least {MIN_TEXT} characters).")
    return v


def _today(body: dict) -> date | None:
    v = body.get("today")
    if not v:
        return None
    try:
        return datetime.strptime(str(v), "%Y-%m-%d").date()
    except ValueError:
        raise ApiError(400, "today must be YYYY-MM-DD") from None


def _clean_key(value: str | None) -> str | None:
    """The visitor's key from the header, or None. Never logged or echoed."""
    if value is None:
        return None
    key = value.strip()
    if not key:
        return None
    if len(key) > MAX_KEY or not all(33 <= ord(c) < 127 for c in key):
        raise ApiError(400, "That doesn't look like a Claude API key. Copy it again from the Claude Console.")
    return key


def _rewriter_for_key(key: str) -> Rewriter:
    """A rewriter with its own client for one request. The key lives only as long as this object."""
    return AnthropicRewriter(api_key=key, model=os.environ.get("JOBASSIST_MODEL") or DEFAULT_MODEL)


def _label(score: int) -> str:
    return "Strong match" if score >= 80 else "Good match" if score >= 60 else "Partial match" if score >= 40 else "Weak match"


class App:
    def __init__(self, tracker_db: str | Path | None = None, rewriter_factory: Callable[[], Rewriter] | None = None,
                 rate_limit: RateLimit | None = None, samples_dir: str | Path | None = None,
                 key_rewriter: Callable[[str], Rewriter] | None = None, cors_origins: tuple[str, ...] = CORS_ORIGINS):
        self.tracker = Tracker(tracker_db) if tracker_db else None
        self.rewriter_factory = rewriter_factory   # server-wide key; None: only visitors' own keys
        self.key_rewriter = key_rewriter or _rewriter_for_key
        self.rate = rate_limit or RateLimit()
        self.samples = Path(samples_dir) if samples_dir else ROOT / "samples"
        self.cors_origins = cors_origins

    @classmethod
    def from_env(cls, hosted: bool) -> "App":
        factory = None
        use_server_key = not hosted or os.environ.get("USE_SERVER_KEY") == "1"
        if os.environ.get("ANTHROPIC_API_KEY") and use_server_key:
            factory = lambda: get_rewriter(True)  # noqa: E731
        db = None if hosted else os.environ.get("JOBASSIST_DB", os.path.join("data", "tracker.db"))
        extra = tuple(o.strip().rstrip("/") for o in os.environ.get("JOBASSIST_CORS_ORIGINS", "").split(",") if o.strip())
        return cls(db, factory, samples_dir=os.environ.get("JOBASSIST_SAMPLES"), cors_origins=CORS_ORIGINS + extra)

    def cors_allowed(self, origin: str) -> bool:
        return bool(origin) and (origin in self.cors_origins or bool(CORS_LOCAL.match(origin)))

    # ---- API ------------------------------------------------------------------
    def health(self) -> dict:
        return {"ok": True, "server_key": self.rewriter_factory is not None, "tracker": self.tracker is not None}

    def sample(self) -> dict:
        try:
            return {"resume": (self.samples / SAMPLE_RESUME).read_text(encoding="utf-8"),
                    "job": (self.samples / SAMPLE_JOB).read_text(encoding="utf-8"),
                    "note": "The sample candidate, employers and job post are fictional."}
        except OSError:
            raise ApiError(404, "No sample is bundled with this install.") from None

    def analyze(self, body: dict) -> dict:
        resume, job, match, gaps = analyze_text(_text(body, "resume"), _text(body, "job"), _today(body))
        counts = {s: sum(1 for g in gaps if g.status == s) for s in ("met", "partially met", "missing")}
        return {"score": match.total, "label": _label(match.total),
                "job": {"title": job.title, "company": job.company}, "candidate": resume.name,
                "components": match.to_dict()["components"], "gaps": [g.to_dict() for g in gaps],
                "counts": counts,
                "do_not_claim": [g.requirement for g in gaps if g.status == "missing" and g.kind != "education"]}

    def generate(self, body: dict, client_ip: str, api_key: str | None = None) -> dict:
        resume_text, job_text, today = _text(body, "resume"), _text(body, "job"), _today(body)
        rewriter: Rewriter = NoOpRewriter()
        source, notice = "rules", None
        key = _clean_key(api_key)
        if body.get("llm"):
            if key or self.rewriter_factory:
                if not self.rate.allow(client_ip):
                    raise ApiError(429, "Too many AI rewrites in the last minute. Try again shortly.")
                try:
                    rewriter = self.key_rewriter(key) if key else self.rewriter_factory()
                except ImportError:
                    raise ApiError(503, "This server is missing the anthropic package, so the AI polish is off. "
                                        "Use the template drafts.") from None
                source = "llm"
            else:
                notice = "Template mode: add your Claude key for AI-written results."
        resume, job, match, gaps = analyze_text(resume_text, job_text, today)
        try:
            docs = build_documents(resume, job, match, gaps, rewriter)
        except FactGuardError as e:
            raise ApiError(422, "The fact guard blocked this draft: it had claims your resume does not support. "
                                "Nothing was produced.",
                           unsupported=[{"kind": c.kind, "text": c.text} for c in e.report.unsupported]) from None
        except Exception as e:  # noqa: BLE001 - a Claude call failed; never echo its text (it could hold the key)
            if source != "llm":
                raise
            status = getattr(e, "status_code", None)
            if status == 401 or type(e).__name__ == "AuthenticationError":
                raise ApiError(401, "Anthropic did not accept that API key. Check it in Your Claude API key, "
                                    "or switch to template drafts.") from None
            if status == 429:
                raise ApiError(429, "Anthropic is rate limiting your key. Wait a minute and try again.") from None
            raise ApiError(502, "The request to Claude failed, so nothing was polished. Try again, "
                                "or use the template drafts.") from None
        t, letter = docs["tailored"], docs["letter"]
        return {"score": match.total, "source": source, "notice": notice,
                "resume_md": t.markdown, "letter": letter.text, "letter_words": letter.word_count,
                "match_report_md": docs["files"]["match_report.md"],
                "guard": {"tailored_resume": t.guard_report.to_dict(), "cover_letter": letter.guard_report.to_dict()},
                "docx_name": docx_name(resume, job), "docx_b64": base64.b64encode(docx_bytes(t.markdown)).decode()}

    def tracker_call(self, method: str, rest: str, body: dict) -> dict:
        if self.tracker is None:
            raise ApiError(403, "The tracker is only in the app you run on your own computer "
                                "(python -m jobassist serve).")
        if method == "GET" and not rest:
            return {"rows": self.tracker.list(), "statuses": STATUSES}
        fields = {k: body.get(k) for k in ("company", "role", "date_applied", "status", "next_follow_up",
                                           "match_score", "notes") if body.get(k) not in (None, "")}
        try:
            if method == "POST" and not rest:
                i = self.tracker.add(company=str(fields.pop("company", "")), role=str(fields.pop("role", "")), **fields)
                return {"row": self.tracker.get(i)}
            if rest.isdigit() and method == "POST":
                return {"row": self.tracker.update(int(rest), **fields)}
            if rest.isdigit() and method == "DELETE":
                return {"row": self.tracker.delete(int(rest))}
        except KeyError as e:
            raise ApiError(404, str(e.args[0] if e.args else e)) from None
        except (ValueError, TypeError) as e:
            raise ApiError(400, str(e)) from None
        raise ApiError(404, "Not found")


def _static_file(rel: str):
    """A file from the packaged web/ folder, or None."""
    rel = unquote(rel).lstrip("/") or "index.html"
    if any(part in ("", ".", "..") for part in rel.split("/")) or "\\" in rel:
        return None
    f = resources.files("jobassist") / "web"
    for part in rel.split("/"):
        f = f / part
    return f if f.is_file() else None


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        server_version = "jobassist"
        sys_version = ""

        def _send(self, status: int, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "same-origin")
            self._cors()
            if ctype.startswith("text/html"):
                self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)

        def _cors(self):
            origin = self.headers.get("Origin", "")
            if app.cors_allowed(origin):
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", f"Content-Type, {KEY_HEADER}")
                self.send_header("Access-Control-Max-Age", "600")
            self.send_header("Vary", "Origin")

        def do_OPTIONS(self):
            self.send_response(204)
            self._cors()
            self.send_header("Content-Length", "0")
            self.end_headers()

        def _body(self) -> dict:
            n = int(self.headers.get("Content-Length") or 0)
            if n > MAX_BODY:
                raise ApiError(413, "That text is too large.")
            raw = self.rfile.read(n) if n else b"{}"
            try:
                data = json.loads(raw.decode("utf-8") or "{}")
            except (UnicodeDecodeError, json.JSONDecodeError):
                raise ApiError(400, "Send JSON.") from None
            if not isinstance(data, dict):
                raise ApiError(400, "Send a JSON object.")
            return data

        def _client_ip(self) -> str:
            # The hosting proxy appends the address it saw to X-Forwarded-For; earlier entries come
            # from the visitor and can be made up, so the rate limit keys on the last one.
            fwd = [p.strip() for p in self.headers.get("X-Forwarded-For", "").split(",") if p.strip()]
            return fwd[-1] if fwd else self.client_address[0]

        def _api(self, method: str, path: str):
            try:
                if path == "/api/health" and method == "GET":
                    return self._send(200, app.health())
                if path == "/api/sample" and method == "GET":
                    return self._send(200, app.sample())
                if path == "/api/analyze" and method == "POST":
                    return self._send(200, app.analyze(self._body()))
                if path == "/api/generate" and method == "POST":
                    return self._send(200, app.generate(self._body(), self._client_ip(),
                                                        self.headers.get(KEY_HEADER)))
                if path == "/api/tracker" or path.startswith("/api/tracker/"):
                    body = self._body() if method in ("POST",) else {}
                    return self._send(200, app.tracker_call(method, path[len("/api/tracker"):].strip("/"), body))
                raise ApiError(404, "Not found")
            except ApiError as e:
                return self._send(e.status, {"error": e.message, **e.extra})
            except Exception:  # noqa: BLE001 - never echo internals, the user's text or a key
                return self._send(500, {"error": "Something went wrong. Try again."})

        def do_GET(self):
            path = urlparse(self.path).path
            if path.startswith("/api/"):
                return self._api("GET", path)
            if path == "/healthz":
                return self._send(200, b"ok", "text/plain")
            f = _static_file(path)
            if f is None:
                return self._send(404, b"Not found", "text/plain")
            ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
            if ctype.startswith("text/") or ctype.endswith("javascript"):
                ctype += "; charset=utf-8"
            return self._send(200, f.read_bytes(), ctype)

        do_HEAD = do_GET

        def do_POST(self):
            self._api("POST", urlparse(self.path).path)

        def do_DELETE(self):
            self._api("DELETE", urlparse(self.path).path)

        def log_message(self, fmt, *args):  # request lines only (never headers or bodies), and only when asked
            if os.environ.get("JOBASSIST_ACCESS_LOG"):
                super().log_message(fmt, *args)

    return Handler


def make_server(app: App, host: str = "127.0.0.1", port: int = 8790) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), make_handler(app))


def serve(host: str = "127.0.0.1", port: int = 8790, hosted: bool = False) -> None:
    if not hosted and host not in LOCAL_HOSTS:
        raise SystemExit("The local app (with the tracker) only listens on 127.0.0.1. Use serve-cloud for hosting.")
    app = App.from_env(hosted)
    srv = make_server(app, host, port)
    h = app.health()
    print(f"jobassist on http://{host}:{srv.server_address[1]}  (AI polish: visitors' own keys"
          f"{' or the server key' if h['server_key'] else ''}, "
          f"tracker: {'on' if h['tracker'] else 'off'})", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


def serve_from_env() -> None:
    serve(os.environ.get("JOBASSIST_HOST", "0.0.0.0"), int(os.environ.get("PORT") or "7860"), hosted=True)
