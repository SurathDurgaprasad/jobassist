"""Skill, certification and domain taxonomy with synonyms.

Every entry maps a canonical key to the surface forms that mean the same thing.
Matching is case-insensitive and uses symbol-aware word boundaries so that
"Java" never matches "JavaScript" and "C#" or "CI/CD" match as whole tokens.
"""
from __future__ import annotations

import re
from functools import lru_cache

SKILLS: dict[str, list[str]] = {
    # testing / QA
    "selenium": ["selenium webdriver", "selenium", "webdriver"],
    "playwright": ["playwright"],
    "cypress": ["cypress"],
    "appium": ["appium"],
    "testng": ["testng"],
    "junit": ["junit"],
    "pytest": ["pytest"],
    "cucumber": ["cucumber", "bdd", "gherkin"],
    "api testing": ["api testing", "rest api", "rest apis", "restful api", "restful apis", "api tests"],
    "postman": ["postman"],
    "rest assured": ["rest assured", "rest-assured", "restassured"],
    "jmeter": ["jmeter", "apache jmeter"],
    "k6": ["k6"],
    "performance testing": ["performance testing", "load testing", "performance tests"],
    "manual testing": ["manual testing", "manual and exploratory testing", "exploratory testing"],
    "regression testing": ["regression testing", "regression suite", "regression suites", "regression tests"],
    "test automation": ["test automation", "automation testing", "automated testing"],
    "pci dss": ["pci dss", "pci-dss", "pci compliance"],
    # languages
    "javascript": ["javascript", "js", "ecmascript"],
    "typescript": ["typescript"],
    "python": ["python"],
    "java": ["java"],
    "c#": ["c#", "csharp"],
    "sql": ["sql"],
    "node.js": ["node.js", "nodejs"],
    # devops / tooling
    "jenkins": ["jenkins"],
    "github actions": ["github actions"],
    "ci/cd": ["ci/cd", "ci cd", "cicd", "continuous integration", "ci pipelines", "ci pipeline"],
    "git": ["git"],
    "docker": ["docker"],
    "kubernetes": ["kubernetes", "k8s"],
    "terraform": ["terraform"],
    "aws": ["aws", "amazon web services"],
    "azure": ["azure", "microsoft azure"],
    "gcp": ["gcp", "google cloud"],
    "jira": ["jira"],
    "agile": ["agile", "scrum"],
    "android": ["android"],
    "ios": ["ios"],
    # data
    "excel": ["microsoft excel", "ms excel", "excel"],
    "power bi": ["power bi", "powerbi"],
    "tableau": ["tableau"],
    "looker": ["looker"],
    "pandas": ["pandas"],
    "numpy": ["numpy"],
    "statistics": ["statistics", "statistical analysis", "regression analysis"],
    "a/b testing": ["a/b testing", "a/b tests", "a/b test", "ab testing"],
    "dashboards": ["dashboards", "dashboard", "data visualization", "data visualisation"],
    "machine learning": ["machine learning"],
    "etl": ["etl", "data pipelines", "data pipeline"],
    "dbt": ["dbt"],
    "airflow": ["airflow", "apache airflow"],
    "bigquery": ["bigquery"],
    "snowflake": ["snowflake"],
    "postgresql": ["postgresql", "postgres"],
    "mysql": ["mysql"],
    "spark": ["pyspark", "apache spark", "spark"],
    "google analytics": ["google analytics"],
    "stakeholder management": ["stakeholder management", "stakeholders"],
    "team leadership": ["leading a team", "led a team", "team lead", "managed a team"],
    "mentoring": ["mentored", "mentoring"],
}

CERTIFICATIONS: dict[str, list[str]] = {
    "istqb": ["istqb"],
    "aws certified": ["aws certified"],
    "pmp": ["pmp"],
    "csm": ["certified scrummaster", "certified scrum master", "csm"],
    "google data analytics certificate": ["google data analytics certificate", "google data analytics professional certificate"],
    "pl-300": ["pl-300", "power bi data analyst associate"],
    "tableau certified": ["tableau desktop specialist", "tableau certified"],
}

DOMAINS: dict[str, list[str]] = {
    "ecommerce": ["e-commerce", "ecommerce", "online storefront", "online retail", "checkout"],
    "retail": ["retail"],
    "fintech": ["fintech"],
    "payments": ["payments", "payment"],
    "healthcare": ["healthcare", "health care", "hospital", "clinic", "clinics", "patient", "patients"],
    "banking": ["banking"],
    "insurance": ["insurance"],
    "logistics": ["logistics", "supply chain", "shipment", "warehouses", "warehouse"],
    "saas": ["saas"],
    "mobile": ["mobile app", "mobile apps"],
    "edtech": ["edtech"],
}

DISPLAY = {
    "selenium": "Selenium", "api testing": "API testing", "rest assured": "REST Assured", "jmeter": "JMeter",
    "javascript": "JavaScript", "typescript": "TypeScript", "c#": "C#", "sql": "SQL", "ci/cd": "CI/CD",
    "aws": "AWS", "gcp": "GCP", "power bi": "Power BI", "a/b testing": "A/B testing", "etl": "ETL",
    "dbt": "dbt", "bigquery": "BigQuery", "postgresql": "PostgreSQL", "mysql": "MySQL", "testng": "TestNG",
    "junit": "JUnit", "pytest": "pytest", "pandas": "pandas", "numpy": "NumPy", "ios": "iOS", "pci dss": "PCI DSS",
    "github actions": "GitHub Actions", "node.js": "Node.js", "istqb": "ISTQB", "pmp": "PMP", "k6": "k6",
}


def display_name(key: str) -> str:
    return DISPLAY.get(key, key.title() if key.islower() else key)


def _pattern(term: str) -> str:
    esc = re.escape(term).replace(r"\ ", r"[\s\-]+")
    return rf"(?<![\w#+/.-]){esc}(?![\w#+/-])"


@lru_cache(maxsize=None)
def _compiled(table_name: str):
    table = {"skills": SKILLS, "certs": CERTIFICATIONS, "domains": DOMAINS}[table_name]
    pairs = [(syn, key) for key, syns in table.items() for syn in syns]
    pairs.sort(key=lambda p: -len(p[0]))  # longest first
    return [(re.compile(_pattern(syn), re.IGNORECASE), key) for syn, key in pairs]


def _find(text: str, table_name: str) -> dict[str, str]:
    found: dict[str, tuple[int, str]] = {}
    taken: list[tuple[int, int]] = []
    for rx, key in _compiled(table_name):
        for m in rx.finditer(text):
            s, e = m.span()
            # ignore a trailing "." that belongs to the sentence, e.g. "Node.js." is fine
            if any(s < te and e > ts for ts, te in taken):
                continue
            taken.append((s, e))
            if key not in found or s < found[key][0]:
                found[key] = (s, m.group(0))
    return {k: v[1] for k, v in sorted(found.items(), key=lambda kv: kv[1][0])}


def find_skills(text: str) -> dict[str, str]:
    """Return {canonical_skill: first surface form as written} in order of appearance."""
    return _find(text, "skills")


def find_certs(text: str) -> dict[str, str]:
    return _find(text, "certs")


def find_domains(text: str) -> dict[str, str]:
    return _find(text, "domains")


def canonical(term: str) -> str | None:
    t = term.strip().lower()
    for table in (SKILLS, CERTIFICATIONS, DOMAINS):
        for key, syns in table.items():
            if t == key or t in syns:
                return key
    return None


def synonyms(key: str) -> list[str]:
    return SKILLS.get(key) or CERTIFICATIONS.get(key) or DOMAINS.get(key) or [key]
