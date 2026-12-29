"""Optional LLM rewriting behind a small interface.

The default is NoOpRewriter (deterministic: text is returned unchanged). The
Anthropic adapter is only used when explicitly requested (--llm) and
ANTHROPIC_API_KEY is set. Whatever an LLM returns still goes through the fact
guard, so it cannot add facts that are not in the source resume.
"""
from __future__ import annotations

import os
from typing import Protocol

DEFAULT_MODEL = "claude-opus-5-5"

SYSTEM_PROMPT = (
    "You polish resume and cover-letter text for one job application. Rules: "
    "never add employers, job titles, dates, numbers, metrics, skills, tools, degrees or certifications that are not "
    "already in the text you are given; never change a number; keep every factual detail; you may reorder, tighten "
    "wording and use the job's own words only for things the text already shows. "
    "Return only the rewritten text, with no preamble, no markdown fences and no placeholders in brackets."
)


class Rewriter(Protocol):
    def rewrite(self, text: str, purpose: str, job_keywords: list[str]) -> str: ...


class NoOpRewriter:
    """Deterministic default: returns the text unchanged."""

    def rewrite(self, text: str, purpose: str, job_keywords: list[str]) -> str:
        return text


class AnthropicRewriter:
    def __init__(self, client=None, model: str | None = None, api_key: str | None = None):
        if client is None:
            import anthropic

            client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()
        self.client = client
        self.model = model or DEFAULT_MODEL

    def rewrite(self, text: str, purpose: str, job_keywords: list[str]) -> str:
        prompt = (
            f"Purpose: {purpose}\n"
            f"Job keywords (use one only where the text already proves it): {', '.join(job_keywords) or 'none'}\n\n"
            f"Text to rewrite:\n{text}"
        )
        resp = self.client.beta.messages.create(
            model=self.model,
            max_tokens=4000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"effort": "low"},
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
        )
        if getattr(resp, "stop_reason", None) == "refusal":
            return text
        out = "".join(getattr(b, "text", "") for b in resp.content if getattr(b, "type", "") == "text").strip()
        return out or text


def get_rewriter(use_llm: bool = False, model: str | None = None) -> Rewriter:
    if not use_llm:
        return NoOpRewriter()
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise RuntimeError("LLM rewriting was requested but ANTHROPIC_API_KEY is not set. "
                           "Set it in your environment (see .env.example) or run without --llm.")
    return AnthropicRewriter(api_key=key, model=model or os.environ.get("JOBASSIST_MODEL") or DEFAULT_MODEL)
