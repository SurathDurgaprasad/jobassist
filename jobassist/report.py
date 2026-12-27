"""Markdown rendering of the match score and gap table."""
from __future__ import annotations

from .gaps import GapRow
from .parsing import JobPost, Resume
from .scoring import MatchResult


def _cell(s: str) -> str:
    return (s or "—").replace("|", "\\|").replace("\n", " ")


def match_report_markdown(resume: Resume, job: JobPost, match: MatchResult, gaps: list[GapRow]) -> str:
    lines = [f"# Match report: {resume.name} → {job.title}" + (f" at {job.company}" if job.company else ""), "",
             f"**Match score: {match.total} / 100**", "",
             "| Component | Weight | Score | Points | Why |", "|---|---:|---:|---:|---|"]
    for c in match.components:
        if c.applicable:
            lines.append(f"| {c.label} | {c.weight} | {round(c.ratio * 100)}% | {c.points:.1f} | {_cell(c.detail)} |")
        else:
            lines.append(f"| {c.label} | {c.weight} | n/a | — | {_cell(c.detail)} (weight redistributed) |")
    lines += ["", "## Gap table", "", "| Requirement | Type | Status | Evidence (exact resume line) | Suggestion |",
              "|---|---|---|---|---|"]
    for g in gaps:
        ev = f'"{g.evidence}"' if g.evidence else "—"
        lines.append(f"| {_cell(g.requirement)} | {g.kind} | {g.status} | {_cell(ev)} | {_cell(g.suggestion)} |")
    lines += ["", "_Suggestions for missing items mean: learn it, or add it only if it is true. "
              "Nothing in this report was added to your resume automatically._", ""]
    return "\n".join(lines)


def match_report_text(match: MatchResult, gaps: list[GapRow]) -> str:
    out = [f"Match score: {match.total}/100", ""]
    for c in match.components:
        pts = f"{c.points:5.1f}" if c.applicable else "  n/a"
        out.append(f"  {c.label:<28} {pts}  {c.detail}")
    out += ["", "Gaps:"]
    for g in gaps:
        out.append(f"  [{g.status}] ({g.kind}) {g.requirement}")
        if g.evidence:
            out.append(f'      evidence: "{g.evidence}"')
        out.append(f"      suggestion: {g.suggestion}")
    return "\n".join(out)
