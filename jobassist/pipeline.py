"""End-to-end generation: score, gaps, tailored resume (md + docx), cover letter, guard report."""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

from .cover import write_cover_letter
from .gaps import build_gap_table
from .llm import Rewriter
from .parsing import load_job, load_resume
from .report import match_report_markdown
from .scoring import score_match
from .tailor import tailor_resume, write_docx


def analyze(resume_path, job_path, today: date | None = None):
    resume, job = load_resume(resume_path), load_job(job_path)
    match = score_match(resume, job, today=today)
    gaps = build_gap_table(resume, job, today=today)
    return resume, job, match, gaps


def generate(resume_path, job_path, out_dir, rewriter: Rewriter | None = None, today: date | None = None) -> dict:
    resume, job, match, gaps = analyze(resume_path, job_path, today)
    # Both documents are generated (and fact-guarded) before anything touches the disk.
    tailored = tailor_resume(resume, job, rewriter=rewriter)  # raises FactGuardError on any unsupported claim
    letter = write_cover_letter(resume, job, rewriter=rewriter)

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    files = {
        "match_report.md": match_report_markdown(resume, job, match, gaps),
        "match_report.json": json.dumps({"resume": resume.name, "job": job.title, "company": job.company,
                                         "score": match.to_dict(), "gaps": [g.to_dict() for g in gaps]}, indent=2),
        "tailored_resume.md": tailored.markdown,
        "cover_letter.md": letter.text,
        "fact_guard_report.json": json.dumps({"tailored_resume": tailored.guard_report.to_dict(),
                                              "cover_letter": letter.guard_report.to_dict()}, indent=2),
    }
    paths = {}
    for name, content in files.items():
        p = out / name
        p.write_text(content, encoding="utf-8")
        paths[name] = p
    paths["tailored_resume.docx"] = write_docx(tailored.markdown, out / "tailored_resume.docx")
    surname = re.sub(r"\W+", "", resume.name.split()[-1]) if resume.name else "Resume"
    role = re.sub(r"\W+", "_", job.title).strip("_")
    paths["named_docx"] = write_docx(tailored.markdown, out / f"{surname}_{role}.docx")
    return {"paths": paths, "score": match.total, "cover_words": letter.word_count}
