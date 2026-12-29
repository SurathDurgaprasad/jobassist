# Hosting jobassist for free

jobassist is free and open source. Hosting it costs nothing: no paid plan, no card, and no
API bill for you, because visitors bring their own Claude key.

| Part | Where | Cost |
|---|---|---|
| Web app and API (`python -m jobassist serve-cloud`, `Dockerfile`) | Hugging Face Spaces, Docker SDK, free "CPU basic" hardware | Free; no card needed |
| Optional static copy of the page (`jobassist/web/`) | GitHub Pages, from `.github/workflows/pages.yml` | Free for public repositories |
| Claude polish | Each visitor's own Anthropic API key | Billed to the visitor's own Anthropic account |
| Tests | GitHub Actions, `.github/workflows/test.yml` | Free for public repositories |

The Space alone is a complete demo: it serves the page and the API from one address. GitHub Pages
is optional and only adds a `github.io` address for the same page, which then calls the Space.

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

## 1. Hugging Face Space (backend and page)

1. Create a free account at huggingface.co and a new Space: SDK **Docker**, hardware **CPU basic**
   (free). The name you choose becomes `your-user/your-space`.
2. Create a write token at huggingface.co/settings/tokens.
3. In this GitHub repository, add the secret `HF_TOKEN` (the token) and the variable `HF_SPACE`
   (`your-user/your-space`) under Settings > Secrets and variables > Actions.
4. Run the **deploy-hf-space** workflow (Actions tab > deploy-hf-space > Run workflow). It pushes the
   repository to the Space, using `hf-space/README.md` as the Space's README (its front matter tells
   Spaces to build the `Dockerfile` and use port 7860). If the secret or the variable is missing, it
   stops with a note and pushes nothing.
5. Open `https://your-user-your-space.hf.space`, load the sample and check the score, the drafts with
   a green fact-guard note, the .docx download and the privacy page.

Free Spaces sleep after a while without visits and wake on the next visit, which takes a little time.

Instead of the workflow you can push by hand: clone the Space repository, copy this repository into
it, copy `hf-space/README.md` over `README.md`, leave out `examples/`, and push.

To try the container on your computer first (needs Docker):

```bash
docker build -t jobassist . && docker run --rm -p 7860:7860 jobassist
# open http://127.0.0.1:7860/
```

## 2. GitHub Pages (optional static copy of the page)

GitHub Pages serves only static files, so the page needs the Space for the checks.

1. Make the repository public (Pages on the free plan needs a public repository; the deploy job
   skips itself while the repository is private).
2. Settings > Pages > Source: **GitHub Actions**.
3. Add the repository variable `JOBASSIST_API_BASE` with your Space address, for example
   `https://your-user-your-space.hf.space`. The workflow writes it into `config.js`.
4. Push to `main` or run the **pages** workflow. The page appears at
   `https://surathdurgaprasad.github.io/jobassist/`.

Without `JOBASSIST_API_BASE`, the Pages copy shows a note that the engine is not connected and how to
connect it. All asset paths are relative, so the page works under `/jobassist/`.

## Settings for serve-cloud

| Variable | Default | Meaning |
|---|---|---|
| `PORT` | `7860` | Port to listen on |
| `USE_SERVER_KEY` | off | `1` lets `ANTHROPIC_API_KEY` pay for visitors without a key. Not for public demos |
| `ANTHROPIC_API_KEY` | none | Only used with `USE_SERVER_KEY=1` (and by the CLI and the local app) |
| `JOBASSIST_MODEL` | `claude-opus-5-5` | Model for the Claude polish |
| `JOBASSIST_CORS_ORIGINS` | none | Extra origins allowed to call the API |
| `JOBASSIST_ACCESS_LOG` | off | Print request lines (never headers or bodies) |
| `JOBASSIST_SAMPLES` | `samples/` | Folder with the sample resume and job post |

Set secrets as Space secrets in the Space's settings, never in the repository.
