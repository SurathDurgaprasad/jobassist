// JobAssist MVP server: serves the tool (app/) and adds the Pro AI rewrite.
//
//   npm install && npm start            -> http://localhost:8790
//
// Credentials: `ant auth login` or ANTHROPIC_API_KEY. Without credentials the
// server runs in free mode: the page works exactly as the static demo does.

import http from "node:http";
import { readFile, stat } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const E = require("../app/lib/engine.js");
const P = require("../app/lib/prompts.js");

const here = path.dirname(fileURLToPath(import.meta.url));
const APP_DIR = path.resolve(here, "../app");
const PORT = Number(process.env.PORT || 8790);
const MODEL = process.env.JOBASSIST_MODEL || "claude-opus-5-6";
const FREE_ONLY = process.env.JOBASSIST_FREE_ONLY === "1";

let client = null;
if (!FREE_ONLY) {
  try {
    const { default: Anthropic } = await import("@anthropic-ai/sdk");
    client = new Anthropic(); // resolves ANTHROPIC_API_KEY or an `ant auth login` profile
  } catch (err) {
    console.warn("Anthropic SDK not available, running in free mode:", err.message);
  }
}

// Per-IP limit so one visitor cannot run up the API bill. Replace with
// per-account quotas (40 a month on Pro) once accounts exist.
const hits = new Map();
function allowed(ip, perHour = 10) {
  const now = Date.now();
  const list = (hits.get(ip) || []).filter((t) => now - t < 3600_000);
  if (list.length >= perHour) return false;
  list.push(now);
  hits.set(ip, list);
  return true;
}

async function aiTailor(resumeText, jobText) {
  const analysis = E.analyse(resumeText, jobText);
  const req = P.buildRequest(resumeText, jobText, analysis, MODEL);
  const response = await client.beta.messages.create({
    ...req,
    // If a safety classifier declines, the API retries on a fallback model.
    betas: ["server-side-fallback-2026-07-01"],
    fallbacks: "default",
  });
  if (response.stop_reason === "refusal") throw Object.assign(new Error("The model declined this request."), { status: 422 });
  if (response.stop_reason === "schema_enforcement_failed") throw Object.assign(new Error("The reply did not match the expected format. Try again."), { status: 502 });
  if (response.stop_reason !== "end_turn") throw Object.assign(new Error(`Generation stopped early (${response.stop_reason}).`), { status: 502 });
  const text = response.content.filter((b) => b.type === "text").map((b) => b.text).join("");
  const out = JSON.parse(text);
  const resume = P.renderResume(analysis.resume, out);
  // Never show the user a claim their resume does not support.
  const check = E.unsupportedTerms(resume + "\n" + out.cover_letter, resumeText);
  return { source: "claude", model: response.model, usage: response.usage, resume, letter: out.cover_letter, requirements: out.requirements, questions: out.questions, doNotClaim: out.do_not_claim, check };
}

const TYPES = { ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".json": "application/json", ".svg": "image/svg+xml" };

function send(res, status, body, type = "application/json") {
  res.writeHead(status, { "content-type": type, "cache-control": "no-store", "x-content-type-options": "nosniff" });
  res.end(typeof body === "string" || Buffer.isBuffer(body) ? body : JSON.stringify(body));
}

async function readJson(req, limit = 60_000) {
  let size = 0;
  const chunks = [];
  for await (const c of req) {
    size += c.length;
    if (size > limit) throw Object.assign(new Error("Text is too large."), { status: 413 });
    chunks.push(c);
  }
  return JSON.parse(Buffer.concat(chunks).toString("utf8") || "{}");
}

const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, "http://localhost");
  try {
    if (url.pathname === "/api/health") return send(res, 200, { mode: client ? "claude" : "free", model: client ? MODEL : null });

    if (url.pathname === "/api/tailor" && req.method === "POST") {
      if (!client) return send(res, 503, { error: "Free mode: no Claude credentials on the server." });
      if (!allowed(req.socket.remoteAddress || "?")) return send(res, 429, { error: "Too many rewrites this hour. Try again later." });
      const body = await readJson(req);
      const problems = P.inputProblems(body.resume, body.job);
      if (problems.length) return send(res, 400, { error: problems.join(" ") });
      return send(res, 200, await aiTailor(String(body.resume), String(body.job)));
    }

    if (req.method !== "GET") return send(res, 405, { error: "Method not allowed" });
    const rel = decodeURIComponent(url.pathname === "/" ? "/index.html" : url.pathname);
    const file = path.resolve(APP_DIR, "." + rel);
    if (!file.startsWith(APP_DIR + path.sep)) return send(res, 403, { error: "Forbidden" });
    const info = await stat(file).catch(() => null);
    if (!info?.isFile()) return send(res, 404, { error: "Not found" });
    return send(res, 200, await readFile(file), TYPES[path.extname(file)] || "application/octet-stream");
  } catch (err) {
    console.error(err);
    return send(res, err.status || 500, { error: err.status ? err.message : "Something went wrong while writing. Try again." });
  }
});

server.listen(PORT, () => console.log(`JobAssist on http://localhost:${PORT} (${client ? "Claude: " + MODEL : "free mode"})`));
