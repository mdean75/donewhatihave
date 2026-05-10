"""
analyze.py — Semantic analysis of the day's Claude Code sessions.

Uses the Anthropic API authenticated via ANTHROPIC_API_KEY environment variable.
"""
import json
import os
import re
import urllib.request
import urllib.error
from pathlib import Path
from harvest import compute_active_minutes, compute_elapsed_minutes

API_URL = "https://api.anthropic.com/v1/messages"
DEFAULT_MODEL = os.environ.get("WHATIDID_MODEL", "claude-haiku-4-5-20251001")
MAX_TRANSCRIPT_CHARS = 12000


def _load_taxonomy() -> tuple:
    path = Path(__file__).parent / "prompts" / "skills_taxonomy.txt"
    domain, tech = [], []
    section = None
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line == "[domain_skills]":
            section = "domain"
        elif line == "[tech_skills]":
            section = "tech"
        elif section == "domain":
            domain.append(line)
        elif section == "tech":
            tech.append(line)
    return tuple(domain), tuple(tech)


DOMAIN_SKILLS, TECH_SKILLS = _load_taxonomy()


def _get_api_key() -> str:
    # 1. Environment variable (normal CLI usage)
    key = os.environ.get("ANTHROPIC_API_KEY", "")
    if key:
        return key

    # 2. Dedicated key file (useful when running from Claude Code skills
    #    where shell profiles are not sourced)
    key_file = Path.home() / ".anthropic_api_key"
    if key_file.exists():
        try:
            return key_file.read_text().strip()
        except Exception:
            pass

    # 3. Extract from shell profile (last resort)
    import re as _re2
    for profile in ("~/.zshrc", "~/.bashrc", "~/.bash_profile", "~/.profile"):
        p = Path(profile).expanduser()
        if not p.exists():
            continue
        try:
            for line in p.read_text().splitlines():
                m = _re2.match(r'^\s*export\s+ANTHROPIC_API_KEY=["\']?([^"\'#\s]+)["\']?', line)
                if m:
                    return m.group(1)
        except Exception:
            continue

    return ""


def _extract_json(raw: str) -> str:
    if "```json" in raw:
        raw = raw.split("```json", 1)[1].split("```", 1)[0].strip()
    elif "```" in raw:
        raw = raw.split("```", 1)[1].split("```", 1)[0].strip()
    start = raw.find("{")
    end = raw.rfind("}") + 1
    if start >= 0 and end > start:
        raw = raw[start:end]
    return raw


def check_api_health() -> tuple:
    """Quick connectivity check to the Anthropic API.

    Returns (status: str, message: str) where status is one of:
      "ok"   — API reachable and authenticated
      "auth" — reachable but auth failed (don't retry)
      "down" — unreachable or server error (retry may help)
    """
    key = _get_api_key()
    if not key:
        return "auth", "No ANTHROPIC_API_KEY found. Set it in your environment."

    payload = json.dumps({
        "model": DEFAULT_MODEL,
        "max_tokens": 5,
        "messages": [{"role": "user", "content": "ping"}],
    }).encode("utf-8")

    req = urllib.request.Request(
        API_URL, data=payload,
        headers={
            "x-api-key":         key,
            "anthropic-version": "2023-06-01",
            "content-type":      "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15):
            return "ok", "API reachable."
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            return "auth", f"Authentication failed (HTTP {e.code}). Check your ANTHROPIC_API_KEY."
        return "down", f"API returned HTTP {e.code}."
    except urllib.error.URLError:
        return "down", "API unreachable (timed out)."
    except Exception as e:
        return "down", f"API check failed ({e})."


def _build_transcript(sessions: list) -> str:
    lines = []
    for s in sessions:
        proj   = s["project"]
        branch = s.get("branch", "")

        header = f"PROJECT: {proj}"
        if branch:
            header += f" | BRANCH: {branch}"
        lines.append(f"\n=== {header} | SESSION: {s['session_id'][:8]} ===")

        if s.get("workspace_summary"):
            lines.append(f"Session title: {s['workspace_summary']}")
        if s.get("session_start") and s.get("session_end"):
            lines.append(f"Time: {s['session_start'][11:19]} → {s['session_end'][11:19]} UTC")

        cc = s.get("code_changes", {})
        n_files = len(cc.get("filesModified", []))
        if n_files:
            lines.append(f"Files modified: {n_files}")

        user_msgs = [m for m in s["messages"] if m["role"] == "user"]
        n_tools = s.get("tool_invocations", 0)
        reads = edits = runs = searches = 0
        edit_targets: dict = {}
        for m in s["messages"]:
            for t in m.get("tools_after", []):
                tl = t.lower()
                if tl.startswith(("glob ", "grep ", "websearch", "webfetch")):
                    searches += 1
                elif tl.startswith(("read ", "list ", "ls ")):
                    reads += 1
                elif tl.startswith(("write ", "edit ", "notebookedit ")):
                    edits += 1
                    fname_m = re.search(r'[\\/]?([^\\/]+\.\w{1,8})\s*$', t)
                    if fname_m:
                        fn = fname_m.group(1)
                        edit_targets[fn] = edit_targets.get(fn, 0) + 1
                elif tl.startswith("bash"):
                    runs += 1

        iter_depth = round(sum(edit_targets.values()) / max(len(edit_targets), 1), 1) if edit_targets else 0.0
        active_min = compute_active_minutes(s["messages"])
        wall_min   = compute_elapsed_minutes(s.get("session_start", ""), s.get("session_end", ""))

        signals = [f"SIGNALS: {n_tools} tools ({reads} reads, {searches} searches, {edits} edits, {runs} runs)"]
        signals.append(f"  Conversation turns: {len(user_msgs)}")
        signals.append(f"  Files touched: {n_files}")
        signals.append(f"  Active time: {active_min:.0f}m of {wall_min:.0f}m wall clock")
        if iter_depth > 1:
            signals.append(f"  Iteration depth: {iter_depth} edits/file avg")
        if s.get("git_ops"):
            ops = s["git_ops"]
            parts = []
            commits = ops.count("commit")
            prs = ops.count("pr")
            if commits:
                parts.append(f"{commits} commit{'s' if commits != 1 else ''}")
            if prs:
                parts.append(f"{prs} PR{'s' if prs != 1 else ''}")
            if parts:
                signals.append(f"  Git ops: {', '.join(parts)}")
        lines.append("\n".join(signals))

        for msg in s["messages"]:
            if msg["role"] != "user":
                continue
            lines.append(f"\n[INSTRUCTION] {msg['text']}")
            for t in msg.get("tools_after", []):
                lines.append(f"  • {t}")

    return "\n".join(lines)


_CACHE_DIR = Path(__file__).parent / "cache"


def _cache_path(target_date: str) -> Path:
    return _CACHE_DIR / f"{target_date}.json"


def _build_analysis_prompt(transcript: str, domain_list: str, tech_list: str) -> str:
    prompt_path = Path(__file__).parent / "prompts" / "analysis.txt"
    template = prompt_path.read_text(encoding="utf-8")
    return template.format(
        transcript=transcript,
        domain_list=domain_list,
        tech_list=tech_list,
    )


def _prepare_prompt(sessions: list) -> str:
    transcript = _build_transcript(sessions)
    if len(transcript) > MAX_TRANSCRIPT_CHARS:
        transcript = transcript[:MAX_TRANSCRIPT_CHARS] + "\n\n[... transcript truncated for length ...]"
    domain_list = ", ".join(DOMAIN_SKILLS[:6]) + ", ..."
    tech_list   = ", ".join(TECH_SKILLS[:6])   + ", ..."
    return _build_analysis_prompt(transcript, domain_list, tech_list)


def has_cli_fallback() -> bool:
    """Return True if the claude CLI is available as an analysis fallback."""
    import shutil
    return bool(shutil.which("claude"))


def _call_claude_cli(prompt: str) -> dict | None:
    import subprocess
    if not has_cli_fallback():
        return None
    try:
        result = subprocess.run(
            ["claude", "-p", prompt, "--model", DEFAULT_MODEL],
            capture_output=True, text=True, timeout=180,
        )
        if result.returncode != 0:
            return None
        raw = _extract_json(result.stdout.strip())
        return json.loads(raw)
    except Exception:
        return None


def analyze_day(target_date: str, sessions: list, refresh: bool = False, use_api: bool = True) -> dict:
    total_tokens = {"input": 0, "output": 0, "cache_read": 0, "cache_creation": 0, "total": 0}
    total_premium     = 0
    total_api_ms      = 0
    total_lines_added = 0
    total_lines_removed = 0

    all_files = []
    for s in sessions:
        all_files.extend(s.get("code_changes", {}).get("filesModified", []))
        all_files.extend(s.get("files_touched", []))
    all_files = list(dict.fromkeys(all_files))

    # Build per-project session metrics
    _session_metrics: dict = {}
    for s in sessions:
        proj = s["project"]
        n_tools = s.get("tool_invocations", 0)
        cc = s.get("code_changes", {})
        active_min = compute_active_minutes(s["messages"])
        wall_min = compute_elapsed_minutes(s.get("session_start", ""), s.get("session_end", ""))

        user_msgs = [m for m in s["messages"] if m["role"] == "user"]
        conv_turns = len(user_msgs)

        _trivial_rx = re.compile(
            r'^(yes|no|ok|okay|sure|thanks|thank you|perfect|great|good|looks good|'
            r'go ahead|do it|please|correct|exactly|right|got it|nice|awesome|'
            r'commit|push|open|lgtm|ship it|done|\d)\s*[.!?]*$', re.I)
        substantive = 0
        for um in user_msgs:
            first_line = um["text"].strip().split("\n")[0].strip()
            if len(first_line) >= 20 and not _trivial_rx.match(first_line):
                substantive += 1

        files_touched = list(set(
            cc.get("filesModified", []) + s.get("files_touched", [])
        ))
        files_count = len(files_touched)

        reads = edits = runs = searches = 0
        edit_targets: dict = {}
        for m in s["messages"]:
            for t in m.get("tools_after", []):
                tl = t.lower()
                if tl.startswith(("glob ", "grep ", "websearch", "webfetch")):
                    searches += 1
                elif tl.startswith(("read ", "list ", "ls ")):
                    reads += 1
                elif tl.startswith(("write ", "edit ", "notebookedit ")):
                    edits += 1
                    import re as _re2
                    fname_m = _re2.search(r'[\\/]?([^\\/]+\.\w{1,8})\s*$', t)
                    if fname_m:
                        fn = fname_m.group(1)
                        edit_targets[fn] = edit_targets.get(fn, 0) + 1
                elif tl.startswith("bash"):
                    runs += 1

        iter_depth = round(sum(edit_targets.values()) / max(len(edit_targets), 1), 1) if edit_targets else 0.0

        if proj in _session_metrics:
            m = _session_metrics[proj]
            m["tokens"]             += 0
            m["tool_invocations"]   += n_tools
            m["premium_requests"]   += 0
            m["lines_added"]        += 0
            m["lines_removed"]      += 0
            m["lines_logic"]        += s.get("lines_logic", 0)
            m["lines_boilerplate"]  += s.get("lines_boilerplate", 0)
            m["active_minutes"]     += active_min
            m["wall_clock_minutes"] += wall_min
            m["sessions"]           += 1
            m["conversation_turns"] += conv_turns
            m["substantive_turns"]  += substantive
            m["reads"]              += reads
            m["edits"]              += edits
            m["runs"]               += runs
            m["searches"]           += searches
            m["files_touched_count"] = max(m["files_touched_count"], files_count)
            prev_edits = m.get("_total_file_edits", 0)
            prev_files = m.get("_total_files_edited", 0)
            curr_edits = sum(edit_targets.values())
            curr_files = len(edit_targets)
            total_e = prev_edits + curr_edits
            total_f = prev_files + curr_files
            m["iteration_depth"] = round(total_e / max(total_f, 1), 1)
            m["_total_file_edits"] = total_e
            m["_total_files_edited"] = total_f
        else:
            _session_metrics[proj] = {
                "tokens":             0,
                "tool_invocations":   n_tools,
                "premium_requests":   0,
                "lines_added":        0,
                "lines_removed":      0,
                "lines_logic":        s.get("lines_logic", 0),
                "lines_boilerplate":  s.get("lines_boilerplate", 0),
                "active_minutes":     active_min,
                "wall_clock_minutes": wall_min,
                "sessions":           1,
                "conversation_turns": conv_turns,
                "substantive_turns":  substantive,
                "reads":              reads,
                "edits":              edits,
                "runs":               runs,
                "searches":           searches,
                "files_touched_count": files_count,
                "iteration_depth":    iter_depth,
                "_total_file_edits":  sum(edit_targets.values()),
                "_total_files_edited": len(edit_targets),
            }

    for proj in list(_session_metrics.keys()):
        last = proj.replace("\\", "/").split("/")[-1]
        _session_metrics.setdefault(last, _session_metrics[proj])

    def _attach_metrics(result: dict) -> dict:
        result["tokens"]          = total_tokens
        result["tokens_by_model"] = {}
        result["premium_requests"] = total_premium
        result["total_api_ms"]    = total_api_ms
        result["lines_added"]     = total_lines_added
        result["lines_removed"]   = total_lines_removed
        result["files_modified"]  = all_files
        result["session_metrics"] = _session_metrics
        return result

    cache_file = _cache_path(target_date)
    if cache_file.exists():
        try:
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            if cached.get("locked"):
                if refresh:
                    print("  (Cache is locked — ignoring --refresh. Delete the cache file to unlock.)")
                else:
                    print("  (Using locked cache — estimates are frozen.)")
                return _attach_metrics(cached)
            if not refresh:
                method = cached.get("analysis_method", "ai")
                if method == "heuristic":
                    print("  WARNING: Using cached HEURISTIC analysis — pass --refresh to re-analyse with AI.")
                else:
                    print("  (Using cached analysis — pass --refresh to re-analyse.)")
                return _attach_metrics(cached)
        except Exception:
            pass

    def _finalize_and_cache(result: dict, method: str) -> dict:
        result["sessions_count"]  = len(sessions)
        result["projects"]        = list(dict.fromkeys(s["project"] for s in sessions))
        result["analysis_method"] = method
        _attach_metrics(result)
        try:
            _CACHE_DIR.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(result, indent=2), encoding="utf-8")
        except Exception:
            pass
        return result

    if not use_api:
        return _attach_metrics(_fallback_analysis(target_date, sessions))

    key = _get_api_key()
    if not key:
        print("  (No ANTHROPIC_API_KEY found — trying claude CLI…)")
        prompt = _prepare_prompt(sessions)
        cli_result = _call_claude_cli(prompt)
        if cli_result is not None:
            return _finalize_and_cache(cli_result, "ai")
        print("  claude CLI unavailable — using heuristic analysis.")
        return _attach_metrics(_fallback_analysis(target_date, sessions))

    prompt = _prepare_prompt(sessions)
    payload = json.dumps({
        "model":       DEFAULT_MODEL,
        "max_tokens":  3000,
        "messages":    [{"role": "user", "content": prompt}],
    }).encode("utf-8")

    req = urllib.request.Request(
        API_URL, data=payload,
        headers={
            "x-api-key":         key,
            "anthropic-version": "2023-06-01",
            "content-type":      "application/json",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            response = json.loads(resp.read().decode("utf-8"))
        raw = response["content"][0]["text"].strip()
        raw = _extract_json(raw)
        analysis = json.loads(raw)
        return _finalize_and_cache(analysis, "ai")
    except urllib.error.HTTPError as e:
        body = e.read().decode()[:300]
        print(f"  WARNING: API error {e.code}: {body}")
    except (urllib.error.URLError, json.JSONDecodeError, KeyError) as e:
        print(f"  WARNING: API unavailable ({type(e).__name__}).")

    print("  Using heuristic fallback — re-run with --refresh when API is available.")
    return _attach_metrics(_fallback_analysis(target_date, sessions))


# ── Heuristic fallback ───────────────────────────────────────────────────────

def _word(w: str, s: str) -> bool:
    return bool(re.search(r'\b' + re.escape(w) + r'\b', s))


def _infer_skills(text: str, tools: list) -> tuple:
    t, ts = text.lower(), " ".join(tools).lower()
    domain, tech = [], []
    if any(_word(w, t) for w in ("plan", "design", "architect", "structure")):
        domain.append("System Architecture")
    if any(_word(w, t) for w in ("research", "find", "look up", "understand")):
        domain.append("Technical Research")
    if any(_word(w, t) for w in ("analyze", "report", "metric", "data")):
        domain.append("Data Analysis")
    if any(_word(w, t) for w in ("write", "draft", "document")):
        domain.append("Technical Writing")
    if any(_word(w, t) for w in ("debug", "fix", "error", "bug")):
        tech.append("Debugging")
    if ".py" in ts or "python" in ts:
        tech.append("Python")
    if ".html" in ts or "html" in ts:
        tech.append("HTML/CSS")
    if any(_word(w, t) for w in ("deploy", "commit", "push")):
        tech.append("DevOps/CI-CD")
    if not domain:
        domain.append("Product Planning")

    task_type = "Development"
    if any(_word(w, t) for w in ("debug", "fix", "error", "bug", "crash", "broken")):
        task_type = "Bug Fix & Debug"
    elif any(_word(w, t) for w in ("analyze", "research", "investigate", "report", "metric", "data")):
        task_type = "Analysis & Research"
    elif any(_word(w, t) for w in ("design", "ui", "ux", "layout", "style", "css", "visual")):
        task_type = "Design & UX"
    elif any(_word(w, t) for w in ("deploy", "release", "pipeline", "ci", "cd", "ops", "config")):
        task_type = "Execution & Ops"

    roles = []
    if task_type == "Bug Fix & Debug":
        roles.append("QA Engineer")
    if task_type == "Design & UX" or ".html" in ts or ".css" in ts:
        roles.append("UX Designer" if "ux" in ts or "wireframe" in ts else "Frontend Developer")
    if ".py" in ts or "python" in ts or task_type == "Development":
        roles.append("Software Engineer")
    if any(_word(w, t) for w in ("sql", "query", "dashboard", "kpi", "dataset", "dataframe")):
        roles.append("Data Analyst")
    if any(_word(w, t) for w in ("document", "readme", "how-to", "guide")):
        roles.append("Technical Writer")
    if any(_word(w, t) for w in ("deploy", "dockerfile", "kubernetes", "terraform", "ci/cd")):
        roles.append("DevOps Engineer")
    if not roles:
        roles.append("Software Engineer")

    return domain[:2], tech[:2], task_type, roles[:2]


def _conservative_hours(text: str, tools: list) -> float:
    n, t = len(tools), text.lower()
    if any(_word(w, t) for w in ("install", "deploy", "push", "run", "config", "setup")):
        return 0.5 if n > 5 else 0.25
    if any(_word(w, t) for w in ("update", "change", "small", "quick", "rename", "tweak")):
        return 0.5
    if n <= 1:
        return 0.25
    if n <= 3:
        return 0.5
    if any(_word(w, t) for w in ("fix", "debug", "error", "bug")):
        if n > 30:   return 3.0
        if n > 10:   return 1.5
        return 1.0
    if any(_word(w, t) for w in ("implement", "build", "create", "write", "code")):
        if n > 50:   return 6.0
        if n > 30:   return 4.0
        if n > 15:   return 2.5
        return 1.5
    if any(_word(w, t) for w in ("plan", "design", "architect")):
        if n > 20:   return 3.0
        return 1.5
    if any(_word(w, t) for w in ("analyze", "research", "investigate", "report")):
        if n > 20:   return 3.0
        return 1.5
    if n > 30:   return 2.0
    if n > 10:   return 1.0
    return 0.75


def _fallback_analysis(target_date: str, sessions: list) -> dict:
    goals = []
    for s in sessions:
        user_msgs = [m for m in s["messages"] if m["role"] == "user"]
        if not user_msgs:
            continue
        proj = s["project"].replace("/", " › ").title()
        tasks = []
        for msg in user_msgs:
            text, tools = msg["text"], msg.get("tools_after", [])
            hours = _conservative_hours(text, tools)
            domain, tech, task_type, prof_roles = _infer_skills(text, tools)
            first = text.split("\n")[0].strip()
            title = (first if not first[0].isdigit() else text[:75])[:75]
            tasks.append({
                "title":              title,
                "what_got_done":      first[:100],
                "domain_skills":      domain,
                "tech_skills":        tech,
                "task_type":          task_type,
                "professional_roles": prof_roles,
                "human_hours":        hours,
            })
        goals.append({
            "title":       f"Worked on {proj}",
            "summary":     f"{len(tasks)} task{'s' if len(tasks) != 1 else ''} completed in {proj}.",
            "human_hours": sum(t["human_hours"] for t in tasks),
            "tasks":       tasks,
        })

    projects = list({s["project"] for s in sessions})
    return {
        "headline":        f"Claude Code activity on {target_date}",
        "primary_focus":   sessions[0]["project"].split("/")[-1].title() if sessions else "Mixed",
        "day_narrative":   "Heuristic summary — estimates are approximate. Re-run with --refresh when API is available.",
        "goals":           goals,
        "sessions_count":  len(sessions),
        "projects":        projects,
        "analysis_method": "heuristic",
    }
