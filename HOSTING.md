# Hosting jobassist for free

jobassist is free and open source. Hosting it costs nothing: no paid plan, no card, and no
API bill for you, because visitors bring their own Claude key.

| Part | Where | Cost |
|---|---|---|
| Web app and API (`python -m jobassist serve-cloud`, `Dockerfile`, `render.yaml`) | Render, free web service (Docker) | Free; no card needed |
| Optional static copy of the page (`jobassist/web/`) | GitHub Pages, from `.github/workflows/pages.yml` | Free for public repositories |
| Claude polish | Each visitor's own Anthropic API key | Billed to the visitor's own Anthropic account |
| Tests | GitHub Actions, `.github/workflows/test.yml` | Free for public repositories |

The Render service alone is a complete demo: it serves the page and the API from one address.
GitHub Pages is optional and only adds a `github.io` address for the same page, which then calls
the Render service.

## What the hosted app does and doesn't keep

- Resume and job text are processed in memory and returned. They are not written to disk or to the
  log (request logging is off unless `JOBASSIST_ACCESS_LOG` is set, and even then it logs only the
  request line, never headers or bodies).
- The tracker is off in hosted mode (`/api/tracker` answers 403). It works in the local app
  (`python -m jobassist serve`), where it is the same SQLite file as `jobassist track`.
- **Bring your own key.** The page keeps the visitor's key in their browser and sends it only on a
  Polish with Claude request, in the `X-Anthropic-Key` header. The server builds an Anthropic client
  from it for that one request and never stores, logs or returns it. Without a key the drafts are the
  rule-based ones (template mode). Each visitor gets at most 5 polished drafts a minute per instance,
  and every polished draft still goes through the fact guard.
- **The host's own key is never used by default.** `serve-cloud` ignores `ANTHROPIC_API_KEY` unless
  `USE_SERVER_KEY=1` is also set. Leave it off for a public demo.
- CORS allows `https://surathdurgaprasad.github.io` and `localhost` / `127.0.0.1` on any port, with
  the `X-Anthropic-Key` header. Add other origins with `JOBASSIST_CORS_ORIGINS` (comma separated).

## 1. Render (backend and page, free)

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/SurathDurgaprasad/jobassist)

1. Sign up at render.com with your GitHub account. No card is needed.
2. Press the **Deploy to Render** button above, or in the Render dashboard choose **New > Blueprint**.
3. Pick this repository (`SurathDurgaprasad/jobassist`). Render reads `render.yaml`: one free web
   service named `jobassist`, built from the `Dockerfile`, health check `/healthz`, redeployed on
   every push to `main`, with `USE_SERVER_KEY=0` so the host's key is never used.
4. Press **Apply**. The first build takes a few minutes.
5. Open `https://jobassist.onrender.com` (Render shows the exact address on the service page), load
   the sample and check the score, the drafts with a green fact-guard note, the .docx download and
   the privacy page.

What the free plan means, in plain words:

- **It sleeps.** After 15 minutes without visits the service stops, and the next visit wakes it,
  which takes about a minute. The page shows the engine as not connected until it is awake.
- **750 free hours a month** per Render workspace, shared by all your free services. A sleeping
  service uses none, so one demo stays well inside it.
- **No disk that lasts.** Files written inside the service are lost on every restart, redeploy or
  sleep. That is fine here: the hosted mode keeps no data and has no tracker.
- **Small machine:** 512 MB of memory and 0.1 CPU. Enough for the engine; the first request after a
  wake is slower.
- **When the hours run out** and no payment method is on the account, Render suspends free services
  until the next month instead of charging you. **Don't add a payment method if you want it to stay
  free.**

To try the container on your computer first (needs Docker):

```bash
docker build -t jobassist . && docker run --rm -p 7860:7860 jobassist
# open http://127.0.0.1:7860/
```

## 2. GitHub Pages (optional static copy of the page)

GitHub Pages serves only static files, so the page needs the Render service for the checks.

1. Make the repository public (Pages on the free plan needs a public repository; the deploy job
   skips itself while the repository is private).
2. Settings > Pages > Source: **GitHub Actions**.
3. Add the repository variable `JOBASSIST_API_BASE` (Settings > Secrets and variables > Actions >
   Variables) with your Render address, for example `https://jobassist.onrender.com`, with no
   trailing slash. The workflow writes it into `config.js`.
4. Push to `main` or re-run the **pages** workflow (Actions tab > pages > Run workflow). The page appears at
   `https://surathdurgaprasad.github.io/jobassist/`.

Without `JOBASSIST_API_BASE`, the Pages copy shows a note that the engine is not connected and how to
connect it. All asset paths are relative, so the page works under `/jobassist/`.

## Settings for serve-cloud

| Variable | Default | Meaning |
|---|---|---|
| `PORT` | `7860` | Port to listen on (Render sets it, usually 10000) |
| `USE_SERVER_KEY` | off | `1` lets `ANTHROPIC_API_KEY` pay for visitors without a key. Not for public demos |
| `ANTHROPIC_API_KEY` | none | Only used with `USE_SERVER_KEY=1` (and by the CLI and the local app) |
| `JOBASSIST_MODEL` | `claude-opus-5-5` | Model for the Claude polish |
| `JOBASSIST_CORS_ORIGINS` | none | Extra origins allowed to call the API |
| `JOBASSIST_ACCESS_LOG` | off | Print request lines (never headers or bodies) |
| `JOBASSIST_SAMPLES` | `samples/` | Folder with the sample resume and job post |

Set secrets in the Render service's Environment settings, never in the repository or in `render.yaml`.
