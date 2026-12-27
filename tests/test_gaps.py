from jobassist.gaps import build_gap_table
from tests.conftest import TODAY


def _row(rows, text):
    return next(r for r in rows if text.lower() in r.requirement.lower())


def test_one_row_per_requirement(qa_resume, qa_job):
    rows = build_gap_table(qa_resume, qa_job, today=TODAY)
    assert len(rows) == len(qa_job.required) + len(qa_job.nice) + len(qa_job.education)
    assert all(r.status in {"met", "partially met", "missing"} for r in rows)


def test_met_row_quotes_exact_resume_line(qa_resume, qa_job):
    rows = build_gap_table(qa_resume, qa_job, today=TODAY)
    row = _row(rows, "API testing")
    assert row.status == "met"
    resume_lines = qa_resume.raw_text
    assert row.evidence and row.evidence in resume_lines


def test_partial_and_missing(qa_resume, qa_job):
    rows = build_gap_table(qa_resume, qa_job, today=TODAY)
    assert _row(rows, "Jenkins or GitHub Actions").status == "met"  # either/or satisfied
    assert _row(rows, "Docker and Kubernetes").status == "missing"
    assert _row(rows, "Playwright or Cypress").status == "missing"


def test_missing_suggestion_is_honest(qa_resume, qa_job):
    rows = build_gap_table(qa_resume, qa_job, today=TODAY)
    for r in rows:
        if r.status != "met":
            assert "only if true" in r.suggestion.lower()
            assert not r.suggestion.lower().startswith("add ")


def test_years_row(qa_resume, sdet_job):
    rows = build_gap_table(qa_resume, sdet_job, today=TODAY)
    row = _row(rows, "10+ years")
    assert row.status == "partially met"
    assert row.evidence in qa_resume.raw_text


def test_partial_skill_row(da_resume, da_job):
    rows = build_gap_table(da_resume, da_job, today=TODAY)
    row = _row(rows, "dbt or Airflow")
    assert row.status == "missing"
    row = _row(rows, "Snowflake or BigQuery")
    assert row.status == "missing"
    row = _row(rows, "SQL and Microsoft Excel")
    assert row.status == "met"


def test_mentoring_is_not_counted_as_leading_a_team(qa_resume, sdet_job):
    rows = build_gap_table(qa_resume, sdet_job, today=TODAY)
    assert _row(rows, "leading a team").status == "missing"
