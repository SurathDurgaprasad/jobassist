/* JobAssist page logic. All analysis runs in the Python engine behind /api (jobassist/web.py);
   this file only sends the text and draws the answers. The API may live elsewhere (config.js apiBase),
   for example a Hugging Face Space behind a GitHub Pages copy of this page.
   The visitor's Claude key is kept in this browser and sent only on AI requests (X-Anthropic-Key). */
{
  const $ = (id) => document.getElementById(id);
  const escH = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const todayISO = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
  const fmtDate = (iso) => { if (!iso) return ""; const [y, m, d] = iso.split("-").map(Number); return new Date(y, m - 1, d).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" }); };
  const ord = (n) => n + (n % 10 === 1 && n % 100 !== 11 ? "st" : n % 10 === 2 && n % 100 !== 12 ? "nd" : n % 10 === 3 && n % 100 !== 13 ? "rd" : "th");
  const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);

  // Marks: the engine's three statuses, each shown with colour, icon and word (never colour alone).
  const ICON = {
    shown: '<svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="7" fill="currentColor"/><path d="M4.6 8.2l2.2 2.2 4.6-4.8" fill="none" style="stroke:var(--paper)" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    listed: '<svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="6.2" fill="none" stroke="currentColor" stroke-width="1.6"/><path d="M8 1.8a6.2 6.2 0 0 1 0 12.4z" fill="currentColor"/></svg>',
    missing: '<svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="6.2" fill="none" stroke="currentColor" stroke-width="1.6" stroke-dasharray="2.4 2"/><path d="M5 8h6" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>',
    ok: '<svg viewBox="0 0 20 20" aria-hidden="true"><circle cx="10" cy="10" r="9" style="fill:var(--shownbg)"/><path d="M6 10.4l2.6 2.6L14 7.4" fill="none" style="stroke:var(--shown)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    no: '<svg viewBox="0 0 20 20" aria-hidden="true"><circle cx="10" cy="10" r="9" style="fill:var(--missingbg)"/><path d="M7 7l6 6M13 7l-6 6" style="stroke:var(--missing)" stroke-width="2" stroke-linecap="round"/></svg>',
    arrow: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 12h15M13 6l6 6-6 6" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  };
  const STATE = { met: ["shown", "Met"], "partially met": ["listed", "Partly met"], missing: ["missing", "Missing"] };
  const MEANS = { met: "A line in your resume shows it. That line is quoted as evidence.", "partially met": "Some parts of this requirement are in your resume, others are not.", missing: "Nothing in your resume shows it. Don't claim it." };
  const COUNTED = { met: "met", "partially met": "partly met", missing: "missing" };
  const KIND = { required: "Required", "nice-to-have": "Nice to have", education: "Education" };
  const chip = (status, text) => { const [cls, word] = STATE[status] || ["listed", status]; return `<span class="chip c-${cls}">${ICON[cls]}${escH(text ?? word)}</span>`; };

  const API_BASE = String((window.JOBASSIST_CONFIG && window.JOBASSIST_CONFIG.apiBase) || "").trim().replace(/\/+$/, "");
  const apiUrl = (path) => API_BASE ? `${API_BASE}/${path}` : path;
  async function api(path, opts = {}) {
    const r = await fetch(apiUrl(path), { ...opts, headers: { "content-type": "application/json", ...(opts.headers || {}) } });
    const j = await r.json().catch(() => ({ error: "The server sent an unexpected answer." }));
    if (!r.ok) throw Object.assign(new Error(j.error || "Request failed"), { data: j, status: r.status });
    return j;
  }

  let health = { server_key: false, tracker: false };

  // ---- The visitor's Claude key. Session storage by default; local storage only when "Remember" is ticked.
  // Never prefilled into the input, never logged, never put in a URL.
  const KEY_NAME = "jobassist.claudeKey";
  let memKey = "";   // used only when the browser blocks storage
  const keyStore = {
    get() { try { return localStorage.getItem(KEY_NAME) || sessionStorage.getItem(KEY_NAME) || ""; } catch { return memKey; } },
    remembered() { try { return !!localStorage.getItem(KEY_NAME); } catch { return false; } },
    set(k, remember) {
      try { (remember ? localStorage : sessionStorage).setItem(KEY_NAME, k); (remember ? sessionStorage : localStorage).removeItem(KEY_NAME); }
      catch { memKey = k; }
    },
    clear() { memKey = ""; try { localStorage.removeItem(KEY_NAME); sessionStorage.removeItem(KEY_NAME); } catch { /* storage blocked */ } },
  };
  const aiReady = () => !!keyStore.get() || !!health.server_key;
  let analysis = null, docs = null, mode = "rule", tab = "bullets", sample = null, seq = 0, filter = "all", firstPaint = true;
  let tailoredBullets = "";

  // ---- Gauge: ticks and zone labels (centre 200,200; arc radius 160). Zones match the engine's labels.
  const pt = (v, r) => { const a = Math.PI * (1 - v / 100); return [200 + r * Math.cos(a), 200 - r * Math.sin(a)]; };
  $("ticks").innerHTML = Array.from({ length: 21 }, (_, i) => { const v = i * 5, major = [0, 40, 60, 80, 100].includes(v); const [x1, y1] = pt(v, major ? 116 : 126), [x2, y2] = pt(v, 138); return `<line x1="${x1.toFixed(1)}" y1="${y1.toFixed(1)}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}" style="stroke:var(--${major ? "muted" : "line"})" stroke-width="${major ? 2.5 : 2}" stroke-linecap="round"/>`; }).join("");
  $("zonelabels").innerHTML = [[20, "Weak"], [50, "Partial"], [70, "Good"], [90, "Strong"]].map(([v, t]) => { const [x, y] = pt(v, 190); return `<text x="${x.toFixed(1)}" y="${(y + 5).toFixed(1)}">${t}</text>`; }).join("");
  const setGauge = (score) => {
    const s = Math.max(0, Math.min(100, score));
    $("arc").style.strokeDashoffset = String(100 - s);
    $("disc").style.transform = `translateY(${(78 - 118 * s / 100).toFixed(1)}px)`;
  };
  $("legend").innerHTML = Object.keys(STATE).map((k) => `<li>${chip(k)}<span>${MEANS[k]}</span></li>`).join("");

  // ---- Run status next to the inputs
  const setStatus = (text, kind = "") => { $("runtext").textContent = text; $("runstatus").className = "status" + (kind ? " " + kind : ""); };

  // ---- Inputs
  const resumeEl = $("resume"), jobEl = $("job");
  const isSample = () => !!sample && resumeEl.value.trim() === sample.resume.trim() && jobEl.value.trim() === sample.job.trim();
  let timer = null;
  const schedule = () => { clearTimeout(timer); setStatus("Updating", "busy"); timer = setTimeout(run, 500); };
  resumeEl.addEventListener("input", schedule);
  jobEl.addEventListener("input", schedule);
  $("check").addEventListener("click", run);
  $("gocheck").addEventListener("click", () => { $("inputs").scrollIntoView({ block: "start" }); resumeEl.focus({ preventScroll: true }); });
  document.querySelectorAll("[data-clear]").forEach((b) => b.addEventListener("click", () => { const el = $(b.dataset.clear); el.value = ""; el.dispatchEvent(new Event("input", { bubbles: true })); el.focus(); }));
  $("loadsample").addEventListener("click", async () => {
    try { sample = sample || await api("api/sample"); } catch (e) { toast(e.message); return; }
    resumeEl.value = sample.resume; jobEl.value = sample.job; run();
  });
  document.addEventListener("click", (e) => { if (e.target.closest("[data-sample]")) $("loadsample").click(); });
  for (const [inp, target] of [["resumefile", resumeEl], ["jobfile", jobEl]]) {
    $(inp).addEventListener("change", async (e) => {
      const f = e.target.files && e.target.files[0];
      if (!f) return;
      if (f.size > 90000) { toast("That file is over 90 KB. Paste the text instead."); return; }
      target.value = await f.text();
      e.target.value = "";
      run();
    });
  }

  // ---- Tabs and mode
  const tabBtns = [...document.querySelectorAll("[data-tab]")];
  tabBtns.forEach((b) => b.addEventListener("click", () => setTab(b.dataset.tab)));
  document.querySelector(".tabs").addEventListener("keydown", (e) => {
    if (!["ArrowRight", "ArrowLeft", "Home", "End"].includes(e.key)) return;
    e.preventDefault();
    const i = tabBtns.findIndex((t) => t.dataset.tab === tab);
    const j = e.key === "Home" ? 0 : e.key === "End" ? tabBtns.length - 1 : (i + (e.key === "ArrowRight" ? 1 : tabBtns.length - 1)) % tabBtns.length;
    setTab(tabBtns[j].dataset.tab); tabBtns[j].focus();
  });
  function setTab(t) {
    tab = t;
    tabBtns.forEach((b) => { const on = b.dataset.tab === t; b.setAttribute("aria-selected", String(on)); b.tabIndex = on ? 0 : -1; });
    for (const p of ["bullets", "resume", "letter", "questions"]) $("p-" + p).hidden = p !== t;
    $("modebar").hidden = t === "questions";
    $("aibar").hidden = t === "questions";
  }
  const showMode = () => document.querySelectorAll("[data-mode]").forEach((x) => x.setAttribute("aria-pressed", String(x.dataset.mode === mode)));
  document.querySelectorAll("[data-mode]").forEach((b) => b.addEventListener("click", () => {
    if (b.dataset.mode === "ai" && !aiReady()) { openKey(b, true); return; }
    mode = b.dataset.mode;
    showMode();
    setTab(tab);
    generate();
  }));
  async function copyText(text, what) {
    try { await navigator.clipboard.writeText(text); toast(what + " copied"); }
    catch { toast("Copy was blocked here. Select the text and copy it yourself."); }
  }
  document.querySelectorAll("[data-copy]").forEach((b) => b.addEventListener("click", () => {
    const text = $(b.dataset.copy).textContent;
    if (!text.trim()) { toast("Paste a resume and a job post first"); return; }
    copyText(text, { letterout: "Cover letter", runcmds: "Commands" }[b.dataset.copy] || "Resume");
  }));
  $("copybullets").addEventListener("click", () => tailoredBullets ? copyText(tailoredBullets, "Bullets") : toast("Paste a resume and a job post first"));
  $("docx").addEventListener("click", () => {
    if (!docs) { toast("Paste a resume and a job post first"); return; }
    const bytes = Uint8Array.from(atob(docs.docx_b64), (c) => c.charCodeAt(0));
    const url = URL.createObjectURL(new Blob([bytes], { type: "application/vnd.openxmlformats-officedocument.wordprocessingml.document" }));
    const a = Object.assign(document.createElement("a"), { href: url, download: docs.docx_name });
    document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  });

  // ---- Main run
  const body = (extra = {}) => JSON.stringify({ resume: resumeEl.value, job: jobEl.value, ...extra });
  const wordCount = (el) => el.value.length ? el.value.split(/\s+/).filter(Boolean).length + " words" : "";
  function clearOut(msg, detail = "Both boxes need some text before the check can run.") {
    analysis = null; docs = null; tailoredBullets = "";
    $("score").textContent = "0"; $("label").textContent = msg; $("jobline").textContent = detail;
    $("chips").innerHTML = ""; $("coach").hidden = true; $("filters").innerHTML = "";
    setGauge(0);
    $("p-report").innerHTML = '<div class="tablewrap"><p class="empty">The requirements show here once both boxes have text. <button class="link" type="button" data-sample>Load the sample</button></p></div>';
    $("pairs").innerHTML = '<p class="empty">Your bullets, before and after, show here once both boxes have text.</p>';
    for (const id of ["resumeout", "letterout"]) $(id).textContent = "";
    for (const id of ["changes", "lettercheck", "bulletcheck", "qcount"]) $(id).innerHTML = "";
    $("p-questions").innerHTML = '<p class="empty">What to check shows here once both boxes have text.</p>';
    $("samplenote").textContent = "";
  }
  async function run() {
    clearTimeout(timer);
    $("resumecount").textContent = wordCount(resumeEl);
    $("jobcount").textContent = wordCount(jobEl);
    if (resumeEl.value.trim().length < 40 || jobEl.value.trim().length < 40) {
      ++seq; clearOut("Paste a resume and a job post"); setStatus("Waiting for both boxes"); setTab(tab); return;
    }
    const my = ++seq;
    setStatus("Checking", "busy");
    try {
      const a = await api("api/analyze", { method: "POST", body: body() });
      if (my !== seq) return;
      analysis = a;
      setStatus(`Checked: ${a.score} out of 100, ${a.gaps.length ? a.label.toLowerCase() : "no requirements found"}. Everything below is up to date.`);
      renderReadout(); renderReport(); renderTodo(); setTab(tab);
      generate();
    } catch (e) {
      if (my === seq) {
        clearOut("Could not read this text", "");
        setStatus("Could not read this text", "bad");
        $("p-report").innerHTML = `<div class="tablewrap"><p class="empty">${escH(e.message)}</p></div>`;
      }
    }
  }

  async function generate() {
    if (!analysis) return;
    const my = seq, ai = mode === "ai";
    const key = ai ? keyStore.get() : "";
    const wait = ai ? "Polishing with Claude..." : "Writing...";
    $("resumeout").textContent = wait;
    $("letterout").textContent = "";
    $("pairs").innerHTML = `<p class="empty">${wait}</p>`;
    for (const id of ["changes", "lettercheck", "bulletcheck"]) $(id).innerHTML = "";
    try {
      const d = await api("api/generate", { method: "POST", body: body({ llm: ai }),
        headers: key ? { "X-Anthropic-Key": key } : {} });
      if (my !== seq) return;
      docs = d;
      $("resumeout").textContent = d.resume_md;
      $("letterout").textContent = d.letter;
      $("changes").innerHTML = guardNote(d.guard.tailored_resume, d.source);
      $("lettercheck").innerHTML = guardNote(d.guard.cover_letter, d.source) + `<div class="note plain"><span>${d.letter_words} words.</span></div>`;
      renderBullets(d.resume_md);
      $("bulletcheck").innerHTML = guardNote(d.guard.tailored_resume, d.source);
      if (d.notice) { mode = "rule"; showMode(); toast(d.notice); }
    } catch (e) {
      if (my !== seq) return;
      docs = null; tailoredBullets = "";
      const list = (e.data && e.data.unsupported || []).map((c) => `${c.kind}: ${c.text}`);
      $("resumeout").textContent = ""; $("letterout").textContent = "";
      $("pairs").innerHTML = "";
      const msg = `<div class="note bad">${ICON.no}<span>${escH(e.message)}${list.length ? `<br>Not in your resume: ${escH(list.join(", "))}` : ""}</span></div>`;
      $("changes").innerHTML = msg; $("lettercheck").innerHTML = msg; $("bulletcheck").innerHTML = msg;
      if (ai) {
        mode = "rule"; showMode(); setTab(tab); toast(e.message);
        if (e.status === 401) setKeyError("Anthropic did not accept this key. Paste it again, or remove it to use the template drafts.");
      }
    }
  }

  const guardNote = (g, source) => g.ok
    ? `<div class="note good">${ICON.ok}<span>Fact guard: ${g.checked_claims} claims checked (employers, titles, dates, numbers, skills, degrees). Every one is in your resume.${source === "llm" ? " Wording polished by Claude." : ""}</span></div>`
    : `<div class="note bad">${ICON.no}<span>Check before sending. Not found in your resume: ${escH(g.unsupported.map((c) => c.text).join(", "))}</span></div>`;

  function renderReadout() {
    const a = analysis, c = a.counts;
    $("score").textContent = a.score;
    $("label").textContent = a.gaps.length ? a.label : "No requirements found in the job post";
    $("jobline").textContent = [a.job.title, a.job.company].filter(Boolean).join(" at ");
    if (firstPaint) { firstPaint = false; requestAnimationFrame(() => requestAnimationFrame(() => setGauge(a.score))); } else setGauge(a.score);
    $("chips").innerHTML = Object.keys(STATE).map((k) => `<li>${chip(k, `${c[k] || 0} ${COUNTED[k]}`)}</li>`).join("");
    const req = a.gaps.filter((g) => g.kind === "required");
    const todo = a.gaps.filter((g) => g.status !== "met");
    const lines = [];
    if (req.length) lines.push(escH(`${req.filter((g) => g.status === "met").length} of ${req.length} required items are met, each with a line from your resume as evidence.`));
    if (todo.length) lines.push(escH(`${todo.length} ${todo.length === 1 ? "requirement needs" : "requirements need"} a look. The To do tab says what to check. Only add what is true.`));
    if (a.do_not_claim.length) lines.push(`<em>Don't claim ${escH(a.do_not_claim.slice(0, 3).join("; "))}${a.do_not_claim.length > 3 ? " and others" : ""}. Nothing on your resume shows ${a.do_not_claim.length === 1 ? "it" : "them"}.</em>`);
    $("coach").innerHTML = lines.map((l) => `<p>${l}</p>`).join("");
    $("coach").hidden = !lines.length;
    $("samplenote").textContent = isSample()
      ? `Showing the fictional sample: ${a.candidate || "the sample candidate"}, checked against ${[a.job.title, a.job.company].filter(Boolean).join(" at ") || "the sample job post"}. Change the text below to check your own.`
      : "Showing your own resume against the job post you pasted.";
  }

  function renderFilters() {
    const c = analysis.counts;
    const total = analysis.gaps.length;
    $("filters").innerHTML = `<button type="button" class="filter all" data-filter="all" aria-pressed="${filter === "all"}">All ${total}</button>` +
      Object.keys(STATE).map((k) => `<button type="button" class="filter" data-filter="${k}" aria-pressed="${filter === k}">${chip(k)} ${c[k] || 0}</button>`).join("");
  }
  $("filters").addEventListener("click", (e) => {
    const b = e.target.closest("[data-filter]"); if (!b || !analysis) return;
    filter = b.dataset.filter; renderReport();
  });

  function renderReport() {
    const a = analysis;
    renderFilters();
    const shown = a.gaps.filter((g) => filter === "all" || g.status === filter);
    const rows = shown.map((g) => `<tr data-state="${(STATE[g.status] || ["listed"])[0]}">
      <td data-l="Requirement"><b>${escH(g.requirement)}</b></td>
      <td data-l="" class="statecell">${chip(g.status)}</td>
      <td data-l="Type" class="kind">${KIND[g.kind] || escH(g.kind)}</td>
      <td data-l="Evidence in your resume" class="ev">${g.evidence ? "&ldquo;" + escH(g.evidence) + "&rdquo;" : ""}</td>
      <td data-l="What to do">${escH(g.suggestion)}</td></tr>`).join("");
    const table = a.gaps.length
      ? `<div class="tablewrap"><table class="stack"><caption class="sr">Requirements from the job post and what your resume shows</caption><thead><tr><th>Requirement</th><th>Mark</th><th>Type</th><th>Evidence in your resume</th><th>What to do</th></tr></thead><tbody>${rows || '<tr><td colspan="5" class="empty">No requirements with this mark.</td></tr>'}</tbody></table></div>`
      : '<div class="tablewrap"><p class="empty">No requirements were found in this job post. Paste the whole post, including the part that lists what you will need.</p></div>';
    const parts = a.components.map((c) => `<tr><td data-l="Part"><b>${escH(c.label)}</b></td><td data-l="Weight" class="num">${c.weight}</td>
      <td data-l="Score" class="num">${c.applicable ? `<span class="bar2" aria-hidden="true"><i style="width:${Math.round(c.ratio * 100)}%"></i></span>${Math.round(c.ratio * 100)}%` : '<span class="na">n/a</span>'}</td>
      <td data-l="Points" class="num">${c.applicable ? c.points.toFixed(1) : "-"}</td>
      <td data-l="Why" class="ev">${escH(c.detail)}${c.applicable ? "" : " (weight shared out)"}</td></tr>`).join("");
    $("p-report").innerHTML = table + `<div class="sidegrid">
      ${a.do_not_claim.length ? `<div class="box warn"><h3>Do not claim</h3><p><b>${escH(a.do_not_claim.join("; "))}</b>. Nothing on your resume shows these. If you have done them, add a true bullet first.</p></div>` : `<div class="box"><h3>Nothing to hold back</h3><p>Every requirement has some support in your resume.</p></div>`}
      <div class="box"><h3>Your score, ${a.score} out of 100</h3><p class="muted">${a.score >= 80 ? "Strong" : a.score >= 60 ? "Good" : a.score >= 40 ? "Partial" : "Weak"} zone on the gauge. The parts below add up to it, each with its reason.</p></div>
    </div>
    <div class="parts"><h3>How the score adds up</h3><p>A part that does not apply to this post shares its weight out to the others.</p>
      <div class="tablewrap"><table class="stack"><caption class="sr">Parts of the match score</caption><thead><tr><th>Part</th><th>Weight</th><th>Score</th><th>Points</th><th>Why</th></tr></thead><tbody>${parts}</tbody></table></div></div>`;
  }

  function renderTodo() {
    const todo = analysis.gaps.filter((g) => g.status !== "met");
    $("qcount").textContent = todo.length || "";
    $("p-questions").innerHTML = todo.length
      ? `<p class="muted" style="margin-bottom:16px;max-width:60ch">Check each of these against what you have really done. Only add what is true, then paste the new line into your resume above.</p><ol class="qlist">${todo.map((g) => `<li><b>${escH(g.requirement)}</b>: ${escH(g.suggestion)}</li>`).join("")}</ol>`
      : '<p class="empty">Nothing to do. Every requirement is met.</p>';
  }

  // ---- Before and after: pair each bullet of the server's tailored resume with the bullet it came from.
  // Display only: the tailored text itself comes from /api/generate and has passed the fact guard.
  const BULLET = /^\s*(?:[-*•]|\d+[.)])\s+/;
  function groups(text) {
    const out = []; let header = "", cur = null;
    for (const raw of String(text).split(/\r?\n/)) {
      const l = raw.trim(); if (!l) continue;
      if (BULLET.test(l)) { if (!cur) { cur = { header, bullets: [] }; out.push(cur); } cur.bullets.push(l.replace(BULLET, "")); }
      else { header = l.replace(/^#+\s*/, ""); cur = null; }
    }
    return out;
  }
  const plainB = (s) => String(s).replace(/\*\*/g, "");
  const words = (s) => plainB(s).toLowerCase().replace(/[^a-z0-9+#.%\s]/g, " ").split(/\s+/).map((w) => w.replace(/\.$/, "")).filter(Boolean);
  const overlap = (a, b) => { const A = new Set(words(a)), B = new Set(words(b)); let n = 0; A.forEach((w) => B.has(w) && n++); return n / Math.max(1, Math.min(A.size, B.size)); };
  const diffWords = (text, other, wrap) => { const O = new Set(words(other)); return String(text).split(/(\s+)/).map((t) => { const w = words(t)[0]; return w && !O.has(w) ? wrap(escH(t)) : escH(t); }).join(""); };
  const afterHTML = (tb, ob) => tb.split(/(\*\*[^*]+\*\*)/).map((seg) => /^\*\*[^*]+\*\*$/.test(seg) ? `<mark>${escH(seg.slice(2, -2))}</mark>` : ob ? diffWords(seg, ob, (x) => `<mark>${x}</mark>`) : escH(seg)).join("");
  function renderBullets(md) {
    const orig = groups(resumeEl.value), tail = groups(md);
    const norm = (h) => h.toLowerCase().replace(/[^a-z0-9]/g, "");
    const plain = []; let html = "";
    // A tailored group pairs with the original group of the same heading, else the one sharing the most words.
    const closest = (t) => {
      let best = null, bs = 0;
      for (const x of orig) { const s = t.bullets.reduce((n, b) => n + Math.max(0, ...x.bullets.map((ob) => overlap(b, ob))), 0); if (s > bs) { bs = s; best = x; } }
      return best;
    };
    tail.forEach((t, gi) => {
      const o = orig.find((x) => x.header && norm(x.header) === norm(t.header)) || closest(t) || orig[gi] || { bullets: [] };
      const used = new Set();
      const rows = t.bullets.map((tb, ti) => {
        let best = o.bullets.findIndex((ob, oi) => !used.has(oi) && ob.trim() === plainB(tb).trim()), bs = best >= 0 ? 1 : 0;
        if (best < 0) o.bullets.forEach((ob, oi) => { if (used.has(oi)) return; const s = overlap(tb, ob); if (s > bs) { bs = s; best = oi; } });
        if (best >= 0 && bs >= 0.5) used.add(best); else best = -1;
        return { ti, tb, oi: best, ob: best >= 0 ? o.bullets[best] : "" };
      });
      o.bullets.forEach((ob, oi) => { if (!used.has(oi)) rows.push({ ti: -1, tb: "", oi, ob }); });
      const changed = rows.some((r) => r.ti !== r.oi || plainB(r.tb) !== r.ob || /\*\*/.test(r.tb));
      if (!changed && !/\b(19|20)\d{2}\b|present/i.test(t.header)) return;
      if (t.header) plain.push(t.header);
      t.bullets.forEach((b) => plain.push("- " + plainB(b)));
      plain.push("");
      const [title, dates] = t.header.split(/\s+\|\s+(?=[^|]*$)/);
      html += `<div class="entry"><h3>${escH(title || t.header || "Bullets")}</h3>${dates ? `<p class="when">${escH(dates)}</p>` : '<p class="when"></p>'}
        <div class="pairhead" aria-hidden="true"><span>As you wrote it</span><span></span><span>Tailored for this post</span></div>
        <ol class="pairs">${rows.map((r) => {
          const before = r.oi >= 0
            ? `<div class="side before"><span class="tag">${ord(r.oi + 1)} in your resume</span>${r.ti >= 0 ? diffWords(r.ob, r.tb, (x) => `<span class="gone">${x}</span>`) : escH(r.ob)}</div>`
            : `<div class="side before"><span class="tag">Reworded</span>No single bullet in your resume matches this one closely.</div>`;
          const moved = r.ti >= 0 && r.oi >= 0 && r.ti !== r.oi ? (r.ti < r.oi ? `Moved up to ${ord(r.ti + 1)}` : `Now ${ord(r.ti + 1)}`) : r.ti >= 0 ? `Stays ${ord(r.ti + 1)}` : "";
          const after = r.ti >= 0
            ? `<div class="side after"><span class="tag">${moved}</span>${afterHTML(r.tb, r.ob)}</div>`
            : '<div class="side after out"><span class="tag">Left out</span>Not in the tailored version. It stays in your master resume.</div>';
          return `<li class="pair">${before}<span class="arrow">${ICON.arrow}</span>${after}</li>`;
        }).join("")}</ol></div>`;
    });
    tailoredBullets = plain.length ? plain.join("\n").trim() + "\n" : "";
    $("pairs").innerHTML = html || '<p class="empty">No bullets found. Start each bullet on its own line with a dash.</p>';
  }

  // ---- Tracker (local app only: the SQLite tracker of `jobassist track`)
  let statuses = [];
  async function loadTracker() {
    const t = await api("api/tracker");
    statuses = t.statuses;
    const counts = Object.fromEntries(statuses.map((s) => [s, t.rows.filter((r) => r.status === s).length]));
    $("stages").innerHTML = statuses.map((s) => `<li class="${(s === "interviewing" || s === "offer") && counts[s] ? "hotstage" : ""}"><b>${counts[s]}</b><span>${cap(s)}</span></li>`).join("");
    const today = todayISO();
    $("tbody").innerHTML = t.rows.length ? t.rows.map((r) => {
      const due = r.next_follow_up && r.next_follow_up <= today && ["saved", "applied", "interviewing"].includes(r.status);
      return `<tr data-id="${r.id}">
      <td data-l="Company and role"><div class="who"><b>${escH(r.company)}</b><span>${escH(r.role)}</span></div></td>
      <td data-l="Stage"><select aria-label="Stage for ${escH(r.company)}" data-act="status">${statuses.map((s) => `<option value="${s}"${s === r.status ? " selected" : ""}>${cap(s)}</option>`).join("")}</select></td>
      <td data-l="Applied">${escH(fmtDate(r.date_applied))}</td>
      <td data-l="Score">${r.match_score == null ? "" : escH(r.match_score)}</td>
      <td data-l="Next step" class="${due ? "due" : ""}">${escH(fmtDate(r.next_follow_up))}${due ? " (due)" : ""}</td>
      <td data-l="Notes" class="ev">${escH(r.notes)}</td>
      <td data-l=""><button class="del" type="button" data-act="del" aria-label="Remove ${escH(r.company)}">Remove</button></td></tr>`; }).join("")
      : '<tr><td colspan="7" class="empty">No applications yet. Add one above, or save the current match from the score card.</td></tr>';
    if (!$("f-status").options.length) { $("f-status").innerHTML = statuses.map((s) => `<option value="${s}">${cap(s)}</option>`).join(""); $("f-status").value = "saved"; }
  }
  const trackerError = (e) => toast(e.message);
  $("tbody").addEventListener("change", (e) => {
    const tr = e.target.closest("tr[data-id]");
    if (tr && e.target.dataset.act === "status") api(`api/tracker/${tr.dataset.id}`, { method: "POST", body: JSON.stringify({ status: e.target.value }) }).then(() => { toast("Stage updated"); return loadTracker(); }).catch(trackerError);
  });
  $("tbody").addEventListener("click", async (e) => {
    const tr = e.target.closest("tr[data-id]");
    if (!tr || e.target.dataset.act !== "del") return;
    try {
      const { row } = await api(`api/tracker/${tr.dataset.id}`, { method: "DELETE" });
      await loadTracker();
      toast(`Removed ${row.company}`, () => api("api/tracker", { method: "POST", body: JSON.stringify(row) }).then(loadTracker, trackerError));
    } catch (err) { trackerError(err); }
  });
  $("addform").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const { row } = await api("api/tracker", { method: "POST", body: JSON.stringify({ company: $("f-company").value, role: $("f-role").value,
        status: $("f-status").value, date_applied: $("f-date").value, next_follow_up: $("f-next").value, notes: $("f-notes").value }) });
      for (const id of ["f-company", "f-role", "f-next", "f-notes"]) $(id).value = "";
      $("f-status").value = "saved"; $("f-date").value = todayISO();
      await loadTracker();
      toast(`Added ${row.company}`);
    } catch (err) { trackerError(err); }
  });
  $("save").addEventListener("click", async () => {
    if (!analysis) { toast("Paste a resume and a job post first"); return; }
    try {
      const { row } = await api("api/tracker", { method: "POST", body: JSON.stringify({ company: analysis.job.company || "Company",
        role: analysis.job.title || "Role", status: "saved", date_applied: todayISO(), match_score: analysis.score,
        notes: analysis.do_not_claim.length ? "Gaps: " + analysis.do_not_claim.slice(0, 4).join("; ") : "" }) });
      await loadTracker();
      toast(`Saved ${row.company} to the tracker`);
    } catch (err) { trackerError(err); }
  });
  $("f-date").value = todayISO();

  // ---- Toast with undo
  let toastTimer = null, undoFn = null;
  function toast(msg, undo) {
    $("toastmsg").textContent = msg;
    undoFn = undo || null;
    $("toastundo").hidden = !undo;
    $("toast").hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { $("toast").hidden = true; undoFn = null; }, undo ? 6000 : 2600);
  }
  $("toastundo").addEventListener("click", () => { if (undoFn) undoFn(); undoFn = null; $("toast").hidden = true; });

  // ---- Your Claude API key (dialog)
  const dlg = $("keydlg");
  let opener = null, polishAfterSave = false;
  function renderKeyState() {
    const own = !!keyStore.get();
    const text = own ? "Using your key" : health.server_key ? "Using this server's key" : "Template mode: add your Claude key for AI-written results";
    $("aistatetext").textContent = text;
    $("aistate").classList.toggle("on", own || !!health.server_key);
    $("aikey").textContent = own ? "Change key" : "Add your key";
    $("keybtntext").textContent = own ? "Using your Claude key" : "Add your Claude key";
    $("keybtn").classList.toggle("on", own);
    $("freekey").textContent = own ? "Change your Claude key" : "Add your Claude key";
    $("k-statetext").textContent = own ? "Using your key" + (keyStore.remembered() ? ", remembered on this device" : " until you close this tab") : "Template mode: no key saved";
    $("k-state").classList.toggle("on", own);
    $("k-remove").hidden = !own;
  }
  function setKeyError(msg) {
    const inp = $("k-input");
    $("k-error").textContent = msg || "";
    $("k-error").hidden = !msg;
    if (msg) inp.setAttribute("aria-invalid", "true"); else inp.removeAttribute("aria-invalid");
  }
  function openKey(from, polish = false) {
    opener = from || document.activeElement;
    polishAfterSave = polish;
    $("k-input").value = "";
    $("k-remember").checked = keyStore.remembered();
    renderKeyState();
    if (!dlg.open) dlg.showModal();
    $("k-input").focus();
  }
  function closeKey() {
    if (dlg.open) dlg.close();
  }
  dlg.addEventListener("close", () => {
    $("k-input").value = ""; polishAfterSave = false;
    if (opener && document.contains(opener)) opener.focus();
  });
  dlg.addEventListener("click", (e) => { if (e.target === dlg) closeKey(); });   // click on the backdrop
  for (const id of ["keybtn", "aikey", "freekey"]) $(id).addEventListener("click", (e) => openKey(e.currentTarget));
  $("k-close").addEventListener("click", closeKey);
  $("k-input").addEventListener("input", () => { if (!$("k-error").hidden) setKeyError(""); });
  $("k-input").addEventListener("blur", () => {
    const v = $("k-input").value.trim();
    if (v && !v.startsWith("sk-ant-")) setKeyError("That doesn't look like a Claude API key. Keys start with sk-ant-. Copy it again from the Claude Console.");
  });
  $("keyform").addEventListener("submit", (e) => {
    e.preventDefault();
    const v = $("k-input").value.trim();
    if (!v) { setKeyError("Paste your key first. It starts with sk-ant-."); $("k-input").focus(); return; }
    if (!v.startsWith("sk-ant-") || /\s/.test(v)) { setKeyError("That doesn't look like a Claude API key. Keys start with sk-ant-. Copy it again from the Claude Console."); $("k-input").focus(); return; }
    setKeyError("");
    keyStore.set(v, $("k-remember").checked);
    const polish = polishAfterSave;
    renderKeyState();
    closeKey();
    toast($("k-remember").checked ? "Key saved on this device. Using your key." : "Key saved for this tab. Using your key.");
    if (polish) { mode = "ai"; showMode(); setTab(tab); generate(); }
  });
  $("k-remove").addEventListener("click", () => {
    keyStore.clear();
    setKeyError("");
    renderKeyState();
    if (mode === "ai" && !aiReady()) { mode = "rule"; showMode(); generate(); }
    toast("Key removed. Drafts are back to template mode.");
    $("k-input").focus();
  });
  // Remember on this device: move a saved key between session and local storage right away.
  $("k-remember").addEventListener("change", () => { const k = keyStore.get(); if (k) { keyStore.set(k, $("k-remember").checked); renderKeyState(); } });

  // ---- Free and open source: what you get (all of it, for everyone)
  const GETS = [
    "A match score from 0 to 100 with a breakdown you can check",
    "A gap table that quotes the exact resume line used as evidence",
    "A tailored resume to copy or download as a Word file",
    "A cover letter draft of 120 to 250 words",
    "A fact guard on every draft, so nothing your resume doesn't prove gets in",
    "An application tracker that stays on your own computer",
    "Optional polish by Claude, with your own API key",
  ];
  $("gets").innerHTML = GETS.map((g) => `<li>${ICON.ok}<span>${escH(g)}</span></li>`).join("");

  const STEPS = [
    ["Read the post", "Finds the required and nice-to-have skills, years, education, seniority and domain."],
    ["Map your resume", "Marks each requirement met, partly met or missing, with the exact resume line as evidence."],
    ["Rewrite, honestly", "Puts the most relevant bullets first in the post's own words. A fact guard blocks any claim the resume does not support."],
    ["Track and follow up", "Saves each application with its score and the next date to act (in the app on your computer)."],
  ];
  $("steps").innerHTML = STEPS.map(([b, s]) => `<li><b>${b}</b><span>${s}</span></li>`).join("");

  // ---- Start
  clearOut("Paste a resume and a job post");
  renderKeyState();
  setTab(tab);
  api("api/health").then((h) => {
    health = h;
    for (const id of ["tracker", "navtracker", "save"]) $(id).hidden = !h.tracker;
    if (h.tracker) loadTracker().catch(trackerError);
    renderKeyState();
    setTab(tab);
    $("loadsample").click();
  }).catch(() => {
    $("offline").hidden = false;
    setStatus("The engine is not connected", "bad");
  });
}
