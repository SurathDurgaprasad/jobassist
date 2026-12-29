"""Gap table: requirement -> status -> evidence (exact resume line) -> suggestion."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from datetime import date

from .parsing import YEARS_RX, JobPost, Resume
from .scoring import degree_level, group_label, requirement_groups
from .taxonomy import display_name, find_certs, find_domains, synonyms

STOP = set("""a an the and or of to in on for with using as is are be been being this that your our you we will
experience experienced strong knowledge familiarity hands-on hands good great excellent ability able skills skill
related field basics basic plus working work years year advanced expert clear""".split())


@dataclass
class GapRow:
    requirement: str
    kind: str  # required | nice-to-have | education
    status: str  # met | partially met | missing
    evidence: str
    suggestion: str

    def to_dict(self) -> dict:
        return asdict(self)


def _evidence_lines(resume: Resume) -> list[str]:
    """Resume lines in preference order: experience bullets, summary, projects, skills, rest."""
    bullets = [b for r in resume.roles for b in r.bullets]
    ordered = bullets + resume.summary + resume.projects + resume.skills_lines + resume.certifications + resume.education
    for ln in resume.lines:
        if ln not in ordered:
            ordered.append(ln)
    return ordered


def _line_with(resume: Resume, terms: list[str]) -> str:
    for ln in _evidence_lines(resume):
        for t in terms:
            if re.search(r"(?<![\w#+/.-])" + re.escape(t).replace(r"\ ", r"[\s\-]+") + r"(?![\w#+/-])", ln, re.IGNORECASE):
                return ln
    return ""


def _words(text: str) -> set[str]:
    return {w[:5] for w in re.findall(r"[a-z][a-z+#/.-]{2,}", text.lower()) if w not in STOP}


def evaluate(requirement: str, kind: str, resume: Resume, today: date) -> GapRow:
    rskills = resume.skills
    checks: list[tuple[str, str, str]] = []  # (state, evidence, missing_label)

    m = YEARS_RX.search(requirement)
    if m:
        need = int(m.group(1))
        have = resume.total_years(today)
        first_role = sorted(resume.roles, key=lambda r: r.start or date.max)[0] if resume.roles else None
        ev = first_role.header if first_role else ""
        if have >= need:
            checks.append(("met", ev, ""))
        elif have > 0:
            checks.append(("partial", ev, f"{need}+ years (dated roles add up to about {have})"))
        else:
            checks.append(("missing", "", f"{need}+ years of experience"))

    for g in requirement_groups(requirement):
        hit = [s for s in g if s in rskills]
        if hit:
            terms = [t for s in hit for t in synonyms(s)]
            checks.append(("met", _line_with(resume, terms), ""))
        else:
            checks.append(("missing", "", group_label(g)))

    if re.search(r"degree|bachelor|master|ph\.?d|b\.?tech|b\.?sc", requirement, re.IGNORECASE):
        need = degree_level(requirement, minimum=True)
        have = degree_level("\n".join(resume.education))
        ev = resume.education[0] if resume.education else ""
        if have and have >= need:
            checks.append(("met", ev, ""))
        elif have:
            checks.append(("partial", ev, "a higher degree level"))
        else:
            checks.append(("missing", "", "the requested degree"))

    for cert in find_certs(requirement):
        if cert in find_certs(resume.raw_text):
            checks.append(("met", _line_with(resume, synonyms(cert)), ""))
        else:
            checks.append(("missing", "", display_name(cert)))

    for dom in find_domains(requirement):
        if dom in find_domains(resume.raw_text):
            checks.append(("met", _line_with(resume, synonyms(dom)), ""))
        else:
            checks.append(("missing", "", f"{dom} domain experience"))

    if not checks:  # free-text requirement: fall back to keyword overlap
        want = _words(requirement)
        best, best_line = 0.0, ""
        for ln in _evidence_lines(resume):
            if not want:
                break
            ov = len(want & _words(ln)) / len(want)
            if ov > best:
                best, best_line = ov, ln
        if best >= 0.5:
            checks.append(("met", best_line, ""))
        elif best >= 0.25:
            checks.append(("partial", best_line, "the rest of this requirement"))
        else:
            checks.append(("missing", "", "this requirement"))

    states = [c[0] for c in checks]
    if all(s == "met" for s in states):
        status = "met"
    elif all(s == "missing" for s in states):
        status = "missing"
    else:
        status = "partially met"
    evidence = next((c[1] for c in checks if c[1]), "")
    missing = [c[2] for c in checks if c[0] != "met" and c[2]]
    gap = ", ".join(missing)

    if status == "met" and kind == "education":
        suggestion = "Already supported. Keep it visible in your Education or Certifications section."
    elif status == "met":
        suggestion = "Already supported. Keep this line and move it near the top of its role so a reviewer sees it quickly."
    elif status == "partially met":
        if any("years" in x for x in missing):
            suggestion = (f"Partly supported. Missing: {gap}. Do not stretch dates; lead with your most relevant work instead. "
                          "Learn or add any earlier relevant experience only if true.")
        else:
            suggestion = (f"Partly supported. Missing: {gap}. Learn or add it only if true; if you have real experience, "
                          "describe it with a concrete example.")
    else:
        suggestion = (f"Not found in your resume: {gap}. Learn or add it only if true; if you have related experience, "
                      "describe that honestly instead.")
    return GapRow(requirement=requirement, kind=kind, status=status, evidence=evidence, suggestion=suggestion)


def build_gap_table(resume: Resume, job: JobPost, today: date | None = None) -> list[GapRow]:
    today = today or date.today()
    rows = [evaluate(r, "required", resume, today) for r in job.required]
    rows += [evaluate(r, "nice-to-have", resume, today) for r in job.nice]
    rows += [evaluate(r, "education", resume, today) for r in job.education]
    return rows
