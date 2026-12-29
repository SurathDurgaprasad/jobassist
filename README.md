# jobassist

A resume and job-post assistant with a command line and a web app. It runs locally and offline by
default; the same engine can be hosted (see [HOSTING.md](HOSTING.md)). Give it a resume (`.txt`, `.md` or `.docx`) and a job post (`.txt` or `.md`). It produces:

1. **A match score from 0 to 100** with a breakdown you can check: required skills, nice-to-have skills, years of experience, education and certifications, domain keywords, and seniority. Skills are matched through a taxonomy of synonyms, so "JS" counts as JavaScript and "Selenium WebDriver" counts as Selenium.
2. **A gap table** with one row per job requirement: status (met, partially met or missing), the exact resume line used as evidence, and a suggestion. A suggestion for a missing skill always says to learn it or add it *only if true*. It never says "add X".
3. **A tailored resume** in `.md` and `.docx`. It reorders and emphasises your existing bullets and uses the job's own wording only for things the resume already shows.
4. **A cover letter** of 120 to 250 words with no placeholders left in it.
5. **An application tracker**: a local SQLite database with `add`, `list`, `update` and `export` commands (xlsx and csv), plus an offline HTML dashboard.

A **fact guard** checks both the tailored resume and the cover letter. It extracts every claim (employers, titles, dates, numbers and metrics, skills, degrees, certifications, full role lines) and checks each one against the source resume. A single unsupported claim stops generation, and nothing is written to disk.

Everything runs locally and is deterministic by default. Rewriting with an LLM is optional and off unless you turn it on, and its output goes through the same fact guard.

## Setup (Windows, Python 3.14)

```powershell
cd jobassist
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
```

Linux / macOS:

```bash
cd jobassist
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
```

On Linux/macOS use `$py = .venv/bin/python` (or just `.venv/bin/python`) in the examples below, and
`/` instead of `\` in paths.

Dependencies are `python-docx`, `openpyxl` and `pytest`, plus `anthropic`, which is needed only for `--llm`. All of them install into `.venv`. All of them installed on Python 3.14 without needing a substitute.

## Usage

```powershell
$py = ".venv\Scripts\python"

# Match score and gap table (add --json for machine-readable output)
& $py -m jobassist analyze --resume samples\resumes\qa_engineer_meera_kalvani.md --job samples\jobs\senior_qa_automation_nimbuscart.md

# Everything: match report (md and json), tailored resume (md and docx), cover letter, fact-guard report
& $py -m jobassist generate --resume samples\resumes\qa_engineer_meera_kalvani.md --job samples\jobs\senior_qa_automation_nimbuscart.md --out out\nimbuscart

# Optional: polish the wording with Claude (needs ANTHROPIC_API_KEY; the fact guard still applies)
& $py -m jobassist generate --resume ... --job ... --out ... --llm

# Tracker (default database: data\tracker.db; change it with --db or JOBASSIST_DB)
& $py -m jobassist track add --company "Nimbuscart Retail Tech" --role "Senior QA Automation Engineer" --date 2026-12-20 --score 90 --notes "Sent v1"
& $py -m jobassist track list                 # --status interviewing | --due
& $py -m jobassist track update 1 --status interviewing --follow-up 2027-01-05 --notes "Round 1 booked"
& $py -m jobassist track export --xlsx data\applications.xlsx --csv data\applications.csv
& $py -m jobassist track dashboard --out data\dashboard.html
```

### Web app

```powershell
& $py -m jobassist serve            # http://127.0.0.1:8790
```

The page (pricing, privacy draft and the tool, from the first web build) sends the pasted resume and
job post to the local server, which runs the same engine as the CLI: match score with its breakdown,
gap table with evidence lines, tailored resume (copy or download as .docx), cover letter and the fact
guard's result for both. The tracker on the page is the same SQLite database as `jobassist track`
(`JOBASSIST_DB`). When `ANTHROPIC_API_KEY` is set, a "Pro (polish with AI)" switch appears; its drafts
go through the same fact guard. The local app only listens on 127.0.0.1.

`python -m jobassist serve-cloud` is the hosted mode used by the `Dockerfile`: it listens on
`0.0.0.0:$PORT`, keeps no data (no tracker), and turns the AI polish on only when
`JOBASSIST_PRO_ACCESS_CODE` is set as well. See [HOSTING.md](HOSTING.md).

API: `GET /api/health`, `GET /api/sample`, `POST /api/analyze` and `POST /api/generate` with
`{"resume": "...", "job": "...", "llm": false}`, and `/api/tracker` (local only). Details are in the
docstring of `jobassist/web.py`.

`--today YYYY-MM-DD` fixes the reference date used for "Present" in role dates, so results can be reproduced.

Exit codes: `0` means success. `1` means bad input (missing file, unknown tracker id, invalid value). `2` means a usage problem, such as `--llm` without a key. `3` means the fact guard blocked the output.

### Input format

The parser accepts markdown headings (`## Experience`), ALL-CAPS headings (`EXPERIENCE`) and docx heading styles. Role lines need a date range, for example:

- `### Senior QA Engineer — Quantaloop Systems Pvt Ltd | Jan 2022 – Present`
- `Data Analyst, Lumora Health Analytics, Mar 2021 - Present`

Bullets start with `-`, `*` or `•`. In job posts, the parser looks for a `Company:` line and for sections named like Requirements, Nice to have, Education and About.

## Environment variables

Every variable is optional. See `.env.example`. Secrets are read only from the environment and are never hardcoded.

| Variable | Used for |
|---|---|
| `ANTHROPIC_API_KEY` | Needed only for `generate --llm`. |
| `JOBASSIST_MODEL` | Model override for `--llm`. The default is `claude-opus-5-5`. |
| `JOBASSIST_DB` | Path to the tracker database. The default is `data/tracker.db`. |
| `JOBASSIST_PRO_ACCESS_CODE` | Web app: access code for the AI polish. Required for it on a hosted server. |
| `JOBASSIST_FREE_ONLY` | Web app: set to `1` to keep the AI polish off even when a key is set. |
| `JOBASSIST_SAMPLES` | Web app: folder with the sample resume and job post (default: `samples/` in the repo). |
| `PORT` | `serve-cloud`: port to listen on (default 8080). |
| `JOBASSIST_ACCESS_LOG` | Web app: set to anything to print request lines (never request bodies). |

## Architecture

```
jobassist/
  taxonomy.py   skills, certifications and domains with synonyms; symbol-aware matching (Java is not JavaScript; C# and CI/CD match as whole tokens)
  parsing.py    load txt/md/docx -> Resume (roles, dates, bullets, sections); job post -> JobPost (required, nice, education, years, seniority, domains)
  scoring.py    six weighted components; a component that doesn't apply is dropped and its weight shared out; "or" in a requirement makes the skills alternatives
  gaps.py       one row per requirement: met / partially met / missing, exact evidence line, honest suggestion
  factguard.py  extracts claims from any text and checks each against the source resume; FactGuardError on any unsupported claim
  tailor.py     reorders bullets by relevance, bolds matched skills, mirrors job wording for aliases ("JavaScript (JS)"), writes .md and .docx
  cover.py      four-part letter (role, results, why this employer, contact), 120-250 words, placeholder check, fact guard
  llm.py        Rewriter interface: NoOpRewriter (default) and AnthropicRewriter (optional, client can be injected)
  tracker.py    SQLite store, csv/xlsx export, offline HTML dashboard
  pipeline.py   analyze(), analyze_text(), build_documents() and generate(); both documents pass the guard before anything is written
  web.py        stdlib web server: the page in web/ plus a JSON API over pipeline.py and tracker.py
  web/          index.html, app.js, styles.css, privacy.html (the page only draws what the API returns)
  report.py     markdown and text rendering of the score and the gap table
  cli.py        argparse entry point (python -m jobassist)
```

Score weights are required skills 35, years 20, seniority 15, nice-to-have 10, education and certifications 10, and domain 10. If a component doesn't apply (for example, the job states no number of years), it is marked n/a and the remaining weights are scaled back up to 100.

How the fact guard decides (it is conservative on purpose):

- Skills and certifications match through the taxonomy, so synonyms count as support.
- A number must appear in the source with the same unit. `420 test cases` supports `420`, but not `420%`.
- A month and year must appear in the source as that exact month and year. A bare year must appear in the source as a year.
- A capitalised name with an organisation suffix, or any name after "at" or "joined", must appear in the source.
- A title such as "Lead QA Engineer" must appear in the source.
- A degree type and its field must appear in the source.
- A full role line (title, employer and date range) must match a source role exactly.
- The target company and job title are allowlisted, so the letter can name the employer you are applying to.

**LLM option.** `AnthropicRewriter` calls `client.beta.messages.create` with `claude-opus-5-5`, low effort, and the server-side refusal fallback (`fallbacks="default"`). Its system prompt forbids adding any facts. If the model refuses, the original text is kept. Tests inject a fake client, so no test makes a network call.

**Docx.** The output is built with python-docx so the project needs only Python. The docx skill's default tool is docx-js, but using it would have added a Node dependency. The layout is a single column with standard headings and real bold runs, which suits screening software.

## Tests

See [TESTING.md](TESTING.md): `.venv\Scripts\python -m pytest` (Linux/macOS: `.venv/bin/python -m pytest`).

## Sample data

Every person, employer, phone number and email below is made up (phone numbers follow the pattern `+91 90000 000XX`, emails use `example.com`).

- `samples/resumes/qa_engineer_meera_kalvani.md`: QA engineer, markdown
- `samples/resumes/data_analyst_rohan_dastikar.txt`: data analyst, plain text
- `samples/jobs/senior_qa_automation_nimbuscart.md`, `data_analyst_pellucid_health.md`, `sdet_lead_ferrovia_payments.txt`

`examples/` holds a full sample run: three `generate` outputs, one poor-fit `analyze`, and a tracker export with its dashboard.

## Plans and prices (proposed, not on sale)

Free (3 tailored applications a month, rule-based drafts), Pro ₹299 a month (40 AI-polished
applications) and Pro yearly ₹2,999. Payments, accounts and quotas are not built yet.

## Going live

Hosting is prepared in [HOSTING.md](HOSTING.md) (Cloud Run in Mumbai). Still needed: accounts and
quotas, payments, a server-side tracker per account, a reviewed privacy policy and terms (the page
has a draft at `jobassist/web/privacy.html`), and a contact address.

## Safety

jobassist never submits applications, sends email or needs an account. The only network call it can make is the optional Claude request (`--llm`, or the web app's AI polish) to the Anthropic API.
