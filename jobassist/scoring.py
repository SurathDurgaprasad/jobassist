"""Explainable 0-100 match score."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import date

from .parsing import SENIORITY_LEVELS, JobPost, Resume, seniority_of
from .taxonomy import display_name, find_certs, find_domains, find_skills

WEIGHTS = {
    "required_skills": 35,
    "years_of_experience": 20,
    "seniority": 15,
    "nice_to_have_skills": 10,
    "education_certifications": 10,
    "domain_keywords": 10,
}
LABELS = {
    "required_skills": "Required skills",
    "nice_to_have_skills": "Nice-to-have skills",
    "years_of_experience": "Years of experience",
    "education_certifications": "Education / certifications",
    "domain_keywords": "Domain keywords",
    "seniority": "Seniority",
}

DEGREE_LEVELS = [
    (r"\bph\.?\s?d\b|\bdoctorate\b", 3),
    (r"\bm\.?\s?tech\b|\bm\.?\s?sc\b|\bmca\b|\bmba\b|\bm\.?\s?e\.?(?=\s)|\bmaster'?s?\b", 2),
    (r"\bb\.?\s?tech\b|\bb\.?\s?sc\b|\bbca\b|\bb\.?\s?e\.?(?=\s)|\bb\.?\s?com\b|\bbachelor'?s?\b|\bdegree\b", 1),
]


def degree_level(text: str, minimum: bool = False) -> int:
    """Highest (or, with minimum=True, lowest) degree level mentioned; 0 if none."""
    t = text.lower()
    levels = [lvl for rx, lvl in DEGREE_LEVELS if re.search(rx, t)]
    if not levels:
        return 0
    return min(levels) if minimum else max(levels)


_SPLIT_RX = re.compile(r",|;|\band\b|\bwith\b|\busing\b|\bin\b|\bplus\b", re.IGNORECASE)


def requirement_groups(text: str) -> list[list[str]]:
    """Split a requirement into skill groups. Skills joined by "or" are alternatives."""
    groups: list[list[str]] = []
    for seg in _SPLIT_RX.split(text):
        skills = list(find_skills(seg))
        if not skills:
            continue
        if re.search(r"\bor\b|/", seg, re.IGNORECASE) and len(skills) > 1:
            groups.append(skills)
        else:
            groups.extend([s] for s in skills)
    # de-duplicate while keeping order
    seen, out = set(), []
    for g in groups:
        key = tuple(sorted(g))
        if key not in seen:
            seen.add(key)
            out.append(g)
    return out


def group_label(group: list[str]) -> str:
    return " or ".join(display_name(s) for s in group)


@dataclass
class Component:
    name: str
    label: str
    weight: int
    ratio: float
    applicable: bool
    detail: str
    matched: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    points: float = 0.0


@dataclass
class MatchResult:
    total: int
    components: list[Component]

    def component(self, name: str) -> Component:
        return next(c for c in self.components if c.name == name)

    def to_dict(self) -> dict:
        return {"total": self.total, "components": [asdict(c) for c in self.components]}


def _skills_component(name: str, lines: list[str], resume_skills: dict) -> Component:
    groups = []
    for ln in lines:
        for g in requirement_groups(ln):
            if g not in groups:
                groups.append(g)
    if not groups:
        return Component(name, LABELS[name], WEIGHTS[name], 1.0, False, "No skills listed in this section of the job post.")
    matched, missing = [], []
    for g in groups:
        hit = [s for s in g if s in resume_skills]
        if hit:
            matched.extend(hit)
        else:
            missing.extend(g)
    sat = sum(1 for g in groups if any(s in resume_skills for s in g))
    ratio = sat / len(groups)
    detail = f"{sat} of {len(groups)} skill requirements found in the resume"
    if matched:
        detail += "; found: " + ", ".join(display_name(s) for s in matched)
    miss_groups = [group_label(g) for g in groups if not any(s in resume_skills for s in g)]
    if miss_groups:
        detail += "; not found: " + ", ".join(miss_groups)
    return Component(name, LABELS[name], WEIGHTS[name], ratio, True, detail, matched, missing)


def current_title(resume: Resume) -> str:
    if not resume.roles:
        return ""
    ordered = sorted(resume.roles, key=lambda r: (r.end is None, r.end or date.max, r.start or date.min), reverse=True)
    return ordered[0].title


def score_match(resume: Resume, job: JobPost, today: date | None = None) -> MatchResult:
    today = today or date.today()
    rskills = resume.skills
    comps: list[Component] = []

    comps.append(_skills_component("required_skills", job.required, rskills))
    comps.append(_skills_component("nice_to_have_skills", job.nice, rskills))

    # years
    years = resume.total_years(today)
    need = job.min_years
    if need:
        ratio = min(1.0, years / need)
        comps.append(Component("years_of_experience", LABELS["years_of_experience"], WEIGHTS["years_of_experience"], ratio, True,
                               f"Dated roles add up to about {years} years; the job asks for {need}+ years."))
    else:
        comps.append(Component("years_of_experience", LABELS["years_of_experience"], WEIGHTS["years_of_experience"], 1.0, False,
                               "The job post does not state a number of years."))

    # education + certifications
    edu_text = "\n".join(job.education + job.required)
    need_level = degree_level("\n".join(job.education + [l for l in job.required if "degree" in l.lower()]), minimum=True)
    have_level = degree_level("\n".join(resume.education))
    parts, notes, matched, missing = [], [], [], []
    if need_level:
        r = 1.0 if have_level >= need_level else (0.5 if have_level else 0.0)
        parts.append(r)
        names = {1: "bachelor's", 2: "master's", 3: "doctorate"}
        notes.append(f"degree: job asks for {names[need_level]}, resume shows {names.get(have_level, 'none')}")
    job_certs = find_certs(edu_text + "\n" + "\n".join(job.nice))
    if job_certs:
        rc = find_certs(resume.raw_text)
        hit = [c for c in job_certs if c in rc]
        matched += hit
        missing += [c for c in job_certs if c not in rc]
        parts.append(len(hit) / len(job_certs))
        notes.append(f"certifications: {len(hit)} of {len(job_certs)} found ({', '.join(display_name(c) for c in job_certs)})")
    if parts:
        comps.append(Component("education_certifications", LABELS["education_certifications"], WEIGHTS["education_certifications"],
                               sum(parts) / len(parts), True, "; ".join(notes), matched, missing))
    else:
        comps.append(Component("education_certifications", LABELS["education_certifications"], WEIGHTS["education_certifications"],
                               1.0, False, "No degree or certification requirement found."))

    # domain
    jd = job.domains
    if jd:
        rd = find_domains(resume.raw_text)
        hit = [d for d in jd if d in rd]
        comps.append(Component("domain_keywords", LABELS["domain_keywords"], WEIGHTS["domain_keywords"], len(hit) / len(jd), True,
                               f"{len(hit)} of {len(jd)} domain keywords found: " + ", ".join(
                                   f"{d} ({'yes' if d in rd else 'no'})" for d in jd),
                               hit, [d for d in jd if d not in rd]))
    else:
        comps.append(Component("domain_keywords", LABELS["domain_keywords"], WEIGHTS["domain_keywords"], 1.0, False,
                               "No domain keywords detected in the job post."))

    # seniority
    title = current_title(resume)
    have = seniority_of(title) if title else "intern"
    want = job.seniority
    diff = SENIORITY_LEVELS[want] - SENIORITY_LEVELS[have]
    ratio = 1.0 if diff <= 0 else (0.5 if diff == 1 else 0.0)
    comps.append(Component("seniority", LABELS["seniority"], WEIGHTS["seniority"], ratio, True,
                           f"Job level '{want}' (from title '{job.title}'); latest resume title '{title or 'none'}' reads as '{have}'."))

    applicable_weight = sum(c.weight for c in comps if c.applicable) or 1
    for c in comps:
        c.points = round(c.weight * c.ratio * 100 / applicable_weight, 2) if c.applicable else 0.0
    total = int(round(sum(c.points for c in comps if c.applicable)))
    return MatchResult(total=max(0, min(100, total)), components=comps)
