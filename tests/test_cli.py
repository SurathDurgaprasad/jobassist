import json

import docx

from jobassist.cli import main
from tests.conftest import QA_JOB, QA_RESUME, DA_RESUME, DA_JOB


def test_analyze_json(capsys):
    assert main(["analyze", "--resume", str(QA_RESUME), "--job", str(QA_JOB), "--json", "--today", "2026-12-27"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert 0 <= data["score"]["total"] <= 100
    assert data["gaps"]


def test_analyze_text(capsys):
    assert main(["analyze", "--resume", str(DA_RESUME), "--job", str(DA_JOB), "--today", "2026-12-27"]) == 0
    out = capsys.readouterr().out
    assert "Match score" in out and "missing" in out


def test_generate_writes_all_outputs(tmp_path):
    out = tmp_path / "run"
    assert main(["generate", "--resume", str(QA_RESUME), "--job", str(QA_JOB), "--out", str(out), "--today", "2026-12-27"]) == 0
    names = {p.name for p in out.iterdir()}
    assert {"match_report.md", "match_report.json", "tailored_resume.md", "tailored_resume.docx",
            "cover_letter.md", "fact_guard_report.json"} <= names
    report = json.loads((out / "fact_guard_report.json").read_text(encoding="utf-8"))
    assert report["tailored_resume"]["ok"] and report["cover_letter"]["ok"]
    docx.Document(out / "tailored_resume.docx")


def test_generate_with_llm_without_key_fails_cleanly(tmp_path, capsys):
    rc = main(["generate", "--resume", str(QA_RESUME), "--job", str(QA_JOB), "--out", str(tmp_path), "--llm"])
    assert rc == 2
    assert "ANTHROPIC_API_KEY" in capsys.readouterr().err


def test_track_commands(tmp_path, capsys):
    db = str(tmp_path / "t.db")
    assert main(["track", "--db", db, "add", "--company", "Nimbuscart Retail Tech", "--role", "Senior QA Automation Engineer",
                 "--date", "2026-12-20", "--score", "78"]) == 0
    assert main(["track", "--db", db, "update", "1", "--status", "interviewing", "--notes", "Call on Monday"]) == 0
    capsys.readouterr()
    assert main(["track", "--db", db, "list"]) == 0
    out = capsys.readouterr().out
    assert "Nimbuscart" in out and "interviewing" in out
    x = tmp_path / "a.xlsx"
    h = tmp_path / "d.html"
    assert main(["track", "--db", db, "export", "--xlsx", str(x)]) == 0
    assert main(["track", "--db", db, "dashboard", "--out", str(h)]) == 0
    assert x.exists() and h.exists()


def test_track_update_unknown_id(tmp_path, capsys):
    db = str(tmp_path / "t.db")
    assert main(["track", "--db", db, "update", "42", "--status", "offer"]) == 1
    assert "42" in capsys.readouterr().err


def test_missing_file_error(capsys, tmp_path):
    assert main(["analyze", "--resume", str(tmp_path / "nope.md"), "--job", str(QA_JOB)]) == 1
