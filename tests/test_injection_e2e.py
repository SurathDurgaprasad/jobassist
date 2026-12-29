"""Inject fabricated facts into real generated output and prove the guard catches each one."""
import pytest

from jobassist import cli
from jobassist.cover import write_cover_letter
from jobassist.factguard import FactGuard
from jobassist.tailor import tailor_resume
from tests.conftest import QA_JOB, QA_RESUME

INJECTIONS = {
    "skill": ("- Built a Selenium", "- Built a Kubernetes and Selenium"),
    "metric": ("for 35 order", "for 35 order endpoints, raising coverage by 72%, and"),
    "employer": ("### QA Engineer — Zorbitek Labs", "### QA Engineer — Halcyon Nexus Technologies"),
    "date": ("Jul 2018 – Dec 2021", "Jul 2016 – Dec 2021"),
}


@pytest.mark.parametrize("kind", list(INJECTIONS))
def test_injection_into_tailored_resume_is_caught(qa_resume, qa_job, kind):
    md = tailor_resume(qa_resume, qa_job).markdown.replace("**", "")
    old, new = INJECTIONS[kind]
    assert old in md, f"fixture text missing: {old}"
    tampered = md.replace(old, new, 1)
    report = FactGuard(qa_resume.raw_text).check(tampered)
    assert not report.ok
    assert kind in {c.kind for c in report.unsupported}


@pytest.mark.parametrize("sentence, kind", [
    ("I also hold expertise in Terraform.", "skill"),
    ("I reduced release defects by 64%.", "metric"),
    ("Before that I worked at Corvane Digital Labs.", "employer"),
    ("I started testing in 2012.", "date"),
])
def test_injection_into_cover_letter_is_caught(qa_resume, qa_job, sentence, kind):
    letter = write_cover_letter(qa_resume, qa_job).text
    tampered = letter.replace("Kind regards", sentence + "\n\nKind regards")
    report = FactGuard(qa_resume.raw_text, allowed_phrases=[qa_job.title, qa_job.company]).check(tampered)
    assert kind in {c.kind for c in report.unsupported}


def test_cli_generate_blocks_fabricating_llm_and_writes_nothing(tmp_path, monkeypatch, capsys):
    class Fabricator:
        def rewrite(self, text, purpose, job_keywords):
            return text + " Certified Kubernetes Administrator since 2015."

    monkeypatch.setattr(cli, "get_rewriter", lambda use_llm, model=None: Fabricator())
    out = tmp_path / "out"
    rc = cli.main(["generate", "--resume", str(QA_RESUME), "--job", str(QA_JOB), "--out", str(out), "--llm"])
    assert rc == 3
    assert "Fact guard blocked" in capsys.readouterr().err
    assert not out.exists()
