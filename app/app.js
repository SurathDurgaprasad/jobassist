/* JobAssist page logic. Uses window.JobAssist from lib/*.js. */
{
  const J = window.JobAssist;
  const S = J.SAMPLE;
  const $ = (id) => document.getElementById(id);
  const escH = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const todayISO = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
  const fmtDate = (iso) => { if (!iso) return ""; const [y, m, d] = iso.split("-").map(Number); return new Date(y, m - 1, d).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" }); };

  const STATE = { shown: "Shown", listed: "Named only", ask: "Ask you", missing: "Missing" };
  const KIND = { must: "Required", duty: "Main task", nice: "Nice to have", intro: "Mentioned", about: "Mentioned" };
  let analysis = null;
  let mode = "rule";
  let tab = "report";
  let aiServer = false; // true when served by the server or Worker with Claude credentials
  let aiGated = false;  // Worker: an access code is needed until accounts and payments exist
  let aiCache = { key: "", data: null, busy: false };

  // ---- Scale ticks
  $("ticks").innerHTML = Array.from({ length: 21 }, () => "<b></b>").join("");

  // ---- Inputs
  const resumeEl = $("resume"), jobEl = $("job");
  resumeEl.value = S.resume;
  jobEl.value = S.job;
  const isSample = () => resumeEl.value.trim() === S.resume.trim() && jobEl.value.trim() === S.job.trim();

  let timer = null;
  const schedule = () => { clearTimeout(timer); timer = setTimeout(run, 250); };
  resumeEl.addEventListener("input", schedule);
  jobEl.addEventListener("input", schedule);
  $("mentiongap").addEventListener("change", () => renderLetter());
  document.querySelectorAll("[data-clear]").forEach((b) => b.addEventListener("click", () => { const el = $(b.dataset.clear); el.value = ""; el.dispatchEvent(new Event("input", { bubbles: true })); el.focus(); }));
  $("loadsample").addEventListener("click", () => {
    for (const [el, v] of [[resumeEl, S.resume], [jobEl, S.job]]) { el.value = v; el.dispatchEvent(new Event("input", { bubbles: true })); }
  });
  for (const [inp, target] of [["resumefile", resumeEl], ["jobfile", jobEl]]) {
    $(inp).addEventListener("change", async (e) => {
      const f = e.target.files && e.target.files[0];
      if (!f) return;
      if (f.size > 200000) { toast("That file is over 200 KB. Paste the text instead."); return; }
      target.value = await f.text();
      target.dispatchEvent(new Event("input", { bubbles: true }));
      e.target.value = "";
    });
  }

  // ---- Tabs and mode
  document.querySelectorAll("[data-tab]").forEach((b) => b.addEventListener("click", () => setTab(b.dataset.tab)));
  document.querySelector(".tabs").addEventListener("keydown", (e) => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    const tabs = [...document.querySelectorAll("[data-tab]")];
    const i = tabs.findIndex((t) => t.dataset.tab === tab);
    const n = tabs[(i + (e.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length];
    setTab(n.dataset.tab); n.focus();
  });
  function setTab(t) {
    tab = t;
    document.querySelectorAll("[data-tab]").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.tab === t)));
    for (const p of ["report", "resume", "letter", "questions"]) $("p-" + p).hidden = p !== t;
    $("modebar").hidden = !((isSample() || aiServer) && (t === "resume" || t === "letter"));
    document.querySelector('[data-mode="ai"]').textContent = isSample() ? "Pro (AI-written sample)" : "Pro (write with AI)";
    $("codewrap").hidden = !(aiServer && aiGated && !isSample());
  }
  document.querySelectorAll("[data-mode]").forEach((b) => b.addEventListener("click", () => {
    mode = b.dataset.mode;
    document.querySelectorAll("[data-mode]").forEach((x) => x.setAttribute("aria-pressed", String(x.dataset.mode === mode)));
    renderResume(); renderLetter();
  }));
  document.querySelectorAll("[data-copy]").forEach((b) => b.addEventListener("click", async () => {
    try { await navigator.clipboard.writeText($(b.dataset.copy).textContent); toast("Copied"); }
    catch { toast("Copy was blocked here. Select the text and copy it yourself."); }
  }));

  // ---- Main run
  function run() {
    $("resumecount").textContent = resumeEl.value.length ? resumeEl.value.split(/\s+/).filter(Boolean).length + " words" : "";
    $("jobcount").textContent = jobEl.value.length ? jobEl.value.split(/\s+/).filter(Boolean).length + " words" : "";
    if (resumeEl.value.trim().length < 40 || jobEl.value.trim().length < 40) {
      analysis = null;
      $("score").textContent = "0";
      $("label").textContent = "Paste a resume and a job post";
      $("jobline").textContent = "";
      $("chips").innerHTML = "";
      $("pointer").style.left = "0%";
      $("p-report").innerHTML = '<p class="empty">The report shows here once both boxes have text.</p>';
      $("resumeout").textContent = ""; $("letterout").textContent = ""; $("changes").innerHTML = ""; $("lettercheck").innerHTML = "";
      $("p-questions").innerHTML = ""; $("qcount").textContent = "";
      setTab(tab);
      return;
    }
    try {
      analysis = J.analyse(resumeEl.value, jobEl.value);
    } catch (err) {
      console.error(err);
      $("p-report").innerHTML = '<p class="empty">Something in this text could not be read. Try plain text with clear headings.</p>';
      return;
    }
    if (!isSample() && !aiServer && mode === "ai") { mode = "rule"; document.querySelectorAll("[data-mode]").forEach((x) => x.setAttribute("aria-pressed", String(x.dataset.mode === "rule"))); }
    renderReadout(); renderReport(); renderResume(); renderLetter(); renderQuestions(); setTab(tab);
  }

  function renderReadout() {
    const a = analysis;
    $("score").textContent = a.score;
    $("label").textContent = a.reqs.length ? a.label : "No known skills found in the job post";
    $("jobline").textContent = [a.job.title, a.job.company].filter(Boolean).join(" at ");
    $("pointer").style.left = Math.max(0, Math.min(100, a.score)) + "%";
    const c = a.counts;
    const chip = (n, label, color) => `<span class="chip"><i style="background:${color}"></i>${n} ${label}</span>`;
    $("chips").innerHTML = chip(c.shown, "shown", "#5fd38a") + chip(c.listed, "named only", "#f2b544") + chip(c.ask, "to check", "#6b8cff") + chip(c.missing, "missing", "#ff8a80");
  }

  function renderReport() {
    const a = analysis;
    const must = a.reqs.filter((r) => r.kind === "must");
    const mustShown = must.filter((r) => r.state === "shown").length;
    const rows = a.reqs.map((r) => `<tr>
      <td data-l="Requirement"><b>${escH(r.label)}</b>${r.note ? `<div class="kind">${escH(r.note)}</div>` : ""}</td>
      <td data-l="Type" class="kind">${KIND[r.kind] || "Mentioned"}</td>
      <td data-l="State"><span class="state s-${r.state}"><i></i>${STATE[r.state]}</span></td>
      <td data-l="Evidence" class="ev">${escH(r.where)}</td>
      <td data-l="What to do">${escH(r.action)}</td></tr>`).join("");
    const y = a.yearsCheck;
    const yearsRow = y ? `<tr><td data-l="Requirement"><b>${y.asked}+ years</b></td><td data-l="Type" class="kind">Required</td>
      <td data-l="State"><span class="state s-${y.state}"><i></i>${STATE[y.state]}</span></td>
      <td data-l="Evidence" class="ev">${y.found != null ? `Job dates cover about ${y.found} years, since ${y.since}` : "No job dates found"}</td>
      <td data-l="What to do">${y.state === "shown" ? "Keep. Dates are clear." : y.found != null ? "Do not stretch dates. Lead with your strongest results instead." : "Add start and end dates to each job."}</td></tr>` : "";
    $("p-report").innerHTML = `
      <div class="summary">
        <div class="stat"><b>${a.score}</b><span>match score</span></div>
        <div class="stat"><b>${mustShown} of ${must.length}</b><span>required skills shown</span></div>
        <div class="stat"><b>${a.counts.missing}</b><span>not on your resume</span></div>
        <div class="stat"><b>${a.questions.length}</b><span>questions for you</span></div>
      </div>
      ${a.reqs.length ? `<table class="stack"><thead><tr><th>Requirement</th><th>Type</th><th>State</th><th>Evidence in your resume</th><th>What to do</th></tr></thead><tbody>${yearsRow}${rows}</tbody></table>` : '<p class="empty">No skills from the built-in list were found in this job post. The Pro tier reads any requirement.</p>'}
      <div class="sub"><h3>Resume format</h3><ul class="checks">${a.checks.map((c) => `<li class="${c.ok ? "" : "no"}">${escH(c.label)}</li>`).join("")}</ul></div>
      ${a.doNotClaim.length ? `<div class="note bad"><b>Do not claim:</b> ${escH(a.doNotClaim.join(", "))}. Nothing on your resume shows these. If you have done them, add a true bullet first.</div>` : ""}`;
  }

  // Pro tier through the server. Cached per input so tab switches do not re-bill.
  function withAI(render) {
    const key = resumeEl.value + "\u0000" + jobEl.value;
    if (aiCache.key === key && aiCache.data) return render(aiCache.data);
    if (aiGated && !$("accesscode").value.trim()) { render({ waiting: true }); return; }
    render(null);
    if (aiCache.busy) return;
    aiCache = { key, data: null, busy: true };
    fetch("api/tailor", { method: "POST", headers: { "content-type": "application/json", ...(aiGated ? { "x-access-code": $("accesscode").value.trim() } : {}) }, body: JSON.stringify({ resume: resumeEl.value, job: jobEl.value }) })
      .then(async (r) => { const j = await r.json(); if (!r.ok) throw new Error(j.error || "Request failed"); return j; })
      .then((d) => { if (aiCache.key === key) { aiCache = { key, data: d, busy: false }; renderResume(); renderLetter(); } })
      .catch((e) => { aiCache = { key: "", data: null, busy: false }; toast(e.message); mode = "rule"; document.querySelectorAll("[data-mode]").forEach((x) => x.setAttribute("aria-pressed", String(x.dataset.mode === "rule"))); renderResume(); renderLetter(); });
  }
  const aiCheckNote = (c) => (!c.terms.length && !c.numbers.length ? '<div class="note good">Checked: every skill and number in this draft appears in your resume.</div>' : `<div class="note bad">Check before sending. Not found in your resume: ${escH([...c.terms, ...c.numbers].join(", "))}</div>`);

  function renderResume() {
    if (!analysis) return;
    if (mode === "ai" && !isSample() && aiServer) {
      return withAI((d) => { $("resumeout").textContent = d?.waiting ? "Enter your Pro access code above, then pick Pro again." : d ? d.resume : "Writing with AI..."; $("changes").innerHTML = d && !d.waiting ? aiCheckNote(d.check) : ""; });
    }
    if (mode === "ai" && isSample()) {
      $("resumeout").textContent = S.aiResume;
      $("changes").innerHTML = checkNote(S.aiResume) + `<div class="note">This is the Pro sample for this pair, written to the same rules the AI gets: reorder, use the post's words where true, add nothing.</div>`;
      return;
    }
    const t = J.tailorResume(analysis);
    $("resumeout").textContent = t.text;
    $("changes").innerHTML = checkNote(t.text) + `<div class="note"><b>What changed</b><ul>${t.changes.map((c) => `<li>${escH(c)}</li>`).join("")}</ul></div>`;
  }

  function renderLetter() {
    if (!analysis) return;
    if (mode === "ai" && !isSample() && aiServer) {
      return withAI((d) => { $("letterout").textContent = d?.waiting ? "Enter your Pro access code above, then pick Pro again." : d ? d.letter : "Writing with AI..."; $("lettercheck").innerHTML = d && !d.waiting ? aiCheckNote(d.check) : ""; });
    }
    const text = mode === "ai" && isSample() ? S.aiLetter : J.coverLetter(analysis, { mentionGap: $("mentiongap").checked }).text;
    $("letterout").textContent = text;
    $("lettercheck").innerHTML = checkNote(text);
  }

  function checkNote(text) {
    const u = J.unsupportedTerms(text, resumeEl.value);
    if (!u.terms.length && !u.numbers.length) return '<div class="note good">Checked: every skill and number in this draft appears in your resume.</div>';
    return `<div class="note bad">Check before sending. Not found in your resume: ${escH([...u.terms, ...u.numbers].join(", "))}</div>`;
  }

  function renderQuestions() {
    const q = analysis.questions;
    $("qcount").textContent = q.length || "";
    $("p-questions").innerHTML = q.length
      ? `<p class="muted" style="margin-bottom:14px">Answer these to make the resume stronger. Only add what is true.</p><ol class="qlist">${q.map((x) => `<li>${escH(x)}</li>`).join("")}</ol>`
      : '<p class="empty">No questions. Every required skill is either shown or clearly missing.</p>';
  }

  // ---- Tracker
  let store = null;
  try { store = window.localStorage; } catch { store = null; }
  const T = J.tracker.createTracker(store, S.tracker);
  $("f-status").innerHTML = T.STATUSES.map((s) => `<option>${s}</option>`).join("");
  $("f-date").value = todayISO();

  function renderTracker() {
    const rows = T.list();
    const counts = T.counts();
    const max = Math.max(1, ...Object.values(counts));
    $("stages").innerHTML = T.STATUSES.map((s) => `<div class="stagerow ${s}"><span>${s}</span><div class="stagebar"><i style="width:${(counts[s] / max) * 100}%"></i></div><b>${counts[s]}</b></div>`).join("");
    const today = todayISO();
    $("tbody").innerHTML = rows.length ? rows.map((r) => `<tr data-id="${escH(r.id)}">
      <td data-l="Company"><div class="who"><b>${escH(r.company)}${r.sample ? '<span class="tag">sample</span>' : ""}</b><span>${escH(r.role)}</span></div></td>
      <td data-l="Stage"><select aria-label="Stage for ${escH(r.company)}" data-act="status">${T.STATUSES.map((s) => `<option${s === r.status ? " selected" : ""}>${s}</option>`).join("")}</select></td>
      <td data-l="Applied">${escH(fmtDate(r.date))}</td>
      <td data-l="Score">${r.score == null ? "" : escH(r.score)}</td>
      <td data-l="Next step" class="${r.next && r.next <= today && !["Offer", "Rejected"].includes(r.status) ? "due" : ""}">${escH(fmtDate(r.next))}</td>
      <td data-l="Notes" class="ev">${escH(r.notes)}</td>
      <td data-l=""><button class="del" type="button" data-act="del" aria-label="Remove ${escH(r.company)}">Remove</button></td></tr>`).join("")
      : '<tr><td colspan="7" class="empty">No applications yet. Add one above, or save the current match.</td></tr>';
    const hasSample = rows.some((r) => r.sample);
    $("samplerows").innerHTML = hasSample ? 'Rows marked sample are examples. <button class="link" type="button" id="clearsamples">Remove the samples</button>' : "";
    if (hasSample) $("clearsamples").addEventListener("click", () => { T.clearSamples(); renderTracker(); toast("Sample rows removed"); });
  }

  $("tbody").addEventListener("change", (e) => {
    const tr = e.target.closest("tr[data-id]");
    if (tr && e.target.dataset.act === "status") { T.update(tr.dataset.id, { status: e.target.value }); renderTracker(); }
  });
  $("tbody").addEventListener("click", (e) => {
    const tr = e.target.closest("tr[data-id]");
    if (!tr || e.target.dataset.act !== "del") return;
    const res = T.remove(tr.dataset.id);
    renderTracker();
    if (res) toast(`Removed ${res.row.company}`, () => { T.restore(res.row, res.index); renderTracker(); });
  });
  $("addform").addEventListener("submit", (e) => {
    e.preventDefault();
    const row = T.add({ company: $("f-company").value, role: $("f-role").value, status: $("f-status").value, date: $("f-date").value, next: $("f-next").value, notes: $("f-notes").value });
    for (const id of ["f-company", "f-role", "f-next", "f-notes"]) $(id).value = "";
    $("f-status").value = "Saved"; $("f-date").value = todayISO();
    renderTracker();
    toast(`Added ${row.company}`);
  });
  $("save").addEventListener("click", () => {
    if (!analysis) { toast("Paste a resume and a job post first"); return; }
    const row = T.add({ company: analysis.job.company || "Company", role: analysis.job.title || "Role", status: "Saved", date: todayISO(), score: analysis.score, notes: analysis.doNotClaim.length ? "Gaps: " + analysis.doNotClaim.slice(0, 4).join(", ") : "" });
    renderTracker();
    toast(`Saved ${row.company} to the tracker`);
  });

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

  // ---- Pricing and steps
  const PLANS = [
    { name: "Free", price: "₹0", per: "", blurb: "Try it on your next application.", items: ["3 tailored applications a month", "Match score and gap report", "Rule-based resume and cover letter drafts", "Tracker for up to 10 applications"], cta: "Use it above", href: "#tool" },
    { name: "Pro", price: "₹299", per: "/month", blurb: "For an active job search.", items: ["40 AI-tailored applications a month", "AI-written resume and cover letter, checked against your resume", "Answers to the gap questions built into the rewrite", "Word and PDF export, unlimited tracker", "Follow-up reminders by email"], cta: "Coming soon", hot: true },
    { name: "Pro yearly", price: "₹2,999", per: "/year", blurb: "Same as Pro, about two months free.", items: ["Everything in Pro", "Interview prep notes for each saved job", "Priority support"], cta: "Coming soon" },
  ];
  $("plans").innerHTML = PLANS.map((p) => `<div class="plan${p.hot ? " hot" : ""}">${p.hot ? '<span class="badge">Best for weekly applying</span>' : ""}
    <h3>${p.name}</h3><div class="price">${p.price}<small>${p.per}</small></div><p class="muted">${p.blurb}</p>
    <ul>${p.items.map((i) => `<li>${i}</li>`).join("")}</ul>
    ${p.href ? `<a class="btn" href="${p.href}">${p.cta}</a>` : `<button class="btn" type="button" disabled aria-disabled="true">${p.cta}</button>`}</div>`).join("");

  const STEPS = [
    ["Read the post", "Finds the required skills, main tasks, nice-to-haves and years asked for."],
    ["Map your resume", "Marks each one shown, named only, worth asking about, or missing."],
    ["Rewrite, honestly", "Puts the strongest bullets first in the post's own words. Adds nothing."],
    ["Track and follow up", "Saves each application with its score and the next date to act."],
  ];
  $("steps").innerHTML = STEPS.map(([b, s]) => `<li><b>${b}</b><span>${s}</span></li>`).join("");

  renderTracker();
  run();
  // Only answers when the page is served by server/server.mjs; elsewhere it fails quietly.
  if (typeof fetch === "function" && location.protocol.startsWith("http")) fetch("api/health").then((r) => (r.ok ? r.json() : null)).then((h) => { if (h && h.mode === "claude") { aiServer = true; aiGated = !!h.gated; setTab(tab); } }).catch(() => {});
}
