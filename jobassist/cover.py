"""Cover letter (120-250 words) built only from resume facts, checked by the fact guard.

Structure follows the four-part pattern: role + source, one or two matching
results, why this employer (a fact from the job post itself), next step + contact.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .factguard import FactGuard, GuardReport
from .llm import NoOpRewriter, Rewriter
from .parsing import JobPost, Resume
from .tailor import _Context

PLACEHOLDER_RX = re.compile(r"\[[^\]]*\]|\{[^}]*\}|<[^>]+>|\bTODO\b|\bTBD\b|\bXX+\b|_{3,}")
MIN_WORDS, MAX_WORDS = 120, 250


@dataclass
class CoverLetter:
    text: str
    word_count: int
    guard_report: GuardReport = field(default_factory=GuardReport)


def _article(phrase: str) -> str:
    return "an" if phrase[:1].lower() in "aeio" else "a"


def _lower_first(s: str) -> str:
    if len(s) > 1 and s[1].isupper():  # acronym such as "QA"
        return s
    return s[:1].lower() + s[1:]


def _sentence(s: str) -> str:
    s = s.strip()
    return s if s.endswith((".", "!", "?")) else s + "."


def _contact(resume: Resume) -> tuple[str, str]:
    phone = re.search(r"\+?\d[\d\s-]{7,}\d", resume.contact)
    email = re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", resume.contact)
    return (phone.group(0).strip() if phone else "", email.group(0) if email else "")


def _word_count(text: str) -> int:
    return len(text.split())


def write_cover_letter(resume: Resume, job: JobPost, rewriter: Rewriter | None = None) -> CoverLetter:
    rewriter = rewriter or NoOpRewriter()
    ctx = _Context(resume, job)
    company = job.company or "your team"
    allowed = [p for p in (job.title, job.company) if p]
    guard = FactGuard(resume.raw_text, allowed_phrases=allowed)

    # evidence: most relevant bullets across roles, keeping the role they came from
    evidence = []
    for idx, r in enumerate(resume.roles):
        for b in r.bullets:
            evidence.append((ctx.relevance(b), -idx, r, b))
    evidence.sort(key=lambda e: (-e[0], -e[1]))

    opening = f"I am applying for the {job.title} role at {company}."
    if resume.summary:
        first = re.split(r"(?<=[.!?])\s+", " ".join(resume.summary).strip())[0]
        first = _lower_first(first.rstrip("."))
        opening += f" I am {_article(first)} {first}."

    results = []
    used_roles = set()
    for _, _, r, b in evidence:
        verb_line = _sentence(_lower_first(b))
        if r.employer not in used_roles:
            results.append(f"As {_article(r.title)} {r.title} at {r.employer}, I {verb_line}")
            used_roles.add(r.employer)
        else:
            results.append(f"I also {verb_line}")

    skills_par = ""
    if ctx.matched:
        names = [ctx.name(k) for k in ctx.matched if k in ctx.req][:5] or [ctx.name(k) for k in ctx.matched][:5]
        listed = ", ".join(names[:-1]) + (f" and {names[-1]}" if len(names) > 1 else names[0])
        skills_par = f"Your posting asks for {listed}, and my resume shows hands-on use of each one in the roles above."

    why = ""
    for sentence in re.split(r"(?<=[.!?])\s+", " ".join(job.about).strip()):
        if sentence and guard.check(sentence).ok:
            why = f"What draws me to {company} is the work your posting describes: {_sentence(sentence)}"
            break
    if not why:
        why = f"What draws me to {company} is the chance to apply this experience to the problems your posting describes."

    phone, email = _contact(resume)
    if phone and email:
        reach = f"You can reach me at {phone} or {email}."
    elif phone or email:
        reach = f"You can reach me at {phone or email}."
    else:
        reach = "My contact details are on my resume."
    closing = f"I would welcome a short conversation about the role. {reach}"

    def assemble(n_results: int) -> str:
        body = [opening, " ".join(results[:n_results])]
        if skills_par:
            body.append(skills_par)
        body += [why, closing]
        return f"Dear Hiring Team at {company},\n\n" + "\n\n".join(p for p in body if p) + f"\n\nKind regards,\n{resume.name}\n"

    n = min(2, len(results))
    text = assemble(n)
    while _word_count(text) < MIN_WORDS and n < len(results):
        n += 1
        text = assemble(n)
    while _word_count(text) > MAX_WORDS and n > 1:
        n -= 1
        text = assemble(n)

    text = rewriter.rewrite(text, "cover letter", [ctx.job_surface.get(k, k) for k in ctx.matched]).strip() + "\n"

    if PLACEHOLDER_RX.search(text):
        raise ValueError("Cover letter still contains a placeholder: " + PLACEHOLDER_RX.search(text).group(0))
    wc = _word_count(text)
    if not MIN_WORDS <= wc <= MAX_WORDS:
        raise ValueError(f"Cover letter is {wc} words; it must be between {MIN_WORDS} and {MAX_WORDS}.")
    report = guard.enforce(text, "cover letter")
    return CoverLetter(text=text, word_count=wc, guard_report=report)
