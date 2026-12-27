import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const E = require("../app/lib/engine.js");
const S = require("../app/lib/sample.js");
const P = require("../app/lib/prompts.js");
const { createTracker } = require("../app/lib/tracker.js");

const today = new Date(2026, 11, 26);
const a = E.analyse(S.resume, S.job, { today });
const byLabel = (l) => a.reqs.find((r) => r.label === l);

test("parses title, company and years from the job post", () => {
  assert.equal(a.job.title, "Senior Frontend Engineer");
  assert.equal(a.job.company, "Brightleaf Health");
  assert.equal(a.job.years.min, 5);
});

test("marks each requirement shown, named only, ask or missing", () => {
  assert.equal(byLabel("React").state, "shown");
  assert.equal(byLabel("TypeScript").state, "shown");
  assert.equal(byLabel("GraphQL").state, "listed");
  assert.equal(byLabel("design system").state, "ask");
  assert.equal(byLabel("Next.js").state, "missing");
  assert.equal(byLabel("Core Web Vitals").state, "shown", "Largest Contentful Paint proves it");
  assert.equal(byLabel("CI/CD").state, "shown", "GitHub Actions proves it");
  assert.equal(byLabel("Healthcare").kind, "nice");
});

test("'Playwright or Cypress' becomes one requirement", () => {
  assert.ok(byLabel("Playwright or Cypress"));
  assert.equal(a.reqs.filter((r) => r.label === "Playwright" || r.label === "Cypress").length, 0);
});

test("Next.js in the post does not count as JavaScript", () => {
  assert.equal(a.reqs.find((r) => r.term === "JavaScript"), undefined);
});

test("experience years come from job dates", () => {
  assert.equal(a.yearsCheck.state, "shown");
  assert.equal(a.yearsCheck.since, 2019);
});

test("score is stable for the sample", () => {
  assert.equal(a.score, 59);
});

test("tailored resume and letter add nothing the resume lacks", () => {
  const t = E.tailorResume(a);
  const c = E.coverLetter(a, { today, mentionGap: true });
  for (const text of [t.text, c.text]) {
    const u = E.unsupportedTerms(text, S.resume);
    assert.deepEqual(u, { terms: [], numbers: [] });
  }
  assert.ok(!/Next\.js/.test(t.text), "missing skill never appears in the resume");
  assert.match(c.text, /haven't used Next\.js/);
  assert.match(t.text, /^- Built a shared React component library/m);
});

test("the hand-written AI sample passes the same check", () => {
  assert.deepEqual(E.unsupportedTerms(S.aiResume + "\n" + S.aiLetter, S.resume), { terms: [], numbers: [] });
});

test("the checker catches an invented skill and number", () => {
  const u = E.unsupportedTerms("Led a Next.js migration that cut costs by 47%.", S.resume);
  assert.deepEqual(u.terms, ["Next.js"]);
  assert.deepEqual(u.numbers, ["47"]);
});

test("advert words replace exact synonyms only", () => {
  const job = "Data Analyst at Fernhill\nRequirements\n- Strong JavaScript and PostgreSQL";
  const res = "Sam Lee\nsam@example.com\nEXPERIENCE\nAnalyst — Co | 2020 – 2024\n- Wrote JS dashboards on Postgres\nEDUCATION\nBSc\nSKILLS\nJS, Postgres";
  const r = E.analyse(res, job, { today });
  const t = E.tailorResume(r).text;
  assert.match(t, /Wrote JavaScript dashboards on PostgreSQL/);
});

test("works on a differently formatted post", () => {
  const job = "Title: QA Automation Engineer\nCompany: Ridgeway Labs\n\nRequirements:\n* 3-5 years in test automation\n* Python and Selenium\n* API testing with Postman\nPreferred:\n* Docker";
  const res = "Kiran Shah\nkiran@example.com\n\nExperience\nQA Engineer at Ridgefield Soft, 2021 - Present\n- Automated 300 regression tests in Python with Selenium\n\nEducation\nBTech, 2021\n\nSkills\nPython, Selenium, Jira";
  const r = E.analyse(res, job, { today });
  assert.equal(r.job.title, "QA Automation Engineer");
  assert.equal(r.job.company, "Ridgeway Labs");
  assert.equal(r.reqs.find((x) => x.label === "Selenium").state, "shown");
  assert.equal(r.reqs.find((x) => x.label === "Docker").kind, "nice");
  assert.equal(r.reqs.find((x) => x.label === "API testing").state, "missing");
});

test("prompt request is well formed", () => {
  const req = P.buildRequest(S.resume, S.job, a);
  assert.equal(req.model, "claude-opus-5-6");
  assert.equal(req.output_config.format.type, "json_schema");
  assert.match(req.messages[0].content, /<resume>/);
  assert.deepEqual(P.inputProblems("short", "short").length, 2);
});

test("tracker adds, updates, removes and restores", () => {
  const mem = new Map();
  const storage = { getItem: (k) => mem.get(k) ?? null, setItem: (k, v) => mem.set(k, v) };
  const t = createTracker(storage, S.tracker);
  assert.equal(t.list().length, 3);
  const row = t.add({ company: "Acme", role: "Dev", status: "Applied", date: "2026-12-26", score: 72.4 });
  assert.equal(row.score, 72);
  t.update(row.id, { status: "Interview" });
  assert.equal(t.counts().Interview, 2);
  const gone = t.remove(row.id);
  t.restore(gone.row, gone.index);
  t.clearSamples();
  assert.deepEqual(t.list().map((r) => r.company), ["Acme"]);
  assert.equal(JSON.parse(mem.get("jobassist.tracker.v1")).length, 1);
  const broken = createTracker({ getItem: () => { throw new Error("blocked"); }, setItem: () => { throw new Error("blocked"); } }, []);
  assert.equal(broken.add({ company: "X", role: "Y" }).company, "X");
});

test("model JSON renders to a resume and is checked", () => {
  const out = { summary: "Frontend developer.", experience: [{ header: "Dev — Kestrel Commerce | 2022 – Present", bullets: ["Built a shared React component library used by 4 product teams.", "Shipped Next.js pages."] }], skills: ["React", "TypeScript"], cover_letter: "Hi", requirements: [], questions: [], do_not_claim: [] };
  const text = P.renderResume(a.resume, out);
  assert.match(text, /^ANANYA RAO/);
  assert.match(text, /EDUCATION\nB\.E\./);
  assert.deepEqual(E.unsupportedTerms(text, S.resume).terms, ["Next.js"]);
});
