# Testing jobassist

## How to run

```powershell
cd jobassist
.venv\Scripts\python -m pytest -v
```

Linux / macOS: `.venv/bin/python -m pytest -v`. Without a virtual environment, from the repo root:
`python3 -m pytest -q -p no:cacheprovider`.

The tests make no network calls. The web app tests (`test_web.py`) start a server on 127.0.0.1 and allow connections to that address only. `tests/conftest.py` removes `ANTHROPIC_API_KEY` from the environment and replaces `socket.connect` with a function that raises, for every test. The LLM is always a fake client or rewriter injected by the test.

## Latest run (2026-12-29, Linux, open-source branch)

```
platform linux -- Python 3.13, pytest
============================= 105 passed ==============================
```

**105 passed, 0 failed, 0 skipped, 0 errors.** Command: `python3 -m pytest -q -p no:cacheprovider`.
Also `node --check` on `jobassist/web/app.js` and `config.js` (both pass). Earlier runs: 96 passed
(2026-12-29, before bring-your-own-key), 85 passed (2026-12-27, Windows 11, Python 3.14.4).

| File | Tests | What it covers |
|---|---:|---|
| test_taxonomy.py | 6 | Synonyms (JS = JavaScript, Selenium WebDriver = Selenium, Postgres = PostgreSQL); Java is not JavaScript; symbol skills such as C#, CI/CD and A/B testing; domain detection |
| test_parsing.py | 8 | Markdown, plain-text and docx resumes; role, employer and date parsing; "Present"; total years with overlapping roles merged; job post sections, years, seniority, domains; unsupported file type |
| test_scoring.py | 6 | Score between 0 and 100 and equal to the sum of its components; each component explains itself; good fit scores higher than poor fit; either/or requirements; years, seniority, education and certification components |
| test_gaps.py | 7 | One row per requirement; evidence is an exact resume line; met, partially met and missing; suggestions say "only if true" and never start with "add"; years gap; mentoring is not counted as leading a team |
| test_factguard.py | 15 | Source resume passes its own guard; supported rewording passes; fabricated **skill, metric (2), employer (2), date (2), title, degree, certification** each caught; error message names the claims; metric units must match; target company and job title allowlisted |
| test_injection_e2e.py | 9 | A fabricated **skill, metric, employer or date** injected into the *generated* tailored resume is caught; a skill, metric, employer or date injected into the *generated* cover letter is caught; the CLI blocks a fabricating LLM with exit code 3 and writes no output folder |
| test_tailor.py | 7 | Tailored resume passes the guard; every original bullet kept; relevant bullets moved up; job keyword mirrored only when the resume supports it (JavaScript yes; Kubernetes, Playwright and GitHub Actions never added); matched skills listed first; docx round-trip (real bold runs, re-parses, passes the guard); a fabricating rewriter fails generation |
| test_cover.py | 7 | 120 to 250 words, no placeholders, company, title and name present, guard passes, for four resume and job pairs; missing skills not claimed; a fabricating rewriter raises FactGuardError; a placeholder raises ValueError |
| test_llm.py | 6 | Default is a deterministic no-op; `--llm` without a key gives a clear error; the Anthropic adapter is called with model `claude-opus-5-5` and a system prompt that forbids new facts; a refusal keeps the original text; fabricating LLM output is blocked; honest LLM output is accepted |
| test_tracker.py | 8 | Add and list with the default +7-day follow-up; update and filter; invalid status, score and id rejected; due follow-ups; xlsx and csv export headers and values; dashboard escapes HTML, needs no network, and hides follow-ups for closed applications; delete |
| test_web.py | 19 | Health, sample and the static page incl. `config.js` (no browser engine scripts; `..` paths refused); `/api/analyze` gives the same score and gap rows as the CLI engine; short text, a bad date, non-JSON and oversized bodies refused; `/api/generate` returns guarded documents and a .docx that python-docx opens; **bring your own key**: AI requested without a key falls back to template drafts with a notice; the `X-Anthropic-Key` header builds the rewriter for that request only (not reused, not built for rule drafts); visitor-key drafts still pass the fact guard (422 on a fabrication) and the rate limit (429); an oversized key is refused without being echoed; Claude errors (401, 429, other) map to 401/429/502 without the key or upstream text; with the access log on, the key appears in no log line and no response; the server key is used only when the host opted in; CORS preflight allows the Pages site and localhost with `X-Anthropic-Key` and refuses other origins; hosted mode ignores `ANTHROPIC_API_KEY` unless `USE_SERVER_KEY=1`, the local app uses it; extra CORS origins from the environment; tracker API adds, updates, rejects bad values, deletes, all in the SQLite tracker; the local app refuses a public address; rate-limit window |
| test_cli.py | 7 | `analyze` (json and text), `generate` writes all outputs, `--llm` without a key exits 2, the `track` add/update/list/export/dashboard flow, unknown id, missing file |

## TDD notes

The test files were written before the modules they test, and the first run failed because the modules did not exist (`ModuleNotFoundError`).

Two later behaviours went through their own red-then-green cycle:

- `test_mentoring_is_not_counted_as_leading_a_team` failed first, then the taxonomy was fixed.
- The years fixture: Meera's resume really spans 8.5 years, so the Lead SDET post was changed to ask for 10+ years.

Before any implementation, one assertion in `test_scoring.py` was corrected because it contradicted the agreed either/or rule ("Jenkins or GitHub Actions" is satisfied by Jenkins).

Not every test went through a red step:

- `test_injection_e2e.py` was added after the guard existed, as end-to-end proof, and passed on its first run.
- The closed-follow-up dashboard test was written together with that fix.

## Manual checks done (2026-12-27)

- Ran `generate` for three resume and job pairs, and `analyze` for one poor fit. The outputs are in `examples/`. Scores: Meera to Nimbuscart Senior QA 90/100; Rohan to Pellucid Data Analyst 90/100; Meera to Ferrovia Lead SDET 50/100; Rohan to Nimbuscart 32/100.
- Read the generated tailored resumes and cover letters. They contain no invented facts, and missing skills (Kubernetes, Playwright, AWS) do not appear. Letters are 149 to 161 words.
- Read the generated `.docx` back with python-docx. Styles are Title, Heading 1 and Heading 2, List Bullet and Normal, with bold runs for matched skills.
- Rendered `examples/tracker/dashboard.html` in headless Edge at 1280px and checked the screenshot: transit-line status strip, follow-up list with overdue and due-today states, table with match bars. The 390px mobile screenshot hung in headless Edge and was stopped, so the mobile layout was checked only by reading the CSS.
- Ran the tracker CLI end to end: add, update, list, `list --due`, export to xlsx and csv, dashboard.

## Known gaps

- **Years of experience ignore the field of work.** The count includes every dated role, so a data analyst is shown as meeting "5+ years in software testing". The skill rows of the same post still show the mismatch.
- **The fact guard is lexical, not semantic.** It catches new names, numbers, dates, skills, titles, degrees and certifications. It does not catch rewording that changes meaning without adding a new term, such as "led" instead of "helped with", and it does not read numbers written as words ("five years").
- **The fact guard can over-flag.** Free-form LLM text can trigger false positives, for example a capitalised phrase after "at". In that case generation fails rather than passing something unchecked.
- **The taxonomy is hand-curated** (about 70 skills, 7 certification families and 11 domains). A skill outside it is invisible to scoring, though the gap table falls back to keyword overlap for those rows.
- **The resume parser expects a date range on every role line.** A role without dates is not recognised as a role.
- **Job posts must be `.txt` or `.md`.** Resumes can be `.txt`, `.md` or `.docx`. PDF is not supported.
- **The web page was not opened in a browser here** (no browser in that environment). The API was tested over HTTP, the page's script was syntax-checked, and every element id it uses exists in the page. The Your Claude API key dialog (save, remember, remove, template mode) and the Free and open source section were checked by reading the code only. Open `python -m jobassist serve` once in a browser before hosting it.
- **The container image was not built here** (no Docker). Build and run it once before deploying (HOSTING.md). The GitHub Pages workflow and the Render Blueprint (`render.yaml`) have not run yet.
- **The real Anthropic API path has not been exercised.** No key was used, so `--llm` and Polish with Claude have only been tested against fakes.
- **No PDF rendering of the docx was done.** LibreOffice is not installed, so the docx was checked by reading it back with python-docx and by its structure, not visually in Word.

## Run on Linux with packages installed (2026-12-29)

Node 24.24, Python 3.13, on a cloud machine with each project's listed packages installed.

`python3 -m pytest -q`: 96 passed.
