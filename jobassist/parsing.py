"""Load and parse resumes (txt/md/docx) and job posts (txt/md)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from .taxonomy import find_domains, find_skills

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}
MONTH_RX = r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
DATE_RX = rf"(?:{MONTH_RX}\.?\s+(?:19|20)\d{{2}}|(?:0?[1-9]|1[0-2])/(?:19|20)\d{{2}}|(?:19|20)\d{{2}})"
RANGE_RX = re.compile(
    rf"(?P<start>{DATE_RX})\s*(?:-|–|—|to)\s*(?P<end>{DATE_RX}|present|current|now)", re.IGNORECASE)
BULLET_RX = re.compile(r"^\s*(?:[-*•▪◦]|\d+[.)])\s+")

SECTION_ALIASES = {
    "summary": ["summary", "profile", "professional summary", "objective", "about me"],
    "skills": ["skills", "technical skills", "core skills", "key skills", "tools"],
    "experience": ["experience", "work experience", "professional experience", "employment", "employment history", "work history"],
    "education": ["education", "academics", "qualifications"],
    "certifications": ["certifications", "certificates", "certification", "licenses", "licenses & certifications"],
    "projects": ["projects"],
}
JOB_SECTION_ALIASES = {
    "about": ["about us", "about the company", "about", "company", "who we are"],
    "responsibilities": ["responsibilities", "what you will do", "what you'll do", "the role", "about the role", "role"],
    "required": ["requirements", "required", "must have", "must-have", "what you need", "required skills",
                 "qualifications", "what we are looking for", "what we're looking for", "minimum qualifications"],
    "nice": ["nice to have", "nice-to-have", "preferred", "preferred qualifications", "bonus", "good to have", "pluses"],
    "education": ["education", "education & certifications", "education and certifications"],
}


def load_text(path: str | Path) -> str:
    """Return the text of a .txt/.md/.docx file. docx headings become markdown headings."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"File not found: {p}")
    ext = p.suffix.lower()
    if ext in {".txt", ".md", ".markdown"}:
        return p.read_text(encoding="utf-8-sig")
    if ext == ".docx":
        import docx  # python-docx

        out: list[str] = []
        for para in docx.Document(str(p)).paragraphs:
            t = para.text.strip()
            if not t:
                continue
            style = (para.style.name or "").lower() if para.style is not None else ""
            if style == "title":
                out.append(f"# {t}")
            elif style.startswith("heading"):
                level = re.findall(r"\d+", style)
                n = int(level[0]) if level else 2
                out.append("#" * min(n + 1, 6) + " " + t)
            elif "list" in style:
                out.append(f"- {t}")
            else:
                out.append(t)
        return "\n".join(out) + "\n"
    raise ValueError(f"Unsupported file type '{ext}'. Use .txt, .md or .docx")


def parse_date(s: str, end: bool = False) -> date | None:
    s = s.strip().lower().rstrip(".")
    if s in {"present", "current", "now"}:
        return None
    m = re.match(r"([a-z]+)\.?\s+(\d{4})", s)
    if m:
        return date(int(m.group(2)), MONTHS[m.group(1)[:3]], 1)
    m = re.match(r"(\d{1,2})/(\d{4})", s)
    if m:
        return date(int(m.group(2)), int(m.group(1)), 1)
    m = re.match(r"(\d{4})", s)
    if m:
        return date(int(m.group(1)), 12 if end else 1, 1)
    return None


def _strip_md(line: str) -> str:
    return re.sub(r"\*\*|__", "", line).strip()


def _heading(line: str, aliases: dict[str, list[str]]) -> str | None:
    raw = line.strip()
    md = re.match(r"^#{1,6}\s+(.*)$", raw)
    text = (md.group(1) if md else raw).strip().rstrip(":").strip().lower()
    is_heading_shape = bool(md) or raw.endswith(":") or (raw.isupper() and len(raw) > 2)
    if not is_heading_shape:
        return None
    for key, names in aliases.items():
        if text in names:
            return key
    return None


@dataclass
class Role:
    title: str
    employer: str
    start: date | None
    end: date | None  # None means present
    header: str
    bullets: list[str] = field(default_factory=list)


@dataclass
class Resume:
    name: str
    contact: str
    summary: list[str]
    skills_lines: list[str]
    roles: list[Role]
    education: list[str]
    certifications: list[str]
    projects: list[str]
    raw_text: str

    @property
    def lines(self) -> list[str]:
        """Every non-empty source line, with list markers / markdown removed."""
        out = []
        for ln in self.raw_text.splitlines():
            t = BULLET_RX.sub("", re.sub(r"^#{1,6}\s+", "", ln)).strip()
            if t:
                out.append(_strip_md(t))
        return out

    @property
    def skills(self) -> dict[str, str]:
        return find_skills(self.raw_text)

    def total_years(self, today: date | None = None) -> float:
        today = today or date.today()
        spans = []
        for r in self.roles:
            if r.start is None:
                continue
            end = r.end or today
            if end > r.start:
                spans.append((r.start, end))
        spans.sort()
        merged: list[list[date]] = []
        for s, e in spans:
            if merged and s <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], e)
            else:
                merged.append([s, e])
        months = sum((e.year - s.year) * 12 + (e.month - s.month) + 1 for s, e in merged)
        return round(months / 12, 1)


def _parse_role_header(line: str) -> Role | None:
    text = _strip_md(re.sub(r"^#{1,6}\s+", "", line.strip()))
    m = RANGE_RX.search(text)
    if not m:
        return None
    start = parse_date(m.group("start"))
    end = parse_date(m.group("end"), end=True)
    rest = (text[: m.start()] + " " + text[m.end():]).strip()
    rest = re.sub(r"[\s|,–—-]+$", "", rest).strip()
    parts = [p.strip() for p in re.split(r"\s+[—–]\s+|\s+-\s+|\s*\|\s*|,\s+|\s+at\s+", rest) if p.strip()]
    title = parts[0] if parts else ""
    employer = parts[1] if len(parts) > 1 else ""
    return Role(title=title, employer=employer, start=start, end=end, header=text)


def parse_resume(text: str) -> Resume:
    lines = [ln.rstrip() for ln in text.splitlines()]
    nonempty = [ln for ln in lines if ln.strip()]
    name = _strip_md(re.sub(r"^#{1,6}\s+", "", nonempty[0])) if nonempty else ""
    sections: dict[str, list[str]] = {k: [] for k in SECTION_ALIASES}
    contact: list[str] = []
    current = None
    for ln in nonempty[1:]:
        key = _heading(ln, SECTION_ALIASES)
        if key:
            current = key
            continue
        if current is None:
            contact.append(_strip_md(ln))
        else:
            sections[current].append(ln)

    roles: list[Role] = []
    for ln in sections["experience"]:
        if BULLET_RX.match(ln):
            if roles:
                roles[-1].bullets.append(_strip_md(BULLET_RX.sub("", ln)))
            continue
        role = _parse_role_header(ln)
        if role:
            roles.append(role)
        elif roles:  # wrapped continuation line
            if roles[-1].bullets:
                roles[-1].bullets[-1] += " " + _strip_md(ln)

    def items(key):
        return [_strip_md(BULLET_RX.sub("", re.sub(r"^#{1,6}\s+", "", ln))) for ln in sections[key]]

    return Resume(
        name=name,
        contact=" | ".join(contact),
        summary=items("summary"),
        skills_lines=items("skills"),
        roles=roles,
        education=items("education"),
        certifications=items("certifications"),
        projects=items("projects"),
        raw_text=text,
    )


SENIORITY_LEVELS = {"intern": 0, "junior": 1, "mid": 2, "senior": 3, "lead": 4, "principal": 5}
SENIORITY_WORDS = [
    (r"\b(intern|trainee|graduate)\b", "intern"),
    (r"\b(junior|jr\.?|associate|entry[- ]level)\b", "junior"),
    (r"\b(principal|staff|architect|head of|director)\b", "principal"),
    (r"\b(lead|manager)\b", "lead"),
    (r"\b(senior|sr\.?)\b", "senior"),
]


def seniority_of(title: str) -> str:
    t = title.lower()
    for rx, level in SENIORITY_WORDS:
        if re.search(rx, t):
            return level
    return "mid"


YEARS_RX = re.compile(r"(\d{1,2})\s*\+?\s*(?:-\s*\d{1,2}\s*)?(?:years?|yrs?)", re.IGNORECASE)


@dataclass
class JobPost:
    title: str
    company: str
    about: list[str]
    responsibilities: list[str]
    required: list[str]
    nice: list[str]
    education: list[str]
    raw_text: str

    @property
    def required_skills(self) -> dict[str, str]:
        return find_skills("\n".join(self.required + self.responsibilities))

    @property
    def nice_skills(self) -> dict[str, str]:
        req = self.required_skills
        return {k: v for k, v in find_skills("\n".join(self.nice)).items() if k not in req}

    @property
    def min_years(self) -> int | None:
        found = [int(m.group(1)) for ln in self.required + self.responsibilities for m in YEARS_RX.finditer(ln)]
        return max(found) if found else None

    @property
    def seniority(self) -> str:
        return seniority_of(self.title)

    @property
    def domains(self) -> dict[str, str]:
        return find_domains("\n".join([self.title] + self.about + self.responsibilities + self.required + self.nice))

    @property
    def surface_forms(self) -> dict[str, str]:
        return find_skills(self.raw_text)


def parse_job(text: str) -> JobPost:
    lines = [ln.rstrip() for ln in text.splitlines() if ln.strip()]
    title = _strip_md(re.sub(r"^#{1,6}\s+", "", lines[0])) if lines else ""
    company = ""
    sections: dict[str, list[str]] = {k: [] for k in JOB_SECTION_ALIASES}
    current = None
    for ln in lines[1:]:
        m = re.match(r"^\s*(?:\*\*)?(company|employer|organisation|organization)(?:\*\*)?\s*:\s*(.+)$", ln, re.IGNORECASE)
        if m and not company:
            company = _strip_md(m.group(2))
            continue
        key = _heading(ln, JOB_SECTION_ALIASES)
        if key:
            current = key
            continue
        if current is None:
            continue
        sections[current].append(_strip_md(BULLET_RX.sub("", ln)))
    return JobPost(title=title, company=company, about=sections["about"], responsibilities=sections["responsibilities"],
                   required=sections["required"], nice=sections["nice"], education=sections["education"], raw_text=text)


def load_resume(path: str | Path) -> Resume:
    return parse_resume(load_text(path))


def load_job(path: str | Path) -> JobPost:
    p = Path(path)
    if p.suffix.lower() not in {".txt", ".md", ".markdown"}:
        raise ValueError("Job posts must be .txt or .md")
    return parse_job(load_text(p))
