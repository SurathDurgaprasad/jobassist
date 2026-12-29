from types import SimpleNamespace

import pytest

from jobassist.llm import AnthropicRewriter, NoOpRewriter, get_rewriter
from jobassist.tailor import tailor_resume
from jobassist.factguard import FactGuardError


class FakeMessages:
    def __init__(self, reply, stop_reason="end_turn"):
        self.reply = reply
        self.stop_reason = stop_reason
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(
            stop_reason=self.stop_reason,
            content=[SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=self.reply)],
        )


def fake_client(reply, stop_reason="end_turn"):
    msgs = FakeMessages(reply, stop_reason)
    return SimpleNamespace(beta=SimpleNamespace(messages=msgs)), msgs


def test_default_is_deterministic_noop():
    assert isinstance(get_rewriter(use_llm=False), NoOpRewriter)
    assert NoOpRewriter().rewrite("abc", "summary", []) == "abc"


def test_llm_requested_without_key_raises():
    with pytest.raises(RuntimeError):
        get_rewriter(use_llm=True)


def test_anthropic_rewriter_uses_injected_client():
    client, msgs = fake_client("Rewritten text.")
    rw = AnthropicRewriter(client=client)
    assert rw.rewrite("Original text.", "summary", ["Selenium"]) == "Rewritten text."
    call = msgs.calls[0]
    assert call["model"] == "claude-opus-5-5"
    assert "Original text." in call["messages"][0]["content"]
    assert "never" in call["system"].lower()


def test_anthropic_refusal_falls_back_to_original():
    client, _ = fake_client("", stop_reason="refusal")
    assert AnthropicRewriter(client=client).rewrite("Keep me.", "summary", []) == "Keep me."


def test_llm_output_passes_through_fact_guard(qa_resume, qa_job):
    client, _ = fake_client("QA engineer with 12 years at Globex Megacorp Inc using Kubernetes.")
    with pytest.raises(FactGuardError):
        tailor_resume(qa_resume, qa_job, rewriter=AnthropicRewriter(client=client))


def test_honest_llm_output_is_accepted(qa_resume, qa_job):
    honest = "QA engineer focused on test automation for e-commerce and retail web and mobile apps, owning regression suites and CI pipelines."
    client, _ = fake_client(honest)
    t = tailor_resume(qa_resume, qa_job, rewriter=AnthropicRewriter(client=client))
    assert honest in t.markdown
