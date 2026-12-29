from datetime import date

import docx
import pytest

from jobassist.parsing import load_resume, parse_job, parse_resume, load_text
from tests.conftest import DA_RESUME, QA_RESUME, TODAY


def test_parse_markdown_resume(qa_resume):
    assert qa_resume.name == "Meera Kalvani"
    assert "meera.kalvani@example.com" in qa_resume.contact
    assert len(qa_resume.roles) == 2
    r0 = qa_resume.roles[0]
    assert r0.title == "Senior QA Engineer"
    assert r0.employer == "Quantaloop Systems Pvt Ltd"
    assert r0.start == date(2022, 1, 1)
    assert r0.end is None  # Present
    assert len(r0.bullets) == 4
    assert qa_resume.education and "B.Tech" in qa_resume.education[0]
    assert "ISTQB" in qa_resume.certifications[0]


def test_parse_plain_text_resume(da_resume):
    assert da_resume.name == "Rohan Dastikar"
    assert [r.employer for r in da_resume.roles] == ["Lumora Health Analytics", "Trellisway Logistics"]
    assert da_resume.roles[1].title == "Junior Data Analyst"
    assert da_resume.roles[1].end == date(2021, 2, 1)
    assert "pandas" in " ".join(da_resume.skills_lines)


def test_total_years_from_dates(qa_resume, da_resume):
    # Jul 2018 -> Dec 2026 (Present) is roughly 8.4 years
    assert 8.0 < qa_resume.total_years(TODAY) < 8.8
    assert 7.3 < da_resume.total_years(TODAY) < 7.9


def _write_docx_from_markdown(md_path, out_path):
    d = docx.Document()
    for line in md_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        if line.startswith("### "):
            d.add_paragraph(line[4:], style="Heading 3")
        elif line.startswith("## "):
            d.add_paragraph(line[3:], style="Heading 2")
        elif line.startswith("# "):
            d.add_paragraph(line[2:], style="Title")
        elif line.startswith("- "):
            d.add_paragraph(line[2:], style="List Bullet")
        else:
            d.add_paragraph(line)
    d.save(out_path)


def test_docx_resume_parses_same_as_markdown(tmp_path, qa_resume):
    p = tmp_path / "resume.docx"
    _write_docx_from_markdown(QA_RESUME, p)
    r = load_resume(p)
    assert r.name == qa_resume.name
    assert [(x.title, x.employer) for x in r.roles] == [(x.title, x.employer) for x in qa_resume.roles]
    assert r.roles[0].bullets == qa_resume.roles[0].bullets


def test_unsupported_extension(tmp_path):
    p = tmp_path / "resume.pdf"
    p.write_bytes(b"%PDF")
    with pytest.raises(ValueError):
        load_text(p)


def test_parse_job(qa_job, sdet_job):
    assert qa_job.title == "Senior QA Automation Engineer"
    assert qa_job.company == "Nimbuscart Retail Tech"
    assert len(qa_job.required) == 5
    assert len(qa_job.nice) == 3
    assert qa_job.min_years == 5
    assert qa_job.seniority == "senior"
    assert {"selenium", "javascript", "postman", "rest assured", "jenkins", "agile"} <= set(qa_job.required_skills)
    assert "playwright" in qa_job.nice_skills and "playwright" not in qa_job.required_skills
    assert "ecommerce" in qa_job.domains
    assert sdet_job.title == "Lead SDET (Payments)"
    assert sdet_job.seniority == "lead"
    assert sdet_job.min_years == 10
    assert "playwright" in sdet_job.required_skills


def test_job_surface_forms(qa_job):
    assert qa_job.surface_forms["javascript"] == "JavaScript"


def test_parse_resume_minimal_text():
    r = parse_resume("Jane Doe\njane@example.com\n\nSKILLS\nSQL, Excel\n")
    assert r.name == "Jane Doe"
    assert r.roles == []
    assert r.total_years(TODAY) == 0
