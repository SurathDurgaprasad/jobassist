// Writes the sample application to sample-output/ (text and Markdown).
//   node scripts/export_sample.mjs && python3 scripts/make_docs.py
import { writeFile, mkdir } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const E = require("../app/lib/engine.js");
const S = require("../app/lib/sample.js");
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const out = path.join(root, "sample-output");
await mkdir(out, { recursive: true });

const today = new Date(2026, 11, 26);
const a = E.analyse(S.resume, S.job, { today });
const STATE = { shown: "Shown", listed: "Named only", ask: "Ask", missing: "Missing" };
const cell = (s) => String(s).replace(/\|/g, "\\|");
const y = a.yearsCheck;
const md = [
  "# Sample match report",
  "",
  "Fictional candidate (Ananya Rao) and fictional job post (Senior Frontend Engineer at Brightleaf Health).",
  "",
  `**Match score: ${a.score}/100, ${a.label}.** ${a.counts.shown} shown, ${a.counts.listed} named only, ${a.counts.ask} to check, ${a.counts.missing} missing. Keyword match estimate, not an employer's real screening score.`,
  "",
  "## Gap table",
  "",
  "| Requirement | Type | State | Evidence in the resume | Action |",
  "|---|---|---|---|---|",
  y ? `| ${y.asked}+ years | must | ${STATE[y.state]} | Job dates cover about ${y.found} years, since ${y.since} | Keep |` : "",
  ...a.reqs.map((r) => `| ${cell(r.label)} | ${r.kind} | ${STATE[r.state]} | ${cell(r.where)} | ${cell(r.action)} |`),
  "",
  "## Questions for the candidate",
  "",
  ...a.questions.map((q, i) => `${i + 1}. ${q}`),
  "",
  "## Do not claim",
  "",
  a.doNotClaim.join(", "),
  "",
  "## Resume format checks",
  "",
  ...a.checks.map((c) => `- ${c.ok ? "OK" : "Fix"}: ${c.label}`),
  "",
].filter((l) => l !== null).join("\n");

const rule = E.tailorResume(a);
const letter = E.coverLetter(a, { today, mentionGap: true });
const files = {
  "match-report.md": md,
  "original-resume.txt": S.resume,
  "job-post.txt": S.job,
  "tailored-resume-pro.txt": S.aiResume,
  "cover-letter-pro.txt": S.aiLetter,
  "tailored-resume-free.txt": rule.text,
  "cover-letter-free.txt": letter.text,
};
for (const [name, text] of Object.entries(files)) await writeFile(path.join(out, name), text);
const check = E.unsupportedTerms(S.aiResume + S.aiLetter + rule.text + letter.text, S.resume);
console.log("wrote", Object.keys(files).length, "files; unsupported:", JSON.stringify(check));
