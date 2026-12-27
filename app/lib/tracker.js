/*
 * Application tracker kept in the visitor's own browser (localStorage).
 * Works without storage too: it then keeps rows in memory for the visit.
 */
(function (root) {
  "use strict";
  const KEY = "jobassist.tracker.v1";
  const STATUSES = ["Saved", "Applied", "Interview", "Offer", "Rejected"];

  function createTracker(storage, seed = []) {
    let mem = null;
    const read = () => {
      if (mem) return mem;
      try {
        const raw = storage && storage.getItem(KEY);
        mem = raw ? JSON.parse(raw) : null;
      } catch { mem = null; }
      if (!Array.isArray(mem)) mem = seed.map((r) => ({ ...r }));
      return mem;
    };
    const write = () => { try { storage && storage.setItem(KEY, JSON.stringify(mem)); } catch { /* storage full or blocked */ } };
    const id = () => "a" + Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
    const clean = (r) => ({
      id: r.id || id(),
      company: String(r.company || "").trim().slice(0, 80),
      role: String(r.role || "").trim().slice(0, 80),
      status: STATUSES.includes(r.status) ? r.status : "Saved",
      date: /^\d{4}-\d{2}-\d{2}$/.test(r.date || "") ? r.date : "",
      score: Number.isFinite(+r.score) && r.score !== "" && r.score !== null ? Math.max(0, Math.min(100, Math.round(+r.score))) : null,
      next: /^\d{4}-\d{2}-\d{2}$/.test(r.next || "") ? r.next : "",
      notes: String(r.notes || "").slice(0, 400),
      sample: !!r.sample,
    });
    return {
      STATUSES,
      list: () => read().slice(),
      add(r) { const row = clean(r); read().unshift(row); write(); return row; },
      update(idv, patch) { const rows = read(); const i = rows.findIndex((r) => r.id === idv); if (i < 0) return null; rows[i] = clean({ ...rows[i], ...patch, id: idv }); write(); return rows[i]; },
      remove(idv) { const rows = read(); const i = rows.findIndex((r) => r.id === idv); if (i < 0) return null; const [row] = rows.splice(i, 1); write(); return { row, index: i }; },
      restore(row, index) { const rows = read(); rows.splice(Math.min(index, rows.length), 0, row); write(); },
      clearSamples() { mem = read().filter((r) => !r.sample); write(); },
      counts() { const c = Object.fromEntries(STATUSES.map((s) => [s, 0])); read().forEach((r) => c[r.status]++); return c; },
    };
  }

  const api = { createTracker, STATUSES, KEY };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.JobAssist = Object.assign(root.JobAssist || {}, { tracker: api });
})(typeof self !== "undefined" ? self : this);
