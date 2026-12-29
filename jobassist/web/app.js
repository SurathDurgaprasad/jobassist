/* JobAssist page logic. All analysis runs in the Python engine behind /api (jobassist/web.py);
   this file only sends the text and draws the answers. */
{
  const $ = (id) => document.getElementById(id);
  const escH = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const todayISO = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
  const fmtDate = (iso) => { if (!iso) return ""; const [y, m, d] = iso.split("-").map(Number); return new Date(y, m - 1, d).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" }); };
  const STATE = { met: ["shown", "Met"], "partially met": ["listed", "Partly met"], missing: ["missing", "Missing"] };
  const KIND = { required: "Required", "nice-to-have": "Nice to have", education: "Education" };

  async function api(path, opts = {}) {
    const r = await fetch(path, { ...opts, headers: { "content-type": "application/json", ...(opts.headers || {}) } });
    const j = await r.json().catch(() => ({ error: "The server sent an unexpected answer." }));
    if (!r.ok) throw Object.assign(new Error(j.error || "Request failed"), { data: j, status: r.status });
    return j;
  }

  let health = { mode: "free", gated: false, tracker: false };
  let analysis = null, docs = null, mode = "rule", tab = "report", sample = null, seq = 0;
  $("ticks").innerHTML = Array.from({ length: 21 }, () => "<b></b>").join("");

  // ---- Inputs
  const resumeEl = $("resume"), jobEl = $("job");
  let timer = null;
  const schedule = () => { clearTimeout(timer); timer = setTimeout(run, 500); };
  resumeEl.addEventListener("input", schedule);
  jobEl.addEventListener("input", schedule);
  $("check").addEventListener("click", run);
  document.querySelectorAll("[data-clear]").forEach((b) => b.addEventListener("click", () => { const el = $(b.dataset.clear); el.value = ""; el.dispatchEvent(new Event("input", { bubbles: true })); el.focus(); }));
  $("loadsample").addEventListener("click", async () => {
    try { sample = sample || await api("api/sample"); } catch (e) { toast(e.message); return; }
    resumeEl.value = sample.resume; jobEl.value = sample.job; run();
  });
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
    $("modebar").hidden = !(health.mode === "llm" && (t === "resume" || t === "letter"));
    $("codewrap").hidden = !(health.gated && mode === "ai");
  }
  document.querySelectorAll("[data-mode]").forEach((b) => b.addEventListener("click", () => {
    mode = b.dataset.mode;
    document.querySelectorAll("[data-mode]").forEach((x) => x.setAttribute("aria-pressed", String(x.dataset.mode === mode)));
    setTab(tab);
    if (mode === "ai" && health.gated && !$("accesscode").value.trim()) { $("accesscode").focus(); return; }
    generate();
  }));
  $("accesscode").addEventListener("change", () => { if (mode === "ai") generate(); });
  document.querySelectorAll("[data-copy]").forEach((b) => b.addEventListener("click", async () => {
    try { await navigator.clipboard.writeText($(b.dataset.copy).textContent); toast("Copied"); }
    catch { toast("Copy was blocked here. Select the text and copy it yourself."); }
  }));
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
  function clearOut(msg) {
    analysis = null; docs = null;
    $("score").textContent = "0"; $("label").textContent = msg; $("jobline").textContent = "";
    $("chips").innerHTML = ""; $("pointer").style.left = "0%";
    $("p-report").innerHTML = '<p class="empty">The report shows here once both boxes have text.</p>';
    for (const id of ["resumeout", "letterout"]) $(id).textContent = "";
    for (const id of ["changes", "lettercheck", "p-questions", "qcount"]) $(id).innerHTML = "";
  }
  async function run() {
    $("resumecount").textContent = resumeEl.value.length ? resumeEl.value.split(/\s+/).filter(Boolean).length + " words" : "";
    $("jobcount").textContent = jobEl.value.length ? jobEl.value.split(/\s+/).filter(Boolean).length + " words" : "";
    if (resumeEl.value.trim().length < 40 || jobEl.value.trim().length < 40) { clearOut("Paste a resume and a job post"); setTab(tab); return; }
    const my = ++seq;
    try {
      const a = await api("api/analyze", { method: "POST", body: body() });
      if (my !== seq) return;
      analysis = a;
      renderReadout(); renderReport(); renderTodo(); setTab(tab);
      generate();
    } catch (e) {
      if (my === seq) { clearOut("Could not read this text"); $("p-report").innerHTML = `<p class="empty">${escH(e.message)}</p>`; }
    }
  }

  async function generate() {
    if (!analysis) return;
    const my = seq, ai = mode === "ai";
    $("resumeout").textContent = ai ? "Polishing with AI..." : "Writing...";
    $("letterout").textContent = "";
    try {
      const d = await api("api/generate", { method: "POST", body: body({ llm: ai }),
        headers: ai && health.gated ? { "x-access-code": $("accesscode").value.trim() } : {} });
      if (my !== seq) return;
      docs = d;
      $("resumeout").textContent = d.resume_md;
      $("letterout").textContent = d.letter;
      $("changes").innerHTML = guardNote(d.guard.tailored_resume, d.source);
      $("lettercheck").innerHTML = guardNote(d.guard.cover_letter, d.source) + `<div class="note">${d.letter_words} words.</div>`;
    } catch (e) {
      if (my !== seq) return;
      docs = null;
      const list = (e.data && e.data.unsupported || []).map((c) => `${c.kind}: ${c.text}`);
      $("resumeout").textContent = ""; $("letterout").textContent = "";
      const msg = `<div class="note bad">${escH(e.message)}${list.length ? `<br>Not in your resume: ${escH(list.join(", "))}` : ""}</div>`;
      $("changes").innerHTML = msg; $("lettercheck").innerHTML = msg;
      if (ai) { mode = "rule"; document.querySelectorAll("[data-mode]").forEach((x) => x.setAttribute("aria-pressed", String(x.dataset.mode === "rule"))); setTab(tab); toast(e.message); }
    }
  }

  const guardNote = (g, source) => g.ok
    ? `<div class="note good">Fact guard: ${g.checked_claims} claims checked (employers, titles, dates, numbers, skills, degrees). Every one is in your resume.${source === "llm" ? " AI-polished wording." : ""}</div>`
    : `<div class="note bad">Check before sending. Not found in your resume: ${escH(g.unsupported.map((c) => c.text).join(", "))}</div>`;

  function renderReadout() {
    const a = analysis, c = a.counts;
    $("score").textContent = a.score;
    $("label").textContent = a.gaps.length ? a.label : "No requirements found in the job post";
    $("jobline").textContent = [a.job.title, a.job.company].filter(Boolean).join(" at ");
    $("pointer").style.left = Math.max(0, Math.min(100, a.score)) + "%";
    const chip = (n, label, color) => `<span class="chip"><i style="background:${color}"></i>${n} ${label}</span>`;
    $("chips").innerHTML = chip(c.met, "met", "#5fd38a") + chip(c["partially met"], "partly met", "#f2b544") + chip(c.missing, "missing", "#ff8a80");
  }

  function renderReport() {
    const a = analysis;
    const comps = a.components.map((c) => `<tr><td data-l="Part"><b>${escH(c.label)}</b></td><td data-l="Weight">${c.weight}</td>
      <td data-l="Score">${c.applicable ? Math.round(c.ratio * 100) + "%" : "n/a"}</td><td data-l="Points">${c.applicable ? c.points.toFixed(1) : "-"}</td>
      <td data-l="Why" class="ev">${escH(c.detail)}${c.applicable ? "" : " (weight shared out)"}</td></tr>`).join("");
    const rows = a.gaps.map((g) => { const [cls, txt] = STATE[g.status] || ["ask", g.status]; return `<tr>
      <td data-l="Requirement"><b>${escH(g.requirement)}</b></td>
      <td data-l="Type" class="kind">${KIND[g.kind] || escH(g.kind)}</td>
      <td data-l="State"><span class="state s-${cls}"><i></i>${txt}</span></td>
      <td data-l="Evidence" class="ev">${g.evidence ? "&ldquo;" + escH(g.evidence) + "&rdquo;" : ""}</td>
      <td data-l="What to do">${escH(g.suggestion)}</td></tr>`; }).join("");
    const req = a.gaps.filter((g) => g.kind === "required");
    $("p-report").innerHTML = `
      <div class="summary">
        <div class="stat"><b>${a.score}</b><span>match score</span></div>
        <div class="stat"><b>${req.filter((g) => g.status === "met").length} of ${req.length}</b><span>requirements met</span></div>
        <div class="stat"><b>${a.counts.missing}</b><span>not on your resume</span></div>
      </div>
      <table class="stack"><thead><tr><th>Part</th><th>Weight</th><th>Score</th><th>Points</th><th>Why</th></tr></thead><tbody>${comps}</tbody></table>
      ${a.gaps.length ? `<table class="stack"><thead><tr><th>Requirement</th><th>Type</th><th>State</th><th>Evidence in your resume</th><th>What to do</th></tr></thead><tbody>${rows}</tbody></table>` : ""}
      ${a.do_not_claim.length ? `<div class="note bad"><b>Do not claim:</b> ${escH(a.do_not_claim.join("; "))}. Nothing on your resume shows these. If you have done them, add a true bullet first.</div>` : ""}`;
  }

  function renderTodo() {
    const todo = analysis.gaps.filter((g) => g.status !== "met");
    $("qcount").textContent = todo.length || "";
    $("p-questions").innerHTML = todo.length
      ? `<p class="muted" style="margin-bottom:14px">Only add what is true.</p><ol class="qlist">${todo.map((g) => `<li><b>${escH(g.requirement)}</b>: ${escH(g.suggestion)}</li>`).join("")}</ol>`
      : '<p class="empty">Nothing to do. Every requirement is met.</p>';
  }

  // ---- Tracker (local app only: the SQLite tracker of `jobassist track`)
  let statuses = [];
  async function loadTracker() {
    const t = await api("api/tracker");
    statuses = t.statuses;
    const counts = Object.fromEntries(statuses.map((s) => [s, t.rows.filter((r) => r.status === s).length]));
    const max = Math.max(1, ...Object.values(counts));
    $("stages").innerHTML = statuses.map((s) => `<div class="stagerow ${s}"><span>${s}</span><div class="stagebar"><i style="width:${(counts[s] / max) * 100}%"></i></div><b>${counts[s]}</b></div>`).join("");
    const today = todayISO();
    $("tbody").innerHTML = t.rows.length ? t.rows.map((r) => `<tr data-id="${r.id}">
      <td data-l="Company"><div class="who"><b>${escH(r.company)}</b><span>${escH(r.role)}</span></div></td>
      <td data-l="Stage"><select aria-label="Stage for ${escH(r.company)}" data-act="status">${statuses.map((s) => `<option${s === r.status ? " selected" : ""}>${s}</option>`).join("")}</select></td>
      <td data-l="Applied">${escH(fmtDate(r.date_applied))}</td>
      <td data-l="Score">${r.match_score == null ? "" : escH(r.match_score)}</td>
      <td data-l="Next step" class="${r.next_follow_up && r.next_follow_up <= today && ["saved", "applied", "interviewing"].includes(r.status) ? "due" : ""}">${escH(fmtDate(r.next_follow_up))}</td>
      <td data-l="Notes" class="ev">${escH(r.notes)}</td>
      <td data-l=""><button class="del" type="button" data-act="del" aria-label="Remove ${escH(r.company)}">Remove</button></td></tr>`).join("")
      : '<tr><td colspan="7" class="empty">No applications yet. Add one above, or save the current match.</td></tr>';
    if (!$("f-status").options.length) { $("f-status").innerHTML = statuses.map((s) => `<option>${s}</option>`).join(""); $("f-status").value = "saved"; }
  }
  const trackerError = (e) => toast(e.message);
  $("tbody").addEventListener("change", (e) => {
    const tr = e.target.closest("tr[data-id]");
    if (tr && e.target.dataset.act === "status") api(`api/tracker/${tr.dataset.id}`, { method: "POST", body: JSON.stringify({ status: e.target.value }) }).then(loadTracker, trackerError);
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

  // ---- Pricing and steps (proposed prices; payments are not switched on)
  const PLANS = [
    { name: "Free", price: "₹0", per: "", blurb: "Try it on your next application.", items: ["3 tailored applications a month", "Match score and gap report", "Rule-based resume and cover letter drafts", "Word download of the tailored resume"], cta: "Use it above", href: "#tool" },
    { name: "Pro", price: "₹299", per: "/month", blurb: "For an active job search.", items: ["40 AI-polished applications a month", "Every AI draft checked by the fact guard against your resume", "Application tracker with follow-up dates", "Follow-up reminders by email"], cta: "Coming soon", hot: true },
    { name: "Pro yearly", price: "₹2,999", per: "/year", blurb: "Same as Pro, about two months free.", items: ["Everything in Pro", "Interview prep notes for each saved job", "Priority support"], cta: "Coming soon" },
  ];
  $("plans").innerHTML = PLANS.map((p) => `<div class="plan${p.hot ? " hot" : ""}">${p.hot ? '<span class="badge">Best for weekly applying</span>' : ""}
    <h3>${p.name}</h3><div class="price">${p.price}<small>${p.per}</small></div><p class="muted">${p.blurb}</p>
    <ul>${p.items.map((i) => `<li>${i}</li>`).join("")}</ul>
    ${p.href ? `<a class="btn" href="${p.href}">${p.cta}</a>` : `<button class="btn" type="button" disabled aria-disabled="true">${p.cta}</button>`}</div>`).join("");

  const STEPS = [
    ["Read the post", "Finds the required and nice-to-have skills, years, education, seniority and domain."],
    ["Map your resume", "Marks each requirement met, partly met or missing, with the exact resume line as evidence."],
    ["Rewrite, honestly", "Puts the most relevant bullets first in the post's own words. A fact guard blocks any claim the resume does not support."],
    ["Track and follow up", "Saves each application with its score and the next date to act (in the app on your computer)."],
  ];
  $("steps").innerHTML = STEPS.map(([b, s]) => `<li><b>${b}</b><span>${s}</span></li>`).join("");

  // ---- Start
  clearOut("Paste a resume and a job post");
  api("api/health").then((h) => {
    health = h;
    for (const id of ["tracker", "navtracker", "save"]) $(id).hidden = !h.tracker;
    if (h.tracker) loadTracker().catch(trackerError);
    setTab(tab);
  }).catch(() => toast("The server is not answering. Start it with: python -m jobassist serve"));
  $("loadsample").click();
}
