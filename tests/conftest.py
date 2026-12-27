from datetime import date
from pathlib import Path

import pytest

from jobassist.parsing import load_job, load_resume

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "samples"
TODAY = date(2026, 12, 27)

QA_RESUME = SAMPLES / "resumes" / "qa_engineer_meera_kalvani.md"
DA_RESUME = SAMPLES / "resumes" / "data_analyst_rohan_dastikar.txt"
QA_JOB = SAMPLES / "jobs" / "senior_qa_automation_nimbuscart.md"
DA_JOB = SAMPLES / "jobs" / "data_analyst_pellucid_health.md"
SDET_JOB = SAMPLES / "jobs" / "sdet_lead_ferrovia_payments.txt"


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    """Tests must never make real network calls or pick up a real API key."""
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    import socket

    def _blocked(*args, **kwargs):
        raise RuntimeError("Network access is disabled in tests")

    monkeypatch.setattr(socket.socket, "connect", _blocked)


@pytest.fixture
def qa_resume():
    return load_resume(QA_RESUME)


@pytest.fixture
def da_resume():
    return load_resume(DA_RESUME)


@pytest.fixture
def qa_job():
    return load_job(QA_JOB)


@pytest.fixture
def da_job():
    return load_job(DA_JOB)


@pytest.fixture
def sdet_job():
    return load_job(SDET_JOB)
