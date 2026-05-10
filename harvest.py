"""
harvest.py — Read Claude Code session JSONL files and extract structured activity data.

Sessions are stored at ~/.claude/projects/<encoded-project-path>/<uuid>.jsonl
Subagents are stored at ~/.claude/projects/<encoded-project-path>/<uuid>/subagents/agent-*.jsonl
"""
import json
import os as _os
import re as _re
import sys as _sys
from datetime import datetime
from pathlib import Path

PROJECTS_DIR = Path.home() / ".claude" / "projects"
_HOME = Path.home()
_SELF_PATTERN = _re.compile(r'whatidid|claude-whatidid|activity report', _re.I)

_LOGIC_EXTS = {
    ".py", ".js", ".ts", ".jsx", ".tsx", ".go", ".rs", ".java", ".cs",
    ".cpp", ".c", ".h", ".hpp", ".sh", ".bash", ".zsh", ".ps1", ".rb",
    ".php", ".r", ".sql", ".kt", ".swift", ".dart", ".scala", ".ex", ".exs",
    ".vue", ".svelte", ".tf", ".hcl",
}

_APPROVALS = {
    "yes", "y", "yep", "yeah", "yup", "no", "n", "nope",
    "ok", "okay", "sure", "fine", "right", "correct",
    "proceed", "go ahead", "go for it", "do it", "do that",
    "looks good", "sounds good", "that's fine", "that works",
    "approved", "continue", "perfect", "great", "good",
    "got it", "understood", "makes sense",
}


def _is_approval(text: str) -> bool:
    cleaned = text.strip().rstrip(".!").lower()
    if len(cleaned.split()) > 8:
        return False
    return cleaned in _APPROVALS


def _extract_text(content) -> str:
    """Extract plain text from message content (string or content-block list)."""
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                parts.append(block.get("text", ""))
        return "\n".join(parts).strip()
    return ""


def _tool_summary(name: str, inp: dict) -> str:
    """Generate a human-readable one-liner for a tool invocation."""
    if name == "Bash":
        cmd = inp.get("command", "").strip()
        desc = inp.get("description", "").strip()
        if desc:
            return f"Bash: {desc}"
        return f"Bash: {cmd[:80]}" if cmd else "Bash"
    if name in ("Read",):
        return f"Read {Path(inp.get('file_path', '')).name}"
    if name in ("Write",):
        return f"Write {Path(inp.get('file_path', '')).name}"
    if name in ("Edit",):
        return f"Edit {Path(inp.get('file_path', '')).name}"
    if name == "Glob":
        return f"Glob {inp.get('pattern', '')}"
    if name == "Grep":
        return f"Grep {inp.get('pattern', '')}"
    if name in ("LS", "Ls"):
        return f"List {inp.get('path', '')}"
    if name == "WebFetch":
        url = inp.get("url", "")
        return f"WebFetch {url[:60]}"
    if name == "WebSearch":
        return f"WebSearch: {inp.get('query', '')[:60]}"
    if name == "Agent":
        desc = inp.get("description", "") or inp.get("prompt", "")[:40]
        return f"Agent: {desc}"
    if name == "NotebookEdit":
        return f"NotebookEdit {Path(inp.get('notebook_path', '')).name}"
    return name


def _classify_tool(summary: str) -> str:
    """Return 'read', 'edit', 'run', 'search', or 'other'."""
    sl = summary.lower()
    if sl.startswith(("read ", "list ", "ls ")):
        return "read"
    if sl.startswith(("write ", "edit ", "notebookedit ")):
        return "edit"
    if sl.startswith("bash"):
        return "run"
    if sl.startswith(("glob ", "grep ", "websearch", "webfetch")):
        return "search"
    if sl.startswith("agent"):
        return "other"
    return "other"


def _get_ai_title(records: list) -> str:
    for r in records:
        if r.get("type") == "ai-title":
            return r.get("aiTitle", "")
    return ""


def _get_model(records: list) -> str:
    for r in records:
        if r.get("type") == "assistant":
            return r.get("message", {}).get("model", "")
    return ""


def _detect_git_ops(messages: list) -> list:
    ops = []
    _pr_kw = {"create the pr", "create a pr", "gh pr create", "pull request", "open a pr", "open pr"}
    _commit_kw = {"commit", "git commit", "push to remote", "push to origin", "push it", "commit and push"}
    for m in messages:
        txt = m.get("text", "").lower()
        tools_text = " ".join(m.get("tools_after", [])).lower()
        if any(k in txt for k in _pr_kw) or "create pr" in tools_text or "gh pr create" in tools_text:
            if "pr" not in ops[-1:]:
                ops.append("pr")
        if any(k in txt for k in _commit_kw) or "git commit" in tools_text:
            if "commit" not in ops[-1:]:
                ops.append("commit")
    return ops


def _parse_records(jsonl_file: Path) -> list:
    records = []
    try:
        with open(jsonl_file, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    records.append(json.loads(line))
                except Exception:
                    continue
    except Exception:
        pass
    return records


def _merge_subagent_records(session_uuid: Path, target_date: str,
                            messages: list, files_touched: set) -> int:
    """Parse subagent JSONL files and fold their activity into the parent session.
    Returns the number of subagent files merged."""
    subagent_dir = session_uuid / "subagents"
    if not subagent_dir.exists():
        return 0

    merged = 0
    for agent_file in subagent_dir.glob("*.jsonl"):
        records = _parse_records(agent_file)

        has_date = any(
            r.get("timestamp", "")[:10] == target_date
            for r in records
            if r.get("type") in ("user", "assistant")
        )
        if not has_date:
            continue

        merged += 1

        pending_tools: list = []
        for r in records:
            ts = r.get("timestamp", "")
            if not ts or ts[:10] != target_date:
                continue

            if r.get("type") == "user" and not r.get("isMeta"):
                content = r.get("message", {}).get("content", "")
                text = _extract_text(content)
                if text and not _is_approval(text):
                    if pending_tools and messages and messages[-1]["role"] == "user":
                        messages[-1]["tools_after"].extend(pending_tools)
                        pending_tools = []
                    messages.append({
                        "role": "user",
                        "text": f"[subagent] {text}",
                        "timestamp": ts,
                        "tools_after": [],
                    })

            elif r.get("type") == "assistant":
                content = r.get("message", {}).get("content", [])
                if not isinstance(content, list):
                    continue
                for block in content:
                    if not isinstance(block, dict) or block.get("type") != "tool_use":
                        continue
                    tool_name = block.get("name", "")
                    tool_input = block.get("input", {}) or {}
                    summary = _tool_summary(tool_name, tool_input)
                    pending_tools.append(summary)
                    if tool_name in ("Write", "Edit"):
                        fp = tool_input.get("file_path", "")
                        if fp:
                            files_touched.add(fp)

        if pending_tools and messages and messages[-1]["role"] == "user":
            messages[-1]["tools_after"].extend(pending_tools)

    return merged


def _parse_session(jsonl_file: Path, target_date: str) -> dict | None:
    """Parse one session JSONL and return a session dict, or None if no activity on target_date."""
    records = _parse_records(jsonl_file)
    if not records:
        return None

    has_date = any(
        r.get("timestamp", "")[:10] == target_date
        for r in records
        if r.get("type") in ("user", "assistant")
    )
    if not has_date:
        return None

    # Extract session metadata from the first system/user record
    cwd = ""
    git_branch = ""
    entrypoint = "cli"
    for r in records:
        if r.get("type") in ("user", "system", "assistant"):
            if not cwd:
                cwd = r.get("cwd", "")
            if not git_branch:
                gb = r.get("gitBranch", "")
                if gb and gb != "HEAD":
                    git_branch = gb
            if not entrypoint:
                entrypoint = r.get("entrypoint", "cli")
            if cwd:
                break

    project_name = Path(cwd).name if cwd else jsonl_file.stem[:12]
    session_id = jsonl_file.stem

    messages: list = []
    files_touched: set = set()
    session_start = None
    session_end = None
    pending_tools: list = []

    for r in records:
        ts = r.get("timestamp", "")
        if not ts or ts[:10] != target_date:
            continue

        rtype = r.get("type", "")

        if rtype == "user" and not r.get("isMeta"):
            content = r.get("message", {}).get("content", "")
            # Skip pure tool_result user turns (they're Claude internal plumbing)
            if isinstance(content, list) and all(
                isinstance(b, dict) and b.get("type") == "tool_result"
                for b in content if isinstance(b, dict)
            ):
                continue
            text = _extract_text(content)
            if not text or _is_approval(text):
                continue

            if not session_start:
                session_start = ts
            session_end = ts

            # Attach any pending tools to the previous user message
            if pending_tools and messages and messages[-1]["role"] == "user":
                messages[-1]["tools_after"].extend(pending_tools)
                pending_tools = []

            messages.append({
                "role": "user",
                "text": text,
                "timestamp": ts,
                "tools_after": [],
            })

        elif rtype == "assistant":
            content = r.get("message", {}).get("content", [])
            if not isinstance(content, list):
                continue
            for block in content:
                if not isinstance(block, dict) or block.get("type") != "tool_use":
                    continue
                tool_name = block.get("name", "")
                tool_input = block.get("input", {}) or {}
                summary = _tool_summary(tool_name, tool_input)
                pending_tools.append(summary)

                if tool_name in ("Write", "Edit"):
                    fp = tool_input.get("file_path", "")
                    if fp:
                        files_touched.add(fp)

    # Flush any trailing pending tools
    if pending_tools and messages and messages[-1]["role"] == "user":
        messages[-1]["tools_after"].extend(pending_tools)

    # Pull in subagent activity
    subagent_parent = jsonl_file.parent / jsonl_file.stem
    subagents_merged = _merge_subagent_records(subagent_parent, target_date, messages, files_touched)

    user_messages = [m for m in messages if m["role"] == "user"]
    if not user_messages:
        return None

    tool_invocations = sum(len(m.get("tools_after", [])) for m in messages if m["role"] == "user")

    # Filter ghost sessions: 1 turn, no tools, no files — no real signal
    if len(user_messages) <= 1 and tool_invocations == 0 and not files_touched:
        return None

    # Filter self-recording: home-dir sessions whose content is a whatidid invocation
    if Path(cwd) == _HOME and _SELF_PATTERN.search(user_messages[0].get("text", "")):
        return None

    # Classify tool types
    reads = edits = runs = searches = 0
    for m in messages:
        for t in m.get("tools_after", []):
            kind = _classify_tool(t)
            if kind == "read":
                reads += 1
            elif kind == "edit":
                edits += 1
            elif kind == "run":
                runs += 1
            elif kind == "search":
                searches += 1

    # Estimate logic vs boilerplate for files we edited
    if files_touched:
        logic_files = sum(
            1 for f in files_touched
            if _os.path.splitext(f)[1].lower() in _LOGIC_EXTS
        )
        logic_frac = logic_files / len(files_touched)
    else:
        logic_frac = 1.0

    return {
        "session_id":        session_id,
        "project":           project_name,
        "project_path":      cwd or str(jsonl_file.parent),
        "repository":        "",
        "branch":            git_branch,
        "entrypoint":        entrypoint,
        "date":              target_date,
        "messages":          messages,
        "tokens":            {"input": 0, "output": 0, "cache_read": 0, "cache_creation": 0, "total": 0},
        "tokens_by_model":   {},
        "premium_requests":  0,
        "total_api_ms":      0,
        "code_changes":      {"filesModified": sorted(files_touched)} if files_touched else {},
        "model_used":        _get_model(records),
        "session_start":     session_start,
        "session_end":       session_end,
        "git_repos":         [],
        "git_ops":           _detect_git_ops(messages),
        "workspace_summary": _get_ai_title(records),
        "tool_invocations":  tool_invocations,
        "files_touched":     sorted(files_touched),
        "lines_logic":       0,
        "lines_boilerplate": 0,
        "subagents_merged":  subagents_merged,
    }


def get_sessions_for_date(target_date: str) -> list:
    """
    Find all Claude Code sessions with activity on target_date (YYYY-MM-DD).
    Returns a list of session dicts compatible with the whatidid schema.
    """
    sessions = []

    if not PROJECTS_DIR.exists():
        return sessions

    for project_dir in PROJECTS_DIR.iterdir():
        if not project_dir.is_dir():
            continue

        for jsonl_file in project_dir.glob("*.jsonl"):
            session = _parse_session(jsonl_file, target_date)
            if session:
                sessions.append(session)

    return sessions


def compute_elapsed_minutes(session_start: str, session_end: str) -> float:
    if not session_start or not session_end:
        return 0
    try:
        fmt = "%Y-%m-%dT%H:%M:%S"
        t0 = datetime.strptime(session_start[:19], fmt)
        t1 = datetime.strptime(session_end[:19], fmt)
        return max(0, (t1 - t0).total_seconds() / 60)
    except Exception:
        return 0


def compute_active_minutes(messages: list) -> float:
    """Estimate active engagement time from inter-message gaps under 5 minutes."""
    timestamps = []
    for m in messages:
        ts = m.get("timestamp", "")
        if ts:
            try:
                timestamps.append(datetime.strptime(ts[:19], "%Y-%m-%dT%H:%M:%S"))
            except ValueError:
                pass

    if not timestamps:
        return 0.0
    if len(timestamps) == 1:
        return 1.0

    timestamps.sort()
    ACTIVE_THRESHOLD = 300
    active_s = 0.0

    for i in range(1, len(timestamps)):
        gap = (timestamps[i] - timestamps[i - 1]).total_seconds()
        if gap <= ACTIVE_THRESHOLD:
            active_s += gap

    active_s += 30
    return round(active_s / 60, 1)


# ── Intent Classification ────────────────────────────────────────────────────

def _load_intent_config() -> tuple:
    path = Path(__file__).parent / "prompts" / "intent_classification.txt"
    categories, colors = {}, {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|", 2)]
        if len(parts) != 3:
            continue
        name, color, pattern = parts
        categories[name] = _re.compile(pattern, _re.I)
        colors[name] = color
    return categories, colors


_INTENT_CATEGORIES, _INTENT_COLORS = _load_intent_config()

_INTENT_ICONS = {
    "Building":      "&#128679;",
    "Investigating": "&#128300;",
    "Designing":     "&#127912;",
    "Researching":   "&#128202;",
    "Iterating":     "&#128260;",
    "Shipping":      "&#128640;",
    "Planning":      "&#128203;",
    "Testing":       "&#9989;",
    "Configuring":   "&#9881;",
    "Navigating":    "&#129517;",
}


def classify_message_intent(text: str) -> list:
    matched = []
    for cat, rx in _INTENT_CATEGORIES.items():
        if rx.search(text[:300]):
            matched.append(cat)
    return matched or ["Building"]


def classify_session_intents(session: dict) -> dict:
    counts = {k: 0 for k in _INTENT_CATEGORIES}
    timeline = []

    for m in session.get("messages", []):
        if m.get("role") != "user":
            continue
        intents = classify_message_intent(m.get("text", ""))
        ts = m.get("timestamp", "")
        for cat in intents:
            counts[cat] += 1
        if ts and intents:
            timeline.append((ts, intents[0]))

    total = sum(counts.values()) or 1
    _MERGE_MAP = {
        "Navigating":  "Researching",
        "Configuring": "Building",
        "Testing":     "Building",
        "Planning":    "Researching",
    }
    collapsed = dict(counts)
    for small_cat, parent in _MERGE_MAP.items():
        if counts[small_cat] / total < 0.05 and counts[small_cat] > 0:
            collapsed[parent] += collapsed[small_cat]
            collapsed[small_cat] = 0

    collapsed = {k: v for k, v in collapsed.items() if v > 0}
    return {
        "counts":     collapsed,
        "counts_raw": {k: v for k, v in counts.items() if v > 0},
        "timeline":   timeline,
        "total":      sum(counts.values()),
    }


def aggregate_intents(sessions: list) -> dict:
    totals = {k: 0 for k in _INTENT_CATEGORIES}
    by_project = {}
    timeline = []

    for s in sessions:
        proj = s.get("project", "unknown")
        si = classify_session_intents(s)
        for cat, n in si["counts_raw"].items():
            totals[cat] = totals.get(cat, 0) + n
        if proj not in by_project:
            by_project[proj] = {k: 0 for k in _INTENT_CATEGORIES}
        for cat, n in si["counts_raw"].items():
            by_project[proj][cat] = by_project[proj].get(cat, 0) + n
        timeline.extend(si["timeline"])

    total = sum(totals.values()) or 1
    _MERGE_MAP = {
        "Navigating":  "Researching",
        "Configuring": "Building",
        "Testing":     "Building",
        "Planning":    "Researching",
    }
    collapsed = dict(totals)
    for small_cat, parent in _MERGE_MAP.items():
        if totals[small_cat] / total < 0.05 and totals[small_cat] > 0:
            collapsed[parent] += collapsed[small_cat]
            collapsed[small_cat] = 0
    collapsed = {k: v for k, v in collapsed.items() if v > 0}

    collapsed_by_project = {}
    for proj, pcounts in by_project.items():
        ptotal = sum(pcounts.values()) or 1
        pc = dict(pcounts)
        for small_cat, parent in _MERGE_MAP.items():
            if pcounts[small_cat] / ptotal < 0.05 and pcounts[small_cat] > 0:
                pc[parent] += pc[small_cat]
                pc[small_cat] = 0
        collapsed_by_project[proj] = {k: v for k, v in pc.items() if v > 0}

    timeline.sort(key=lambda x: x[0])
    return {
        "counts":     collapsed,
        "by_project": collapsed_by_project,
        "timeline":   timeline,
        "total":      sum(totals.values()),
    }


# ── Active Time Quality ──────────────────────────────────────────────────────

def _load_quality_config() -> tuple:
    path = Path(__file__).parent / "prompts" / "active_time_quality.txt"
    user_rx = None
    tool_rx = None
    modes_order = []
    colors = {}
    section = None
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("["):
            section = line.strip("[]")
            continue
        if section == "hand_holding_user_patterns":
            user_rx = _re.compile(line, _re.I)
        elif section == "hand_holding_tool_patterns":
            tool_rx = _re.compile(line, _re.I)
        elif section == "modes":
            parts = [p.strip() for p in line.split("|", 2)]
            if len(parts) == 3:
                name, intents_str, desc = parts
                intents = set(i.strip() for i in intents_str.split(","))
                modes_order.append((name, intents, desc))
        elif section == "mode_colors":
            parts = [p.strip() for p in line.split("|", 1)]
            if len(parts) == 2:
                colors[parts[0]] = parts[1]
    return user_rx, tool_rx, modes_order, colors


_QUALITY_USER_RX, _QUALITY_TOOL_RX, _QUALITY_MODES, _QUALITY_COLORS = _load_quality_config()


def compute_active_time_quality(sessions: list) -> dict:
    from datetime import datetime as _dt

    modes = {name: 0.0 for name, _, _ in _QUALITY_MODES}
    modes["Course-correcting"] = 0.0

    for s in sessions:
        user_turns = []
        for m in s.get("messages", []):
            if m.get("role") != "user":
                continue
            ts_str = m.get("timestamp", "")
            try:
                ts = _dt.fromisoformat(ts_str.replace("Z", "+00:00"))
            except (ValueError, TypeError):
                ts = None

            text = m.get("text", "").strip()
            intents = classify_message_intent(text)

            user_correcting = bool(_QUALITY_USER_RX and _QUALITY_USER_RX.search(text[:300]))
            needs_handholding = user_correcting

            first_line = text.split("\n")[0].strip()
            is_trivial = len(first_line) < 20

            user_turns.append({
                "ts": ts, "intents": intents, "tools": len(m.get("tools_after", [])),
                "needs_handholding": needs_handholding, "is_trivial": is_trivial,
            })

        for i in range(len(user_turns)):
            if i < len(user_turns) - 1 and user_turns[i]["ts"] and user_turns[i + 1]["ts"]:
                gap = (user_turns[i + 1]["ts"] - user_turns[i]["ts"]).total_seconds() / 60
                user_turns[i]["minutes"] = min(gap, 5)
            else:
                user_turns[i]["minutes"] = 1

        for t in user_turns:
            mins = t["minutes"]
            if t["needs_handholding"]:
                modes["Course-correcting"] += mins
                continue
            if t["is_trivial"]:
                modes["Delegating"] = modes.get("Delegating", 0) + mins
                continue
            matched = False
            for mode_name, intent_set, _ in _QUALITY_MODES:
                if any(i in intent_set for i in t["intents"]):
                    modes[mode_name] += mins
                    matched = True
                    break
            if not matched:
                modes["Building"] = modes.get("Building", 0) + mins

    return {k: round(v, 1) for k, v in modes.items() if v > 0}
