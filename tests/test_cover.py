import re

import pytest

from jobassist.cover import write_cover_letter
from jobassist.factguard import FactGuard, FactGuardError


@pytest.mark.parametrize("pair", [("qa_resume", "qa_job"), ("da_resume", "da_job"), ("qa_resume", "sdet_job"), ("da_resume", "qa_job")])
def test_cover_letter_rules(request, pair):
    resume = request.getfixturevalue(pair[0])
    job = request.getfixturevalue(pair[1])
    letter = write_cover_letter(resume, job)
    words = len(letter.text.split())
    assert 120 <= words <= 250, words
    assert not re.search(r"\[[^\]]*\]|\{[^}]*\}|<[^>]+>|\bTODO\b|XX", letter.text)
    assert job.title in letter.text and job.company in letter.text
    assert resume.name in letter.text
    assert letter.guard_report.ok
    assert FactGuard(resume.raw_text, allowed_phrases=[job.title, job.company]).check(letter.text).ok


def test_cover_letter_does_not_claim_missing_skills(qa_resume, qa_job):
    text = write_cover_letter(qa_resume, qa_job).text
    assert "Kubernetes" not in text and "Playwright" not in text


def test_cover_letter_fails_on_fabricating_rewriter(qa_resume, qa_job):
    class Fabricator:
        def rewrite(self, text, purpose, job_keywords):
            return text.replace("Kind regards", "I also led QA at Orbisphere Dynamics Inc for 4 years.\n\nKind regards")

    with pytest.raises(FactGuardError):
        write_cover_letter(qa_resume, qa_job, rewriter=Fabricator())


def test_cover_letter_rejects_placeholders(qa_resume, qa_job):
    class Placeholder:
        def rewrite(self, text, purpose, job_keywords):
            return text.replace("Kind regards", "Reach me at [phone].\n\nKind regards")

    with pytest.raises(ValueError):
        write_cover_letter(qa_resume, qa_job, rewriter=Placeholder())
