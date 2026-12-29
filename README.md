# JobAssist

**Fit your resume to each job post, without inventing anything.** Free and open source.

<!-- Add a screenshot here: docs/screenshot.png (the web app with the sample loaded). -->

**Live demo:** coming soon (link placeholder).

Give JobAssist a resume and a job post. It gives you a match score you can check, the gaps that
matter, a tailored resume and a cover letter draft. A fact guard checks every draft against your
resume, so a claim your resume doesn't support is blocked, never added. It has a web app and a
command line, runs on your own computer, and is deterministic by default.

## Features

1. **A match score from 0 to 100** with a breakdown you can check: required skills, nice-to-have skills, years of experience, education and certifications, domain keywords, and seniority. Skills are matched through a taxonomy of synonyms, so "JS" counts as JavaScript and "Selenium WebDriver" counts as Selenium.
2. **A gap table** with one row per job requirement: status (met, partially met or missing), the exact resume line used as evidence, and a suggestion. A suggestion for a missing skill always says to learn it or add it *only if true*. It never says "add X".
3. **A tailored resume** in `.md` and `.docx`. It reorders and emphasises your existing bullets and uses the job's own wording only for things the resume already shows.
4. **A cover letter** of 120 to 250 words with no placeholders left in it.
5. **An application tracker**: a local SQLite database with `add`, `list`, `update` and `export` commands (xlsx and csv), an offline HTML dashboard, and the same tracker in the local web app.
6. **A fact guard** on the tailored resume and the cover letter. It extracts every claim (employers, titles, dates, numbers and metrics, skills, degrees, certifications, full role lines) and checks each one against the source resume. A single unsupported claim stops generation, and nothing is written to disk.
7. **Optional polish by Claude**, with your own Anthropic API key. Its output goes through the same fact guard.

Every feature is free for everyone. There are no accounts, plans or limits beyond a per-visitor rate
limit on the Claude polish of a hosted server.

## Bring your own Claude key

The score, the gap table and the rule-based (template) drafts need no key. To have Claude polish the
wording in the web app, open **Your Claude API key** (top right), paste a key from
[platform.claude.com/settings/keys](https://platform.claude.com/settings/keys) and choose
**Polish with Claude**.

- Your key stays in your browser: in session storage (forgotten when you close the tab), or in local
  storage if you tick **Remember on this device**. **Remove key** deletes it.
- It is sent only with your own AI requests, in the `X-Anthropic-Key` header, never in a web address.
  The server builds an Anthropic client from it for that one request and never stores, logs or
  returns it.
- Without a key the page works in template mode and says so.
- Your Claude usage is billed to your own Anthropic account. The default model is `claude-opus-5-5`
  (`JOBASSIST_MODEL` changes it).
- A hosted server ignores its own `ANTHROPIC_API_KEY` unless its owner sets `USE_SERVER_KEY=1`, so a
  public demo never spends the host's money. The CLI and the local app do use `ANTHROPIC_API_KEY`.

## Run it locally

Needs Python 3.11 or newer.

Linux / macOS:

```bash
git clone https://github.com/SurathDurgaprasad/jobassist.git
cd jobassist
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m jobassist serve        # web app on http://127.0.0.1:8790
```

Windows (PowerShell):

```powershell
git clone https://github.com/SurathDurgaprasad/jobassist.git
cd jobassist
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m jobassist serve
```

Dependencies are `python-docx`, `openpyxl` and `pytest`, plus `anthropic`, which is needed only for
the Claude polish. The local web app only listens on 127.0.0.1 and includes the tracker.

### Command line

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

On Linux/macOS use `.venv/bin/python` for `$py`, and `/` instead of `\` in paths.

`--today YYYY-MM-DD` fixes the reference date used for "Present" in role dates, so results can be reproduced.

Exit codes: `0` means success. `1` means bad input (missing file, unknown tracker id, invalid value). `2` means a usage problem, such as `--llm` without a key. `3` means the fact guard blocked the output.

### Web API

`GET /api/health`, `GET /api/sample`, `POST /api/analyze` and `POST /api/generate` with
`{"resume": "...", "job": "...", "llm": false}` (with `"llm": true`, send the key in `X-Anthropic-Key`),
and `/api/tracker` (local app only). Details are in the docstring of `jobassist/web.py`.

## Input format

The parser accepts markdown headings (`## Experience`), ALL-CAPS headings (`EXPERIENCE`) and docx heading styles. Role lines need a date range, for example:

- `### Senior QA Engineer — Quantaloop Systems Pvt Ltd | Jan 2022 – Present`
- `Data Analyst, Lumora Health Analytics, Mar 2021 - Present`

Bullets start with `-`, `*` or `•`. In job posts, the parser looks for a `Company:` line and for sections named like Requirements, Nice to have, Education and About.

## Run the tests

```bash
.venv/bin/python -m pytest -q        # Windows: .venv\Scripts\python -m pytest -q
```

The tests make no network calls. See [TESTING.md](TESTING.md).

## Deploy the backend free on Render

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/SurathDurgaprasad/jobassist)

`render.yaml` describes one free Render web service built from the `Dockerfile`: `python -m jobassist
serve-cloud` listens on Render's `$PORT`, answers the health check at `/healthz`, keeps no data and has
no tracker. `USE_SERVER_KEY` is `0`, so visitors always bring their own Claude key.

1. Sign up at render.com with your GitHub account (no card needed).
2. Press the button above, or choose **New > Blueprint** in the Render dashboard.
3. Pick this repository and press **Apply**. The service appears at an address like
   `https://jobassist.onrender.com`.

Free-plan limits: the service sleeps after 15 minutes without visits and takes about a minute to wake;
750 free hours a month per workspace, shared by all free services (sleeping uses none); 512 MB of
memory and 0.1 CPU; no lasting disk (files are lost on restart, redeploy or sleep). If the hours run
out and no payment method is on the account, Render suspends the service until next month instead of
charging. Don't add a payment method if you want it to stay free.

**Point the GitHub Pages page at it:** `.github/workflows/pages.yml` publishes `jobassist/web/` and writes
`config.js` from the repository variable `JOBASSIST_API_BASE`. Set that variable (Settings > Secrets and
variables > Actions > Variables) to your Render address, with no trailing slash, then re-run the **pages**
workflow. With `apiBase` empty, the page calls the server it was loaded from.

Step by step, with every setting: [HOSTING.md](HOSTING.md).

## Environment variables

Every variable is optional. See `.env.example`. Secrets are read only from the environment and are never hardcoded.

| Variable | Used for |
|---|---|
| `ANTHROPIC_API_KEY` | CLI `generate --llm` and the local app's Claude polish. Ignored by `serve-cloud` unless `USE_SERVER_KEY=1`. |
| `USE_SERVER_KEY` | `serve-cloud`: set to `1` to let the server's key pay for visitors without one. Off by default. |
| `JOBASSIST_MODEL` | Model for the Claude polish. The default is `claude-opus-5-5`. |
| `JOBASSIST_DB` | Path to the tracker database. The default is `data/tracker.db`. |
| `JOBASSIST_SAMPLES` | Web app: folder with the sample resume and job post (default: `samples/` in the repo). |
| `JOBASSIST_CORS_ORIGINS` | `serve-cloud`: extra origins allowed to call the API (GitHub Pages and localhost always are). |
| `PORT` | `serve-cloud`: port to listen on (default 7860). |
| `JOBASSIST_ACCESS_LOG` | Web app: set to anything to print request lines (never headers or bodies). |

## Project structure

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
  web.py        stdlib web server: the page in web/ plus a JSON API over pipeline.py and tracker.py; per-request visitor key; CORS
  web/          index.html, app.js, config.js (apiBase), styles.css, privacy.html (the page only draws what the API returns)
  report.py     markdown and text rendering of the score and the gap table
  cli.py        argparse entry point (python -m jobassist)
```

Also: `tests/` (pytest), `samples/` (fictional resumes and job posts), `examples/` (a full sample run),
`Dockerfile` and `render.yaml` (free Render web service), `.github/workflows/` (tests, Pages).

## How the score and the fact guard decide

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

**Claude polish.** `AnthropicRewriter` calls `client.beta.messages.create` with `claude-opus-5-5`, low effort, and the server-side refusal fallback (`fallbacks="default"`). Its system prompt forbids adding any facts. If the model refuses, the original text is kept. Tests inject a fake client, so no test makes a network call.

**Docx.** The output is built with python-docx, so the project needs only Python. The layout is a single column with standard headings and real bold runs, which suits screening software.

## Sample data

Every person, employer, phone number and email below is made up (phone numbers follow the pattern `+91 90000 000XX`, emails use `example.com`).

- `samples/resumes/qa_engineer_meera_kalvani.md`: QA engineer, markdown
- `samples/resumes/data_analyst_rohan_dastikar.txt`: data analyst, plain text
- `samples/jobs/senior_qa_automation_nimbuscart.md`, `data_analyst_pellucid_health.md`, `sdet_lead_ferrovia_payments.txt`

`examples/` holds a full sample run: three `generate` outputs, one poor-fit `analyze`, and a tracker export with its dashboard.

## Contributing

Issues and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md). Never paste a real
resume or an API key into an issue.

## Safety

JobAssist never submits applications, sends email or needs an account. The only network call it can
make is the optional Claude request (`--llm`, or Polish with Claude in the web app) to the Anthropic API.

## Licence

MIT. See [LICENSE](LICENSE).
