/*
 * JobAssist engine: job-post parsing, resume parsing, keyword gap analysis,
 * match score, tailored resume and cover letter drafts.
 *
 * Rule that everything here follows: never add a skill, tool, employer,
 * degree, number or date that the resume does not state. Gaps are reported,
 * not filled.
 *
 * Plain script (no build step). In the browser it sets window.JobAssist;
 * in Node it is a CommonJS module (load with createRequire).
 */
(function (root) {
  "use strict";

  // ---------------------------------------------------------------------
  // Skills dictionary.
  //   t     canonical term
  //   aka   exact synonyms: evidence, and safe to rename to the advert's word
  //   cov   narrower things that prove the term: evidence only, never renamed
  //   rel   related terms: if only these are found, the state is "ask" (the
  //         candidate may have done it under another name)
  // ---------------------------------------------------------------------
  const D = (t, aka = [], cov = [], rel = []) => ({ t, aka: [t, ...aka], cov, rel });
  const DICTIONARY = [
    // Languages and frontend
    D("JavaScript", ["js", "es6", "ecmascript"]),
    D("TypeScript", ["ts"]),
    D("React", ["react.js", "reactjs"]),
    D("Next.js", ["nextjs", "next js"]),
    D("Vue", ["vue.js", "vuejs"]),
    D("Angular", ["angularjs"]),
    D("Svelte"),
    D("Redux", ["redux toolkit"]),
    D("HTML", ["html5"]),
    D("CSS", ["css3"]),
    D("Sass", ["scss"]),
    D("Tailwind CSS", ["tailwind"]),
    D("jQuery"),
    D("Webpack"),
    D("Vite"),
    D("Storybook"),
    D("server-side rendering", ["ssr", "server side rendering"]),
    D("design system", [], [], ["component library"]),
    D("component library", ["ui library"], ["shared components"]),
    D("responsive design", ["responsive"]),
    D("accessibility", ["a11y"], ["wcag", "aria", "screen reader"]),
    D("web performance", ["performance optimisation", "performance optimization", "page speed"], ["core web vitals", "largest contentful paint", "lcp", "code splitting", "lazy loading"]),
    D("Core Web Vitals", ["web vitals"], ["largest contentful paint", "lcp", "cumulative layout shift", "interaction to next paint"]),
    // Backend and data
    D("Node.js", ["node", "nodejs"]),
    D("Python"), D("Java"), D("Golang", ["go lang"]), D("C#", [".net", "dotnet"]), D("C++"), D("Ruby"), D("PHP"), D("Kotlin"), D("SwiftUI"),
    D("SQL"), D("PostgreSQL", ["postgres"]), D("MySQL"), D("MongoDB"), D("Redis"),
    D("GraphQL", ["apollo"]),
    D("REST APIs", ["rest api", "restful", "restful apis"]),
    D("microservices"),
    D("Django"), D("Flask"), D("Spring Boot", ["spring"]), D("Express", ["express.js"]),
    // Cloud and delivery
    D("AWS", ["amazon web services"], ["ec2", "s3", "lambda"]),
    D("Azure"), D("GCP", ["google cloud"]),
    D("Docker"), D("Kubernetes", ["k8s"]), D("Terraform"),
    D("CI/CD", ["ci cd", "continuous integration", "continuous delivery", "ci pipeline", "ci/cd pipeline", "ci/cd pipelines"], ["github actions", "jenkins", "gitlab ci", "circleci", "azure devops"]),
    D("GitHub Actions"), D("Jenkins"), D("Git", ["github", "gitlab"]),
    D("Linux"),
    // Testing and QA
    D("unit testing", ["unit tests"], ["jest", "junit", "pytest", "vitest", "mocha"]),
    D("Jest"), D("React Testing Library"), D("Playwright"), D("Cypress"), D("Selenium"),
    D("test automation", ["automated testing", "automation testing"], ["playwright", "cypress", "selenium"]),
    D("end-to-end testing", ["e2e", "e2e testing", "end to end testing"], ["playwright", "cypress", "selenium"]),
    D("API testing", ["postman"]),
    D("performance testing", ["load testing", "jmeter", "k6"]),
    // Data and AI
    D("machine learning", ["ml"]), D("data analysis", ["data analytics"]), D("Excel", ["microsoft excel"]),
    D("Power BI"), D("Tableau"), D("pandas"), D("LLM", ["llms", "large language models"]),
    D("prompt engineering"),
    // Ways of working
    D("Agile", ["scrum", "kanban"]), D("Jira"), D("Figma"),
    D("code review", ["code reviews", "reviewing code"]),
    D("mentoring", ["mentor", "mentored", "coaching", "coached"]),
    D("stakeholder management", ["stakeholders"]),
    D("project management"), D("product management"),
    D("leadership", ["led a team", "team lead"]),
    D("communication", ["communication skills"]),
    D("customer support", ["support tickets"]),
    // Domains
    D("healthcare", ["health tech", "healthtech", "telehealth", "clinical"]),
    D("fintech", ["payments", "banking"]),
    D("e-commerce", ["ecommerce", "checkout"]),
    // Marketing, sales, ops
    D("SEO"), D("content marketing"), D("social media"), D("Google Analytics", ["ga4"]),
    D("Salesforce"), D("HubSpot"), D("CRM"), D("B2B sales", ["b2b"]),
    D("financial modelling", ["financial modeling"]), D("Tally"), D("GST"),
    D("recruitment", ["recruiting", "talent acquisition"]),
  ];

  // ---------------------------------------------------------------------
  // Text helpers
  // ---------------------------------------------------------------------
  const norm = (s) => " " + String(s || "").toLowerCase().replace(/[\u2018\u2019]/g, "'").replace(/[^a-z0-9+#./' -]+/g, " ").replace(/\s+/g, " ") + " ";
  const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const reCache = new Map();
  function phraseRe(p) {
    if (!reCache.has(p)) reCache.set(p, new RegExp("(^|[^a-z0-9+#.])" + esc(p.toLowerCase()) + "(?=$|[^a-z0-9+#])", "i"));
    return reCache.get(p);
  }
  const has = (normText, p) => phraseRe(p).test(normText);
  function findSurface(raw, p) {
    const m = phraseRe(p).exec(String(raw));
    return m ? m[0].slice(m[1].length) : null;
  }
  const BULLET = /^\s*(?:[-*\u2022\u2023\u25E6\u2013\u2014\u00B7>]|\d+[.)])\s+/;
  const isBullet = (l) => BULLET.test(l);
  const stripBullet = (l) => l.replace(BULLET, "").trim();
  const DATE_RANGE = /((?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+)?((?:19|20)\d{2})\s*(?:-|\u2013|\u2014|to)\s*((?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+)?((?:19|20)\d{2}|present|current|now|today)/i;
  const MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];
  const monthIdx = (m) => (m ? Math.max(0, MONTHS.indexOf(m.trim().slice(0, 3).toLowerCase())) : 0);
  const hasNumber = (s) => /\d/.test(s);
  const lines = (t) => String(t || "").replace(/\r/g, "").split("\n");
  const cap = (s) => (s ? s[0].toUpperCase() + s.slice(1) : s);
  const listJoin = (a) => (a.length <= 1 ? a.join("") : a.slice(0, -1).join(", ") + " and " + a[a.length - 1]);

  // ---------------------------------------------------------------------
  // Job post parser
  // ---------------------------------------------------------------------
  const JOB_HEADS = [
    ["must", /^(requirements?|what you('|\u2019)?ll need|what we('|\u2019)?re looking for|must[- ]haves?|qualifications|required skills|you have|about you|who you are|skills required)\b/i],
    ["nice", /^(nice[- ]to[- ]haves?|bonus( points)?|preferred( qualifications)?|good to have|desirable|pluses|extra credit)\b/i],
    ["duty", /^(what you('|\u2019)?ll do|responsibilities|the role|your role|key responsibilities|day to day|you will)\b/i],
    ["about", /^(about\b.*|who we are|benefits|perks|what we offer|why join)\b/i],
  ];

  function parseJob(text) {
    const L = lines(text).map((l) => l.trim());
    const nonEmpty = L.filter(Boolean);
    let title = "", company = "", location = "";
    for (const l of nonEmpty.slice(0, 8)) {
      let m;
      if ((m = /^(job title|title|role|position)\s*:\s*(.+)$/i.exec(l))) title = m[2];
      else if ((m = /^company\s*:\s*(.+)$/i.exec(l))) company = m[1];
      else if ((m = /^location\s*:\s*(.+)$/i.exec(l))) location = m[1];
    }
    const first = nonEmpty[0] || "";
    if (!title) {
      const m = /^(.+?)\s+(?:at|@|-|\u2013|\u2014|\|)\s+(.+)$/.exec(first);
      if (m) { title = m[1]; if (!company) company = m[2]; } else title = first;
    }
    title = title.replace(/\s*\(.*?\)\s*$/, "").trim();

    let section = "intro";
    const parsed = [];
    for (const raw of L) {
      if (!raw) continue;
      const head = raw.replace(/[:\-\u2013]\s*$/, "").trim();
      const hit = !isBullet(raw) && head.length < 48 ? JOB_HEADS.find(([, re]) => re.test(head)) : null;
      if (hit) { section = hit[0]; continue; }
      let kind = section;
      if (/\b(nice to have|is a plus|a plus|bonus|preferred|good to have|desirable)\b/i.test(raw)) kind = "nice";
      parsed.push({ text: stripBullet(raw), kind, bullet: isBullet(raw) });
    }

    const WEIGHT = { must: 3, duty: 2, intro: 1, nice: 1, about: 0.5 };
    const terms = new Map();
    for (const p of parsed) {
      const n = norm(p.text);
      for (const d of DICTIONARY) {
        const alias = d.aka.find((a) => has(n, a));
        if (!alias) continue;
        const w = WEIGHT[p.kind] ?? 1;
        const cur = terms.get(d.t) || { term: d.t, entry: d, weight: 0, kind: p.kind, count: 0, surface: findSurface(p.text, alias) || d.t, lines: [] };
        cur.count += 1;
        if (w > cur.weight || (w === cur.weight && p.kind === "must")) { cur.weight = w; cur.kind = p.kind; cur.surface = findSurface(p.text, alias) || d.t; }
        cur.lines.push(p.text);
        terms.set(d.t, cur);
      }
    }
    // A narrower term found in the same line as its parent ("Playwright or Cypress"
    // under "testing") stays; a parent found only via its child is not added.
    for (const t of terms.values()) t.weight = Math.min(4, t.weight + Math.min(1, (t.count - 1) * 0.5));

    let years = null;
    for (const p of parsed) {
      const m = /(\d{1,2})\s*\+?\s*(?:-\s*\d{1,2}\s*)?(?:years?|yrs?)\b/i.exec(p.text);
      if (m && /experience|years/i.test(p.text)) { years = { min: +m[1], line: p.text, kind: p.kind }; break; }
    }
    return { title, company, location, lines: parsed, terms: [...terms.values()].sort((a, b) => b.weight - a.weight || a.term.localeCompare(b.term)), years };
  }

  // ---------------------------------------------------------------------
  // Resume parser
  // ---------------------------------------------------------------------
  const RES_HEADS = [
    ["summary", /^(summary|professional summary|profile|about me|about|objective|career objective)$/i],
    ["experience", /^(experience|work experience|professional experience|employment( history)?|work history|career history)$/i],
    ["projects", /^(projects|personal projects|key projects|selected projects)$/i],
    ["skills", /^(skills|technical skills|core skills|key skills|tools|tech stack|skills (and|&) tools)$/i],
    ["education", /^(education|academic background|qualifications)$/i],
    ["certifications", /^(certifications?|certificates|licen[cs]es( and certifications)?|courses)$/i],
    ["other", /^(awards|achievements|languages|interests|volunteering|publications)$/i],
  ];

  function splitHeader(h) {
    let dates = null, start = null, end = null;
    const dm = DATE_RANGE.exec(h);
    if (dm) {
      dates = dm[0];
      start = { y: +dm[2], m: monthIdx(dm[1]) };
      end = /^(present|current|now|today)$/i.test(dm[4]) ? { present: true } : { y: +dm[4], m: dm[3] ? monthIdx(dm[3]) : 11 };
    }
    const rest = (dates ? h.replace(dates, "") : h).replace(/[|,\s\u2013\u2014-]+$/, "").trim();
    const parts = rest.split(/\s+(?:\u2014|\u2013|-|\||at|@)\s+/);
    const role = (parts[0] || "").trim();
    const company = (parts[1] || "").split(",")[0].trim();
    return { header: h, role, company, dates, start, end };
  }

  function parseResume(text) {
    const L = lines(text);
    const out = { name: "", contact: [], headline: "", summary: [], entries: [], skills: [], education: [], certifications: [], other: [], raw: String(text || "") };
    let section = "top", entry = null;
    const pushEntry = (h, kind) => { entry = { ...splitHeader(h), kind, bullets: [] }; out.entries.push(entry); };
    for (const rawLine of L) {
      const l = rawLine.trim();
      if (!l) continue;
      const head = l.replace(/:$/, "").trim();
      const hit = !isBullet(l) && head.length < 40 ? RES_HEADS.find(([, re]) => re.test(head)) : null;
      if (hit) { section = hit[0]; entry = null; continue; }
      if (section === "top") {
        if (!out.name) out.name = l;
        else if (/@|\+?\d[\d\s-]{7,}|linkedin|github|\|/.test(l)) out.contact.push(l);
        else if (!out.headline) out.headline = l;
        else out.summary.push(l);
      } else if (section === "summary") out.summary.push(stripBullet(l));
      else if (section === "experience" || section === "projects") {
        if (isBullet(l)) { if (!entry) pushEntry("", section); entry.bullets.push(stripBullet(l)); }
        else if (entry && entry.bullets.length === 0 && !DATE_RANGE.test(l) && entry.header && !DATE_RANGE.test(entry.header)) entry.header += " | " + l;
        else pushEntry(l, section);
      } else if (section === "skills") {
        const items = l.replace(/^[^:]{1,30}:\s*/, "").split(/[,;|\u2022]/).map((s) => stripBullet(s.trim())).filter(Boolean);
        out.skills.push(...items);
      } else out[section].push(stripBullet(l));
    }
    out.summaryText = out.summary.join(" ");
    return out;
  }

  function experienceYears(resume, today = new Date()) {
    const jobs = resume.entries.filter((e) => e.kind === "experience" && e.start);
    if (!jobs.length) return null;
    const toM = (d) => (d.present ? today.getFullYear() * 12 + today.getMonth() : d.y * 12 + d.m);
    const startM = Math.min(...jobs.map((j) => j.start.y * 12 + j.start.m));
    const endM = Math.max(...jobs.map((j) => toM(j.end || j.start)));
    return { years: Math.round(((endM - startM) / 12) * 10) / 10, since: Math.floor(startM / 12) };
  }

  // ---------------------------------------------------------------------
  // Analysis: requirement -> evidence -> state, and a score
  // ---------------------------------------------------------------------
  const STATE_CREDIT = { shown: 1, listed: 0.5, ask: 0.25, missing: 0 };

  function locate(resume, d) {
    const probes = [...d.aka, ...d.cov];
    const ev = { bullets: [], listed: [], related: [] };
    resume.entries.forEach((e, ei) => e.bullets.forEach((b, bi) => {
      const n = norm(b);
      const p = probes.find((a) => has(n, a));
      if (p) ev.bullets.push({ ei, bi, text: b, via: p, exact: d.aka.includes(p) });
    }));
    const nSum = norm(resume.summaryText + " " + resume.headline);
    const nSk = norm(resume.skills.join(" , "));
    const nEd = norm([...resume.education, ...resume.certifications, ...resume.other].join(" "));
    for (const [where, n] of [["summary", nSum], ["skills", nSk], ["education or certifications", nEd]]) {
      const p = probes.find((a) => has(n, a));
      if (p) ev.listed.push({ where, via: p });
    }
    if (d.rel.length) {
      const nAll = norm(resume.raw);
      for (const r of d.rel) if (has(nAll, r)) ev.related.push(r);
    }
    return ev;
  }

  function analyse(resumeText, jobText, opts = {}) {
    const today = opts.today || new Date();
    const resume = parseResume(resumeText);
    const job = parseJob(jobText);
    let reqs = job.terms.map((jt) => {
      const ev = locate(resume, jt.entry);
      let state = "missing";
      if (ev.bullets.length) state = "shown";
      else if (ev.listed.length) state = "listed";
      else if (ev.related.length) state = "ask";
      const where = ev.bullets.length
        ? ev.bullets.slice(0, 2).map((b) => `"${b.text.slice(0, 70)}${b.text.length > 70 ? "..." : ""}"`).join("; ")
        : ev.listed.length ? "Named in " + ev.listed.map((x) => x.where).join(" and ") + ", no bullet proves it"
        : ev.related.length ? "Related: " + ev.related.join(", ")
        : "Not in the resume";
      const action = {
        shown: "Keep. Lead with this bullet.",
        listed: `Add a true bullet that shows ${jt.surface} in use, or leave it in Skills only.`,
        ask: `Did your ${ev.related[0]} work count as ${jt.surface} work? If yes, say so in a bullet.`,
        missing: jt.kind === "nice" ? "Optional. Do not claim it." : `Do not claim it. Mention honestly if it comes up, or learn it first.`,
      }[state];
      const label = jt.surface.toLowerCase() === jt.term.toLowerCase() ? jt.surface : jt.term;
      return { term: jt.term, surface: jt.surface, label, kind: jt.kind, weight: jt.weight, state, where, action, evidence: ev };
    });

    reqs = mergeAlternatives(reqs, job);

    let yearsCheck = null;
    if (job.years) {
      const ry = experienceYears(resume, today);
      yearsCheck = {
        asked: job.years.min, found: ry ? ry.years : null, since: ry ? ry.since : null,
        state: ry && ry.years >= job.years.min ? "shown" : ry ? "missing" : "ask",
        line: job.years.line,
      };
    }

    // Weighted coverage, 0-90
    const all = reqs.map((r) => ({ w: r.weight, c: STATE_CREDIT[r.state] }));
    if (yearsCheck) all.push({ w: 3, c: STATE_CREDIT[yearsCheck.state] });
    const W = all.reduce((s, x) => s + x.w, 0) || 1;
    const coverage = all.reduce((s, x) => s + x.w * x.c, 0) / W;

    // Format checks, 0-10
    const bullets = resume.entries.flatMap((e) => e.bullets);
    const withNum = bullets.filter(hasNumber).length;
    const words = String(resumeText).split(/\s+/).filter(Boolean).length;
    const checks = [
      { label: "Email in the contact line", ok: /@/.test(resume.contact.join(" ") + resume.name), pts: 2 },
      { label: "Standard headings: Experience, Education, Skills", ok: resume.entries.some((e) => e.kind === "experience") && resume.education.length > 0 && resume.skills.length > 0, pts: 3 },
      { label: `Bullets with a number: ${withNum} of ${bullets.length}`, ok: bullets.length > 0 && withNum / bullets.length >= 0.5, pts: 3 },
      { label: `Length: ${words} words (250 to 900 reads well)`, ok: words >= 250 && words <= 900, pts: 2 },
    ];
    const formatPts = checks.reduce((s, c) => s + (c.ok ? c.pts : 0), 0);
    const score = reqs.length || yearsCheck ? Math.round(coverage * 90 + formatPts) : 0;
    const label = score >= 80 ? "Strong match" : score >= 60 ? "Good match, a few gaps" : score >= 40 ? "Partial match" : "Weak match";

    const counts = { shown: 0, listed: 0, ask: 0, missing: 0 };
    reqs.forEach((r) => counts[r.state]++);

    const questions = [];
    reqs.filter((r) => r.state === "ask").forEach((r) => questions.push(`Your resume mentions a ${r.evidence.related.join(", ")}. Did that work count as ${r.surface} work? If yes, add a bullet that says how.`));
    reqs.filter((r) => r.state === "listed" && r.kind !== "nice").forEach((r) => questions.push(`Your skills list names ${r.surface}, but no bullet shows it. Where did you use it, and what changed because of it?`));
    const relevant = rankBullets(resume, reqs).filter((b) => b.score > 0 && !hasNumber(b.text)).slice(0, 3);
    relevant.forEach((b) => questions.push(`Can you add a number to "${b.text}"? For example how many, how much, or how fast. Leave [X] until you know it.`));
    if (yearsCheck && yearsCheck.state === "ask") questions.push("The post asks for years of experience, and no dates were found. Add start and end dates to each job.");

    const doNotClaim = reqs.filter((r) => r.state === "missing").map((r) => r.surface);
    return { resume, job, reqs, yearsCheck, score, label, coverage, checks, counts, questions, doNotClaim };
  }

  // "Playwright or Cypress": one of them is enough. If one is shown, the
  // others in the group are dropped; if none is, they become one requirement.
  function mergeAlternatives(reqs, job) {
    const byTerm = new Map(reqs.map((r) => [r.term, r]));
    const drop = new Set();
    const merged = [];
    for (const line of job.lines) {
      const inLine = reqs.filter((r) => !drop.has(r.term) && findSurface(line.text, r.surface));
      if (inLine.length < 2) continue;
      const group = [];
      for (let i = 0; i < inLine.length; i++) for (let j = 0; j < inLine.length; j++) {
        if (i === j) continue;
        const re = new RegExp(esc(inLine[i].surface) + "\\s*(?:,\\s*|\\s+or\\s+|/)\\s*" + esc(inLine[j].surface) + "(?![a-z])", "i");
        if (re.test(line.text)) { if (!group.includes(inLine[i])) group.push(inLine[i]); if (!group.includes(inLine[j])) group.push(inLine[j]); }
      }
      if (group.length < 2 || !/\bor\b|\//i.test(line.text)) continue;
      const order = { shown: 0, listed: 1, ask: 2, missing: 3 };
      group.sort((x, y) => order[x.state] - order[y.state]);
      group.forEach((g) => drop.add(g.term));
      const best = group[0];
      if (best.state === "missing") {
        merged.push({ ...best, term: group.map((g) => g.term).join(" | "), surface: group.map((g) => g.surface).join(" or "), label: group.map((g) => g.label).join(" or "), group: group.map((g) => g.term), action: "Do not claim either. One of them is enough for this post." });
      } else merged.push({ ...best, surface: best.surface, note: "Post accepts " + group.map((g) => g.surface).join(" or ") });
    }
    return [...reqs.filter((r) => !drop.has(r.term)), ...merged].sort((a, b) => b.weight - a.weight);
  }

  const entryFor = (term) => DICTIONARY.find((x) => x.t === term) || { aka: String(term).split(" | ").flatMap((t) => (DICTIONARY.find((x) => x.t === t) || { aka: [t] }).aka), cov: [], rel: [] };

  // Relevance of each bullet to the advert
  function rankBullets(resume, reqs) {
    const out = [];
    resume.entries.forEach((e, ei) => e.bullets.forEach((text, bi) => {
      const n = norm(text);
      let score = 0;
      const hits = [];
      for (const r of reqs) {
        const d = entryFor(r.term);
        if ([...d.aka, ...d.cov].some((a) => has(n, a))) { score += r.weight; hits.push(r.surface); }
      }
      out.push({ ei, bi, text, score: score + (hasNumber(text) ? 0.5 : 0), hits });
    }));
    return out.sort((a, b) => b.score - a.score || a.ei - b.ei || a.bi - b.bi);
  }

  // Rename exact synonyms to the advert's own word ("JS" -> "JavaScript").
  // Narrower evidence ("Largest Contentful Paint") is never renamed.
  function useAdvertWords(text, reqs) {
    let out = text;
    const renamed = [];
    for (const r of reqs) {
      if (r.state !== "shown" && r.state !== "listed") continue;
      const d = entryFor(r.term);
      for (const a of d.aka) {
        if (a.toLowerCase() === r.surface.toLowerCase()) continue;
        const re = new RegExp("(^|[^A-Za-z0-9+#.])(" + esc(a) + ")(?=$|[^A-Za-z0-9+#.]|\\.(?![A-Za-z0-9]))", "gi");
        if (re.test(out)) {
          out = out.replace(re, (m, pre, word) => { renamed.push(`${word} -> ${r.surface}`); return pre + r.surface; });
        }
      }
    }
    return { text: out, renamed };
  }

  // ---------------------------------------------------------------------
  // Tailored resume (rule-based draft)
  // ---------------------------------------------------------------------
  function tailorResume(a, opts = {}) {
    const maxBullets = opts.maxBullets || 6;
    const { resume, reqs } = a;
    const ranked = rankBullets(resume, reqs);
    const rel = new Map(ranked.map((b) => [b.ei + ":" + b.bi, b.score]));
    const changes = [];
    const out = [];
    out.push(resume.name.toUpperCase());
    if (resume.headline) out.push(resume.headline);
    resume.contact.forEach((c) => out.push(c));
    out.push("");

    if (resume.summary.length) {
      out.push("SUMMARY");
      const sentences = resume.summaryText.match(/[^.!?]+[.!?]+/g) || [resume.summaryText];
      const scored = sentences.map((s, i) => ({ s: s.trim(), i, k: reqs.filter((r) => r.state !== "missing" && [...entryFor(r.term).aka].some((x) => has(norm(s), x))).reduce((t, r) => t + r.weight, 0) }));
      scored.sort((x, y) => y.k - x.k || x.i - y.i);
      let summary = useAdvertWords(scored.map((x) => x.s).join(" "), reqs);
      summary.renamed.forEach((r) => changes.push("Summary: " + r));
      out.push(summary.text);
      const strengths = reqs.filter((r) => r.state === "shown" && r.kind !== "about").sort((x, y) => y.weight - x.weight).slice(0, 6).map((r) => r.surface);
      if (strengths.length) { out.push("Strengths for this role, each shown below: " + strengths.join(", ") + "."); changes.push("Summary: added a line naming " + strengths.length + " advert terms that the bullets prove"); }
      out.push("");
    }

    for (const kind of ["experience", "projects"]) {
      const entries = resume.entries.map((e, ei) => ({ e, ei })).filter((x) => x.e.kind === kind);
      if (!entries.length) continue;
      out.push(kind.toUpperCase());
      for (const { e, ei } of entries) {
        if (e.header) out.push(e.header);
        const order = e.bullets.map((b, bi) => ({ b, bi, s: rel.get(ei + ":" + bi) || 0 })).sort((x, y) => y.s - x.s || x.bi - y.bi);
        if (order.some((o, i) => o.bi !== i)) changes.push(`${e.company || e.role || "Entry"}: put the most relevant bullets first`);
        const positive = order.filter((o) => o.s > 0).slice(0, maxBullets);
        const filler = order.filter((o) => o.s === 0).sort((x, y) => x.bi - y.bi).slice(0, Math.max(0, 3 - positive.length));
        const keep = [...positive, ...filler];
        const dropped = order.filter((o) => !keep.includes(o));
        dropped.forEach((o) => changes.push(`${e.company || e.role || "Entry"}: left out "${o.b.slice(0, 48)}${o.b.length > 48 ? "..." : ""}" (not relevant to this post)`));
        for (const o of keep) {
          const r = useAdvertWords(o.b, reqs);
          r.renamed.forEach((x) => changes.push(`${e.company || e.role}: ${x}`));
          out.push("- " + r.text);
        }
        out.push("");
      }
    }

    if (resume.skills.length) {
      out.push("SKILLS");
      const nSk = resume.skills.map((s) => ({ s, n: norm(s) }));
      const matched = [], rest = [];
      for (const x of nSk) {
        const r = reqs.find((q) => q.state !== "missing" && entryFor(q.term).aka.some((a) => has(x.n, a)));
        (r ? matched : rest).push({ ...x, w: r ? r.weight : 0, label: r && r.term.toLowerCase() === x.s.toLowerCase() ? r.surface : useAdvertWords(x.s, reqs).text });
      }
      matched.sort((p, q) => q.w - p.w);
      if (matched.length) changes.push("Skills: moved " + matched.length + " skills the advert asks for to the front");
      out.push([...matched, ...rest].map((x) => x.label).join(", "));
      out.push("");
    }
    for (const [k, h] of [["education", "EDUCATION"], ["certifications", "CERTIFICATIONS"], ["other", "OTHER"]]) {
      if (resume[k].length) { out.push(h); resume[k].forEach((l) => out.push(l)); out.push(""); }
    }
    changes.push("Nothing was added that the original resume does not state");
    return { text: out.join("\n").trim() + "\n", changes: [...new Set(changes)] };
  }

  // ---------------------------------------------------------------------
  // Cover letter (rule-based draft)
  // ---------------------------------------------------------------------
  const PAST = /^(built|led|ran|wrote|drove|grew|made|cut|set|won|taught|began|brought|sold|shipped|kept|took|gave|held|found|spoke|met|paid|put)\b|ed\b/i;
  function asClause(b) {
    const s = b.replace(/[.;]\s*$/, "");
    const first = s.split(/\s+/)[0];
    return PAST.test(first) ? "I " + s[0].toLowerCase() + s.slice(1) : "my work included " + s[0].toLowerCase() + s.slice(1);
  }

  function coverLetter(a, opts = {}) {
    const { resume, job, reqs } = a;
    const ranked = rankBullets(resume, reqs).filter((b) => b.score > 0);
    const jobs = resume.entries.filter((e) => e.kind === "experience");
    const cur = jobs[0];
    const ry = experienceYears(resume, opts.today || new Date());
    const p = [];
    p.push(job.company ? `Dear Hiring Team at ${job.company},` : "Dear Hiring Manager,");
    let p1 = `I'd like to apply for the ${job.title || "open"} role${job.company ? " at " + job.company : ""}.`;
    if (cur && cur.role) p1 += ` I work as a ${cur.role}${cur.company ? " at " + cur.company : ""}${ry ? `, and I've worked in this field since ${ry.since}` : ""}.`;
    p.push(p1);

    const picks = [];
    for (const b of ranked) { if (picks.length >= 3) break; if (!picks.some((x) => x.ei === b.ei && picks.filter((y) => y.ei === b.ei).length >= 2)) picks.push(b); }
    if (picks.length) {
      const byEntry = new Map();
      picks.forEach((b) => { if (!byEntry.has(b.ei)) byEntry.set(b.ei, []); byEntry.get(b.ei).push(useAdvertWords(b.text, reqs).text); });
      const sents = [];
      [...byEntry.entries()].forEach(([ei, bs], idx) => {
        const e = resume.entries[ei];
        const lead = e === cur ? "In my current role" : `At ${e.company || "an earlier job"}`;
        sents.push(`${lead}, ${asClause(bs[0])}.` + (bs[1] ? ` ${cap(asClause(bs[1]).replace(/^I /, "I also "))}.` : ""));
        if (idx > 1) return;
      });
      p.push(sents.join(" "));
    }
    const proven = reqs.filter((r) => r.state === "shown" && r.kind !== "nice" && r.kind !== "about").slice(0, 4).map((r) => r.surface);
    if (proven.length) p.push(`Your post asks for ${listJoin(proven)}. My resume shows each of these in my work, and I'd be glad to walk you through the details.`);
    const gaps = reqs.filter((r) => r.state === "missing" && r.kind === "must").map((r) => r.surface);
    if (opts.mentionGap && gaps.length) p.push(`I haven't used ${listJoin(gaps.slice(0, 2))} at work yet, and I'm happy to talk about how I'd close that gap.`);
    p.push("Thank you for your time. I'd welcome the chance to talk.");
    p.push("Kind regards,\n" + (resume.name ? resume.name.replace(/\b([A-Z])([A-Z]+)\b/g, (m, a1, b1) => a1 + b1.toLowerCase()) : ""));
    return { text: p.join("\n\n") + "\n", gaps };
  }

  // ---------------------------------------------------------------------
  // Safety check for any generated text (ours or the model's): flags
  // dictionary terms that the output claims but the resume never states.
  // Sentences that say the candidate has NOT done something are allowed.
  // ---------------------------------------------------------------------
  function unsupportedTerms(outputText, resumeText) {
    const nRes = norm(resumeText);
    const sentences = String(outputText).split(/(?<=[.!?])\s+|\n+/);
    const flagged = new Set();
    for (const s of sentences) {
      if (/\b(haven't|have not|not yet|no experience|never used|don't have|do not have)\b/i.test(s)) continue;
      const n = norm(s);
      for (const d of DICTIONARY) {
        if (!d.aka.some((a) => has(n, a))) continue;
        if ([...d.aka, ...d.cov].some((a) => has(nRes, a))) continue;
        flagged.add(d.t);
      }
    }
    // Numbers in the output that the resume does not contain
    const resNums = new Set((String(resumeText).match(/\d+(?:\.\d+)?/g) || []));
    const newNums = (String(outputText).match(/\d+(?:\.\d+)?/g) || []).filter((x) => !resNums.has(x));
    return { terms: [...flagged], numbers: [...new Set(newNums)] };
  }

  const api = { DICTIONARY, parseJob, parseResume, analyse, rankBullets, tailorResume, coverLetter, unsupportedTerms, experienceYears, useAdvertWords };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.JobAssist = Object.assign(root.JobAssist || {}, api);
})(typeof self !== "undefined" ? self : this);
