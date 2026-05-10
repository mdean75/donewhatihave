#!/usr/bin/env python3
"""claude-whatidid — daily Claude Code activity report generator."""

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

from harvest import get_sessions_for_date
from analyze import analyze_day, check_api_health, has_cli_fallback, _cache_path
from report import generate_html

_SKILL_TEMPLATE = """\
---
description: Generate a Claude Code activity report for today or a specific date. Use when asked "what did I do today", "show my activity", or "generate a report". Accepts the same date arguments as the CLI (e.g. /donewhatihave --from 7D).
argument-hint: "[--date DATE | --from DATE [--to DATE] | --refresh]"
allowed-tools: Bash({wrapper_path}*)
---

Run the claude-whatidid report tool:

```!
{wrapper_path} --no-open $ARGUMENTS
```

Summarize the activity report above. Call out the most significant goals accomplished, total estimated human-equivalent hours, and any patterns worth noting. Keep it to 3-5 bullet points.
"""

_WRAPPER_TEMPLATE = """\
#!/bin/sh
exec python3 {script_path} "$@"
"""


# ── skill install ────────────────────────────────────────────────────────────

def _install_skill() -> None:
    script_path = Path(__file__).resolve()

    # Write wrapper to ~/.local/bin/whatidid so the skill doesn't embed the project path
    bin_dir = Path.home() / ".local" / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    wrapper_path = bin_dir / "donewhatihave"
    wrapper_path.write_text(_WRAPPER_TEMPLATE.format(script_path=script_path), encoding="utf-8")
    wrapper_path.chmod(0o755)
    print(f"Installed wrapper        ->  {wrapper_path}")

    skill_dir = Path.home() / ".claude" / "skills" / "donewhatihave"
    skill_file = skill_dir / "SKILL.md"
    skill_dir.mkdir(parents=True, exist_ok=True)
    skill_file.write_text(
        _SKILL_TEMPLATE.format(wrapper_path=wrapper_path),
        encoding="utf-8",
    )
    print(f"Installed /donewhatihave skill  ->  {skill_file}")
    print("Use /donewhatihave inside any Claude Code session.")
    if str(bin_dir) not in os.environ.get("PATH", ""):
        print(f"\n  Note: add {bin_dir} to your PATH if you want to run `donewhatihave` from the terminal:"
              f"\n    echo 'export PATH=\"$HOME/.local/bin:$PATH\"' >> ~/.zshrc")


# ── date parsing ─────────────────────────────────────────────────────────────

_LOOKBACK_RE = re.compile(r"^(\d+)([DWM])$", re.IGNORECASE)

def _parse_date(s: str) -> date:
    """Parse a date string in several formats including lookback shortcuts."""
    today = date.today()
    m = _LOOKBACK_RE.match(s)
    if m:
        n, unit = int(m.group(1)), m.group(2).upper()
        if unit == "D":
            return today - timedelta(days=n)
        elif unit == "W":
            return today - timedelta(weeks=n)
        elif unit == "M":
            return today - timedelta(days=n * 30)
    for fmt in ("%Y-%m-%d", "%m-%d-%Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Unrecognised date: {s!r}  (use YYYY-MM-DD, MM-DD-YYYY, or 7D/2W/1M)")


def _date_range(start: date, end: date):
    """Yield each date from start to end inclusive."""
    d = start
    while d <= end:
        yield d
        d += timedelta(days=1)


# ── merge multi-day analyses ──────────────────────────────────────────────────

def _merge_analyses(day_analyses: list[dict]) -> dict:
    """Combine multiple daily analysis dicts into one summary dict."""
    if not day_analyses:
        return {}
    if len(day_analyses) == 1:
        return day_analyses[0]

    merged_goals: list[dict] = []
    merged_sessions: list[dict] = []
    total_hours = 0.0

    for day in day_analyses:
        merged_goals.extend(day.get("goals", []))
        merged_sessions.extend(day.get("sessions", []))
        total_hours += sum(g.get("human_hours", 0) for g in day.get("goals", []))

    projects = list(dict.fromkeys(g.get("project", "") for g in merged_goals if g.get("project")))
    proj_str = ", ".join(projects[:3]) + (" +" + str(len(projects) - 3) + " more" if len(projects) > 3 else "")
    n_days = len(day_analyses)
    headline = (
        f"{len(merged_goals)} goals across {len(projects)} project(s) "
        f"over {n_days} days ({total_hours:.1f}h estimated)"
    )
    narrative = f"Work over {n_days} days covering {proj_str}. {total_hours:.1f}h of human-equivalent effort."

    return {
        "headline": headline,
        "primary_focus": day_analyses[-1].get("primary_focus", ""),
        "day_narrative": narrative,
        "goals": merged_goals,
        "sessions": merged_sessions,
        "total_human_hours": total_hours,
    }


# ── terminal summary ──────────────────────────────────────────────────────────

def _print_summary(analysis: dict, date_label: str) -> None:
    """Print a brief terminal summary of the analysis."""
    goals = analysis.get("goals", [])
    sessions = analysis.get("sessions", [])
    total_hours = sum(g.get("human_hours", 0) for g in goals)

    print(f"\n{'═' * 60}")
    print(f"  claude-whatidid  •  {date_label}")
    print(f"{'═' * 60}")

    headline = analysis.get("headline", "")
    if headline:
        print(f"\n  {headline}\n")

    print(f"  Sessions  : {len(sessions)}")
    print(f"  Goals     : {len(goals)}")
    print(f"  Est. hours: {total_hours:.2f}h (human-equivalent without AI)")

    if goals:
        print("\n  Goals:")
        for g in goals:
            h = g.get("human_hours", 0)
            print(f"    [{h:4.1f}h]  {g.get('title', '')}")

    print(f"\n{'─' * 60}\n")


# ── API health check with retry ───────────────────────────────────────────────

def _ensure_api_ready(skip_check: bool = False) -> bool:
    """Return True when analysis can proceed (API or CLI fallback available)."""
    if skip_check:
        return True

    status, msg = check_api_health()
    if status == "ok":
        return True

    if status == "auth":
        if has_cli_fallback():
            print("  (No API key — will use claude CLI for analysis.)")
            return True
        print(f"\n[!] No API key and claude CLI not found.")
        print("    Set ANTHROPIC_API_KEY, or install Claude Code (https://claude.ai/code).")
        print("    Tip: echo 'sk-ant-...' > ~/.anthropic_api_key")
        return False

    # status == "down" — API reachable but erroring
    print(f"\n[!] Anthropic API unavailable: {msg}")
    print("    Will fall back to heuristic analysis (no LLM).")
    answer = input("    Continue anyway? [y/N] ").strip().lower()
    return answer in ("y", "yes")


# ── open in browser ───────────────────────────────────────────────────────────

def _open_html(path: Path) -> None:
    """Open an HTML file in the default browser (macOS / Linux)."""
    try:
        if sys.platform == "darwin":
            subprocess.run(["open", str(path)], check=True)
        else:
            subprocess.run(["xdg-open", str(path)], check=True)
    except Exception as exc:
        print(f"[!] Could not open browser: {exc}")
        print(f"    Open manually: {path}")


# ── main ──────────────────────────────────────────────────────────────────────

def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="whatidid",
        description="Generate a Claude Code activity report for a day or date range.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Date formats accepted:
  YYYY-MM-DD   2026-05-09
  MM-DD-YYYY   05-09-2026
  MM/DD/YYYY   05/09/2026
  Lookback     7D  (7 days ago)  |  2W  |  1M

Examples:
  whatidid                          # today
  whatidid --date 2026-05-08        # specific day
  whatidid --from 7D                # last 7 days
  whatidid --from 2026-05-01 --to 2026-05-09
  whatidid --refresh                # bypass cache

Sessions are stored in ~/.claude/projects/
API key  : set ANTHROPIC_API_KEY environment variable
""",
    )
    p.add_argument("--date", metavar="DATE", help="Single date to report on (default: today)")
    p.add_argument("--from", dest="from_date", metavar="DATE", help="Start of date range")
    p.add_argument("--to", dest="to_date", metavar="DATE", help="End of date range (default: today)")
    p.add_argument("--refresh", action="store_true", help="Bypass cached analysis and re-run")
    p.add_argument("--lock", action="store_true", help="Lock cached analysis so --refresh won't overwrite it")
    p.add_argument("--no-open", action="store_true", help="Don't open the report in a browser")
    p.add_argument("--no-api-check", action="store_true", help="Skip API health check at startup")
    p.add_argument("--output", metavar="FILE", help="Custom output filename (default: report_<label>.html)")
    p.add_argument("--install", action="store_true", help="Install the /whatidid Claude Code skill and exit")
    return p


def main() -> None:
    parser = _build_parser()
    args = parser.parse_args()

    if args.install:
        _install_skill()
        sys.exit(0)

    today = date.today()

    # Resolve date range
    if args.date and (args.from_date or args.to_date):
        parser.error("--date cannot be combined with --from / --to")

    if args.date:
        try:
            start = end = _parse_date(args.date)
        except ValueError as e:
            parser.error(str(e))
    elif args.from_date:
        try:
            start = _parse_date(args.from_date)
            end = _parse_date(args.to_date) if args.to_date else today
        except ValueError as e:
            parser.error(str(e))
        if start > end:
            parser.error("--from date must be before --to date")
    else:
        start = end = today

    dates = list(_date_range(start, end))
    multi_day = len(dates) > 1
    date_label = (
        f"{start.isoformat()} → {end.isoformat()}" if multi_day else start.isoformat()
    )
    safe_label = (
        f"{start.isoformat()}_{end.isoformat()}" if multi_day else start.isoformat()
    )

    print(f"\nclaude-whatidid  |  {date_label}")
    print(f"Sessions source  :  ~/.claude/projects/")

    # API health
    if not _ensure_api_ready(skip_check=args.no_api_check):
        sys.exit(1)

    # Harvest + analyse each day
    day_analyses: list[dict] = []

    for d in dates:
        label = d.isoformat()
        print(f"\n[{label}] Harvesting sessions...", end="", flush=True)
        sessions = get_sessions_for_date(label)
        print(f" {len(sessions)} session(s) found.")

        if not sessions:
            print(f"[{label}] No sessions -- skipping.")
            continue

        print(f"[{label}] Analysing...", end="", flush=True)
        result = analyze_day(label, sessions, refresh=args.refresh)
        goals = result.get("goals", [])
        hours = sum(g.get("human_hours", 0) for g in goals)
        print(f" {len(goals)} goal(s), {hours:.1f}h estimated.")

        # Lock the cache if requested
        if args.lock:
            try:
                cf = _cache_path(label)
                if cf.exists():
                    data = json.loads(cf.read_text(encoding="utf-8"))
                    data["locked"] = True
                    cf.write_text(json.dumps(data, indent=2), encoding="utf-8")
            except Exception:
                pass

        # Attach sessions to result so report.py can access them
        result.setdefault("sessions", sessions)
        day_analyses.append(result)

    if not day_analyses:
        print("\nNo activity found for the requested date(s). Nothing to report.")
        sys.exit(0)

    # Merge if multi-day
    if multi_day:
        analysis = _merge_analyses(day_analyses)
        all_sessions = [s for day in day_analyses for s in day.get("sessions", [])]
        analysis["sessions"] = all_sessions
    else:
        analysis = day_analyses[0]

    # Terminal summary
    _print_summary(analysis, date_label)

    # Generate HTML
    print("Generating HTML report…", end="", flush=True)
    sessions_for_report = analysis.get("sessions", [])
    html = generate_html(date_label, analysis, sessions_for_report)
    print(" done.")

    # Save
    if args.output:
        out_path = Path(args.output)
    else:
        out_path = Path(f"report_{safe_label}.html")

    out_path.write_text(html, encoding="utf-8")
    print(f"Report saved  →  {out_path.resolve()}")

    # Open in browser
    if not args.no_open:
        _open_html(out_path)


if __name__ == "__main__":
    main()
