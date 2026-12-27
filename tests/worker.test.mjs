// Worker tests. Need `npm install` (the Worker imports @anthropic-ai/sdk);
// they are skipped without it.
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const S = require("../app/lib/sample.js");
let W = null;
try { W = await import("../worker/index.mjs"); } catch { /* SDK not installed */ }
const opts = { skip: W ? false : "run npm install first" };

const assets = { fetch: async (req) => new Response("static:" + new URL(req.url).pathname) };
const call = (env, path, init) => W.default.fetch(new Request("https://jobassist.example" + path, init), { ASSETS: assets, ...env });
const post = (env, body, code) => call(env, "/api/tailor", { method: "POST", headers: { "content-type": "application/json", ...(code ? { "x-access-code": code } : {}) }, body: JSON.stringify(body) });

test("free mode: health, static files, AI off", opts, async () => {
  assert.deepEqual(await (await call({}, "/api/health")).json(), { mode: "free", gated: false });
  assert.equal(await (await call({}, "/index.html")).text(), "static:/index.html");
  assert.equal((await post({}, { resume: S.resume, job: S.job })).status, 503);
  assert.equal((await call({}, "/api/nope")).status, 404);
});

test("AI needs the access code", opts, async () => {
  const env = { ANTHROPIC_API_KEY: "test", PRO_ACCESS_CODE: "open-sesame" };
  assert.deepEqual(await (await call(env, "/api/health")).json(), { mode: "claude", gated: true });
  assert.equal((await post(env, { resume: S.resume, job: S.job })).status, 401);
  assert.equal((await post(env, { resume: S.resume, job: S.job }, "wrong-code!")).status, 401);
  assert.equal((await post({ ANTHROPIC_API_KEY: "test" }, { resume: S.resume, job: S.job }, "x")).status, 503);
  assert.equal((await post(env, { resume: "short", job: "short" }, "open-sesame")).status, 400);
  const limited = { ...env, AI_LIMIT: { limit: async () => ({ success: false }) } };
  assert.equal((await post(limited, { resume: S.resume, job: S.job }, "open-sesame")).status, 429);
});

test("model output is rendered and checked", opts, async () => {
  const out = { requirements: [], summary: "Frontend developer.", experience: [{ header: "Frontend Developer — Kestrel Commerce, Bengaluru | Mar 2022 – Present", bullets: ["Built a shared React component library used by 4 product teams.", "Built Next.js pages for 9 brands."] }], skills: ["React"], cover_letter: S.aiLetter, questions: [], do_not_claim: ["Next.js"] };
  const fake = { beta: { messages: { create: async (req) => { assert.equal(req.model, "claude-opus-5-6"); assert.equal(req.fallbacks, "default"); return { stop_reason: "end_turn", model: req.model, content: [{ type: "text", text: JSON.stringify(out) }] }; } } } };
  const res = await W.aiTailor({}, S.resume, S.job, fake);
  const body = await res.json();
  assert.equal(res.status, 200);
  assert.match(body.resume, /^ANANYA RAO/);
  assert.deepEqual(body.check.terms, ["Next.js"]);
  assert.deepEqual(body.check.numbers, ["9"]);
  const refused = { beta: { messages: { create: async () => ({ stop_reason: "refusal", content: [] }) } } };
  assert.equal((await W.aiTailor({}, S.resume, S.job, refused)).status, 422);
});
