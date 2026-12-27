import pytest

from jobassist.factguard import FactGuard, FactGuardError
from tests.conftest import QA_RESUME


@pytest.fixture
def guard():
    return FactGuard(QA_RESUME.read_text(encoding="utf-8"), allowed_phrases=["Nimbuscart Retail Tech", "Senior QA Automation Engineer"])


def test_source_resume_passes_its_own_guard(guard):
    assert guard.check(QA_RESUME.read_text(encoding="utf-8")).ok


def test_supported_rephrasing_passes(guard):
    text = "As a Senior QA Engineer at Quantaloop Systems Pvt Ltd, I built a JavaScript (JS) and Selenium suite of 420 test cases."
    report = guard.check(text)
    assert report.ok, report.unsupported


@pytest.mark.parametrize("injected, kind", [
    ("Skilled in Kubernetes and Terraform.", "skill"),
    ("Increased test coverage by 85%.", "metric"),
    ("Saved 2,500 hours of manual effort.", "metric"),
    ("Previously worked at Zentrix Global Technologies Pvt Ltd.", "employer"),
    ("QA Engineer at Brambleford Analytics.", "employer"),
    ("Test Lead — Zorbitek Labs | Jan 2015 – Dec 2016", "date"),
    ("Joined in March 2016.", "date"),
    ("Promoted to Lead QA Engineer.", "title"),
    ("M.Tech in Software Engineering, 2020", "degree"),
    ("AWS Certified Solutions Architect", "certification"),
])
def test_fabricated_claims_are_caught(guard, injected, kind):
    report = guard.check("Built a regression suite. " + injected)
    assert not report.ok
    assert kind in {c.kind for c in report.unsupported}, report.unsupported


def test_enforce_raises_with_details(guard):
    with pytest.raises(FactGuardError) as e:
        guard.enforce("Expert in Kubernetes with 95% uptime.")
    msg = str(e.value)
    assert "Kubernetes" in msg and "95%" in msg


def test_metric_unit_must_match(guard):
    # source has "420 test cases" but never "420%"
    assert not guard.check("Improved speed by 420%.").ok
    assert guard.check("Maintained 420 test cases.").ok


def test_allowed_phrases_are_not_claims(guard):
    assert guard.check("I am applying for the Senior QA Automation Engineer role at Nimbuscart Retail Tech.").ok
