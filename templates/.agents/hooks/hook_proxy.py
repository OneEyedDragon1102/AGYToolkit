"""Deterministic unified Python hook proxy for AGYToolkit lifecycle events."""

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

HOOKS_DIR = Path(__file__).resolve().parent
if str(HOOKS_DIR) not in sys.path:
    sys.path.insert(0, str(HOOKS_DIR))

from hook_guards import (
    STACK_MAP,
    STOP_CODE_EXTENSIONS,
    check_anti_bloat_and_plan,
    check_branch_and_secrets,
)
from hook_state import (
    get_conversation_state,
    get_dirty_count,
    get_git_branch,
    is_plan_approved,
    is_within_repo,
    load_state,
    mutate_state,
    set_compaction_cooldown,
    should_run_compaction,
    update_active_session,
)

ALLOWED_STACKS = set(STACK_MAP.values())
TEST_SEGMENT_PATTERN = re.compile(
    r"^\s*(?:[^\s;&|]*[/\\])?(?:pytest|python3?(?:\.exe)?\s+-m\s+(?:pytest|unittest)|"
    r"vitest|npx\s+vitest|npm\s+(?:run\s+)?test|mvn(?:\.cmd)?\s+.*\btest\b|go\s+test)\b",
    re.IGNORECASE,
)
SKIP_TESTS_PATTERN = re.compile(r"-DskipTests|-Dmaven\.test\.skip=true", re.IGNORECASE)


def _agents_and_repo(payload: Optional[Dict[str, Any]] = None) -> Tuple[Path, Path]:
    local_agents = HOOKS_DIR.parent
    if local_agents.name == ".agents":
        return local_agents, local_agents.parent
    if isinstance(payload, dict):
        ws = payload.get("workspacePaths") or []
        candidate = Path(ws[0]) if ws and ws[0] else (Path(payload["cwd"]) if payload.get("cwd") else None)
        if candidate and (candidate / ".agents").is_dir():
            return candidate / ".agents", candidate
    return local_agents, local_agents.parent


def _resolve_cli_cmd(repo_root: Path) -> Optional[List[str]]:
    """Locate pre-installed agy-toolkit binary outside the target repo working tree."""
    candidates: List[Path] = []
    venv_env = os.environ.get("VIRTUAL_ENV")
    if venv_env:
        candidates.append(Path(venv_env) / "Scripts" / "agy-toolkit.exe")
        candidates.append(Path(venv_env) / "bin" / "agy-toolkit")
    candidates.append(repo_root / ".venv" / "Scripts" / "agy-toolkit.exe")
    candidates.append(repo_root / ".venv" / "bin" / "agy-toolkit")
    for cand in candidates:
        if cand.exists() and cand.is_file():
            return [str(cand)]

    found = shutil.which("agy-toolkit")
    if found:
        found_path = Path(found).resolve()
        try:
            cwd_norm = os.path.normcase(str(Path.cwd().resolve()))
            if os.path.commonpath([cwd_norm, os.path.normcase(str(found_path))]) != cwd_norm:
                return [str(found_path)]
        except Exception:
            return [str(found_path)]
    return None


def _is_test_command(cmd: str) -> bool:
    for seg in re.split(r"[;\r\n]|&&|\|\|", cmd):
        if TEST_SEGMENT_PATTERN.search(seg) and not SKIP_TESTS_PATTERN.search(seg):
            return True
    return False


def _tool_call_failed(payload: Dict[str, Any]) -> bool:
    if payload.get("error"):
        return True
    result = payload.get("toolResult")
    if isinstance(result, dict):
        if result.get("error"):
            return True
        for key in ("exitCode", "exit_code", "returncode"):
            code = result.get(key)
            if isinstance(code, int) and code != 0:
                return True
    return False


def _claim_compaction_slot(memory_dir: Path, repo_root: Path) -> bool:
    sess_path = memory_dir / "active-session.md"
    dec_path = memory_dir / "decisions.md"
    needs = (
        (sess_path.exists() and sess_path.stat().st_size >= 870)
        or (dec_path.exists() and dec_path.stat().st_size >= 2611)
    )
    if not needs:
        return False

    claimed = False

    def _claim(state: Dict[str, Any]) -> bool:
        nonlocal claimed
        now = time.time()
        if not should_run_compaction(state, now):
            return False
        set_compaction_cooldown(state, now)
        claimed = True
        return True

    mutate_state(memory_dir, _claim)
    return claimed


def _run_compaction(repo_root: Path) -> None:
    cmd_prefix = _resolve_cli_cmd(repo_root)
    if not cmd_prefix:
        return
    try:
        subprocess.run(
            cmd_prefix + ["memory", "auto-compact", str(repo_root), "--json"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
        )
    except Exception:
        pass


def handle_session_start(payload: Dict[str, Any]) -> Dict[str, Any]:
    agents_dir, repo_root = _agents_and_repo(payload)
    ws_paths = payload.get("workspacePaths") or []
    ws_path = Path(ws_paths[0]) if ws_paths and ws_paths[0] else repo_root

    branch = get_git_branch(ws_path)
    dirty_count = get_dirty_count(ws_path)
    memory_dir = agents_dir / "memory"
    sess_path = memory_dir / "active-session.md"
    dec_path = memory_dir / "decisions.md"
    sess_bytes = sess_path.stat().st_size if sess_path.exists() else 0
    dec_bytes = dec_path.stat().st_size if dec_path.exists() else 0

    approved, _ = is_plan_approved(memory_dir, branch)
    if branch in ("main", "master"):
        gate_status = f"BLOCKED (on {branch})"
    elif approved:
        gate_status = "FREE (plan approved)"
    else:
        gate_status = "BLOCKED (no approved plan)"

    cli_status = "cli=ok" if _resolve_cli_cmd(repo_root) else "cli=missing-from-PATH"
    msg = (
        f"AGYToolkit Governance Active | Branch: {branch} | Gate Status: {gate_status} | "
        f"Uncommitted files: {dirty_count} | Memory: active-session={sess_bytes}/1024B, "
        f"decisions={dec_bytes}/3072B | {cli_status}. Mandatory protocol: "
        "(1) Run 'agy-toolkit doctor' before feature work; "
        "(2) Follow .agents/agents/orchestrator.md (register specialists via define_subagent and "
        "delegate via invoke_subagent instead of solo coding); "
        "(3) Read bound .agents/skills/*/SKILL.md files before TDD, review, security, and staging gates; "
        "(4) Never edit or commit directly on main."
    )
    return {"injectSteps": [{"systemMessage": {"systemMessage": msg}}]}


def handle_pre_tool_use(payload: Dict[str, Any]) -> Dict[str, str]:
    agents_dir, repo_root = _agents_and_repo(payload)
    tool_name = str((payload.get("toolCall") or {}).get("name") or "")
    if tool_name in ("write_file", "edit_file"):
        return check_anti_bloat_and_plan(payload, agents_dir, repo_root)
    if tool_name == "run_command":
        return check_branch_and_secrets(payload, repo_root)
    return {"decision": "allow"}


def handle_post_tool_use(payload: Dict[str, Any]) -> Dict[str, Any]:
    if _tool_call_failed(payload):
        return {}

    agents_dir, repo_root = _agents_and_repo(payload)
    memory_dir = agents_dir / "memory"
    tool_call = payload.get("toolCall") or {}
    tool_name = str(tool_call.get("name") or "")
    args = tool_call.get("args") or {}
    cid = str(payload.get("conversationId") or "default")
    base_cwd = Path(payload["cwd"]) if payload.get("cwd") else repo_root

    session_file_name: Optional[str] = None

    def _update(state: Dict[str, Any]) -> bool:
        nonlocal session_file_name
        conv = get_conversation_state(state, cid)
        changed = False
        if tool_name in ("write_file", "edit_file"):
            file_path = str(args.get("Path") or "")
            if file_path:
                raw_path = Path(file_path)
                resolved_path = raw_path if raw_path.is_absolute() else (base_cwd / raw_path)
                if is_within_repo(str(resolved_path), repo_root):
                    ext = resolved_path.suffix.lower()
                    target_stack = STACK_MAP.get(ext)
                    if target_stack and target_stack not in conv["touchedStacks"]:
                        conv["touchedStacks"].append(target_stack)
                        changed = True
                    session_file_name = resolved_path.name
                    if ext in STOP_CODE_EXTENSIONS:
                        norm_entry = str(resolved_path.resolve())
                        if norm_entry not in conv["editedRepoFiles"]:
                            conv["editedRepoFiles"].append(norm_entry)
                        conv["ranTestsAfterLastEdit"] = False
                        changed = True
        elif tool_name == "run_command":
            cmd = str(args.get("CommandLine") or "")
            if _is_test_command(cmd) and conv.get("editedRepoFiles"):
                conv["ranTestsAfterLastEdit"] = True
                changed = True
        return changed

    mutate_state(memory_dir, _update)
    if session_file_name:
        update_active_session(memory_dir, session_file_name)
    if _claim_compaction_slot(memory_dir, repo_root):
        _run_compaction(repo_root)
    return {}


def _load_safe_rule(rules_dir: Path, stack: str) -> Optional[str]:
    if stack not in ALLOWED_STACKS:
        return None
    rule_file = rules_dir / f"{stack}.md"
    if not rule_file.exists() or rule_file.is_symlink():
        return None
    try:
        base_norm = os.path.normcase(str(rules_dir.resolve()))
        target_norm = os.path.normcase(str(rule_file.resolve()))
        if os.path.commonpath([base_norm, target_norm]) != base_norm:
            return None
        return rule_file.read_text(encoding="utf-8")
    except Exception:
        return None


def handle_pre_invocation(payload: Dict[str, Any]) -> Dict[str, Any]:
    agents_dir, _ = _agents_and_repo(payload)
    memory_dir = agents_dir / "memory"
    rules_dir = agents_dir / "rules" / "stacks"
    cid = str(payload.get("conversationId") or "default")

    legacy_stacks: List[str] = []
    art_dir = payload.get("artifactDirectoryPath")
    if art_dir:
        legacy_file = Path(art_dir) / "scratch" / ".touched_stacks.json"
        if legacy_file.exists():
            try:
                parsed = json.loads(legacy_file.read_text(encoding="utf-8"))
                if isinstance(parsed, list):
                    legacy_stacks = [s for s in parsed if isinstance(s, str) and s in ALLOWED_STACKS]
            except Exception:
                pass

    steps: List[Dict[str, Any]] = []

    def _inject(state: Dict[str, Any]) -> bool:
        conv = get_conversation_state(state, cid)
        touched = list(conv["touchedStacks"])
        for item in legacy_stacks:
            if item not in touched:
                touched.append(item)
        added = False
        for stack in touched:
            if stack not in ALLOWED_STACKS or stack in conv["injectedStacks"]:
                continue
            rule_body = _load_safe_rule(rules_dir, stack)
            if rule_body is not None:
                steps.append({
                    "systemMessage": {
                        "systemMessage": f"[AGYToolkit Scoped Rule Activated: {stack}]\n{rule_body}"
                    }
                })
                conv["injectedStacks"].append(stack)
                added = True
        return added

    mutate_state(memory_dir, _inject)
    return {"injectSteps": steps, "terminationBehavior": ""}


def handle_stop(payload: Dict[str, Any]) -> Dict[str, str]:
    if payload.get("continuationActive") is True:
        return {"decision": "allow"}
    reason = payload.get("terminationReason")
    if reason and reason != "NO_TOOL_CALL":
        return {"decision": "allow"}

    agents_dir, _ = _agents_and_repo(payload)
    memory_dir = agents_dir / "memory"
    cid = str(payload.get("conversationId") or "default")
    state = load_state(memory_dir)
    conv = get_conversation_state(state, cid)

    if not conv["editedRepoFiles"]:
        return {"decision": "allow"}

    missing: List[str] = []
    sess_path = memory_dir / "active-session.md"
    if sess_path.exists():
        try:
            sess_text = sess_path.read_text(encoding="utf-8", errors="ignore")
            if re.search(r"\*\*Active Goal\*\*:\s*None", sess_text):
                missing.append("update .agents/memory/active-session.md")
        except Exception:
            pass

    if not conv.get("ranTestsAfterLastEdit", False):
        missing.append("run isolated tests after the final code edit")

    if missing:
        return {
            "decision": "continue",
            "reason": "AGYToolkit Stop Gate: Source code was modified. Before ending this turn, please: "
            + "; ".join(missing)
            + ".",
        }
    return {"decision": "allow"}


def dispatch(event: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    if event == "SessionStart":
        return handle_session_start(payload)
    if event == "PreToolUse":
        return handle_pre_tool_use(payload)
    if event == "PostToolUse":
        return handle_post_tool_use(payload)
    if event == "PreInvocation":
        return handle_pre_invocation(payload)
    if event == "Stop":
        return handle_stop(payload)
    return {}


def main() -> int:
    event_arg = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        raw = sys.stdin.buffer.read().decode("utf-8", errors="replace")
        payload = json.loads(raw) if raw.strip() else {}
        if not isinstance(payload, dict):
            payload = {}
    except Exception:
        payload = {}

    event = event_arg or str(payload.get("hookEventName") or "")
    try:
        response = dispatch(event, payload)
    except Exception as exc:
        sys.stderr.write(f"hook_proxy error ({event}): {exc}\n")
        if event == "SessionStart":
            response = {"injectSteps": []}
        elif event == "PreInvocation":
            response = {"injectSteps": [], "terminationBehavior": ""}
        elif event == "PostToolUse":
            response = {}
        else:
            response = {"decision": "allow"}

    sys.stdout.buffer.write((json.dumps(response) + "\n").encode("utf-8"))
    sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
