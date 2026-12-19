"""Shared state, advisory locking, safe git helpers, and plan approval for AGYToolkit hook proxy."""

import contextlib
import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Tuple

if os.name == "nt":
    import msvcrt
else:
    import fcntl

STATE_FILENAME = "governance-state.json"
LOCK_FILENAME = ".governance.lock"
FLAG_FILENAME = "plan-approved.flag"
ACTIVE_SESSION_FILENAME = "active-session.md"
COMPACTION_COOLDOWN_SECONDS = 300
MAX_CONVERSATION_ENTRIES = 30


def run_git(work_dir: Path, args: List[str], timeout: int = 3) -> Tuple[int, str]:
    """Run git safely with external diff/textconv/fsmonitor/hooks disabled."""
    try:
        resolved = str(work_dir.resolve())
        cmd = [
            "git",
            "-c", "core.fsmonitor=false",
            "-c", "core.hooksPath=/dev/null",
            "-C", resolved,
        ] + args
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        return proc.returncode, proc.stdout
    except Exception:
        return -1, ""


def get_git_branch(path: Path) -> str:
    """Return current git branch name for path, or 'unknown' on failure."""
    rc, out = run_git(path, ["branch", "--show-current"])
    branch = out.strip()
    return branch if rc == 0 and branch else "unknown"


def get_dirty_count(path: Path) -> int:
    """Return count of uncommitted paths in git status --porcelain."""
    rc, out = run_git(path, ["status", "--porcelain"])
    if rc != 0 or not out.strip():
        return 0
    return len([line for line in out.splitlines() if line.strip()])


def resolve_git_dir(cmd: str, fallback: Path) -> Path:
    """Resolve git working directory from optional -C <dir> flag or fallback."""
    match = (
        re.search(r'git\s+-C\s+"([^"]+)"', cmd)
        or re.search(r"git\s+-C\s+'([^']+)'", cmd)
        or re.search(r"git\s+-C\s+([^\s;|&]+)", cmd)
    )
    if match:
        candidate = Path(match.group(1))
        if candidate.is_dir():
            return candidate
    return fallback


def is_within_repo(file_path: str, repo_root: Path) -> bool:
    """Return True if non-empty file_path resolves inside repo_root."""
    if not file_path or not file_path.strip():
        return False
    try:
        raw = Path(file_path)
        resolved = raw.resolve() if raw.is_absolute() else (repo_root / raw).resolve()
        root_norm = os.path.normcase(str(repo_root.resolve()))
        target_norm = os.path.normcase(str(resolved))
        return os.path.commonpath([root_norm, target_norm]) == root_norm
    except Exception:
        return False


def _is_safe_parent(parent: Path, anchor: Path) -> bool:
    try:
        if parent.is_symlink():
            return False
        return os.path.commonpath(
            [os.path.normcase(str(anchor.resolve())), os.path.normcase(str(parent.resolve()))]
        ) == os.path.normcase(str(anchor.resolve()))
    except Exception:
        return False


@contextlib.contextmanager
def file_lock(memory_dir: Path, timeout: float = 2.0) -> Iterator[bool]:
    """Cross-process advisory lock with bounded retries; yields True if acquired."""
    lock_path = memory_dir / LOCK_FILENAME
    fh = None
    acquired = False
    deadline = time.monotonic() + timeout
    try:
        memory_dir.mkdir(parents=True, exist_ok=True)
        fh = open(lock_path, "a+", encoding="utf-8")
        while time.monotonic() < deadline:
            try:
                if os.name == "nt":
                    fh.seek(0)
                    msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                acquired = True
                break
            except OSError:
                time.sleep(0.02)
        yield acquired
    except Exception:
        yield False
    finally:
        if fh is not None:
            if acquired:
                try:
                    if os.name == "nt":
                        fh.seek(0)
                        msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
                    else:
                        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
                except OSError:
                    pass
            try:
                fh.close()
            except OSError:
                pass


def _atomic_write_text(path: Path, content: str) -> bool:
    """Atomically write UTF-8 text via temp file and retried os.replace."""
    try:
        parent = path.parent
        parent.mkdir(parents=True, exist_ok=True)
        anchor = parent.parent if parent.name == "memory" else parent
        if not _is_safe_parent(parent, anchor):
            return False
        fd, tmp_name = tempfile.mkstemp(dir=str(parent), prefix=".tmp_", suffix=".agy")
        try:
            try:
                fh = os.fdopen(fd, "w", encoding="utf-8")
            except Exception:
                os.close(fd)
                raise
            with fh:
                fh.write(content)
            for attempt in range(5):
                try:
                    os.replace(tmp_name, str(path))
                    return True
                except PermissionError:
                    if attempt == 4:
                        raise
                    time.sleep(0.015 * (attempt + 1))
        except Exception:
            try:
                if os.path.exists(tmp_name):
                    os.unlink(tmp_name)
            except OSError:
                pass
            return False
    except Exception:
        return False
    return False


def load_state(memory_dir: Path) -> Dict[str, Any]:
    """Load shared governance state JSON or return default schema."""
    state_path = memory_dir / STATE_FILENAME
    default_state: Dict[str, Any] = {
        "branch": "",
        "planApproved": False,
        "approvedPlanPath": "",
        "compactionCooldownUntil": 0.0,
        "conversations": {},
    }
    if not state_path.exists():
        return default_state
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return default_state
        default_state.update(data)
        if not isinstance(default_state.get("conversations"), dict):
            default_state["conversations"] = {}
        return default_state
    except Exception:
        return default_state


def save_state(memory_dir: Path, state: Dict[str, Any]) -> bool:
    """Persist shared governance state JSON atomically with conversation pruning."""
    convs = state.get("conversations")
    if isinstance(convs, dict) and len(convs) > MAX_CONVERSATION_ENTRIES:
        ordered = sorted(
            convs.items(),
            key=lambda kv: float(kv[1].get("lastSeen", 0.0)) if isinstance(kv[1], dict) else 0.0,
            reverse=True,
        )
        state["conversations"] = dict(ordered[:MAX_CONVERSATION_ENTRIES])
    return _atomic_write_text(memory_dir / STATE_FILENAME, json.dumps(state, indent=2, sort_keys=True))


def mutate_state(memory_dir: Path, mutator: Callable[[Dict[str, Any]], bool]) -> Dict[str, Any]:
    """Run read-modify-write on governance state under cross-process advisory lock."""
    with file_lock(memory_dir):
        state = load_state(memory_dir)
        changed = mutator(state)
        if changed:
            save_state(memory_dir, state)
        return state


def get_conversation_state(state: Dict[str, Any], conversation_id: str) -> Dict[str, Any]:
    """Return mutable per-conversation governance state record."""
    cid = conversation_id or "default"
    convs = state.setdefault("conversations", {})
    entry = convs.get(cid)
    if not isinstance(entry, dict):
        entry = {
            "editedRepoFiles": [],
            "ranTestsAfterLastEdit": False,
            "touchedStacks": [],
            "injectedStacks": [],
            "lastSeen": time.time(),
        }
        convs[cid] = entry
    for key in ("editedRepoFiles", "touchedStacks", "injectedStacks"):
        if not isinstance(entry.get(key), list):
            entry[key] = []
    if not isinstance(entry.get("ranTestsAfterLastEdit"), bool):
        entry["ranTestsAfterLastEdit"] = False
    entry["lastSeen"] = time.time()
    return entry


def is_plan_approved(memory_dir: Path, current_branch: str) -> Tuple[bool, str]:
    """Fail-closed check for branch-scoped plan-approved.flag."""
    if not current_branch or current_branch in ("unknown", "main", "master"):
        return False, ""
    flag_path = memory_dir / FLAG_FILENAME
    if not flag_path.exists():
        return False, ""
    try:
        raw = flag_path.read_text(encoding="utf-8", errors="ignore").strip()
    except Exception:
        return False, ""
    if not raw:
        return False, ""

    flag_branch = ""
    plan_path = "implementation_plan.md"

    if raw.startswith("{"):
        try:
            parsed = json.loads(raw)
        except Exception:
            return False, ""
        if not isinstance(parsed, dict):
            return False, ""
        flag_branch = str(parsed.get("branch", "")).strip()
        plan_path = str(parsed.get("plan", plan_path)).strip() or plan_path
    else:
        for line in raw.splitlines():
            if "=" not in line:
                continue
            key, val = line.split("=", 1)
            k = key.strip().lower()
            if k == "branch":
                flag_branch = val.strip()
            elif k == "plan":
                plan_path = val.strip() or plan_path

    if not flag_branch or flag_branch != current_branch:
        return False, ""
    return True, plan_path


def write_plan_approval(memory_dir: Path, branch: str, plan_path: str = "implementation_plan.md") -> bool:
    """Write branch-scoped plan-approved.flag atomically as JSON."""
    payload = {
        "branch": branch.strip(),
        "plan": plan_path.strip() or "implementation_plan.md",
        "approvedBy": "user",
    }
    return _atomic_write_text(memory_dir / FLAG_FILENAME, json.dumps(payload, indent=2))


def _sanitize_label(file_name: str) -> str:
    return re.sub(r"[\r\n`]+", "", file_name).strip()


def update_active_session(memory_dir: Path, file_name: str, max_bytes: int = 1024) -> None:
    """Record sanitized file_name under '## Modified Files' with locking and exact dedup."""
    safe_name = _sanitize_label(file_name)
    sess_path = memory_dir / ACTIVE_SESSION_FILENAME
    if not safe_name or not sess_path.exists():
        return
    with file_lock(memory_dir):
        try:
            content = sess_path.read_text(encoding="utf-8")
        except Exception:
            return
        lines = content.splitlines()
        marker = "## Modified Files"
        hdr_idx = -1
        for idx, line in enumerate(lines):
            if line.strip() == marker:
                hdr_idx = idx
                break
        if hdr_idx < 0:
            return

        bullet_line = f"- `{safe_name}`"
        bullet_indices: List[int] = []
        for idx in range(hdr_idx + 1, len(lines)):
            if lines[idx].startswith("## "):
                break
            if lines[idx].startswith("- "):
                if lines[idx].strip() == bullet_line:
                    return
                bullet_indices.append(idx)

        lines.insert(hdr_idx + 1, bullet_line)
        bullet_indices = [i + 1 for i in bullet_indices]
        trailing = "\n" if content.endswith("\n") else ""
        while len(bullet_indices) > 0 and len(("\n".join(lines) + trailing).encode("utf-8")) > max_bytes:
            drop_idx = bullet_indices.pop()
            lines.pop(drop_idx)
        candidate = "\n".join(lines) + trailing
        if len(candidate.encode("utf-8")) <= max_bytes:
            _atomic_write_text(sess_path, candidate)


def should_run_compaction(state: Dict[str, Any], now: float) -> bool:
    """Return True if compaction cooldown has expired."""
    until = state.get("compactionCooldownUntil", 0.0)
    try:
        return now >= float(until)
    except (TypeError, ValueError):
        return True


def set_compaction_cooldown(state: Dict[str, Any], now: float, seconds: int = COMPACTION_COOLDOWN_SECONDS) -> None:
    """Set compaction cooldown timestamp to prevent silent retry loops."""
    state["compactionCooldownUntil"] = now + float(seconds)
