# claude-whatidid

Generates a daily activity report from your Claude Code sessions. Reads the JSONL files Claude Code writes to `~/.claude/projects/`, sends them to the Anthropic API for analysis, and produces a self-contained HTML report.

Inspired by [Microsoft's What-I-Did-Copilot](https://github.com/microsoft/What-I-Did-Copilot).

## Requirements

- Python 3.11+
- Claude Code installed and used (sessions in `~/.claude/projects/`)
- For AI analysis: either `ANTHROPIC_API_KEY` set, or the `claude` CLI on your PATH (Claude Code satisfies this automatically)

No third-party Python packages required — only the standard library.

## Setup

```bash
git clone <this-repo>
cd claude-whatidid
export ANTHROPIC_API_KEY=sk-ant-...
```

## Usage

```bash
python3 whatidid.py                           # today
python3 whatidid.py --date 2026-05-09         # specific day
python3 whatidid.py --from 7D                 # last 7 days
python3 whatidid.py --from 2026-05-01 --to 2026-05-08  # date range
```

The report opens automatically in your browser and is saved as `report_<date>.html`.

## Options

| Flag | Description |
|---|---|
| `--date DATE` | Report for a single date (default: today) |
| `--from DATE` | Start of a date range |
| `--to DATE` | End of a date range (default: today) |
| `--refresh` | Re-analyse even if a cached result exists |
| `--lock` | Freeze the cached result so `--refresh` won't overwrite it |
| `--output FILE` | Custom output filename |
| `--no-open` | Save the HTML but don't open it in a browser |
| `--no-api-check` | Skip the API health check at startup |

### Date formats

All of these are accepted:

```
2026-05-09      YYYY-MM-DD
05-09-2026      MM-DD-YYYY
05/09/2026      MM/DD/YYYY
7D              7 days ago
2W              2 weeks ago
1M              ~30 days ago
```

## Claude Code slash command

You can add `/whatidid` as a slash command so it's available directly inside any Claude Code session.

**1. Create the skill directory:**

```bash
mkdir -p ~/.claude/skills/whatidid
```

**2. Create `~/.claude/skills/whatidid/SKILL.md`** with the following content (update the path to match where you cloned this repo):

```markdown
---
description: Generate a Claude Code activity report for today or a specific date. Use when asked "what did I do today", "show my activity", or "generate a report". Accepts the same date arguments as the CLI (e.g. /whatidid --from 7D).
argument-hint: "[--date DATE | --from DATE [--to DATE] | --refresh]"
allowed-tools: Bash(python3 /path/to/claude-whatidid/whatidid.py*)
---

Run the claude-whatidid report tool:

\```!
python3 /path/to/claude-whatidid/whatidid.py --no-open $ARGUMENTS
\```

Summarize the activity report above. Call out the most significant goals accomplished, total estimated human-equivalent hours, and any patterns worth noting. Keep it to 3–5 bullet points.
```

Replace `/path/to/claude-whatidid` with the actual path where you cloned the repo.

**3. Use it in any Claude Code session:**

```
/whatidid                    # today
/whatidid --date 2026-05-09  # specific day
/whatidid --from 7D          # last 7 days
/whatidid --refresh          # bypass cache
```

The skill runs the report, saves the HTML file, and asks Claude to give a brief verbal summary of what it found. The `--no-open` flag is included automatically since opening a browser from inside a Claude Code chat doesn't work; open `report_<date>.html` manually if you want the full visual report.

The skill file lives in `~/.claude/skills/` so it's available across all your projects, not just this one. No restart required — Claude Code picks up new skills immediately.

## How it works

1. **Harvest** — scans `~/.claude/projects/` for JSONL session files matching the target date. Subagent files (stored under `<session-uuid>/subagents/`) are merged into their parent session.
2. **Analyse** — builds a transcript per project and sends it to Claude (Haiku by default) with a structured prompt. The model groups work into business goals, estimates human-equivalent hours, and classifies skills used.
3. **Report** — renders a self-contained HTML file with KPI cards, goal breakdowns, session timelines, and an intent chart.

Results are cached in `cache/<date>.json`. Re-running the same date uses the cache unless you pass `--refresh`.

## Model

The default analysis model is `claude-haiku-4-5-20251001` (fast, cheap). Override it:

```bash
WHATIDID_MODEL=claude-sonnet-4-6 python3 whatidid.py
```

## No API key

If `ANTHROPIC_API_KEY` is not set, the tool first tries to run analysis via the `claude` CLI (if it's on your PATH). This works automatically if you have Claude Code installed and authenticated — no extra setup needed.

If the `claude` CLI is also unavailable, the tool falls back to a heuristic analysis — it still produces a report, but goal grouping and effort estimates are rule-based rather than AI-generated.
