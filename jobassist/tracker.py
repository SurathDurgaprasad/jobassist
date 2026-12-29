"""Local application tracker: SQLite store, CSV/xlsx export, static HTML dashboard."""
from __future__ import annotations

import csv
import html
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

STATUSES = ["saved", "applied", "interviewing", "offer", "rejected", "withdrawn"]
FIELDS = ["id", "company", "role", "date_applied", "status", "next_follow_up", "match_score", "notes"]
DEFAULT_FOLLOW_UP_DAYS = 7


def _iso(d) -> str | None:
    if d is None or d == "":
        return None
    if isinstance(d, (date, datetime)):
        return d.strftime("%Y-%m-%d")
    return datetime.strptime(str(d), "%Y-%m-%d").strftime("%Y-%m-%d")


class Tracker:
    def __init__(self, db_path: str | Path):
        self.path = Path(db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS applications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                company TEXT NOT NULL,
                role TEXT NOT NULL,
                date_applied TEXT,
                status TEXT NOT NULL DEFAULT 'applied',
                next_follow_up TEXT,
                match_score INTEGER,
                notes TEXT NOT NULL DEFAULT ''
            )""")

    def _conn(self):
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        return conn

    @staticmethod
    def _validate(status=None, match_score=None):
        if status is not None and status not in STATUSES:
            raise ValueError(f"Unknown status '{status}'. Use one of: {', '.join(STATUSES)}")
        if match_score is not None and not 0 <= int(match_score) <= 100:
            raise ValueError("match_score must be between 0 and 100")

    def add(self, company: str, role: str, date_applied=None, status: str = "applied",
            next_follow_up=None, match_score: int | None = None, notes: str = "") -> int:
        if not company.strip() or not role.strip():
            raise ValueError("company and role are required")
        self._validate(status, match_score)
        applied = _iso(date_applied) or date.today().isoformat()
        follow = _iso(next_follow_up) or (datetime.strptime(applied, "%Y-%m-%d").date()
                                          + timedelta(days=DEFAULT_FOLLOW_UP_DAYS)).isoformat()
        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO applications (company, role, date_applied, status, next_follow_up, match_score, notes) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (company.strip(), role.strip(), applied, status, follow,
                 int(match_score) if match_score is not None else None, notes or ""))
            return int(cur.lastrowid)

    def get(self, app_id: int) -> dict:
        with self._conn() as c:
            row = c.execute("SELECT * FROM applications WHERE id = ?", (app_id,)).fetchone()
        if row is None:
            raise KeyError(f"No application with id {app_id}")
        return dict(row)

    def list(self, status: str | None = None) -> list[dict]:
        self._validate(status)
        q, args = "SELECT * FROM applications", ()
        if status:
            q, args = q + " WHERE status = ?", (status,)
        with self._conn() as c:
            return [dict(r) for r in c.execute(q + " ORDER BY date_applied DESC, id DESC", args)]

    def update(self, app_id: int, **fields) -> dict:
        self.get(app_id)
        allowed = {k: v for k, v in fields.items() if k in FIELDS[1:] and v is not None}
        self._validate(allowed.get("status"), allowed.get("match_score"))
        for k in ("date_applied", "next_follow_up"):
            if k in allowed:
                allowed[k] = _iso(allowed[k])
        if allowed:
            sets = ", ".join(f"{k} = ?" for k in allowed)
            with self._conn() as c:
                c.execute(f"UPDATE applications SET {sets} WHERE id = ?", (*allowed.values(), app_id))
        return self.get(app_id)

    def delete(self, app_id: int) -> dict:
        row = self.get(app_id)
        with self._conn() as c:
            c.execute("DELETE FROM applications WHERE id = ?", (app_id,))
        return row

    def due(self, today: date | None = None) -> list[dict]:
        t = (today or date.today()).isoformat()
        return [r for r in self.list() if r["next_follow_up"] and r["next_follow_up"] <= t
                and r["status"] in {"saved", "applied", "interviewing"}]

    def export_csv(self, path: str | Path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS)
            w.writeheader()
            for r in self.list():
                w.writerow({k: r.get(k) for k in FIELDS})
        return path

    def export_xlsx(self, path: str | Path) -> Path:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
        from openpyxl.utils import get_column_letter

        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        wb = Workbook()
        ws = wb.active
        ws.title = "Applications"
        ws.append(FIELDS)
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="12343B")
        for r in self.list():
            ws.append([r.get(k) for k in FIELDS])
        widths = [6, 28, 34, 14, 14, 16, 12, 40]
        for i, wdt in enumerate(widths, start=1):
            ws.column_dimensions[get_column_letter(i)].width = wdt
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        wb.save(str(path))
        return path

    def render_dashboard(self, path: str | Path, today: date | None = None) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(render_dashboard_html(self.list(), today or date.today()), encoding="utf-8")
        return path


def _fmt(d: str | None) -> str:
    if not d:
        return "—"
    return datetime.strptime(d, "%Y-%m-%d").strftime("%d %b %Y")


def render_dashboard_html(rows: list[dict], today: date) -> str:
    e = lambda v: html.escape("" if v is None else str(v))  # noqa: E731
    t = today.isoformat()
    counts = {s: sum(1 for r in rows if r["status"] == s) for s in STATUSES}
    line = ["saved", "applied", "interviewing", "offer"]
    closed = counts["rejected"] + counts["withdrawn"]
    active = {"saved", "applied", "interviewing"}
    due = sorted((r for r in rows if r["status"] in active and r["next_follow_up"] and r["next_follow_up"] <= t),
                 key=lambda r: r["next_follow_up"])

    stations = "".join(
        f'<li><button type="button" class="stop" data-filter="{s}" aria-pressed="false">'
        f'<span class="dot" aria-hidden="true"></span><span class="n">{counts[s]}</span>'
        f'<span class="s">{s.capitalize()}</span></button></li>' for s in line)
    branch = (f'<button type="button" class="stop branch" data-filter="closed" aria-pressed="false">'
              f'<span class="dot" aria-hidden="true"></span><span class="n">{closed}</span>'
              f'<span class="s">Closed</span></button>')

    if due:
        due_html = "<ul class='due-list'>" + "".join(
            f"<li class='{'overdue' if r['next_follow_up'] < t else 'today'}'>"
            f"<strong>{e(r['company'])}</strong> <span>{e(r['role'])}</span>"
            f"<em>{'Overdue since ' + _fmt(r['next_follow_up']) if r['next_follow_up'] < t else 'Due today'}</em></li>"
            for r in due) + "</ul>"
    else:
        due_html = "<p class='quiet'>Nothing to chase today. Next step: add a role with <code>jobassist track add</code>.</p>"

    def late(r):
        return r['status'] in active and r['next_follow_up'] and r['next_follow_up'] < t

    def score_cell(s):
        if s is None:
            return "<td class='num'>—</td>"
        return (f"<td class='num'><span class='meter' style='--v:{int(s)}' aria-hidden='true'></span>"
                f"<span>{int(s)}</span></td>")

    body = "".join(
        f"<tr data-status='{e(r['status'])}' data-group='{'closed' if r['status'] in ('rejected', 'withdrawn') else e(r['status'])}'>"
        f"<td>{e(r['company'])}</td><td>{e(r['role'])}</td><td class='date'>{_fmt(r['date_applied'])}</td>"
        f"<td><span class='tag {e(r['status'])}'>{e(r['status']).capitalize()}</span></td>"
        f"<td class='date {'late' if late(r) else ''}'>{_fmt(r['next_follow_up']) if r['status'] in active else '—'}{' (overdue)' if late(r) else ''}</td>"
        f"{score_cell(r['match_score'])}<td class='notes'>{e(r['notes'])}</td></tr>"
        for r in rows)
    if not rows:
        body = "<tr><td colspan='7' class='quiet'>No applications yet. Add one with <code>jobassist track add --company … --role …</code></td></tr>"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Job applications</title>
<style>
:root {{
  color-scheme:light dark;
  --ground:light-dark(#F4F8F6,#111C18); --paper:light-dark(#FFFFFF,#18261F); --wash:light-dark(#E9F1ED,#1E2F27);
  --ink:light-dark(#1D2A26,#E6EFEA); --muted:light-dark(#52615B,#A9BAB2); --line:light-dark(#D5E1DB,#2F443A);
  --sun:#F2A93B; --sunsoft:light-dark(#FDE9C4,#4A3712); --sunink:light-dark(#8F5300,#F6BD63);
  --missing:light-dark(#92293F,#F3A2B2); --missingbg:light-dark(#FBE6EB,#43202A);
  --text:"Alegreya Sans",system-ui,-apple-system,"Segoe UI",sans-serif;
}}
* {{ box-sizing:border-box; min-width:0; }}
body {{ margin:0; background:var(--ground); color:var(--ink); font:17px/1.55 var(--text); }}
main {{ max-width:1120px; margin:0 auto; padding:40px clamp(18px,3.5vw,40px) 64px; }}
header {{ display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:8px 24px; }}
.brand {{ display:flex; align-items:center; gap:12px; }}
.brand svg {{ flex:none; }}
h1 {{ font:800 2.6rem/1.05 var(--text); letter-spacing:-0.012em; margin:0; }}
h2 {{ font:700 1.35rem/1.3 var(--text); margin:40px 0 12px; }}
.stamp {{ color:var(--muted); margin:0; }}
.line {{ position:relative; display:flex; align-items:flex-start; gap:0; margin:36px 0 0; padding:0; list-style:none; }}
.line::before {{ content:""; position:absolute; left:14px; right:14px; top:13px; height:6px; background:var(--sun); border-radius:3px; }}
.line li {{ flex:1; position:relative; }}
.track {{ display:flex; align-items:flex-start; gap:28px; background:var(--paper); border:1px solid var(--line); border-radius:22px; padding:6px 22px 18px; margin-top:28px; }}
.track .line {{ flex:4; margin-top:22px; }}
.junction {{ flex:1; position:relative; margin-top:22px; padding-left:28px; border-left:6px dotted var(--line); }}
.stop {{ all:unset; cursor:pointer; display:flex; flex-direction:column; align-items:flex-start; gap:2px; padding:0 6px 4px; border-radius:10px; min-height:44px; }}
.stop:focus-visible {{ outline:3px solid var(--sunink); outline-offset:4px; }}
.dot {{ width:32px; height:32px; border-radius:50%; background:var(--paper); border:6px solid var(--sun); position:relative; z-index:1; }}
.branch .dot {{ border-color:var(--muted); }}
.stop[aria-pressed="true"] .dot {{ background:var(--ink); }}
.stop[aria-pressed="true"] .s {{ color:var(--ink); font-weight:700; }}
.n {{ font:800 2rem/1 var(--text); margin-top:8px; font-variant-numeric:tabular-nums; }}
.s {{ color:var(--muted); }}
.due-list {{ list-style:none; margin:0; padding:0; display:grid; gap:8px; }}
.due-list li {{ display:flex; flex-wrap:wrap; gap:4px 14px; align-items:baseline; background:var(--paper); padding:12px 16px; border:1px solid var(--line); border-left:8px solid var(--sun); border-radius:14px; }}
.due-list li.overdue {{ border-left-color:var(--missing); }}
.due-list em {{ font-style:normal; color:var(--muted); margin-left:auto; }}
.due-list li.overdue em {{ color:var(--missing); font-weight:700; }}
.quiet {{ color:var(--muted); }}
.table-wrap {{ overflow-x:auto; background:var(--paper); border:1px solid var(--line); border-radius:22px; }}
table {{ width:100%; border-collapse:collapse; min-width:760px; }}
th {{ text-align:left; font-weight:700; font-size:.95rem; color:var(--muted); padding:14px 16px; border-bottom:1px solid var(--line); }}
td {{ padding:14px 16px; border-bottom:1px solid var(--line); vertical-align:top; }}
tbody tr:last-child td {{ border-bottom:0; }}
td.date {{ white-space:nowrap; }}
td.num {{ white-space:nowrap; font-variant-numeric:tabular-nums; }}
.meter {{ display:inline-block; width:56px; height:8px; margin-right:8px; vertical-align:middle;
  background:linear-gradient(to right, var(--sun) calc(var(--v) * 1%), var(--wash) 0); border-radius:99px; }}
td.late {{ color:var(--missing); font-weight:700; }}
td.notes {{ color:var(--muted); max-width:28ch; font-style:italic; }}
.tag {{ display:inline-block; padding:2px 12px; border-radius:999px; border:1.5px solid var(--line); font-size:.92rem; font-weight:700; }}
.tag.interviewing, .tag.offer {{ background:var(--sunsoft); border-color:var(--sunink); color:var(--ink); }}
.tag.rejected, .tag.withdrawn {{ border-style:dashed; color:var(--muted); }}
tr[hidden] {{ display:none; }}
code {{ font-family:Consolas,monospace; font-size:.92em; }}
@media (max-width:720px) {{
  h1 {{ font-size:2rem; }}
  .track {{ flex-direction:column; gap:0; }}
  .junction {{ margin-top:20px; }}
  .n {{ font-size:1.5rem; }}
}}
@media (prefers-reduced-motion:no-preference) {{ .dot {{ transition:background-color .15s ease; }} }}
</style>
</head>
<body>
<main>
<header>
  <div class="brand"><svg width="34" height="34" viewBox="0 0 30 30" aria-hidden="true"><path d="M3 21a12 12 0 0 1 24 0" fill="none" stroke="#F2A93B" stroke-width="4" stroke-linecap="round"/><circle cx="15" cy="21" r="4.5" fill="#F2A93B"/><path d="M2 25h26" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"/></svg><h1>Job applications</h1></div>
  <p class="stamp">{len(rows)} tracked, as of {today.strftime('%d %b %Y')}</p>
</header>
<nav class="track" aria-label="Filter by status">
  <ol class="line">{stations}</ol>
  <div class="junction">{branch}</div>
</nav>
<h2>Follow up now</h2>
{due_html}
<h2 id="all">All applications</h2>
<div class="table-wrap">
<table aria-labelledby="all">
<thead><tr><th scope="col">Company</th><th scope="col">Role</th><th scope="col">Applied</th><th scope="col">Status</th><th scope="col">Next follow-up</th><th scope="col">Match</th><th scope="col">Notes</th></tr></thead>
<tbody>{body}</tbody>
</table>
</div>
<p class="quiet">Select a station to show only those applications; select it again to show all.</p>
</main>
<script>
(function () {{
  var stops = document.querySelectorAll('.stop');
  var rows = document.querySelectorAll('tbody tr[data-group]');
  stops.forEach(function (b) {{
    b.addEventListener('click', function () {{
      var on = b.getAttribute('aria-pressed') !== 'true';
      stops.forEach(function (o) {{ o.setAttribute('aria-pressed', 'false'); }});
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
      var f = on ? b.dataset.filter : null;
      rows.forEach(function (r) {{ r.hidden = f !== null && r.dataset.group !== f; }});
    }});
  }});
}})();
</script>
</body>
</html>
"""
