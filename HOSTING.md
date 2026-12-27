# JobAssist hosting plan (Dec 27, 2026)

Same stack as PelliVerse, so one Cloudflare and one GitHub account serve both.

## Phase 1: public free tier (no AI cost, no payments)

| Part | Service | Cost |
|---|---|---|
| Site, tool, tracker | Cloudflare Workers static assets (`app/`) | ₹0 |
| `/api/*` | Same Worker (`worker/index.mjs`) | ₹0 on the free plan (100,000 requests a day) |
| Address | `jobassist.<your-subdomain>.workers.dev` | ₹0 |
| Source | Private GitHub repository | ₹0 |

The free check runs in the visitor's browser, so Phase 1 costs nothing to run. The Pro switch stays hidden until an API key is added.

Checked on Dec 27: `wrangler deploy --dry-run` builds the Worker (248 KB gzipped, under the free plan's 3 MB limit) with the rate-limit and assets bindings. The `/api/tailor` handler used about 3 ms of CPU per request in a local test; the free plan allows 10 ms. If Cloudflare reports CPU-limit errors, the Workers Paid plan is $5 a month (about ₹450).

## Phase 2: Pro AI rewrite for invited testers

| Part | Service | Cost |
|---|---|---|
| AI rewrite | Anthropic Claude API key, with a monthly spend limit you set in the Console | About ₹6 to ₹9 per rewrite (estimate) |
| Gate | `PRO_ACCESS_CODE` secret: only people you give the code to can use the AI | ₹0 |
| Abuse limit | Cloudflare rate limit: 5 rewrites a minute per visitor | ₹0 |

## Phase 3: paid launch (not built yet)

Accounts and plan quotas (Supabase, as for PelliVerse), Razorpay subscriptions for ₹299/month and ₹2,999/year, a custom domain, a reviewed privacy page and terms, and a contact address. See README, "What is needed to go live".

## Accounts, in order (each opened by you)

1. **Cloudflare** (free). Needed for Phase 1. If you open it for PelliVerse, the same account works.
2. **GitHub**: your connected account can hold a new private repository `jobassist`. I can create it and push the code on your yes.
3. **Anthropic Console** (Phase 2 only): create an API key, set a monthly spend limit.

Secrets (`ANTHROPIC_API_KEY`, `PRO_ACCESS_CODE`) go in the Cloudflare dashboard only: Worker > Settings > Variables and secrets. Never in chat or in the repository.

## Deploy steps

1. Push the code to the private GitHub repository (I do this on your yes).
2. In Cloudflare: Workers & Pages > Create > Import a repository > pick `jobassist`. Build command: `npm install`; deploy command: `npx wrangler deploy`. Cloudflare redeploys on every push to `main`.
3. Open the `workers.dev` address on a phone and check: sample loads, score shows 59, tracker saves, privacy page opens.
4. Phase 2: add the two secrets, redeploy, test the Pro switch with your own resume and a real post.
