import csv
from datetime import date

import openpyxl
import pytest

from jobassist.tracker import STATUSES, Tracker


@pytest.fixture
def tracker(tmp_path):
    return Tracker(tmp_path / "tracker.db")


def test_add_and_list(tracker):
    i = tracker.add(company="Nimbuscart Retail Tech", role="Senior QA Automation Engineer",
                    date_applied=date(2026, 12, 20), match_score=78, notes="Referred by a friend")
    rows = tracker.list()
    assert len(rows) == 1 and rows[0]["id"] == i
    assert rows[0]["status"] == "applied"
    assert rows[0]["next_follow_up"] == "2026-12-27"  # default: +7 days
    assert rows[0]["match_score"] == 78


def test_update_and_filter(tracker):
    a = tracker.add(company="A Co", role="QA", date_applied=date(2026, 12, 1))
    tracker.add(company="B Co", role="QA", date_applied=date(2026, 12, 2))
    tracker.update(a, status="interviewing", next_follow_up=date(2027, 1, 5), notes="Round 1 booked")
    assert [r["company"] for r in tracker.list(status="interviewing")] == ["A Co"]
    assert tracker.get(a)["notes"] == "Round 1 booked"


def test_invalid_status_and_missing_id(tracker):
    with pytest.raises(ValueError):
        tracker.add(company="X", role="Y", status="ghosted-forever")
    with pytest.raises(KeyError):
        tracker.update(999, status="offer")
    with pytest.raises(ValueError):
        tracker.add(company="X", role="Y", match_score=150)
    assert "applied" in STATUSES


def test_due_followups(tracker):
    tracker.add(company="Old", role="QA", date_applied=date(2026, 12, 1))
    tracker.add(company="New", role="QA", date_applied=date(2026, 12, 26))
    due = tracker.due(today=date(2026, 12, 27))
    assert [r["company"] for r in due] == ["Old"]


def test_export_xlsx_and_csv(tracker, tmp_path):
    tracker.add(company="Nimbuscart Retail Tech", role="Senior QA Automation Engineer", date_applied=date(2026, 12, 20), match_score=78)
    x = tmp_path / "apps.xlsx"
    c = tmp_path / "apps.csv"
    tracker.export_xlsx(x)
    tracker.export_csv(c)
    ws = openpyxl.load_workbook(x).active
    header = [cell.value for cell in ws[1]]
    assert header == ["id", "company", "role", "date_applied", "status", "next_follow_up", "match_score", "notes"]
    assert ws.cell(row=2, column=2).value == "Nimbuscart Retail Tech"
    rows = list(csv.DictReader(c.open(encoding="utf-8")))
    assert rows[0]["role"] == "Senior QA Automation Engineer"


def test_dashboard_html_escapes_and_lists(tracker, tmp_path):
    tracker.add(company="<script>alert(1)</script>", role="QA", date_applied=date(2026, 12, 1), match_score=40)
    tracker.add(company="Pellucid Health Insights", role="Data Analyst", date_applied=date(2026, 12, 22), match_score=82, status="interviewing")
    out = tmp_path / "dash.html"
    tracker.render_dashboard(out, today=date(2026, 12, 27))
    html = out.read_text(encoding="utf-8")
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html
    assert "Pellucid Health Insights" in html
    assert "http://" not in html and "https://" not in html  # fully offline page


def test_dashboard_hides_follow_up_for_closed_applications(tracker, tmp_path):
    tracker.add(company="Kestrel Ledger Works", role="QA Engineer", date_applied=date(2026, 11, 20), status="rejected")
    out = tracker.render_dashboard(tmp_path / "d.html", today=date(2026, 12, 27))
    html = out.read_text(encoding="utf-8")
    assert "27 Nov 2026" not in html  # no follow-up date shown for a rejected application
    assert "Nothing to chase today" in html


def test_delete(tracker):
    a = tracker.add(company="A Co", role="QA", date_applied=date(2026, 12, 1))
    assert tracker.delete(a)["company"] == "A Co"
    assert tracker.list() == []
    with pytest.raises(KeyError):
        tracker.delete(a)
