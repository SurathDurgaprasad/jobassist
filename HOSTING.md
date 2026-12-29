# jobassist hosting plan

Status: prepared, not deployed. No account has been opened. Each account is opened by you, and each
deploy step waits for your yes.

## What runs where

The product is one Python engine (`jobassist/`). The web page in `jobassist/web/` is served by the same
process and calls its `/api/*` endpoints, so the score, gap table, tailored resume, cover letter and
fact guard are exactly those of the CLI.

| Part | Service | Cost at launch |
|---|---|---|
| Web app and API (`python -m jobassist serve-cloud`, `Dockerfile`) | Google Cloud Run, Mumbai (asia-south1), scales to zero | ₹0 inside the free tier (first 180,000 vCPU-seconds, 360,000 GiB-seconds and 2 million requests a month, as listed on cloud.google.com in Dec 2026; check the current page) |
| Optional Claude polish | Anthropic API key with a monthly spend limit set in the Console | Estimate: a few rupees per polished application. Measure real token use on a few runs before setting the Pro price |
| Secrets | Secret Manager (`anthropic-api-key`, `jobassist-pro-code`) | ₹0 at this size |
| Source and CI | Private GitHub repository; `.github/workflows/test.yml` runs the tests on every push | ₹0 |

Cloud Run needs a billing account with a card even inside the free tier. Set a budget alert (for
example ₹500 a month) when you create it.

Why not the Cloudflare Worker from the first (main) build: that Worker ran the JavaScript copy of the
engine. Keeping it would mean two engines to maintain. The Python engine needs a Python runtime, so it
runs in a container. Cloudflare can still sit in front for a custom domain (DNS and proxy only).

## What the hosted site does and doesn't keep

- Resume and job text are processed in memory and returned. They are not written to disk or to the
  log (request logging is off unless `JOBASSIST_ACCESS_LOG` is set, and even then it logs only the
  request line).
- The tracker is **off** on the hosted site (`/api/tracker` answers 403) until accounts exist. It works
  in the local app (`python -m jobassist serve`), where it is the same SQLite file as `jobassist track`.
- The Claude polish is off unless `ANTHROPIC_API_KEY` **and** `JOBASSIST_PRO_ACCESS_CODE` are set. People
  type the access code on the page. Each visitor gets at most 5 polished drafts a minute per instance.
  Every polished draft still goes through the fact guard; a draft with an unsupported claim is refused
  (HTTP 422) and nothing is shown.

## Accounts, in order (each opened by you)

1. **Google Cloud**: a project (for example `jobassist-prod`), a billing account and a budget alert.
   Install the gcloud CLI, or use Cloud Shell in the browser, and run `gcloud auth login`.
2. **GitHub**: done. The private repository `jobassist` exists.
3. **Anthropic Console** (only for the Pro polish): an API key with a monthly spend limit.

Secrets are typed into Secret Manager by you (the script reads them with hidden input). Never put them
in chat, in the repository or in `.env` files that are committed.

## Deploy steps

From the repository root:

```bash
PROJECT_ID=jobassist-prod ./deploy/cloudrun.sh               # free tier only
PROJECT_ID=jobassist-prod WITH_AI=1 ./deploy/cloudrun.sh     # also the Claude polish behind an access code
```

The script pauses before each step: it enables the APIs, (with `WITH_AI=1`) stores the two secrets,
builds the container from source with Cloud Build and deploys it (512 MiB, scales to zero, at most 2
instances), then prints the address and calls `/api/health`.

Then open the address on a phone and check: the sample loads, the score shows, the tailored resume and
cover letter appear with a green fact-guard note, the .docx downloads, and the privacy page opens.

Before the first deploy, build and run the container once on a computer with Docker:

```bash
docker build -t jobassist . && docker run --rm -p 8080:8080 jobassist
# open http://127.0.0.1:8080/
```

## Not built yet (Phase 3, paid launch)

Accounts and plan quotas (3 free a month, 40 Pro), a server-side tracker per account with follow-up
emails, Razorpay subscriptions for ₹299 a month and ₹2,999 a year with GST invoices, a custom domain,
and a reviewed privacy page, terms and contact address (`jobassist/web/privacy.html` is a draft).
