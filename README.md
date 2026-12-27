# JobAssist (MVP)

AI job application assistant. A job seeker pastes a resume and a job post and gets:

- a **match score** (0-100, keyword match estimate) on a gauge
- a **gap table**: each requirement marked *shown* (a bullet proves it), *named only* (in Skills or Summary, no bullet), *ask* (the resume hints at it under another name) or *missing*
- **questions** that make the resume stronger (missing numbers, skills with no proof)
- a **tailored resume**: most relevant bullets first, the post's own words where they are exact synonyms ("JS" becomes "JavaScript"), skills reordered, irrelevant bullets left out
- a **cover letter** built from the resume's own results, with an optional honest line about one gap
- an **application tracker** (stage, applied date, score, next-step date, notes) kept in the browser

The one rule everything follows: **never add a skill, tool, employer, degree, number or date the resume does not state.** Every draft, rule-based or AI, goes through `unsupportedTerms()`, which flags any known skill or number that is not in the original resume before the user sees it.

Proposed price: Free (3 a month, rule-based drafts) and Pro at ₹299/month (40 AI-tailored applications), Pro yearly ₹2,999.

Status: working demo on fictional sample data. No accounts, payments or hosting yet.

## Hosting

Cloudflare Workers, deployed from a private GitHub repository: `wrangler.toml`, `worker/index.mjs`, plan and costs in `HOSTING.md`. The free tier runs in the browser and costs nothing to host. The Pro rewrite switches on when the `ANTHROPIC_API_KEY` secret is set, and asks for `PRO_ACCESS_CODE` until accounts and payments exist.

## Quick start

Node 22 or newer. The tool itself has no dependencies.

```bash
cd businesses/jobassist
npm test                       # 14 engine tests, no install needed (3 Worker tests run after npm install)
node scripts/build_demo.mjs    # demo/index.html: the whole tool as one self-contained page
open app/index.html            # or open demo/index.html; works from file://
```

With the Pro AI rewrite (needs Claude credentials):

```bash
npm install
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
npm start        # http://localhost:8790
```

When the page is served by the server and `/api/health` reports `claude`, the "Pro (write with AI)" switch appears for any resume, not only the sample. Without credentials the server runs in free mode and the page behaves like the static demo. `JOBASSIST_MODEL` overrides the model (default `claude-opus-5-6`, which needs 30-day data retention on the API account). `JOBASSIST_FREE_ONLY=1` forces free mode.

Sample application (text, Markdown, Word, PDF):

```bash
node scripts/export_sample.mjs && python3 scripts/make_docs.py   # needs python-docx and reportlab
```

## Layout

| Path | What it does |
|---|---|
| `app/lib/engine.js` | Job-post parser (title, company, sections: required / main tasks / nice to have, years), resume parser (contact, summary, jobs with dates and bullets, skills, education), skills dictionary with exact synonyms, narrower evidence and related terms, gap analysis, score, tailored resume, cover letter, `unsupportedTerms()` check |
| `app/lib/prompts.js` | Claude system prompt, JSON schema for structured output, `buildRequest()`, `renderResume()` for the model's JSON |
| `app/lib/tracker.js` | Tracker store over `localStorage`, falls back to memory when storage is blocked |
| `app/lib/sample.js` | Fictional candidate, fictional job post, the hand-written Pro sample for that pair, sample tracker rows |
| `app/index.html`, `app/styles.css`, `app/app.js` | Landing page with pricing, the working tool, tracker |
| `worker/index.mjs`, `wrangler.toml` | Cloudflare Worker: `/api/health`, `/api/tailor` behind an access code and rate limit, static files from `app/` |
| `app/privacy.html` | Draft privacy page |
| `server/server.mjs` | Local Node server (same API without the access code): serves `app/`, `POST /api/tailor` (Claude rewrite, checked before it is returned), `GET /api/health`, per-IP limit |
| `scripts/build_demo.mjs` | Inlines CSS and scripts into `demo/index.html` |
| `scripts/export_sample.mjs`, `scripts/make_docs.py` | Write `sample-output/` |
| `tests/engine.test.mjs` | `node:test` suite |
| `sample-output/` | `match-report.md`, original resume and job post, free and Pro tailored resume and cover letter, `Rao_Senior-Frontend-Engineer.docx` and `.pdf` |

## How the score works

| Part | Points | Rule |
|---|---|---|
| Requirements | 90 | Weighted coverage. Weight: required 3, main task 2, mentioned 1, nice to have 1, plus up to 1 if the post repeats it. Credit: shown 1, named only 0.5, ask 0.25, missing 0. "X or Y" in one line counts once. Years asked vs years covered by job dates count as one required item. |
| Format | 10 | Email in contact line (2), Experience + Education + Skills headings (3), half the bullets have a number (3), 250-900 words (2) |

Labels: Strong 80+, Good 60+, Partial 40+, Weak below 40. The page says this is the tool's estimate, not an employer's screening score.

Narrower evidence proves a broader requirement but is never renamed: "Improved Largest Contentful Paint" shows Core Web Vitals in the report, and the bullet keeps its own words. GitHub Actions proves CI/CD. A shared component library makes "design system" an *ask*, not a claim.

## Limits of the free (rule-based) tier

- It only knows skills in its dictionary (about 100 terms across frontend, backend, cloud, testing, data, ways of working and a few domains). Requirements outside it are not scored. The Pro prompt reads any requirement.
- Resume parsing expects plain text with standard headings and one line per job header with dates. PDF and Word import are not built yet.
- The cover letter is a template filled with the resume's own bullets. It is correct but plain; the Pro sample shows the intended quality.

## What is needed to go live

1. **Hosting**: Cloudflare Worker config is ready (`HOSTING.md`). Not deployed: needs your Cloudflare account.
2. **Accounts and quotas**: sign-in, usage counter per plan (3 free, 40 Pro a month). The server has only a per-IP limit now.
3. **Payments**: Razorpay (or similar) subscriptions for ₹299/month and ₹2,999/year, GST invoices.
4. **Claude API account** on a separate API key with a spending limit. Rough cost per rewrite at `claude-opus-5-6` prices ($4 in / $20 out per million tokens, about 4K tokens in and 2.5K to 4.5K out including thinking) is about $0.07 to $0.11 (about ₹6 to ₹9). 40 a month is ₹240 to ₹360 against ₹299, so either lower the Pro quota, use `claude-sonnet-5-6` (half the price per token) or price Pro higher. This is an estimate; measure real token use on a few rewrites before deciding.
5. **Resume import**: PDF and DOCX text extraction (for example pdf.js and mammoth), with a preview the user confirms.
6. **Exports**: Word and PDF download of the tailored resume and letter (`scripts/make_docs.py` shows the layout).
7. **Privacy**: privacy policy and terms, delete-my-data, no resume text in logs, data kept in India if customers ask. Resumes hold personal data, so this is needed before taking real users (for example under India's DPDP Act).
8. **Server-side tracker** so the list follows the user across devices, and email reminders for next-step dates.

## Safety rules built in

- Never invents experience; missing items go to a "Do not claim" list.
- Exact synonyms only are renamed to the post's words.
- `unsupportedTerms()` runs on every draft, including the model's.
- The job post and resume go to the model inside tags with an instruction to treat them as material, not instructions.
- The tool never applies to jobs or contacts anyone.
