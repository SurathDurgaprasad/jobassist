// JobAssist on Cloudflare Workers. Static files in app/ are served by the
// assets binding; this Worker answers /api/* only (see wrangler.toml).
//
// Secrets, set in the Cloudflare dashboard (Worker > Settings > Variables and
// secrets), never in this repo:
//   ANTHROPIC_API_KEY   turns on the Pro AI rewrite. Without it the site runs free mode.
//   PRO_ACCESS_CODE     required with the key until accounts and payments exist,
//                       so strangers cannot spend the API budget.

import Anthropic from "@anthropic-ai/sdk";
import E from "../app/lib/engine.js";
import P from "../app/lib/prompts.js";

const json = (status, body) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json", "cache-control": "no-store", "x-content-type-options": "nosniff" } });

// Constant-time compare for the access code
function sameCode(a, b) {
  const x = new TextEncoder().encode(String(a || ""));
  const y = new TextEncoder().encode(String(b || ""));
  if (x.length !== y.length || x.length === 0) return false;
  let d = 0;
  for (let i = 0; i < x.length; i++) d |= x[i] ^ y[i];
  return d === 0;
}

export async function aiTailor(env, resumeText, jobText, client) {
  const analysis = E.analyse(resumeText, jobText);
  const req = P.buildRequest(resumeText, jobText, analysis, env.JOBASSIST_MODEL || "claude-opus-5-6");
  const response = await client.beta.messages.create({
    ...req,
    // If a safety classifier declines, the API retries on a fallback model.
    betas: ["server-side-fallback-2026-07-01"],
    fallbacks: "default",
  });
  if (response.stop_reason === "refusal") return json(422, { error: "The model declined this request." });
  if (response.stop_reason === "schema_enforcement_failed") return json(502, { error: "The reply did not match the expected format. Try again." });
  if (response.stop_reason !== "end_turn") return json(502, { error: `Generation stopped early (${response.stop_reason}).` });
  const out = JSON.parse(response.content.filter((b) => b.type === "text").map((b) => b.text).join(""));
  const resume = P.renderResume(analysis.resume, out);
  const check = E.unsupportedTerms(resume + "\n" + out.cover_letter, resumeText);
  return json(200, { source: "claude", model: response.model, resume, letter: out.cover_letter, requirements: out.requirements, questions: out.questions, doNotClaim: out.do_not_claim, check });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const ai = !!env.ANTHROPIC_API_KEY;
    const gated = ai && !!env.PRO_ACCESS_CODE;

    if (url.pathname === "/api/health") return json(200, { mode: ai ? "claude" : "free", gated });

    if (url.pathname === "/api/tailor") {
      if (request.method !== "POST") return json(405, { error: "Method not allowed" });
      if (!ai) return json(503, { error: "Free mode: the AI rewrite is not switched on yet." });
      if (!env.PRO_ACCESS_CODE) return json(503, { error: "The AI rewrite needs an access code to be set first." });
      if (!sameCode(request.headers.get("x-access-code"), env.PRO_ACCESS_CODE)) return json(401, { error: "That access code is not right." });
      const ip = request.headers.get("cf-connecting-ip") || "?";
      if (env.AI_LIMIT) {
        const { success } = await env.AI_LIMIT.limit({ key: ip });
        if (!success) return json(429, { error: "Too many rewrites in a minute. Try again shortly." });
      }
      const len = Number(request.headers.get("content-length") || 0);
      if (len > 60_000) return json(413, { error: "Text is too large." });
      let body;
      try { body = await request.json(); } catch { return json(400, { error: "Send JSON with resume and job." }); }
      const problems = P.inputProblems(body.resume, body.job);
      if (problems.length) return json(400, { error: problems.join(" ") });
      try {
        const client = new Anthropic({ apiKey: env.ANTHROPIC_API_KEY });
        return await aiTailor(env, String(body.resume), String(body.job), client);
      } catch (err) {
        console.error(err);
        return json(500, { error: "Something went wrong while writing. Try again." });
      }
    }

    if (url.pathname.startsWith("/api/")) return json(404, { error: "Not found" });
    return env.ASSETS.fetch(request);
  },
};
