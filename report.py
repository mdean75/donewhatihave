"""
report.py — Daily digest HTML for Claude Code sessions.
Layout: Act 1 (Story) → Act 2 (Journey) → Act 3 (Evidence)
  Act 1: Header → Narrative → KPIs → ROI
  Act 2: How I Collaborated → What Got Built → Skills Augmented → When I Worked
  Act 3: What Got Accomplished → By the Numbers → Estimation Evidence
"""
import os
from datetime import datetime, timezone
from harvest import compute_elapsed_minutes


def _utc_to_local(ts: str) -> datetime:
    dt = datetime.strptime(ts[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    return dt.astimezone()


C = {
    "bg":        "#f0f2f5",
    "card":      "#ffffff",
    "border":    "#dde1e7",
    "accent":    "#0078d4",
    "accent_dk": "#005a9e",
    "accent_lt": "#e8f2fb",
    "text":      "#1b1f23",
    "muted":     "#6a737d",
    "subtle":    "#f7f9fc",
    "green":     "#1a7f37",
    "green_lt":  "#dff6dd",
    "orange":    "#e65100",
    "orange_lt": "#fff3e0",
}

DOMAIN_PILL = ("background:#fff3e0;color:#e65100;padding:2px 8px;border-radius:9px;"
               "font-size:11px;font-weight:600;display:inline-block;margin:2px 3px 2px 0;"
               "white-space:nowrap")
TECH_PILL   = ("background:#e3f2fd;color:#1565c0;padding:2px 8px;border-radius:9px;"
               "font-size:11px;font-weight:600;display:inline-block;margin:2px 3px 2px 0;"
               "white-space:nowrap")


def _pills(domain: list, tech: list) -> str:
    out = [f'<span style="{DOMAIN_PILL}">{s}</span>' for s in domain]
    out += [f'<span style="{TECH_PILL}">{s}</span>' for s in tech]
    return "".join(out)


def _fmt_h(h: float) -> str:
    if h <= 0:      return "—"
    if h < 1:       return f"{int(round(h * 60))}m"
    if h == int(h): return f"{int(h)}h"
    return f"{h:.1f}h"


def _fmt_ms(ms: int) -> str:
    if not ms:
        return "—"
    s = ms // 1000
    if s < 60:
        return f"{s}s"
    return f"{s // 60}m {s % 60}s"


HOURLY_RATE = 72        # $/hr — blended professional services rate (conservative)
CLAUDE_MONTHLY = int(os.environ.get("WHATIDID_MONTHLY_COST", "20"))  # override if you pay more


def _kpi_card(value: str, label: str, sub: str = "") -> str:
    return f"""
    <td style="padding:6px;width:20%;vertical-align:top">
      <div style="background:{C['card']};border:1px solid {C['border']};border-radius:10px;
                  padding:16px 10px;text-align:center;height:80px;
                  box-shadow:0 1px 4px rgba(0,0,0,0.06)">
        <div style="font-size:26px;font-weight:700;color:{C['accent']};line-height:1;
                    letter-spacing:-0.5px">{value}</div>
        <div style="font-size:9px;font-weight:700;color:{C['muted']};text-transform:uppercase;
                    letter-spacing:0.8px;margin-top:6px;line-height:1.3">{label}</div>
        {f'<div style="font-size:10px;color:{C["muted"]};margin-top:3px;line-height:1.3">{sub}</div>' if sub else ""}
      </div>
    </td>"""


def _aggregate_time(analysis: dict) -> tuple[float, float]:
    """Return (total_active_hours, total_human_hours) aggregated across all session metrics."""
    total_active_min = 0.0
    seen: set = set()
    for key, m in analysis.get("session_metrics", {}).items():
        if isinstance(m, str):
            continue
        if "|" in key:
            _date, proj = key.split("|", 1)
            canon = (_date, proj.replace("\\", "/").split("/")[-1].lower().strip().replace(" ", "-"))
        else:
            canon = (key,)
        if canon in seen:
            continue
        seen.add(canon)
        total_active_min += m.get("active_minutes", 0)
    goals = analysis.get("goals", [])
    total_human_h = sum(g.get("human_hours", 0) for g in goals)
    return total_active_min / 60, total_human_h


def _impact_hero(analysis: dict, target_date: str) -> str:
    """Top-of-report hero block: the two numbers that matter for AI productivity reporting."""
    active_h, human_h = _aggregate_time(analysis)

    if active_h <= 0 or human_h <= 0:
        return ""

    speed_x    = human_h / active_h
    saved_h    = human_h - active_h
    n_sessions = analysis.get("sessions_count", 0)
    projects   = analysis.get("projects", [])
    n_projects = len(projects)
    method     = analysis.get("analysis_method", "ai")

    active_str = _fmt_h(active_h)
    human_str  = _fmt_h(human_h)
    saved_str  = _fmt_h(saved_h)
    speed_str  = f"{speed_x:.1f}×"

    method_note = (
        "Estimated by AI analysis of full session transcripts, calibrated against "
        "peer-reviewed LLM productivity research (Cambon et al. 2023, Peng et al. 2023)."
        if method == "ai" else
        "Estimated using heuristic formula (AI analysis unavailable). "
        "Re-run with --refresh for AI-calibrated results."
    )
    method_color = C["muted"] if method == "ai" else C["orange"]

    saved_color = C["green"] if saved_h > 0 else C["muted"]

    return f"""
  <tr>
    <td style="padding:0;border-left:1px solid {C['border']};border-right:1px solid {C['border']}">
      <table width="100%" cellpadding="0" cellspacing="0"
             style="border-collapse:collapse">

        <!-- header bar -->
        <tr>
          <td colspan="3" bgcolor="#0f172a"
              style="background:linear-gradient(135deg,#0f172a,#1e293b);
                     padding:12px 24px 10px;text-align:center">
            <div style="font-size:9px;font-weight:700;text-transform:uppercase;
                        letter-spacing:1.8px;color:rgba(255,255,255,0.5)">
              AI Productivity Impact &nbsp;·&nbsp; {target_date}
            </div>
          </td>
        </tr>

        <!-- three-column metric row -->
        <tr>
          <!-- left: time in Claude -->
          <td style="width:33%;background:#ffffff;padding:20px 16px 16px;
                     text-align:center;border-right:1px solid {C['border']}">
            <div style="font-size:9px;font-weight:700;text-transform:uppercase;
                        letter-spacing:1.2px;color:{C['muted']};margin-bottom:8px">
              Time in Claude
            </div>
            <div style="font-size:36px;font-weight:800;color:{C['text']};
                        line-height:1;letter-spacing:-1px">
              {active_str}
            </div>
            <div style="font-size:11px;color:{C['muted']};margin-top:6px">
              actual working time
            </div>
          </td>

          <!-- center: speed multiplier -->
          <td style="width:34%;background:{C['accent']};padding:20px 16px 16px;
                     text-align:center">
            <div style="font-size:9px;font-weight:700;text-transform:uppercase;
                        letter-spacing:1.2px;color:rgba(255,255,255,0.65);margin-bottom:8px">
              Speed Multiplier
            </div>
            <div style="font-size:52px;font-weight:900;color:#ffffff;
                        line-height:1;letter-spacing:-2px">
              {speed_str}
            </div>
            <div style="font-size:11px;color:rgba(255,255,255,0.7);margin-top:6px">
              faster than unassisted
            </div>
          </td>

          <!-- right: work equivalent -->
          <td style="width:33%;background:#ffffff;padding:20px 16px 16px;
                     text-align:center;border-left:1px solid {C['border']}">
            <div style="font-size:9px;font-weight:700;text-transform:uppercase;
                        letter-spacing:1.2px;color:{C['muted']};margin-bottom:8px">
              Work Equivalent
            </div>
            <div style="font-size:36px;font-weight:800;color:{C['text']};
                        line-height:1;letter-spacing:-1px">
              {human_str}
            </div>
            <div style="font-size:11px;color:{C['muted']};margin-top:6px">
              without AI assistance
            </div>
          </td>
        </tr>

        <!-- time saved bar -->
        <tr>
          <td colspan="3"
              style="background:{C['green_lt']};padding:10px 24px;text-align:center;
                     border-top:1px solid {C['border']}">
            <span style="font-size:13px;font-weight:700;color:{saved_color}">
              {saved_str} saved
            </span>
            <span style="font-size:11px;color:{C['muted']};margin:0 10px">&middot;</span>
            <span style="font-size:11px;color:{C['muted']}">
              {n_sessions} session{'s' if n_sessions != 1 else ''}
              across {n_projects} project{'s' if n_projects != 1 else ''}
            </span>
          </td>
        </tr>

        <!-- methodology footnote -->
        <tr>
          <td colspan="3"
              style="background:{C['subtle']};padding:7px 24px;
                     border-top:1px solid {C['border']}">
            <span style="font-size:9px;color:{method_color}">
              &#128202; <em>{method_note}</em>
            </span>
          </td>
        </tr>

      </table>
    </td>
  </tr>"""


def _kpi_section(goals: list, analysis: dict, n_sessions: int, total_prs: int = 0, total_commits: int = 0) -> str:
    active_h, total_human_h = _aggregate_time(analysis)
    active_days = max(1, len(analysis.get("active_dates", ["x"])))

    total_tool_invocations = 0
    seen: set = set()
    for key, m in analysis.get("session_metrics", {}).items():
        if isinstance(m, str):
            continue
        if "|" in key:
            _date, proj = key.split("|", 1)
            canon = (_date, proj.replace("\\", "/").split("/")[-1].lower().strip().replace(" ", "-"))
        else:
            canon = (key,)
        if canon in seen:
            continue
        seen.add(canon)
        total_tool_invocations += m.get("tool_invocations", 0)

    h_str = _fmt_h(total_human_h)
    effort_sub = (f'<a href="#evidence-hdr" style="color:{C["accent"]};'
                  f'text-decoration:none;font-size:9px" onclick="toggleDetail(\'evidence\');'
                  f'return false;">see evidence &#9656;</a>')

    active_str = _fmt_h(active_h)
    active_sub = f"{active_days} active day{'s' if active_days != 1 else ''}"

    tools_val = f"{total_tool_invocations:,}" if total_tool_invocations else "—"
    tools_sub = f"{n_sessions} session{'s' if n_sessions != 1 else ''}"

    n_files = len(analysis.get("files_modified", []))
    files_val = str(n_files) if n_files else "—"
    files_sub = "files modified"

    return f"""
  <tr>
    <td style="background:{C['bg']};padding:12px 24px;
               border-left:1px solid {C['border']};border-right:1px solid {C['border']}">
      <table width="100%" cellpadding="0" cellspacing="0">
        <tr>
          {_kpi_card(h_str, "Work Equivalent<br>(no AI)", effort_sub)}
          {_kpi_card(active_str, "Time in<br>Claude", active_sub)}
          {_kpi_card(tools_val, "Tool<br>Invocations", tools_sub)}
          {_kpi_card(files_val, "Files<br>Modified", files_sub)}
        </tr>
      </table>
    </td>
  </tr>"""


def _leverage_banner(goals: list, analysis: dict) -> str:
    """ROI banner: professional services equivalent vs Claude subscription cost."""
    total_human_h = sum(g.get("human_hours", 0) for g in goals)
    human_value   = total_human_h * HOURLY_RATE
    seat_cost     = CLAUDE_MONTHLY
    leverage      = round(human_value / seat_cost) if seat_cost > 0 else 0

    if leverage <= 0:
        return ""

    return f"""
  <tr>
    <td style="padding:0;border-left:1px solid {C['border']};border-right:1px solid {C['border']}">
      <table width="100%" cellpadding="0" cellspacing="0" bgcolor="{C['green']}"
             style="background:linear-gradient(135deg,{C['green']},#15803d);border-collapse:collapse">
        <tr>
          <td bgcolor="{C['green']}" style="padding:18px 24px 6px;text-align:center">
            <div style="font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:1.5px;
                        color:rgba(255,255,255,0.65);margin-bottom:6px">Return on Claude Investment</div>
            <div style="font-size:44px;font-weight:800;color:#ffffff;line-height:1;
                        letter-spacing:-2px">{leverage:,}&times;</div>
          </td>
        </tr>
        <tr>
          <td bgcolor="#1a7f37" style="padding:4px 24px 14px">
            <table width="100%" cellpadding="0" cellspacing="0">
              <tr>
                <td style="width:50%;text-align:center;padding:8px 8px;
                           border-right:1px solid rgba(255,255,255,0.2)">
                  <div style="font-size:10px;font-weight:700;text-transform:uppercase;
                              letter-spacing:0.8px;color:rgba(255,255,255,0.55)">Professional Services<br>Equivalent</div>
                  <div style="font-size:18px;font-weight:700;color:#fff;margin-top:4px">
                    ${human_value:,.0f}</div>
                  <div style="font-size:11px;color:rgba(255,255,255,0.7);margin-top:2px">
                    {total_human_h:.0f}h @ ${HOURLY_RATE}/hr</div>
                </td>
                <td style="width:50%;text-align:center;padding:8px 8px">
                  <div style="font-size:10px;font-weight:700;text-transform:uppercase;
                              letter-spacing:0.8px;color:rgba(255,255,255,0.55)">Claude Pro<br>Cost</div>
                  <div style="font-size:18px;font-weight:700;color:#fff;margin-top:4px">
                    ${seat_cost}/mo</div>
                  <div style="font-size:11px;color:rgba(255,255,255,0.7);margin-top:2px">
                    Claude Pro · set WHATIDID_MONTHLY_COST to override</div>
                </td>
              </tr>
            </table>
          </td>
        </tr>
      </table>
    </td>
  </tr>"""


def _what_i_work_on(goals: list, sessions: list, project_label_map: dict = None) -> str:
    """Section: 'What Got Produced' — deliverable files categorized."""
    import re

    if project_label_map is None:
        project_label_map = {}

    file_categories = {
        "Scripts":        {"icon": "&#128187;", "extensions": {".py", ".js", ".ts", ".sh", ".ps1", ".go", ".rs"}},
        "Reports":        {"icon": "&#128202;", "extensions": {".html"}},
        "Documents":      {"icon": "&#128196;", "extensions": {".md", ".txt", ".docx", ".pdf"}},
        "Data & Config":  {"icon": "&#9881;",   "extensions": {".json", ".yaml", ".yml", ".toml", ".env", ".gitignore", ".cfg"}},
        "Notebooks":      {"icon": "&#128210;", "extensions": {".ipynb"}},
    }

    all_files: dict = {}
    for s in sessions:
        raw_proj = s.get("project", "")
        proj = project_label_map.get(raw_proj, raw_proj)
        for f in s.get("code_changes", {}).get("filesModified", []):
            fname = f.replace("\\", "/").split("/")[-1]
            all_files.setdefault(fname, proj)
        for f in s.get("files_touched", []):
            fname = f.replace("\\", "/").split("/")[-1]
            all_files.setdefault(fname, proj)

    if not all_files:
        return ""

    counts: dict = {k: [] for k in file_categories}
    for fname in sorted(all_files.keys()):
        ext = "." + fname.rsplit(".", 1)[-1].lower() if "." in fname else ""
        if fname.lower() == ".gitignore":
            ext = ".gitignore"
        for cat, info in file_categories.items():
            if ext in info["extensions"]:
                counts[cat].append((fname, all_files[fname]))
                break

    total_files = len(all_files)

    cells = ""
    for cat, info in file_categories.items():
        c = len(counts[cat])
        if c <= 0:
            continue
        cells += (
            f'<td style="padding:8px 12px;text-align:center;vertical-align:top">'
            f'<div style="font-size:24px;font-weight:700;color:{C["accent"]};line-height:1">{c}</div>'
            f'<div style="font-size:10px;font-weight:600;color:{C["muted"]};margin-top:4px;'
            f'text-transform:uppercase;letter-spacing:0.5px">{info["icon"]} {cat}</div>'
            f'</td>'
        )

    file_list_rows = ""
    for cat, info in file_categories.items():
        if not counts[cat]:
            continue
        fnames = ", ".join(
            f'<span style="font-size:10px;color:{C["accent"]};font-weight:500">{proj}</span>'
            f'<span style="font-size:10px;color:{C["muted"]}">/{fn}</span>'
            for fn, proj in counts[cat]
        )
        file_list_rows += (
            f'<tr><td style="padding:4px 0;font-size:10px;font-weight:600;'
            f'color:{C["muted"]};white-space:nowrap;vertical-align:top;width:100px">'
            f'{info["icon"]} {cat}</td>'
            f'<td style="padding:4px 8px;font-size:10px;color:{C["text"]}">{fnames}</td></tr>'
        )

    return f"""
  <tr>
    <td style="background:{C['card']};padding:0;
               border-left:1px solid {C['border']};border-right:1px solid {C['border']}">
      <table width="100%" cellpadding="0" cellspacing="0"><tr><td bgcolor="#24292f" style="background:linear-gradient(135deg,#24292f,#1b1f23);padding:10px 24px">
        <div style="font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:1px;
                    color:rgba(255,255,255,0.7)">What Got Produced</div>
        <div style="font-size:11px;color:rgba(255,255,255,0.5);margin-top:2px">
          Artifacts created and skills augmented to produce them</div>
      </td></tr></table>
      <div style="padding:14px 24px 18px">
        <div style="font-size:11px;color:{C['muted']};margin-bottom:10px">
          <strong style="color:{C['text']}">{total_files} files</strong> created or modified</div>
        <table cellpadding="0" cellspacing="0">
          <tr>{cells}</tr>
        </table>
        <div id="deliverables-detail-hdr" style="cursor:pointer;padding:6px 0 0;margin-top:6px"
             onclick="toggleDetail('deliverables-detail')">
          <span id="deliverables-detail-arrow" style="font-size:10px;color:{C['accent']};margin-right:5px">&#9654;</span>
          <span style="font-size:10px;font-weight:600;color:{C['accent']}">Show file names</span>
        </div>
        <div id="deliverables-detail-tasks" style="display:none;margin-top:6px">
          <table cellpadding="0" cellspacing="0" width="100%">{file_list_rows}</table>
        </div>
      </div>
    </td>
  </tr>"""


def _daily_activity_detail(sessions: list) -> str:
    """GitHub-style heatmap grid: rows=days, columns=time periods, color=intensity."""
    from datetime import datetime as _dt
    from collections import defaultdict

    PERIODS = [
        ("Early Morning", "5–9am",   5,  9),
        ("Morning",       "9am–12pm", 9, 12),
        ("Afternoon",     "12–5pm", 12, 17),
        ("Evening",       "5–9pm",  17, 21),
        ("Night",         "9pm–5am", 21, 29),
    ]

    def _period_idx(hour: int) -> int:
        if 5 <= hour < 9:   return 0
        if 9 <= hour < 12:  return 1
        if 12 <= hour < 17: return 2
        if 17 <= hour < 21: return 3
        return 4

    day_periods: dict = defaultdict(lambda: [0] * 5)
    for s in sessions:
        for msg in s.get("messages", []):
            ts = msg.get("timestamp", "")
            if not ts:
                continue
            try:
                dt = _utc_to_local(ts)
                day_key = dt.strftime("%Y-%m-%d")
                day_periods[day_key][_period_idx(dt.hour)] += 1
            except (ValueError, TypeError):
                pass

    if not day_periods:
        return ""

    global_max = max(max(p) for p in day_periods.values()) or 1
    SHADES = [
        (C["bg"],      C["text"]),
        ("#dbeafe",    C["text"]),
        ("#93c5fd",    C["text"]),
        ("#3b82f6",    "#ffffff"),
        ("#1d4ed8",    "#ffffff"),
        ("#1e3a5f",    "#ffffff"),
    ]

    def _shade(count: int) -> tuple:
        if count == 0:
            return SHADES[0]
        import math
        level = min(5, max(1, int(math.log2(count) + 1)))
        return SHADES[level]

    header_cells = f'<td style="width:70px;padding:4px 0"></td>'
    for name, times, _, _ in PERIODS:
        header_cells += (
            f'<td style="text-align:center;padding:4px 2px;width:18%">'
            f'<div style="font-size:9px;font-weight:700;color:{C["muted"]};'
            f'text-transform:uppercase;letter-spacing:0.3px">{name}</div>'
            f'<div style="font-size:8px;color:{C["muted"]}">{times}</div>'
            f'</td>'
        )
    header_cells += f'<td style="width:50px;padding:4px 4px;text-align:right"></td>'

    data_rows = ""
    for day in sorted(day_periods.keys()):
        periods = day_periods[day]
        total = sum(periods)
        try:
            d = _dt.strptime(day, "%Y-%m-%d")
            day_label = d.strftime("%b %d")
            weekday = d.strftime("%a")
        except ValueError:
            day_label = day[5:]
            weekday = ""

        cells = (
            f'<td style="padding:3px 10px 3px 0;vertical-align:middle;width:70px">'
            f'<span style="font-size:10px;font-weight:700;color:{C["text"]}">{day_label}</span>'
            f'&nbsp;<span style="font-size:9px;color:{C["muted"]}">{weekday}</span>'
            f'</td>'
        )
        for i, count in enumerate(periods):
            bg, fg = _shade(count)
            count_label = str(count) if count > 0 else ""
            cells += (
                f'<td style="padding:2px;vertical-align:middle">'
                f'<div style="background:{bg};border-radius:4px;height:28px;'
                f'line-height:28px;text-align:center;font-size:9px;font-weight:600;'
                f'color:{fg}">{count_label}</div>'
                f'</td>'
            )
        cells += (
            f'<td style="padding:3px 0 3px 6px;vertical-align:middle;text-align:right">'
            f'<span style="font-size:9px;color:{C["muted"]}">{total}</span>'
            f'</td>'
        )
        data_rows += f'<tr>{cells}</tr>'

    legend = (
        f'<div style="margin-top:8px;text-align:right">'
        f'<span style="font-size:8px;color:{C["muted"]};margin-right:4px">Less</span>'
    )
    for bg, _ in SHADES:
        legend += (
            f'<span style="display:inline-block;width:12px;height:12px;'
            f'background:{bg};border-radius:2px;margin:0 1px;'
            f'border:1px solid {C["border"]};vertical-align:middle"></span>'
        )
    legend += (
        f'<span style="font-size:8px;color:{C["muted"]};margin-left:4px">More</span>'
        f'</div>'
    )

    return f"""
        <table width="100%" cellpadding="0" cellspacing="0">
          <tr>{header_cells}</tr>
          {data_rows}
        </table>
        {legend}"""


def _work_pattern(sessions: list) -> str:
    """Horizontal bar chart of message counts by time-of-day bucket."""
    from datetime import datetime as _dt

    buckets = {
        "Early Morning (5–9am)":  0,
        "Morning (9am–12pm)":     0,
        "Afternoon (12–5pm)":     0,
        "Evening (5–9pm)":        0,
        "Night (9pm–5am)":        0,
    }

    def _bucket_for_hour(h: int) -> str:
        if 5 <= h < 9:   return "Early Morning (5–9am)"
        if 9 <= h < 12:  return "Morning (9am–12pm)"
        if 12 <= h < 17: return "Afternoon (12–5pm)"
        if 17 <= h < 21: return "Evening (5–9pm)"
        return "Night (9pm–5am)"

    for s in sessions:
        for msg in s.get("messages", []):
            ts = msg.get("timestamp", "")
            if not ts:
                continue
            try:
                dt = _utc_to_local(ts)
                buckets[_bucket_for_hour(dt.hour)] += 1
            except (ValueError, TypeError):
                pass

    total = sum(buckets.values())
    if total == 0:
        return ""

    max_count = max(buckets.values())
    peak_bucket = max(buckets, key=buckets.get)

    rows = ""
    for label, count in buckets.items():
        bar_width = int(count / max_count * 100) if max_count else 0
        is_peak = label == peak_bucket
        label_style = (
            f"font-size:11px;font-weight:{'700' if is_peak else '400'};"
            f"color:{C['text'] if is_peak else C['muted']};white-space:nowrap"
        )
        count_style = (
            f"font-size:11px;font-weight:{'700' if is_peak else '400'};"
            f"color:{C['text'] if is_peak else C['muted']};white-space:nowrap"
        )
        peak_tag = (
            f' <span style="font-size:9px;color:{C["accent"]};font-weight:700">&larr; Peak</span>'
            if is_peak else ""
        )

        rows += f"""
          <tr>
            <td style="padding:3px 12px 3px 0;{label_style};width:160px">{label}</td>
            <td style="padding:3px 0;width:auto">
              <div style="background:{C['accent_lt']};border-radius:4px;height:16px;width:100%">
                <div style="background:{C['accent']};border-radius:4px;height:16px;width:{bar_width}%;
                            min-width:{2 if count else 0}px"></div>
              </div>
            </td>
            <td style="padding:3px 0 3px 10px;{count_style};width:100px">
              {count} msg{'s' if count != 1 else ''}{peak_tag}
            </td>
          </tr>"""

    return f"""
  <tr>
    <td style="background:{C['card']};padding:0;
               border-left:1px solid {C['border']};border-right:1px solid {C['border']}">
      <table width="100%" cellpadding="0" cellspacing="0"><tr><td bgcolor="#24292f" style="background:linear-gradient(135deg,#24292f,#1b1f23);padding:10px 24px">
        <div style="font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:1px;
                    color:rgba(255,255,255,0.7)">When I Worked</div>
        <div style="font-size:11px;color:rgba(255,255,255,0.5);margin-top:2px">
          When Claude Code-assisted work happened during the day</div>
      </td></tr></table>
      <div style="padding:14px 24px 18px">
      <table width="100%" cellpadding="0" cellspacing="0">
        {rows}
      </table>
      <div id="daily-detail-hdr" style="margin-top:12px;padding:8px 12px;background:{C['accent_lt']};
                                         border-radius:6px;cursor:pointer;border:1px solid rgba(0,120,212,0.15)"
           onclick="toggleDetail('daily-detail')">
        <span id="daily-detail-arrow" style="font-size:10px;color:{C['accent']};margin-right:5px">&#9654;</span>
        <span style="font-size:11px;font-weight:600;color:{C['accent']}">See daily breakdown</span>
        <span style="font-size:10px;color:{C['muted']};margin-left:8px">Hourly activity heatmap per day</span>
      </div>
      <div id="daily-detail-tasks" style="display:none;margin-top:8px">
        {_daily_activity_detail(sessions)}
      </div>
      </div>
    </td>
  </tr>"""


def _collaboration_intent(sessions: list, project_label_map: dict = None, analysis: dict = None) -> str:
    """Section: 'How I Collaborated' — card grid showing how Claude contributed."""
    from harvest import compute_active_time_quality, _QUALITY_COLORS

    if project_label_map is None:
        project_label_map = {}

    modes = compute_active_time_quality(sessions)
    total = sum(modes.values())
    if total < 1:
        return ""

    MODE_META = {
        "Designing":         {"icon": "&#127912;", "desc": "Design, strategy, architecture",          "high_value": True},
        "Analyzing":         {"icon": "&#128202;", "desc": "Data analysis, metrics, interpretation",  "high_value": True},
        "Reviewing":         {"icon": "&#128269;", "desc": "Code review, auditing, feedback",          "high_value": True},
        "Researching":       {"icon": "&#128300;", "desc": "Exploring options, investigating",         "high_value": True},
        "Learning":          {"icon": "&#127891;", "desc": "Understanding concepts, knowledge transfer","high_value": True},
        "Building":          {"icon": "&#128679;", "desc": "Writing code, generating files",           "high_value": True},
        "Refining":          {"icon": "&#128260;", "desc": "Iterating, polishing, improving",          "high_value": True},
        "Course-correcting": {"icon": "&#128295;", "desc": "Errors, retries, course-correcting AI",   "high_value": False},
        "Delegating":        {"icon": "&#9889;",   "desc": "Git ops, config, installs, routine",       "high_value": False},
    }

    sorted_modes = sorted(modes.items(), key=lambda x: -x[1])

    low_value_mins = sum(
        mins for mode, mins in sorted_modes
        if not MODE_META.get(mode, {}).get("high_value", False)
    )
    high_value_raw = (total - low_value_mins) / total * 100
    course_raw     = modes.get("Course-correcting", 0) / total * 100
    delegating_raw = modes.get("Delegating", 0) / total * 100
    high_value_pct = max(0, min(100, round(high_value_raw)))
    course_pct     = round(course_raw)
    delegating_pct = round(delegating_raw)
    if analysis is not None:
        active_h, _ = _aggregate_time(analysis)
        total_str = f"{active_h * 60:.0f}m" if active_h < 1 else f"{active_h:.1f}h"
    else:
        total_str = f"{total:.0f}m" if total < 60 else f"{total / 60:.1f}h"
    n_modes        = len([m for m in sorted_modes if m[1] >= 0.1])

    hv_names = sorted(m.lower() for m, meta in MODE_META.items() if meta.get("high_value"))
    if len(hv_names) > 1:
        hv_list = ", ".join(hv_names[:-1]) + ", and " + hv_names[-1]
    elif hv_names:
        hv_list = hv_names[0]
    else:
        hv_list = "various activities"
    headline = (f"{high_value_pct}% of your collaboration was high-value work "
                f"&mdash; {hv_list}.")
    sub_parts = []
    if delegating_pct > 0:
        sub_parts.append(f"Claude automated {delegating_pct}% of routine tasks")
    if course_pct > 0:
        sub_parts.append(f"{course_pct}% was spent course-correcting AI output")
    subtitle = " &middot; ".join(sub_parts) if sub_parts else ""

    visible = [(mode, mins) for mode, mins in sorted_modes if mins >= 0.1]
    grid_rows = []
    for pair_start in range(0, len(visible), 2):
        pair = visible[pair_start:pair_start + 2]
        cells = ""
        for mode, mins in pair:
            pct = mins / total * 100
            meta = MODE_META.get(mode, {"icon": "", "desc": ""})
            color = _QUALITY_COLORS.get(mode, C["muted"])
            mins_str = f"{mins:.0f}m" if mins < 60 else f"{mins / 60:.1f}h"
            bar_width = max(pct, 4)
            cells += f"""
          <td style="padding:5px;width:50%;vertical-align:top">
            <table width="100%" cellpadding="0" cellspacing="0"
                   style="border:1px solid {C['border']};border-left:4px solid {color};
                          border-radius:6px;overflow:hidden">
              <tr>
                <td style="padding:10px 12px">
                  <div style="display:flex;align-items:baseline;margin-bottom:6px">
                    <span style="font-size:18px;margin-right:6px">{meta['icon']}</span>
                    <span style="font-size:12px;font-weight:700;color:{C['text']}">{mode}</span>
                    <span style="font-size:16px;font-weight:800;color:{color};margin-left:auto">
                      {pct:.0f}%</span>
                  </div>
                  <div style="background:{C['bg']};border-radius:3px;height:8px;margin-bottom:6px;
                              overflow:hidden">
                    <div style="width:{bar_width:.0f}%;background:{color};height:100%;
                                border-radius:3px"></div>
                  </div>
                  <div style="font-size:11px;color:{C['muted']};line-height:1.3">
                    {meta['desc']} &middot; <strong style="color:{C['text']}">{mins_str}</strong></div>
                </td>
              </tr>
            </table>
          </td>"""
        if len(pair) == 1:
            cells += '<td style="padding:5px;width:50%"></td>'
        grid_rows.append(f"<tr>{cells}</tr>")

    grid_html = "\n          ".join(grid_rows)

    return f"""
  <tr>
    <td style="background:{C['card']};padding:0;
               border-left:1px solid {C['border']};border-right:1px solid {C['border']}">
      <table width="100%" cellpadding="0" cellspacing="0"><tr><td bgcolor="#24292f" style="background:linear-gradient(135deg,#24292f,#1b1f23);padding:10px 24px">
        <div style="font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:1px;
                    color:rgba(255,255,255,0.7)">How I Collaborated</div>
        <div style="font-size:11px;color:rgba(255,255,255,0.5);margin-top:2px">
          The different types of work Claude handled for you</div>
      </td></tr></table>
      <div style="padding:16px 24px 18px">
        <div style="font-size:14px;font-weight:700;color:{C['text']};margin-bottom:4px;line-height:1.4">
          {headline}</div>
        <div style="font-size:11px;color:{C['muted']};margin-bottom:16px">
          {total_str} of active collaboration across {n_modes} modes &middot; {subtitle}</div>
        <table width="100%" cellpadding="0" cellspacing="0">
          {grid_html}
        </table>
      </div>
    </td>
  </tr>"""


def _skills_mobilized(goals: list) -> str:
    """Ranked horizontal bar chart of professional roles by hours of assistance."""
    from collections import defaultdict

    ROLE_ICONS = {
        "Software Engineer":          "&#128187;",
        "Frontend Developer":         "&#127760;",
        "Data Analyst":               "&#128200;",
        "Data Engineer":              "&#128202;",
        "DevOps Engineer":            "&#9881;",
        "Solutions Architect":        "&#127959;",
        "Security Engineer":          "&#128274;",
        "QA Engineer":                "&#128269;",
        "UX Designer":                "&#9998;",
        "Visual Designer":            "&#127912;",
        "Technical Writer":           "&#128221;",
        "Product Manager":            "&#127919;",
        "Program Manager":            "&#128203;",
        "Business Analyst":           "&#128196;",
        "Management Consultant":      "&#128188;",
        "Research Scientist":         "&#128300;",
        "Financial Analyst":          "&#128185;",
        "Risk & Compliance Analyst":  "&#128737;",
        "Domain Expert":              "&#127891;",
    }

    TECH_AFFINITY: dict = {
        "Python":      {"Software Engineer": 3, "Data Analyst": 1, "Data Engineer": 2},
        "SQL":         {"Data Analyst": 3, "Data Engineer": 2},
        "JavaScript":  {"Software Engineer": 3, "Frontend Developer": 2},
        "TypeScript":  {"Software Engineer": 3, "Frontend Developer": 2},
        "HTML/CSS":    {"Frontend Developer": 2, "UX Designer": 2, "Visual Designer": 1},
        "Bash/Shell":  {"Software Engineer": 2, "DevOps Engineer": 2},
        "Go":          {"Software Engineer": 3, "DevOps Engineer": 1},
        "Rust":        {"Software Engineer": 3},
    }

    role_data: dict = defaultdict(lambda: {"count": 0, "hours": 0.0})
    for g in goals:
        for t in g.get("tasks", []):
            task_hours = t.get("human_hours", 0) or 0
            roles = t.get("professional_roles", [])
            if not roles:
                roles = t.get("domain_skills", []) + t.get("tech_skills", [])
            if not roles:
                continue
            tech = [s for s in t.get("tech_skills", []) if s in TECH_AFFINITY]
            scores: dict = {}
            for r in roles:
                scores[r] = sum(TECH_AFFINITY[sk].get(r, 0) for sk in tech)
            total_score = sum(scores.values())
            for r in roles:
                role_data[r]["count"] += 1
                if total_score > 0:
                    role_data[r]["hours"] += task_hours * (scores[r] / total_score)
                else:
                    role_data[r]["hours"] += task_hours / len(roles)

    if not role_data:
        return ""

    sorted_roles = sorted(role_data.items(), key=lambda x: x[1]["hours"], reverse=True)
    max_hours = sorted_roles[0][1]["hours"] or 1
    total_hours = sum(d["hours"] for _, d in sorted_roles)
    n_roles = len(sorted_roles)
    total_tasks = sum(d["count"] for _, d in sorted_roles)

    rows = ""
    for role, data in sorted_roles:
        icon  = ROLE_ICONS.get(role, "&#128161;")
        hrs   = data["hours"]
        count = data["count"]
        bar   = round(hrs / max_hours * 100)
        h_str = _fmt_h(hrs)
        rows += f"""
          <tr>
            <td style="padding:5px 10px 5px 0;white-space:nowrap;vertical-align:middle;width:24px">
              <span style="font-size:15px">{icon}</span>
            </td>
            <td style="padding:5px 12px 5px 0;white-space:nowrap;vertical-align:middle;width:130px">
              <span style="font-size:12px;font-weight:600;color:{C['text']}">{role}</span>
            </td>
            <td style="padding:5px 0;vertical-align:middle">
              <div style="background:{C['bg']};border-radius:4px;height:14px;width:100%">
                <div style="background:{C['accent']};border-radius:4px;height:14px;width:{bar}%;
                            min-width:4px"></div>
              </div>
            </td>
            <td style="padding:5px 0 5px 12px;white-space:nowrap;vertical-align:middle;width:40px;text-align:right">
              <span style="font-size:13px;font-weight:700;color:{C['accent']}">{h_str}</span>
            </td>
            <td style="padding:5px 0 5px 8px;white-space:nowrap;vertical-align:middle;width:55px">
              <span style="font-size:10px;color:{C['muted']}">{count} task{'s' if count != 1 else ''}</span>
            </td>
          </tr>"""

    return f"""
  <tr>
    <td style="background:{C['card']};padding:16px 24px 18px;
               border-left:1px solid {C['border']};border-right:1px solid {C['border']}">
      <div style="font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:0.8px;
                  color:{C['muted']};margin-bottom:6px">SKILLS AUGMENTED</div>
      <div style="font-size:14px;font-weight:700;color:{C['text']};margin-bottom:4px;line-height:1.4">
        This is the team Claude assembled for me &mdash; on demand, at zero headcount cost.</div>
      <div style="font-size:11px;color:{C['muted']};margin-bottom:14px">
        {_fmt_h(total_hours)} of expert-level assistance across {n_roles} professional disciplines &middot; {total_tasks} tasks delivered</div>
      <table width="100%" cellpadding="0" cellspacing="0">
        {rows}
      </table>
    </td>
  </tr>"""


def _resolve_metrics(project: str, session_metrics: dict, goal_date: str = "") -> dict:
    if goal_date:
        dated_key = goal_date + "|" + project
        metrics = session_metrics.get(dated_key, {})
        if metrics:
            return metrics
        last = project.replace("\\", "/").split("/")[-1]
        metrics = session_metrics.get(goal_date + "|" + last, {})
        if metrics:
            return metrics
    metrics = session_metrics.get(project, {})
    if not metrics:
        last = project.replace("\\", "/").split("/")[-1]
        metrics = session_metrics.get(last, {})
    return metrics


import math as _math


def _turns_h(n: int) -> float:
    if n <= 0:
        return 0.0
    return max(0.0, -0.15 + 0.67 * _math.log(n + 1))


def _lines_h(logic_lines: int) -> float:
    if logic_lines <= 0:
        return 0.0
    return 0.40 * _math.log2(logic_lines / 100 + 1)


def _reads_h(read_calls: int) -> float:
    if read_calls <= 0:
        return 0.0
    return 0.10 * _math.log2(read_calls + 1)


def _tools_h(n: int) -> float:
    if n <= 0:
        return 0.0
    return 0.07 * _math.log2(n + 1)


def compute_formula_estimate(metrics: dict) -> dict:
    turns = metrics.get("substantive_turns")
    if turns is None:
        turns = metrics.get("conversation_turns", 0)
    logic_lines = metrics.get("lines_logic")
    if logic_lines is None:
        logic_lines = metrics.get("lines_added", 0)
    read_calls  = metrics.get("reads", 0) + metrics.get("searches", 0)
    tools       = metrics.get("tool_invocations", 0)

    th  = _turns_h(turns)
    lh  = _lines_h(logic_lines)
    rh  = _reads_h(read_calls)
    tlh = _tools_h(tools)

    interaction_h = th if turns > 0 else tlh

    per_day_total = metrics.get("_per_day_formula_total")
    if per_day_total is not None:
        return {
            "turns_h":       metrics.get("_per_day_turns_h", th),
            "reqs_h":        0.0,
            "lines_h":       metrics.get("_per_day_lines_h", lh),
            "reads_h":       metrics.get("_per_day_reads_h", rh),
            "tools_h":       tlh,
            "interaction_h": interaction_h,
            "total":         per_day_total,
        }

    total = interaction_h + lh + rh + (tlh if turns > 0 else 0)
    total = max(total, 0.25)

    return {
        "turns_h":       th,
        "reqs_h":        0.0,
        "lines_h":       lh,
        "reads_h":       rh,
        "tools_h":       tlh,
        "interaction_h": interaction_h,
        "total":         round(total * 4) / 4,
    }


def _estimation_waterfall_inner(goals: list, analysis: dict) -> str:
    session_metrics = analysis.get("session_metrics", {})
    if not goals:
        return ""

    VISIBLE = 5
    total_h = sum(g.get("human_hours", 0) for g in goals)
    total_formula_h = 0.0

    rows = ""
    for i, g in enumerate(goals):
        bg = C["subtle"] if i % 2 == 0 else C["card"]
        project = g.get("project", "")
        metrics = _resolve_metrics(project, session_metrics, g.get("date", ""))
        fe = compute_formula_estimate(metrics)
        total_formula_h += fe["total"]

        turns = metrics.get("substantive_turns")
        if turns is None:
            turns = metrics.get("conversation_turns", 0)
        edits       = metrics.get("edits", 0)
        read_calls  = metrics.get("reads", 0) + metrics.get("searches", 0)
        tools       = metrics.get("tool_invocations", 0)
        active      = metrics.get("active_minutes", 0)
        iter_depth  = metrics.get("iteration_depth", 0)
        active_str  = f"{active:.0f}m" if active else "&mdash;"
        iter_str    = f"{iter_depth:.1f}×" if iter_depth > 1 else "&mdash;"
        ai_h        = _fmt_h(g.get("human_hours", 0))
        formula_h   = _fmt_h(fe["total"])

        int_label = f"turns {_fmt_h(fe['turns_h'])}"
        formula_parts = f"{int_label} + reads {_fmt_h(fe['reads_h'])} + tools {_fmt_h(fe['tools_h'])}"

        title = g.get("label") or g.get("title", "")
        if len(title) > 40:
            title = title[:37] + "..."

        if i == VISIBLE and len(goals) > VISIBLE:
            n_extra = len(goals) - VISIBLE
            rows += f"""
        <tr id="evidence-more-toggle" style="cursor:pointer;background:{C['accent_lt']}"
            onclick="var rows=document.getElementsByClassName('evidence-extra-row');
                     var show=rows.length && rows[0].style.display==='none';
                     for(var j=0;j<rows.length;j++){{rows[j].style.display=show?'':'none';}}
                     this.style.display='none';">
          <td colspan="9" style="padding:6px 10px;text-align:center;font-size:11px;
                     font-weight:600;color:{C['accent']}">
            &#9660; Show {n_extra} more project{'s' if n_extra != 1 else ''}</td>
        </tr>"""

        extra = len(goals) > VISIBLE and i >= VISIBLE
        extra_attrs = f' class="evidence-extra-row" style="display:none;background:{bg}"' if extra else f' style="background:{bg}"'

        rows += f"""
        <tr{extra_attrs}>
          <td style="padding:6px 8px;border-bottom:1px solid {C['border']};vertical-align:top"
              rowspan="2">
            <div style="font-size:11px;font-weight:600;color:{C['text']};line-height:1.3">{title}</div>
          </td>
          <td style="padding:4px 5px;font-size:11px;color:{C['text']};text-align:center;
                     font-weight:600">{turns}</td>
          <td style="padding:4px 5px;font-size:11px;color:{C['text']};text-align:center;
                     font-weight:600">{edits}</td>
          <td style="padding:4px 5px;font-size:11px;color:{C['text']};text-align:center;
                     font-weight:600">{read_calls}</td>
          <td style="padding:4px 5px;font-size:11px;color:{C['text']};text-align:center;
                     font-weight:600">{tools}</td>
          <td style="padding:4px 5px;font-size:11px;color:{C['muted']};text-align:center">{active_str}</td>
          <td style="padding:4px 5px;font-size:11px;color:{C['muted']};text-align:center">{iter_str}</td>
          <td class="formula-col" style="padding:4px 5px;text-align:center;vertical-align:middle;display:none" rowspan="2">
            <div style="font-size:14px;font-weight:700;color:{C['accent']}">{formula_h}</div>
            <div style="font-size:8px;color:{C['muted']};text-transform:uppercase;margin-top:1px">formula</div>
          </td>
          <td style="padding:4px 5px;text-align:center;vertical-align:middle" rowspan="2">
            <div style="font-size:14px;font-weight:700;color:{C['green']}">{ai_h}</div>
            <div style="font-size:8px;color:{C['muted']};text-transform:uppercase;margin-top:1px">AI est.</div>
          </td>
        </tr>
        <tr{extra_attrs}>
          <td colspan="6" style="padding:2px 5px 6px;text-align:center;border-bottom:1px solid {C['border']};
                     font-size:9px;color:{C['muted']}">
            {formula_parts}</td>
        </tr>"""

    rows += f"""
        <tr style="background:{C['accent_lt']}">
          <td style="padding:8px 8px;border-top:2px solid {C['border']};
                     font-size:11px;font-weight:700;color:{C['accent']};text-align:right" colspan="7">
            Total</td>
          <td class="formula-col" style="padding:8px 5px;border-top:2px solid {C['border']};text-align:center;display:none">
            <div style="font-size:16px;font-weight:700;color:{C['accent']}">{_fmt_h(total_formula_h)}</div>
          </td>
          <td style="padding:8px 5px;border-top:2px solid {C['border']};text-align:center">
            <div style="font-size:16px;font-weight:700;color:{C['green']}">{_fmt_h(total_h)}</div>
          </td>
        </tr>"""

    th_style = (f"padding:6px 5px;text-align:center;font-size:8px;font-weight:700;"
                f"color:{C['accent']};text-transform:uppercase;letter-spacing:0.4px;"
                f"border-bottom:1px solid {C['border']}")
    th_muted = th_style.replace(f"color:{C['accent']}", f"color:{C['muted']}")

    return f"""
      <div style="font-size:11px;color:{C['text']};margin-bottom:14px;line-height:1.7">
        <strong>Why we lead with AI estimation:</strong>
        The AI reads your full session transcript &mdash; every instruction, every tool action,
        every file change &mdash; and understands <em>what</em> was accomplished, not just how many
        actions were taken. It distinguishes a 200-line boilerplate scaffold from a 50-line
        algorithm that required deep design thinking.
        This contextual understanding produces more accurate estimates than counting actions alone.
      </div>
      <table width="100%" cellpadding="0" cellspacing="0"
             style="border:1px solid {C['border']};border-radius:7px;overflow:hidden">
        <tr style="background:{C['accent_lt']}">
          <th style="{th_style};text-align:left;width:20%">Project</th>
          <th style="{th_style};width:9%">Turns</th>
          <th style="{th_style};width:9%">Edits</th>
          <th style="{th_style};width:9%">Reads</th>
          <th style="{th_style};width:9%">Tools</th>
          <th style="{th_muted};width:8%">Active</th>
          <th style="{th_muted};width:8%">Iter.</th>
          <th class="formula-col" style="{th_style};width:9%;display:none">Formula</th>
          <th style="{th_style.replace(f"color:{C['accent']}", f"color:{C['green']}")};width:9%">AI Est.</th>
        </tr>
        {rows}
      </table>"""


def _evidence_strip(goal: dict, session_metrics: dict) -> str:
    project = goal.get("project", "")
    metrics = _resolve_metrics(project, session_metrics, goal.get("date", ""))
    if not metrics:
        return ""

    fe = compute_formula_estimate(metrics)
    parts = []
    turns = metrics.get("substantive_turns")
    if turns is None:
        turns = metrics.get("conversation_turns", 0)
    if turns:
        parts.append(f"<strong>{turns}</strong> turns &rarr; {_fmt_h(fe['turns_h'])}")
    read_calls = metrics.get("reads", 0) + metrics.get("searches", 0)
    if read_calls:
        parts.append(f"<strong>{read_calls}</strong> reads &rarr; {_fmt_h(fe['reads_h'])}")
    tools = metrics.get("tool_invocations", 0)
    if tools:
        parts.append(f"<strong>{tools}</strong> tools &rarr; {_fmt_h(fe['tools_h'])}")

    if not parts:
        return ""

    formula_h = _fmt_h(fe["total"])
    ai_h      = _fmt_h(goal.get("human_hours", 0))
    import hashlib as _hl
    _key = (goal.get('title', '') + goal.get('date', '')).encode()
    fid  = "fs-" + _hl.sha1(_key).hexdigest()[:12]

    return f"""
            <div style="padding:8px 24px;background:{C['subtle']};border-bottom:1px solid {C['border']}">
              <div style="font-size:10px;color:{C['muted']};line-height:1.5">
                <span style="font-weight:700;color:{C['accent']};margin-right:4px">&#128202;</span>
                {' &middot; '.join(parts)}
                &nbsp;&nbsp;
                <strong style="color:{C['green']}">{ai_h}</strong>
                <span style="font-size:9px;color:{C['muted']}"> AI-calibrated</span>
              </div>
            </div>"""


def _date_badge(iso_date: str) -> str:
    if not iso_date:
        return ""
    try:
        from datetime import date as _date
        d = _date.fromisoformat(iso_date)
        label = d.strftime("%-d %b") if hasattr(d, "strftime") else iso_date[5:]
    except Exception:
        label = iso_date[5:]
    return (f'<span style="font-size:10px;font-weight:600;color:{C["accent"]};'
            f'background:{C["accent_lt"]};padding:1px 7px;border-radius:8px;'
            f'margin-right:6px;white-space:nowrap">{label}</span>')


def _narrative_block(goals: list, fallback: str) -> str:
    n = len(goals)
    if not goals:
        return f'<div style="font-size:13px;line-height:1.65;color:{C["text"]}">{fallback}</div>'

    total_h = sum(g.get("human_hours", 0) for g in goals)
    total_tasks = sum(len(g.get("tasks", [])) for g in goals)

    if n == 1:
        g = goals[0]
        label = g.get("label") or g.get("title", "")
        summary = g.get("summary", "")
        date_badge = _date_badge(g.get("date", ""))
        opening = (
            f'<div style="font-size:14px;color:{C["text"]};line-height:1.6;margin-bottom:6px">'
            f'{date_badge}'
            f'<strong style="color:{C["accent"]}">{label}</strong>'
            f'</div>'
            f'<div style="font-size:12px;color:{C["muted"]};line-height:1.6">'
            f'{summary}'
            f'</div>'
        )
    else:
        count_word = {2: "two", 3: "three", 4: "four", 5: "five"}.get(n, str(n))
        opening = (
            f'<div style="font-size:13px;color:{C["text"]};line-height:1.6;margin-bottom:10px">'
            f'Drove <strong>{count_word} projects</strong> forward, '
            f'spanning {total_tasks} distinct tasks and an estimated '
            f'<strong style="color:{C["accent"]}">{_fmt_h(total_h)}</strong> '
            f'of professional effort:</div>'
        )
        items = ""
        for i, g in enumerate(goals):
            label = g.get("label") or g.get("title", f"Goal {i+1}")
            summary = g.get("summary", "")
            date_badge = _date_badge(g.get("date", ""))
            items += (
                f'<div style="display:flex;align-items:baseline;margin-bottom:7px;'
                f'font-size:13px;line-height:1.55">'
                f'<span style="color:{C["accent"]};font-weight:700;min-width:18px;'
                f'margin-right:6px">{i+1}.</span>'
                f'<span>{date_badge}'
                f'<span style="font-weight:700;color:{C["text"]}">{label}:</span>'
                f'&nbsp;<span style="color:{C["muted"]}">{summary}</span></span>'
                f'</div>'
            )
        opening += items

    return opening


def _activity_bar(analysis: dict, sessions: list = None) -> str:
    """By the Numbers section — tool invocations, sessions, files, models."""
    files_mod = analysis.get("files_modified", [])
    n_sessions = analysis.get("sessions_count", 0)
    projects = analysis.get("projects", [])
    active_days = max(1, len(analysis.get("active_dates", ["x"])))

    # Aggregate metrics from session_metrics
    _seen: set = set()
    total_tools = total_reads = total_edits = total_runs = total_searches = 0
    total_active_min = 0
    for _key, _m in analysis.get("session_metrics", {}).items():
        if isinstance(_m, str):
            continue
        if "|" in _key:
            _date, _proj = _key.split("|", 1)
            _canon = (_date, _proj.replace("\\", "/").split("/")[-1].lower().strip().replace(" ", "-"))
        else:
            _canon = (_key,)
        if _canon in _seen:
            continue
        _seen.add(_canon)
        total_tools   += _m.get("tool_invocations", 0)
        total_reads    += _m.get("reads", 0)
        total_edits    += _m.get("edits", 0)
        total_runs     += _m.get("runs", 0)
        total_searches += _m.get("searches", 0)
        total_active_min += _m.get("active_minutes", 0)

    # Subagent count from sessions
    total_subagents = sum(s.get("subagents_merged", 0) for s in (sessions or []))

    # Models used across sessions
    models = {}
    for s in (sessions or []):
        m = s.get("model_used", "")
        if m:
            models[m] = models.get(m, 0) + 1
    model_str = ""
    if models:
        top_model = max(models, key=models.get)
        short = top_model.split("-")[1] if "-" in top_model else top_model
        short = short.capitalize()
        if len(models) > 1:
            model_str = f"{short} +{len(models)-1} more"
        else:
            model_str = short

    active_str  = f"{total_active_min:.0f}m" if total_active_min < 60 else f"{total_active_min / 60:.1f}h"
    days_label  = f"{active_days} day{'s' if active_days != 1 else ''}"
    projs_label = f"{len(projects)} project{'s' if len(projects) != 1 else ''}"

    breakdown_parts = []
    if total_reads:    breakdown_parts.append(f"{total_reads} reads")
    if total_edits:    breakdown_parts.append(f"{total_edits} edits")
    if total_runs:     breakdown_parts.append(f"{total_runs} runs")
    if total_searches: breakdown_parts.append(f"{total_searches} searches")
    breakdown_html = (
        f'<span style="font-size:10px;color:{C["muted"]}"> · ' +
        " · ".join(breakdown_parts) + "</span>"
    ) if breakdown_parts else ""

    subagent_html = ""
    if total_subagents:
        subagent_html = (
            f'&nbsp;&nbsp;·&nbsp;&nbsp;'
            f'<span style="font-size:10px;font-weight:700;text-transform:uppercase;'
            f'letter-spacing:0.7px;color:{C["muted"]};margin-right:6px">Subagents</span>'
            f'<span style="font-size:11px;color:{C["text"]}">'
            f'<strong>{total_subagents}</strong>'
            f'<span style="font-size:10px;color:{C["muted"]}"> spawned</span></span>'
        )

    model_html = ""
    if model_str:
        model_html = (
            f'&nbsp;&nbsp;·&nbsp;&nbsp;'
            f'<span style="font-size:10px;font-weight:700;text-transform:uppercase;'
            f'letter-spacing:0.7px;color:{C["muted"]};margin-right:6px">Model</span>'
            f'<span style="font-size:11px;color:{C["text"]}">{model_str}</span>'
        )

    return f"""
  <tr>
    <td style="background:{C['card']};padding:0;
               border-left:1px solid {C['border']};border-right:1px solid {C['border']}">
      <table width="100%" cellpadding="0" cellspacing="0"><tr><td bgcolor="#24292f" style="background:linear-gradient(135deg,#24292f,#1b1f23);padding:10px 24px">
        <div style="font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:1px;
                    color:rgba(255,255,255,0.7)">By the Numbers</div>
        <div style="font-size:11px;color:rgba(255,255,255,0.5);margin-top:2px">
          Claude Code session usage metrics</div>
      </td></tr></table>
    </td>
  </tr>
  <tr>
    <td style="background:{C['subtle']};padding:9px 24px;
               border:1px solid {C['border']}">
      <span style="font-size:10px;font-weight:700;text-transform:uppercase;
                   letter-spacing:0.7px;color:{C['muted']};margin-right:10px">Sessions</span>
      <span style="font-size:11px;color:{C['text']}">
        <strong>{n_sessions}</strong> session{'s' if n_sessions != 1 else ''}
        <span style="font-size:10px;color:{C['muted']}">across {projs_label} · {days_label}</span>
      </span>
      &nbsp;&nbsp;·&nbsp;&nbsp;
      <span style="font-size:11px;color:{C['text']}">
        <span style="color:{C['muted']}">Active time</span> <strong>{active_str}</strong>
      </span>
      {subagent_html}
      {model_html}
    </td>
  </tr>
  <tr>
    <td style="background:{C['subtle']};padding:5px 24px 9px;
               border:1px solid {C['border']};border-top:none">
      <span style="font-size:10px;font-weight:700;text-transform:uppercase;
                   letter-spacing:0.7px;color:{C['muted']};margin-right:10px">Tools</span>
      <span style="font-size:11px;color:{C['text']}">
        <strong>{total_tools:,}</strong> invocations{breakdown_html}
      </span>
    </td>
  </tr>"""


def _top_skills_for_goal(goal: dict, max_domain: int = 2, max_tech: int = 2) -> tuple:
    from collections import Counter
    domain_counts: Counter = Counter()
    tech_counts:   Counter = Counter()
    for t in goal.get("tasks", []):
        for s in t.get("domain_skills", []):
            domain_counts[s] += 1
        for s in t.get("tech_skills", []):
            tech_counts[s] += 1
    return ([s for s, _ in domain_counts.most_common(max_domain)],
            [s for s, _ in tech_counts.most_common(max_tech)])


def _doc_refs_html(docs: list) -> str:
    if not docs:
        return ""
    shown = docs[:2]
    extra = len(docs) - 2
    parts = [f'<span style="font-size:11px;color:{C["accent"]};font-weight:500">'
             f'&#128196; {d}</span>' for d in shown]
    if extra > 0:
        parts.append(f'<span style="font-size:11px;color:{C["muted"]}">+{extra} more</span>')
    return '<span style="margin-right:8px">' + '</span><span style="margin-right:8px">'.join(parts) + '</span>'


def _goal_context_bar(g: dict, session_lookup: dict) -> str:
    project = g.get("project", "")
    sess    = session_lookup.get(project, {})
    if not sess:
        return ""

    path   = sess.get("project_path", "")
    branch = sess.get("branch", "")
    model  = sess.get("model_used", "")
    subagents = sess.get("subagents_merged", 0)

    parts = []
    if path:
        parts.append(
            f'<span style="font-size:10px;color:{C["muted"]};margin-right:12px">'
            f'&#128193; <code style="font-size:10px;background:{C["bg"]};padding:1px 5px;'
            f'border-radius:3px;color:{C["text"]}">{path}</code></span>'
        )
    if branch:
        parts.append(
            f'<span style="font-size:10px;color:{C["muted"]};margin-right:12px">'
            f'&#9135; <strong>{branch}</strong></span>'
        )
    if model:
        short_model = model.split("-")[1].capitalize() if "-" in model else model
        parts.append(
            f'<span style="font-size:10px;color:{C["muted"]};margin-right:12px">'
            f'&#129302; {short_model}</span>'
        )
    if subagents:
        parts.append(
            f'<span style="font-size:10px;color:{C["muted"]};margin-right:12px">'
            f'&#128101; {subagents} subagent{"s" if subagents != 1 else ""}</span>'
        )

    if not parts:
        return ""
    return (f'<div style="padding:5px 24px 6px;background:{C["subtle"]};'
            f'border-bottom:1px solid {C["border"]}">' + "".join(parts) + "</div>")


def _task_rows(tasks: list) -> str:
    rows = ""
    for j, t in enumerate(tasks):
        bg     = C["card"] if j % 2 == 0 else C["subtle"]
        skills = _pills(t.get("domain_skills", []), t.get("tech_skills", []))
        h      = _fmt_h(t.get("human_hours", 0))
        rows += f"""
              <tr style="background:{bg}">
                <td style="width:3px;background:{C['accent_lt']};padding:0"></td>
                <td style="padding:10px 12px;border-bottom:1px solid {C['border']};
                           vertical-align:top;width:35%">
                  <div style="font-size:10px;color:{C['muted']};font-weight:600;
                              text-transform:uppercase;letter-spacing:0.4px">Task {j+1}</div>
                  <div style="font-size:12px;font-weight:600;color:{C['text']};
                              margin-top:2px;line-height:1.3">{t.get('title', '')}</div>
                  <div style="margin-top:5px">{skills}</div>
                </td>
                <td style="padding:10px 12px;border-bottom:1px solid {C['border']};
                           vertical-align:top;width:52%">
                  <div style="font-size:12px;color:{C['text']};line-height:1.55">
                    {t.get('what_got_done', '')}
                  </div>
                </td>
                <td style="padding:10px 12px;border-bottom:1px solid {C['border']};
                           vertical-align:middle;text-align:center;width:13%">
                  <div style="font-size:15px;font-weight:700;color:{C['accent']}">{h}</div>
                  <div style="font-size:9px;color:{C['muted']};text-transform:uppercase;
                              letter-spacing:0.4px;margin-top:1px">human</div>
                </td>
              </tr>"""
    return rows


def _goals_summary(goals: list, session_lookup: dict = None, session_metrics: dict = None) -> str:
    if session_lookup is None:
        session_lookup = {}
    if session_metrics is None:
        session_metrics = {}

    VISIBLE = 5
    sorted_goals = list(goals)
    n_extra = max(0, len(sorted_goals) - VISIBLE)

    def _goal_row(i: int, g: dict) -> str:
        gid         = f"goal-{i}"
        n           = len(g.get("tasks", []))
        h           = _fmt_h(g.get("human_hours", 0))
        bg          = C["subtle"] if i % 2 == 0 else C["card"]
        top_d, _    = _top_skills_for_goal(g)
        skill_pills = _pills(top_d, [])
        task_sub    = f'{n} task{"s" if n != 1 else ""}'
        doc_html    = _doc_refs_html(g.get("docs_referenced", []))
        date_badge  = _date_badge(g.get("date", ""))
        tasks       = g.get("tasks", [])

        return f"""
        <tr id="{gid}-hdr" style="background:{bg};cursor:pointer"
            onclick="toggleDetail('{gid}')">
          <td style="padding:10px 10px;border-bottom:1px solid {C['border']};
                     vertical-align:top;width:4%">
            <div style="width:22px;height:22px;background:{C['accent']};border-radius:50%;
                        color:#fff;font-size:11px;font-weight:700;text-align:center;
                        line-height:22px">{i+1}</div>
          </td>
          <td style="padding:10px 8px;border-bottom:1px solid {C['border']};
                     vertical-align:top;width:50%">
            <div style="font-size:12px;font-weight:600;color:{C['text']};line-height:1.35">
              <span id="{gid}-arrow" style="font-size:10px;color:{C['accent']};
                                            margin-right:5px">&#9654;</span>
              {date_badge}{g.get('label') or g.get('title', '')}
            </div>
            {f'<div style="margin-top:5px">{doc_html}</div>' if doc_html else ''}
          </td>
          <td style="padding:10px 8px;border-bottom:1px solid {C['border']};
                     vertical-align:middle;width:34%">
            <div>{skill_pills}</div>
            <div style="font-size:10px;color:{C['muted']};margin-top:5px">{task_sub}</div>
          </td>
          <td style="padding:10px 8px;border-bottom:1px solid {C['border']};
                     vertical-align:middle;text-align:right;width:12%">
            <div style="font-size:16px;font-weight:700;color:{C['accent']}">{h}</div>
            <div style="font-size:10px;color:{C['muted']};margin-top:1px">human est.</div>
          </td>
        </tr>
        <tr id="{gid}-tasks" style="display:none">
          <td colspan="4" style="padding:0 8px 12px;background:{C['bg']}">
            {_goal_context_bar(g, session_lookup)}
            <table width="100%" cellpadding="0" cellspacing="0"
                   style="border:1px solid {C['border']};border-radius:6px;overflow:hidden">
              <tr style="background:{C['accent_lt']}">
                <td style="width:3px;padding:0"></td>
                <th style="padding:6px 12px;text-align:left;font-size:10px;font-weight:700;
                           color:{C['accent']};text-transform:uppercase;letter-spacing:0.5px;
                           border-bottom:1px solid {C['border']};width:35%">Task &amp; Skills</th>
                <th style="padding:6px 12px;text-align:left;font-size:10px;font-weight:700;
                           color:{C['accent']};text-transform:uppercase;letter-spacing:0.5px;
                           border-bottom:1px solid {C['border']};width:52%">What Got Done</th>
                <th style="padding:6px 12px;text-align:center;font-size:10px;font-weight:700;
                           color:{C['accent']};text-transform:uppercase;letter-spacing:0.5px;
                           border-bottom:1px solid {C['border']};width:13%">Time</th>
              </tr>
              {_task_rows(tasks)}
            </table>
          </td>
        </tr>"""

    rows = ""
    for i, g in enumerate(sorted_goals[:VISIBLE]):
        rows += _goal_row(i, g)

    if n_extra > 0:
        label = f"Show {n_extra} more project{'s' if n_extra != 1 else ''}"
        rows += f"""
        <tr>
          <td colspan="4" style="padding:0;border-bottom:1px solid {C['border']}">
            <button id="goals-show-more" onclick="toggleExtraGoals({n_extra})"
                    style="width:100%;background:{C['subtle']};border:none;border-top:1px solid {C['border']};
                           padding:8px 16px;font-size:11px;font-weight:600;color:{C['accent']};
                           cursor:pointer;text-align:center;font-family:inherit">
              &#9654; {label}
            </button>
          </td>
        </tr>"""
        extra_rows = ""
        for i, g in enumerate(sorted_goals[VISIBLE:], start=VISIBLE):
            extra_rows += _goal_row(i, g)
        rows += f'<tbody id="goals-extra" style="display:none">{extra_rows}</tbody>'

    return f'<tbody>{rows}</tbody>'


def _share_bar(target_date: str, goals: list, headline: str, total_human_h: float) -> str:
    return f"""
  <tr>
    <td style="background:#ffffff;padding:7px 24px;
               border-left:1px solid {C['border']};border-right:1px solid {C['border']};
               border-bottom:1px solid {C['border']}">
      <span style="font-size:10px;color:{C['muted']}">
        Generated locally from your Claude Code session files &mdash; no telemetry, no cloud uploads.
      </span>
    </td>
  </tr>"""


def generate_html(target_date: str, analysis: dict, sessions: list,
                  max_width: int = 1080) -> str:
    goals     = analysis.get("goals", [])
    goals     = sorted(goals, key=lambda g: g.get("human_hours", 0), reverse=True)
    narrative = analysis.get("day_narrative", "")
    headline  = analysis.get("headline", f"Daily Report — {target_date}")
    n_sessions = analysis.get("sessions_count", len(sessions))
    projects  = sorted({s["project"] for s in sessions})

    total_human_h = sum(g.get("human_hours", 0) for g in goals)
    total_tasks   = sum(len(g.get("tasks", [])) for g in goals)

    totals_row = f"""
        <tr style="background:{C['accent_lt']}">
          <td style="padding:10px 16px;border-top:2px solid {C['border']}"></td>
          <td style="padding:10px 16px;border-top:2px solid {C['border']};
                     font-size:12px;font-weight:700;color:{C['accent']}">
            {len(goals)} project{'s' if len(goals) != 1 else ''} &nbsp;·&nbsp; {total_tasks} tasks total
          </td>
          <td style="padding:10px 16px;border-top:2px solid {C['border']}"></td>
          <td style="padding:10px 16px;border-top:2px solid {C['border']};
                     text-align:right;font-size:18px;font-weight:700;color:{C['accent']}">
            {_fmt_h(total_human_h)}
          </td>
        </tr>"""

    session_lookup = {}
    for s in sessions:
        session_lookup[s["project"]] = s
        last = s["project"].replace("\\", "/").split("/")[-1]
        session_lookup.setdefault(last, s)

    project_label_map = {}
    for g in goals:
        raw = g.get("project", "")
        label = g.get("label") or g.get("title", "")
        if raw and label:
            project_label_map[raw] = label
            last = raw.replace("\\", "/").split("/")[-1]
            project_label_map.setdefault(last, label)

    js = """
<script>
function toggleDetail(id) {
  var tasks = document.getElementById(id + '-tasks');
  var arrow = document.getElementById(id + '-arrow');
  var hdr   = document.getElementById(id + '-hdr');
  if (!tasks) return;
  var openDisplay = tasks.tagName.toLowerCase() === 'tr' ? 'table-row' : 'block';
  var open = tasks.style.display === openDisplay;
  tasks.style.display  = open ? 'none'      : openDisplay;
  hdr.style.background = open ? ''          : '#e8f2fb';
  if (arrow) arrow.innerHTML = open ? '&#9654;' : '&#9660;';
}
function toggleFormula(id) {
  var el    = document.getElementById(id);
  var arrow = document.getElementById(id + '-arrow');
  if (!el) return;
  var open = el.style.display !== 'none';
  el.style.display = open ? 'none' : 'block';
  if (arrow) arrow.innerHTML = open ? '&#9654; formula' : '&#9660; formula';
}
function toggleFormulaCol() {
  var btn  = document.getElementById('formula-col-toggle');
  var cols = document.querySelectorAll('.formula-col');
  var hide = btn.getAttribute('data-open') === '1';
  cols.forEach(function(el) { el.style.display = hide ? 'none' : ''; });
  btn.setAttribute('data-open', hide ? '0' : '1');
  btn.innerHTML = hide ? '&#9654; Insert deterministic formula' : '&#9660; Hide deterministic formula';
}
function toggleExtraGoals(count) {
  var extra = document.getElementById('goals-extra');
  var btn   = document.getElementById('goals-show-more');
  if (!extra) return;
  var showing = extra.style.display !== 'none';
  extra.style.display = showing ? 'none' : '';
  btn.innerHTML = showing
    ? '&#9654; Show ' + count + ' more project' + (count === 1 ? '' : 's')
    : '&#9660; Show fewer';
}
window.onload = function() {
  var hint = document.getElementById('expand-hint');
  if (hint) hint.style.display = 'block';
};
</script>"""

    heuristic_dates  = analysis.get("heuristic_dates", [])
    active_dates     = analysis.get("active_dates", [])
    heuristic_banner = ""
    if heuristic_dates:
        n_h = len(heuristic_dates)
        n_t = len(active_dates) if active_dates else n_h
        scope = "All days in this report" if n_h == n_t else f"{n_h} of {n_t} days"
        heuristic_banner = f"""
  <tr>
    <td style="background:{C['orange_lt']};padding:12px 24px;
               border-left:2px solid {C['orange']};border-right:1px solid {C['border']}">
      <div style="font-size:12px;font-weight:700;color:{C['orange']};margin-bottom:4px">
        &#9888; Approximate Estimates</div>
      <div style="font-size:11px;color:{C['text']};line-height:1.5">
        {scope} used <strong>heuristic fallback</strong> because the AI analysis API was unavailable.
        Re-run with <code style="font-size:10px;background:#fff;padding:1px 5px;border-radius:3px">
        python donewhatihave.py --refresh</code> when the API is available for precise results.
      </div>
    </td>
  </tr>"""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>What I Did (Claude) — {target_date}</title>
<style>
  body {{ -webkit-font-smoothing: antialiased; text-rendering: optimizeLegibility; }}
  .report-wrap {{ max-width: {max_width}px; width: 100%; margin: 0 auto; }}
  @media screen and (max-width: 640px) {{
    .report-wrap {{ max-width: 100% !important; }}
  }}
  ::-webkit-scrollbar {{ width: 8px; }}
  ::-webkit-scrollbar-track {{ background: {C['bg']}; }}
  ::-webkit-scrollbar-thumb {{ background: {C['border']}; border-radius: 4px; }}
  ::-webkit-scrollbar-thumb:hover {{ background: {C['muted']}; }}
</style>
{js}
</head>
<body style="margin:0;padding:0;background:{C['bg']};
      font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Arial,sans-serif;color:{C['text']}">

<table width="100%" cellpadding="0" cellspacing="0" style="background:{C['bg']};padding:24px 16px">
<tr><td align="center">
<table class="report-wrap" width="{max_width}" cellpadding="0" cellspacing="0" style="max-width:{max_width}px;width:100%">

  <!-- HEADER -->
  <tr>
    <td bgcolor="#24292f" style="background:linear-gradient(135deg,#24292f,#1b1f23);border-radius:9px 9px 0 0;padding:22px 24px">
      <div style="font-size:10px;color:rgba(255,255,255,0.6);letter-spacing:1.2px;
                  text-transform:uppercase;margin-bottom:4px">
        {target_date} &nbsp;·&nbsp; Claude Code Impact Report
      </div>
      <div style="font-size:20px;font-weight:700;color:#fff;line-height:1.3">
        &#129302; {headline}
      </div>
    </td>
  </tr>

  {_share_bar(target_date, goals, headline, total_human_h)}

  <!-- PRIVACY -->
  <tr>
    <td style="background:{C['card']};padding:6px 24px;
               border-left:1px solid {C['border']};border-right:1px solid {C['border']}">
      <div style="font-size:9px;color:{C['muted']};text-align:center">
        &#128274; <strong style="color:{C['text']}">Your data, private to you.</strong>
        Generated locally from your Claude Code session logs &mdash; no telemetry, no cloud uploads.
      </div>
    </td>
  </tr>

  {heuristic_banner}

  {_impact_hero(analysis, target_date)}

  <!-- NARRATIVE -->
  <tr>
    <td style="background:{C['card']};padding:16px 24px 18px;
               border-left:1px solid {C['border']};border-right:1px solid {C['border']}">
      {_narrative_block(goals, narrative)}
    </td>
  </tr>

  {_kpi_section(goals, analysis, n_sessions,
              sum(s.get("git_ops", []).count("pr") for s in sessions),
              sum(s.get("git_ops", []).count("commit") for s in sessions))}

  {_leverage_banner(goals, analysis)}

  <!-- WHAT GOT ACCOMPLISHED -->
  <tr>
    <td style="background:{C['card']};padding:0;
               border-left:1px solid {C['border']};border-right:1px solid {C['border']}">
      <table width="100%" cellpadding="0" cellspacing="0"><tr><td bgcolor="#24292f" style="background:linear-gradient(135deg,#24292f,#1b1f23);padding:10px 24px">
        <div style="font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:1px;
                    color:rgba(255,255,255,0.7)">What Got Accomplished</div>
        <div style="font-size:11px;color:rgba(255,255,255,0.5);margin-top:2px">
          Detailed project breakdown with task-level evidence</div>
      </td></tr></table>
      <div style="padding:14px 24px 16px">
      <table width="100%" cellpadding="0" cellspacing="0"
             style="border:1px solid {C['border']};border-radius:7px;overflow:hidden">
        {_goals_summary(goals, session_lookup, analysis.get("session_metrics", {}))}
        <tbody>{totals_row}</tbody>
      </table>
      <div id="expand-hint" style="display:none;font-size:11px;color:{C['muted']};
                                    text-align:right;margin-top:6px">
        Click a project to see task details &#9656;
      </div>
      </div>
    </td>
  </tr>

  {_what_i_work_on(goals, sessions, project_label_map)}

  {_skills_mobilized(goals)}

  {_collaboration_intent(sessions, project_label_map, analysis)}

  {_work_pattern(sessions)}

  {_activity_bar(analysis, sessions)}

  <!-- ESTIMATION EVIDENCE -->
  <tr>
    <td style="background:{C['card']};padding:0 24px 12px;
               border-left:1px solid {C['border']};border-right:1px solid {C['border']}">
      <div id="evidence-hdr" style="cursor:pointer;padding:10px 0 6px"
           onclick="toggleDetail('evidence')">
        <span id="evidence-arrow" style="font-size:10px;color:{C['accent']};margin-right:5px">&#9654;</span>
        <span style="font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:0.8px;
                     color:{C['muted']}">Estimation Evidence &mdash; how these numbers were calculated</span>
      </div>
      <div id="evidence-tasks" style="display:none">
        {_estimation_waterfall_inner(goals, analysis)}
      </div>
    </td>
  </tr>

  <!-- FOOTER -->
  <tr>
    <td bgcolor="#1f2328" style="background:{C['text']};border-radius:0 0 9px 9px;padding:16px 24px;
               text-align:center">
      <div style="font-size:13px;font-weight:700;color:#ffffff;margin-bottom:4px">
        claude-whatidid &mdash; Your Claude Code Impact Report
      </div>
      <div style="font-size:11px;color:rgba(255,255,255,0.55);margin-bottom:8px">
        Powered by the Anthropic API &mdash; built on the Microsoft What-I-Did-Copilot framework.
      </div>
      <div style="font-size:10px;color:rgba(255,255,255,0.25);margin-top:10px">
        {target_date} &nbsp;·&nbsp; Claude Code Impact Report
      </div>
    </td>
  </tr>

</table>
</td></tr>
</table>
</body>
</html>"""
