import docx
import pytest

from jobassist.factguard import FactGuard, FactGuardError
from jobassist.parsing import load_resume
from jobassist.tailor import tailor_resume, write_docx
from tests.conftest import QA_RESUME, DA_RESUME


def test_tailored_resume_passes_fact_guard(qa_resume, qa_job):
    t = tailor_resume(qa_resume, qa_job)
    report = FactGuard(qa_resume.raw_text).check(t.markdown)
    assert report.ok, report.unsupported
    assert t.guard_report.ok


def test_tailored_resume_keeps_every_original_bullet(qa_resume, qa_job):
    md = tailor_resume(qa_resume, qa_job).markdown.replace("**", "")
    for role in qa_resume.roles:
        assert role.employer in md and role.title in md
        for b in role.bullets:
            words = [w for w in b.split() if w.isalpha() and len(w) > 4]
            assert all(w in md for w in words)


def test_relevant_bullets_are_moved_up(da_resume, da_job):
    t = tailor_resume(da_resume, da_job)
    role0 = t.roles[0]
    first = role0.bullets[0].replace("**", "")
    assert "Power BI" in first or "SQL" in first


def test_job_keyword_mirrored_only_when_supported(qa_resume, qa_job):
    md = tailor_resume(qa_resume, qa_job).markdown
    assert "JavaScript" in md  # resume says JS -> mirrored with job wording
    assert "Kubernetes" not in md  # job wants it, resume lacks it -> never added
    assert "Playwright" not in md
    assert "GitHub Actions" not in md


def test_matched_skills_listed_first(qa_resume, qa_job):
    t = tailor_resume(qa_resume, qa_job)
    first_three = [s.lower() for s in t.skills[:3]]
    assert any("selenium" in s for s in first_three)


def test_docx_output_round_trips(tmp_path, qa_resume, qa_job):
    t = tailor_resume(qa_resume, qa_job)
    out = tmp_path / "Kalvani_Senior_QA_Automation_Engineer.docx"
    write_docx(t.markdown, out)
    d = docx.Document(out)
    text = "\n".join(p.text for p in d.paragraphs)
    assert "Meera Kalvani" in text
    assert "**" not in text  # markdown bold converted to real bold runs
    assert any(r.bold for p in d.paragraphs for r in p.runs)
    assert FactGuard(qa_resume.raw_text).check(text).ok
    reparsed = load_resume(out)
    assert [r.employer for r in reparsed.roles] == [r.employer for r in qa_resume.roles]


def test_generation_fails_when_rewriter_fabricates(qa_resume, qa_job):
    class Fabricator:
        def rewrite(self, text, purpose, job_keywords):
            return text + " Led a Kubernetes migration that cut costs by 37%."

    with pytest.raises(FactGuardError):
        tailor_resume(qa_resume, qa_job, rewriter=Fabricator())
