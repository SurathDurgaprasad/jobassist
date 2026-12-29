"""Fact guard: every claim in generated text must be supported by the source resume.

Claims extracted from the output:
  skill          - any taxonomy skill (synonym-aware)
  certification  - taxonomy certifications and "... Certified ..." / "... Certificate ..." phrases
  degree         - B.Tech / B.Sc / MBA / Bachelor of ... etc., including the field of study
  employer       - capitalised names with an organisation suffix (Ltd, Labs, Analytics...) or after "at"/"joined"
  title          - job titles such as "Lead QA Engineer"
  date           - month-year and bare years
  metric         - numbers with their unit (%, +, x, k, million...)
  role           - full role header lines (title + employer + date range)

The guard is deliberately conservative: when in doubt a claim is reported as
unsupported and generation fails. Phrases passed in `allowed_phrases` (the
target company and job title) are removed before extraction, so naming the
employer you are applying to is not a claim about yourself.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

from .parsing import MONTH_RX, RANGE_RX, _parse_role_header, parse_resume
from .taxonomy import display_name, find_certs, find_skills

ORG_SUFFIXES = {
    "pvt", "ltd", "private", "limited", "inc", "llc", "llp", "labs", "lab", "technologies", "technology", "solutions",
    "systems", "softworks", "analytics", "corp", "corporation", "group", "bank", "consulting", "services", "software",
    "health", "logistics", "insights", "payments", "tech", "dynamics", "global", "retail", "industries", "studios",
    "ventures", "partners", "institute", "college", "university", "megacorp", "co", "company", "enterprises", "networks",
}
ROLE_NOUNS = {"engineer", "analyst", "developer", "tester", "manager", "scientist", "architect", "consultant",
              "specialist", "director", "intern", "lead", "sdet", "administrator", "officer", "head"}
TITLE_WORDS = {"junior", "jr", "senior", "sr", "lead", "principal", "staff", "associate", "chief", "head", "trainee",
               "qa", "data", "software", "test", "automation", "quality", "assurance", "business", "product", "project",
               "machine", "learning", "mobile", "web", "frontend", "backend", "full", "stack", "devops", "cloud", "sdet",
               "analytics", "bi", "reporting", "operations", "research", "performance", "manual", "security", "systems",
               "engineering", "program", "delivery", "support", "graduate"}
DEGREE_RX = re.compile(
    r"\b(B\.?\s?Tech|B\.?\s?E\.?(?=[\s,])|B\.?\s?Sc|M\.?\s?Sc|M\.?\s?Tech|B\.?\s?Com|BCA|MCA|MBA|Ph\.?\s?D|[Bb]achelor(?:'s)?|[Mm]aster(?:'s)?)"
    r"(?:\.)?(?:[ \t]+(?:degree[ \t]+)?(?:in|of)[ \t]+([A-Z][\w&]*(?:[ \t]+(?:[A-Z][\w&]*|of|and))*))?")
BACHELOR = {"btech", "be", "bsc", "bcom", "bca", "bachelor"}
MASTER = {"msc", "mtech", "mca", "mba", "master"}
CERT_PHRASE_RX = re.compile(r"(?:\b[A-Z][\w+-]*[ \t]+){0,4}\bCertifi(?:ed|cate)\b(?:[ \t]+[A-Z][\w+-]*){0,5}")
NUMBER_RX = re.compile(
    r"(?<![\w.])([$₹€£]?)(\d+(?:,\d{3})*(?:\.\d+)?)\s*(%|percent\b|x\b|\+|k\b|K\b|M\b|million\b|lakh\b|crore\b|hrs?\b|hours?\b)?")
MONTHYEAR_RX = re.compile(rf"\b({MONTH_RX})\.?\s+((?:19|20)\d{{2}})\b", re.IGNORECASE)
YEAR_RX = re.compile(r"(?<![\d.,])((?:19|20)\d{2})(?![\d])")
STOP_LEAD = {"in", "at", "the", "a", "an", "my", "our", "as", "and", "of", "with", "for", "i", "dear", "previously"}


def norm(s: str) -> str:
    s = s.replace("**", "").replace("’", "'").replace("–", "-").replace("—", "-")
    s = re.sub(r"[.,;:()|]", " ", s.lower())
    return re.sub(r"\s+", " ", s).strip()


@dataclass
class Claim:
    kind: str
    text: str
    supported: bool


@dataclass
class GuardReport:
    claims: list[Claim] = field(default_factory=list)

    @property
    def unsupported(self) -> list[Claim]:
        return [c for c in self.claims if not c.supported]

    @property
    def ok(self) -> bool:
        return not self.unsupported

    def to_dict(self) -> dict:
        return {"ok": self.ok, "checked_claims": len(self.claims),
                "unsupported": [asdict(c) for c in self.unsupported],
                "claims": [asdict(c) for c in self.claims]}


class FactGuardError(Exception):
    def __init__(self, report: GuardReport, label: str = "output"):
        self.report = report
        items = "; ".join(f"{c.kind}: '{c.text}'" for c in report.unsupported)
        super().__init__(f"Fact guard blocked the {label}: unsupported claims -> {items}")


def _numbers(text: str) -> list[tuple[str, str, str]]:
    """Return (raw, value, unit) for numbers that are not dates."""
    text = MONTHYEAR_RX.sub(" ", text)
    text = YEAR_RX.sub(" ", text)
    out = []
    for m in NUMBER_RX.finditer(text):
        value = m.group(2).replace(",", "")
        try:
            value = repr(float(value))
        except ValueError:
            continue
        unit = (m.group(3) or "").lower()
        unit = {"percent": "%", "hr": "hours", "hrs": "hours", "hour": "hours"}.get(unit, unit)
        unit = m.group(1) + unit if m.group(1) else unit
        out.append((m.group(0).strip(), value, unit))
    return out


def _cap_runs(text: str) -> list[tuple[str, list[str], str]]:
    """Capitalised word runs: (preceding word, tokens, raw run)."""
    tokens = list(re.finditer(r"[A-Za-z][\w&'+#-]*\.?|\S", text))
    runs, cur, prev_word, before = [], [], "", ""
    for t in tokens:
        w = t.group(0)
        word = w.rstrip(".")
        is_cap = word[:1].isupper() or (cur and word in {"of", "&"})
        if is_cap and re.match(r"[A-Za-z&]", word):
            if not cur:
                before = prev_word
            cur.append(word)
            if w.endswith(".") and word.lower() not in {"pvt", "ltd", "inc", "co", "corp", "sr", "jr"}:
                runs.append((before, cur, " ".join(cur)))
                cur = []
        else:
            if cur:
                runs.append((before, cur, " ".join(cur)))
                cur = []
        if re.match(r"[A-Za-z]", w):
            prev_word = word.lower()
    if cur:
        runs.append((before, cur, " ".join(cur)))
    # trailing "of"/"&" are not part of a name
    cleaned = []
    for b, toks, _ in runs:
        while toks and toks[-1] in {"of", "&"}:
            toks = toks[:-1]
        if toks:
            cleaned.append((b, toks, " ".join(toks)))
    return cleaned


class FactGuard:
    def __init__(self, source_text: str, allowed_phrases=()):
        self.source = source_text
        self.allowed = sorted({p.strip() for p in allowed_phrases if p and p.strip()}, key=len, reverse=True)
        self.nsrc = norm(source_text)
        self.skills = set(find_skills(source_text))
        self.certs = set(find_certs(source_text))
        self.numbers = {(v, u) for _, v, u in _numbers(source_text)}
        self.number_values = {v for v, _ in self.numbers}
        self.monthyears = {(m.group(1)[:3].lower(), m.group(2)) for m in MONTHYEAR_RX.finditer(source_text)}
        self.years = set(YEAR_RX.findall(source_text))
        self.degrees = set()
        for m in DEGREE_RX.finditer(source_text):
            d = re.sub(r"[.\s']|s$", "", m.group(1).lower())
            self.degrees.add(d)
            self.degrees.add("bachelor" if d in BACHELOR else "master" if d in MASTER else d)
        src_resume = parse_resume(source_text)
        self.roles = {(norm(r.title), norm(r.employer), r.start, r.end) for r in src_resume.roles}

    def _in_source(self, phrase: str) -> bool:
        p = norm(phrase)
        return bool(p) and (f" {p} " in f" {self.nsrc} ")

    def _strip_allowed(self, text: str) -> str:
        for p in self.allowed:
            text = re.sub(re.escape(p), " ; ", text, flags=re.IGNORECASE)
        return text

    def check(self, text: str) -> GuardReport:
        report = GuardReport()
        add = lambda kind, t, ok: report.claims.append(Claim(kind, t, ok))  # noqa: E731
        text = self._strip_allowed(text.replace("**", ""))

        for key, surface in find_skills(text).items():
            add("skill", surface, key in self.skills)
        for key, surface in find_certs(text).items():
            add("certification", surface, key in self.certs)
        for m in CERT_PHRASE_RX.finditer(text):
            phrase = m.group(0).strip()
            words = phrase.split()
            while words and words[0].lower() in STOP_LEAD:
                words = words[1:]
            if len(words) > 1:
                add("certification", " ".join(words), self._in_source(" ".join(words)))

        for m in DEGREE_RX.finditer(text):
            d = re.sub(r"[.\s']|s$", "", m.group(1).lower())
            ok = d in self.degrees
            if m.group(2):
                ok = ok and self._in_source(m.group(2))
            add("degree", m.group(0).strip(), ok)

        for b, toks, raw in [run for ln in text.splitlines() for run in _cap_runs(ln)]:
            lower = [t.lower().rstrip(".") for t in toks]
            if any(t in ORG_SUFFIXES for t in lower) or b in {"at", "joined"}:
                if b not in {"at", "joined"} and all(t in ORG_SUFFIXES or t in TITLE_WORDS or t in ROLE_NOUNS for t in lower):
                    pass  # e.g. "Data Analytics" - generic words, not a name
                else:
                    cands = [" ".join(toks[i:]) for i in range(len(toks))
                             if any(t not in ORG_SUFFIXES and t not in STOP_LEAD for t in lower[i:])]
                    if cands:
                        ok = any(self._in_source(c) for c in cands) or any(
                            self._in_source(" ".join(toks[:j])) for j in range(1, len(toks) + 1)
                            if lower[0] not in ORG_SUFFIXES and b in {"at", "joined"})
                        add("employer", raw, ok)
            if lower[-1] in ROLE_NOUNS:
                i = 0
                while i < len(toks) - 1 and lower[i] not in TITLE_WORDS:
                    i += 1
                cand = toks[i:]
                if len(cand) >= 2:
                    add("title", " ".join(cand), self._in_source(" ".join(cand)))

        for m in MONTHYEAR_RX.finditer(text):
            add("date", m.group(0), (m.group(1)[:3].lower(), m.group(2)) in self.monthyears)
        for y in YEAR_RX.findall(MONTHYEAR_RX.sub(" ", text)):
            add("date", y, y in self.years)

        for raw, v, u in _numbers(text):
            ok = (v, u) in self.numbers if u else v in self.number_values
            add("metric", raw, ok)

        for line in text.splitlines():
            if RANGE_RX.search(line):
                r = _parse_role_header(line)
                if r and r.title and r.employer:
                    add("role", r.header, (norm(r.title), norm(r.employer), r.start, r.end) in self.roles)
        return report

    def enforce(self, text: str, label: str = "output") -> GuardReport:
        report = self.check(text)
        if not report.ok:
            raise FactGuardError(report, label)
        return report


__all__ = ["FactGuard", "FactGuardError", "GuardReport", "Claim", "display_name"]
