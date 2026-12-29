"""Tailored resume: reorder + emphasise existing content, mirror job wording only where supported."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .factguard import FactGuard, GuardReport
from .llm import NoOpRewriter, Rewriter
from .parsing import JobPost, Resume
from .taxonomy import display_name, find_domains, find_skills


@dataclass
class TailoredRole:
    title: str
    employer: str
    header: str
    bullets: list[str]


@dataclass
class TailoredResume:
    markdown: str
    roles: list[TailoredRole]
    skills: list[str]
    guard_report: GuardReport = field(default_factory=GuardReport)


def _boundary(term: str) -> re.Pattern:
    return re.compile(r"(?<![\w#+/.-])" + re.escape(term) + r"(?![\w#+/-])", re.IGNORECASE)


class _Context:
    def __init__(self, resume: Resume, job: JobPost):
        self.req = job.required_skills
        self.nice = job.nice_skills
        self.job_surface = job.surface_forms
        self.resume_skills = resume.skills
        self.matched = [k for k in list(self.req) + list(self.nice) if k in self.resume_skills]
        self.domains = set(job.domains)

    def name(self, key: str) -> str:
        """Job's own wording when it is a proper name (e.g. 'Microsoft Excel'), else the taxonomy name."""
        w = self.job_surface.get(key, "")
        return w if w[:1].isupper() else display_name(key)

    def mirror(self, line: str) -> str:
        """Use the job's wording for a skill the line already shows, e.g. 'JS' -> 'JavaScript (JS)'."""
        for key, surface in find_skills(line).items():
            if key not in self.matched:
                continue
            job_word = self.job_surface.get(key)
            is_alias = min(len(job_word or ""), len(surface)) <= 4 and " " not in surface
            if job_word and is_alias and job_word.lower() not in line.lower():
                line = _boundary(surface).sub(f"{job_word} ({surface})", line, count=1)
        return line

    def emphasise(self, line: str) -> str:
        for key, surface in find_skills(line).items():
            if key in self.matched and f"**{surface}" not in line:
                line = _boundary(surface).sub(lambda m: f"**{m.group(0)}**", line, count=1)
        return line

    def relevance(self, line: str) -> float:
        found = find_skills(line)
        score = 3 * sum(1 for k in found if k in self.req) + sum(1 for k in found if k in self.nice)
        score += sum(1 for d in find_domains(line) if d in self.domains)
        return score + (0.5 if re.search(r"\d", line) else 0)


def _split_skills(lines: list[str]) -> list[str]:
    out = []
    for ln in lines:
        for part in re.split(r",|;|•|\|", ln):
            p = part.strip().rstrip(".")
            if p and p not in out:
                out.append(p)
    return out


def tailor_resume(resume: Resume, job: JobPost, rewriter: Rewriter | None = None) -> TailoredResume:
    rewriter = rewriter or NoOpRewriter()
    ctx = _Context(resume, job)
    keywords = [ctx.job_surface.get(k, k) for k in ctx.matched]

    # skills: matched (in job order) first, then the rest in the resume's own order
    tokens = _split_skills(resume.skills_lines)
    def key_of(tok):
        f = find_skills(tok)
        return next(iter(f), None)
    first = sorted([t for t in tokens if key_of(t) in ctx.matched], key=lambda t: ctx.matched.index(key_of(t)))
    rest = [t for t in tokens if t not in first]
    skills = [ctx.mirror(t) for t in first] + rest

    roles = []
    for r in resume.roles:
        ordered = sorted(r.bullets, key=lambda b: -ctx.relevance(b))  # stable: ties keep original order
        bullets = [ctx.emphasise(ctx.mirror(rewriter.rewrite(b, "resume bullet", keywords))) for b in ordered]
        roles.append(TailoredRole(r.title, r.employer, r.header, bullets))

    summary = " ".join(resume.summary).strip()
    if summary:
        summary = rewriter.rewrite(summary, "resume summary", keywords).strip()

    md = [f"# {resume.name}"]
    if resume.contact:
        md.append(resume.contact)
    md.append("")
    if summary or ctx.matched:
        md.append("## Summary")
        if summary:
            md.append(ctx.mirror(summary))
        if ctx.matched:
            md.append("")
            md.append("Relevant strengths for this role: " + ", ".join(ctx.name(k) for k in ctx.matched) + ".")
        md.append("")
    if skills:
        md += ["## Skills", ", ".join(skills), ""]
    if roles:
        md.append("## Experience")
        for r in roles:
            md.append(f"### {r.header}")
            md += [f"- {b}" for b in r.bullets]
            md.append("")
    if resume.projects:
        md += ["## Projects"] + [f"- {p}" for p in resume.projects] + [""]
    if resume.education:
        md += ["## Education"] + [f"- {e}" for e in resume.education] + [""]
    if resume.certifications:
        md += ["## Certifications"] + [f"- {c}" for c in resume.certifications] + [""]
    markdown = "\n".join(md).rstrip() + "\n"

    report = FactGuard(resume.raw_text).enforce(markdown, "tailored resume")
    return TailoredResume(markdown=markdown, roles=roles, skills=skills, guard_report=report)


def _add_runs(paragraph, text: str):
    for i, part in enumerate(re.split(r"\*\*", text)):
        if part:
            paragraph.add_run(part).bold = (i % 2 == 1)


def _build_docx(markdown: str):
    """Render the tailored markdown as a single-column, ATS-friendly python-docx Document."""
    import docx
    from docx.shared import Inches, Pt

    d = docx.Document()
    for s in d.sections:
        s.left_margin = s.right_margin = Inches(0.8)
        s.top_margin = s.bottom_margin = Inches(0.7)
    normal = d.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)
    for ln in markdown.splitlines():
        if not ln.strip():
            continue
        if ln.startswith("### "):
            p = d.add_heading(level=2)
            _add_runs(p, ln[4:])
        elif ln.startswith("## "):
            p = d.add_heading(level=1)
            _add_runs(p, ln[3:])
        elif ln.startswith("# "):
            p = d.add_heading(level=0)
            _add_runs(p, ln[2:])
        elif ln.startswith("- "):
            p = d.add_paragraph(style="List Bullet")
            _add_runs(p, ln[2:])
        else:
            p = d.add_paragraph()
            _add_runs(p, ln)
    return d


def write_docx(markdown: str, path: str | Path) -> Path:
    """Write the tailored markdown as a .docx file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    _build_docx(markdown).save(str(path))
    return path


def docx_bytes(markdown: str) -> bytes:
    """The same .docx as write_docx, in memory (for the web app's download)."""
    import io

    buf = io.BytesIO()
    _build_docx(markdown).save(buf)
    return buf.getvalue()
