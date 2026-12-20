"""PreToolUse guard checks for AGYToolkit deterministic hook proxy."""

import json
import os
import posixpath
import re
import shlex
from pathlib import Path
from typing import Any, Dict, List, Tuple

from hook_state import (
    get_git_branch,
    is_plan_approved,
    is_within_repo,
    mutate_state,
    run_git,
    write_plan_approval,
)

CODE_EXTENSIONS = {
    ".java", ".ts", ".tsx", ".js", ".jsx", ".mts", ".cts",
    ".py", ".go", ".rs", ".cpp", ".c", ".cs",
    ".json", ".yml", ".yaml", ".sql", ".sh", ".ps1", ".toml", ".properties",
}
STOP_CODE_EXTENSIONS = {".java", ".ts", ".tsx", ".js", ".jsx", ".py", ".go", ".rs", ".sql"}
STACK_MAP = {
    ".ts": "ts-tsx",
    ".tsx": "ts-tsx",
    ".mts": "ts-tsx",
    ".cts": "ts-tsx",
    ".java": "java-spring",
    ".py": "python",
    ".go": "go",
    ".yml": "infra-config",
    ".yaml": "infra-config",
    ".sql": "infra-config",
    ".ps1": "infra-config",
    ".sh": "infra-config",
}

PROD_MAX_LINES = 600
TEST_MAX_LINES = 1200
MAX_TRANSCRIPT_TAIL_BYTES = 262144

EMOJI_PATTERN = re.compile(r"[\U00010000-\U0010FFFF\u2600-\u26FF\u2700-\u27BF]")
SENSITIVE_FILE_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r"(^|/)\.env$",
        r"(^|/)\.env\.(local|prod|production|stage|staging|dev|development|test)$",
        r"\.pem$",
        r"\.key$",
        r"(^|/)id_rsa$",
        r"(^|/)id_ed25519$",
        r"\.p12$",
        r"\.pfx$",
        r"\.keystore$",
        r"(^|/)credentials\.json$",
        r"(^|/)service[-_]account\.json$",
    )
]
PRIVATE_KEY_PATTERN = re.compile(r"-----BEGIN[ A-Z0-9_-]+PRIVATE KEY-----")
AWS_KEY_PATTERN = re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")
AWS_SECRET_PATTERN = re.compile(r"(?i)aws_secret_access_key\s*[:=]\s*['\"][A-Za-z0-9/+=]{30,}['\"]")
CRED_PATTERN = re.compile(
    r"(?i)(password|passwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token)\s*[:=]\s*['\"]([^'\"\r\n]+)['\"]"
)
HOST_PATH_PATTERN = re.compile(
    r"(?i)(C:\\{1,2}Users\\{1,2}([a-zA-Z0-9_-]+)|[/\\]home[/\\]([a-zA-Z0-9_-]+))"
)
IGNORED_CRED_VALUES = {
    "", "change_me", "your_password", "todo", "dummy", "test", "example", "placeholder", "xxx"
}
GENERIC_USERNAMES = {"username", "user", "runner", "circleci", "root", "node", "app", "ubuntu"}
SAFE_ENV_TEMPLATE_PATTERN = re.compile(r"\.env\.(example|template|sample)$", re.IGNORECASE)
SENSITIVE_ADD_TOKEN_PATTERN = re.compile(
    r"(^|/)\.env(\.(local|prod|production|stage|staging|dev|development|test))?$", re.IGNORECASE
)
BLANKET_ADD_TOKENS = {".", "./", ":/", "-A", "--all", "-Av", "-u", "--update"}
PROTECTED_BRANCHES = {"main", "master"}


def _deny(reason: str) -> Dict[str, str]:
    return {"decision": "deny", "reason": reason}


def _allow() -> Dict[str, str]:
    return {"decision": "allow"}


def _normalize_path(path: str, repo_root: Path = None) -> str:
    norm = path.replace("\\", "/")
    if repo_root is not None:
        try:
            raw = Path(path)
            if raw.is_absolute() and is_within_repo(path, repo_root):
                norm = str(raw.resolve().relative_to(repo_root.resolve())).replace("\\", "/")
        except Exception:
            pass
    return posixpath.normpath(norm)


def is_test_path(path: str, repo_root: Path = None) -> bool:
    """Return True if normalized path refers to a unit or integration test file."""
    norm = _normalize_path(path, repo_root)
    return bool(
        re.search(r"(^|/)tests?(/|$)", norm)
        or re.search(r"\.test\.[a-zA-Z]+$", norm)
        or re.search(r"\.spec\.[a-zA-Z]+$", norm)
        or re.search(r"Test\.java$", norm)
        or re.search(r"_test\.go$", norm)
        or re.search(r"(^|/)test_[^/]+\.py$", norm)
    )


def is_plan_exempt_path(path: str, repo_root: Path = None) -> bool:
    """Return True if normalized path is exempt from plan-approval and branch locks."""
    norm = _normalize_path(path, repo_root)
    return bool(
        norm.lower().endswith(".md")
        or is_test_path(norm)
        or re.search(r"(^|/)\.agents(/|$)", norm)
        or norm.lower().endswith(".gitignore")
        or SAFE_ENV_TEMPLATE_PATTERN.search(norm)
    )


def _split_shell_segments(cmd: str) -> List[str]:
    segments: List[str] = []
    buf: List[str] = []
    quote = ""
    i = 0
    while i < len(cmd):
        ch = cmd[i]
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = ""
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            buf.append(ch)
            i += 1
            continue
        if ch in (";", "\n", "|"):
            seg = "".join(buf).strip()
            if seg:
                segments.append(seg)
            buf = []
            if i + 1 < len(cmd) and ch == "|" and cmd[i + 1] == "|":
                i += 1
            i += 1
            continue
        if ch == "&" and i + 1 < len(cmd) and cmd[i + 1] == "&":
            seg = "".join(buf).strip()
            if seg:
                segments.append(seg)
            buf = []
            i += 2
            continue
        buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        segments.append(tail)
    return segments


def _tokenize_segment(segment: str) -> List[str]:
    try:
        tokens = shlex.split(segment, posix=(os.name != "nt"))
    except ValueError:
        tokens = segment.split()
    cleaned: List[str] = []
    for tok in tokens:
        if len(tok) >= 2 and tok[0] == tok[-1] and tok[0] in ("'", '"'):
            cleaned.append(tok[1:-1])
        else:
            cleaned.append(tok)
    return cleaned


def _parse_git_invocation(tokens: List[str], default_cwd: Path) -> Tuple[Path, str, List[str]]:
    if not tokens:
        return default_cwd, "", []
    first = Path(tokens[0]).name.lower()
    if first not in ("git", "git.exe"):
        return default_cwd, "", []
    work_dir = default_cwd
    i = 1
    flags_with_arg = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix"}
    while i < len(tokens):
        tok = tokens[i]
        if tok == "--":
            i += 1
            break
        if tok.startswith("-C") and len(tok) > 2:
            raw_cand = Path(tok[2:])
            cand = raw_cand if raw_cand.is_absolute() else (default_cwd / raw_cand)
            if cand.is_dir():
                work_dir = cand
            i += 1
            continue
        if tok in flags_with_arg:
            if tok == "-C" and i + 1 < len(tokens):
                raw_cand = Path(tokens[i + 1])
                cand = raw_cand if raw_cand.is_absolute() else (default_cwd / raw_cand)
                if cand.is_dir():
                    work_dir = cand
            i += 2
            continue
        if tok.startswith("-"):
            i += 1
            continue
        return work_dir, tok, tokens[i + 1:]
    return work_dir, "", []


def _scan_staged_secrets(work_dir: Path) -> Dict[str, str]:
    rc_names, staged_files = run_git(work_dir, ["diff", "--cached", "--name-only"], timeout=5)
    if rc_names != 0:
        return _deny("Secret & Leak Sentinel: Unable to inspect staged filenames (fail-closed).")

    for raw_name in staged_files.splitlines():
        normalized = raw_name.strip().replace("\\", "/")
        if not normalized or SAFE_ENV_TEMPLATE_PATTERN.search(normalized):
            continue
        if any(pat.search(normalized) for pat in SENSITIVE_FILE_PATTERNS):
            return _deny(
                f"Secret & Leak Sentinel: Staged sensitive file ({normalized}) detected. "
                "Never commit sensitive credentials or environment secrets."
            )

    rc_diff, diff_output = run_git(
        work_dir,
        ["diff", "--cached", "--no-ext-diff", "--no-textconv", "--no-color", "-U0"],
        timeout=5,
    )
    if rc_diff != 0:
        return _deny("Secret & Leak Sentinel: Unable to inspect staged diff (fail-closed).")
    if not diff_output:
        return _allow()

    current_file = ""
    for line in diff_output.splitlines():
        if line.startswith("+++ b/"):
            current_file = line[6:].strip()
            continue
        if not line.startswith("+") or line.startswith("+++"):
            continue
        is_scanner_def = bool(
            re.search(
                r"(^|/)(\.agents/hooks/(hook_guards\.py|secret-leak-sentinel\.(ps1|sh)))$",
                current_file.replace("\\", "/"),
            )
        )
        if not is_scanner_def and PRIVATE_KEY_PATTERN.search(line):
            return _deny("Secret & Leak Sentinel: Staged private key block detected. Remove private key from commit diff.")
        if AWS_KEY_PATTERN.search(line) or AWS_SECRET_PATTERN.search(line):
            return _deny("Secret & Leak Sentinel: Staged AWS credentials detected. Remove cloud access keys from commit diff.")
        for match in CRED_PATTERN.finditer(line):
            val = match.group(2).strip()
            if val.startswith(("$", "<", "{{", "%")) or val.lower() in IGNORED_CRED_VALUES or len(val) < 3:
                continue
            return _deny(
                "Secret & Leak Sentinel: Hardcoded credential or plaintext password detected in staged diff. "
                "Use environment variables or secrets manager."
            )
        for match in HOST_PATH_PATTERN.finditer(line):
            user = match.group(2) or match.group(3)
            if user and user.lower() not in GENERIC_USERNAMES:
                return _deny(
                    f"Secret & Leak Sentinel: Local host filesystem path / username leak detected ({match.group(1)}). "
                    "Use relative paths or environment variables."
                )
    return _allow()


def _targets_protected_branch(push_args: List[str]) -> bool:
    for arg in push_args:
        if arg.startswith("-"):
            continue
        target = arg.split(":", 1)[1] if ":" in arg else arg
        target_name = target.replace("refs/heads/", "").lstrip("+")
        if target_name in PROTECTED_BRANCHES:
            return True
    return False


def check_branch_and_secrets(payload: Dict[str, Any], repo_root: Path) -> Dict[str, str]:
    """Validate each git invocation against selective staging, branch protection, and secret rules."""
    args = payload.get("toolCall", {}).get("args") or {}
    cmd = str(args.get("CommandLine") or "").strip()
    if not cmd:
        return _allow()

    base_cwd = Path(payload["cwd"]) if payload.get("cwd") else repo_root
    for segment in _split_shell_segments(cmd):
        tokens = _tokenize_segment(segment)
        work_dir, subcmd, subargs = _parse_git_invocation(tokens, base_cwd)
        if not subcmd:
            continue

        if subcmd == "add":
            for arg in subargs:
                if arg in BLANKET_ADD_TOKENS:
                    return _deny(
                        "Selective Stager Violation: Blanket 'git add .' or 'git add -A' is forbidden. "
                        "Stage verified files explicitly by path."
                    )
                norm_arg = arg.replace("\\", "/")
                if SENSITIVE_ADD_TOKEN_PATTERN.search(norm_arg) and not SAFE_ENV_TEMPLATE_PATTERN.search(norm_arg):
                    return _deny(
                        "Secret & Leak Sentinel: Staging plaintext .env files is forbidden. "
                        "Use .env.example or environment variables."
                    )
        elif subcmd == "commit":
            branch = get_git_branch(work_dir)
            if branch in PROTECTED_BRANCHES:
                return _deny(
                    f"Branch Rule Violation: Direct commits or pushes to '{branch}' are strictly forbidden. "
                    "Switch to a feature branch (feature/<name>)."
                )
            secret_res = _scan_staged_secrets(work_dir)
            if secret_res.get("decision") == "deny":
                return secret_res
        elif subcmd == "push":
            branch = get_git_branch(work_dir)
            if branch in PROTECTED_BRANCHES or _targets_protected_branch(subargs):
                target_label = branch if branch in PROTECTED_BRANCHES else "main/master"
                return _deny(
                    f"Branch Rule Violation: Direct commits or pushes to '{target_label}' are strictly forbidden. "
                    "Switch to a feature branch (feature/<name>)."
                )

    return _allow()


def _count_lines(text: str) -> int:
    return len(text.splitlines()) if text else 0


def _check_anti_bloat(
    tool_name: str, args: Dict[str, Any], path: str, payload: Dict[str, Any], repo_root: Path
) -> Dict[str, str]:
    ext = Path(path).suffix.lower()
    if ext not in CODE_EXTENSIONS:
        return _allow()

    chunks: List[str] = []
    if tool_name == "write_file" and args.get("Content"):
        chunks.append(str(args["Content"]))
    elif tool_name == "edit_file":
        if args.get("Replacement"):
            chunks.append(str(args["Replacement"]))
        for ed in args.get("Edits") or []:
            if isinstance(ed, dict) and ed.get("Replacement"):
                chunks.append(str(ed["Replacement"]))

    for chunk in chunks:
        if EMOJI_PATTERN.search(chunk):
            return _deny(
                f"Anti-Bloat Sentinel: Emojis detected in production code ({path}). "
                "Remove all emojis before proceeding."
            )

    test_file = is_test_path(path, repo_root)
    max_lines = TEST_MAX_LINES if test_file else PROD_MAX_LINES
    kind_label = "test file" if test_file else "file"

    raw_path = Path(path)
    base_dir = Path(payload["cwd"]) if payload.get("cwd") else repo_root
    resolved = raw_path if raw_path.is_absolute() else (base_dir / raw_path)

    if tool_name == "write_file" and args.get("Content"):
        content_lines = _count_lines(str(args["Content"]))
        if args.get("Append") and resolved.exists() and is_within_repo(str(resolved), repo_root):
            try:
                existing_lines = _count_lines(resolved.read_text(encoding="utf-8", errors="replace"))
            except Exception:
                existing_lines = 0
            total_lines = existing_lines + content_lines
        else:
            total_lines = content_lines
        if total_lines > max_lines:
            return _deny(
                f"Anti-Bloat Sentinel: Monolithic {kind_label} detected ({total_lines} lines in {path}). "
                f"Break down into modular components (max {max_lines} lines per {kind_label})."
            )
    elif tool_name == "edit_file" and resolved.exists() and is_within_repo(str(resolved), repo_root):
        try:
            existing_lines = _count_lines(resolved.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            existing_lines = 0
        delta = 0
        if args.get("Target") is not None and args.get("Replacement") is not None:
            delta += _count_lines(str(args["Replacement"])) - _count_lines(str(args["Target"]))
        for ed in args.get("Edits") or []:
            if isinstance(ed, dict):
                t_count = _count_lines(str(ed["Target"])) if ed.get("Target") is not None else 0
                r_count = _count_lines(str(ed["Replacement"])) if ed.get("Replacement") is not None else 0
                delta += r_count - t_count
        projected = existing_lines + delta
        if projected > max_lines:
            return _deny(
                f"Anti-Bloat Sentinel: Edit pushes {path} to {projected} lines "
                f"(max {max_lines} lines per {kind_label}). Modularize before expanding."
            )
    return _allow()


def _detect_transcript_approval(payload: Dict[str, Any]) -> bool:
    art_dir = payload.get("artifactDirectoryPath")
    tx_path = payload.get("transcriptPath")
    if not art_dir or not tx_path:
        return False
    plan_file = Path(art_dir) / "implementation_plan.md"
    transcript_file = Path(tx_path)
    if not plan_file.exists() or not transcript_file.exists():
        return False
    try:
        with open(transcript_file, "rb") as fh:
            fh.seek(0, 2)
            size = fh.tell()
            fh.seek(max(0, size - MAX_TRANSCRIPT_TAIL_BYTES))
            tail = fh.read().decode("utf-8", errors="replace")
    except Exception:
        return False

    approval_re = re.compile(r"\[Approved\]\s+implementation_plan\.md")
    for line in tail.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if not isinstance(rec, dict):
            continue
        is_user = (
            rec.get("source") == "USER_EXPLICIT"
            or rec.get("type") == "USER_INPUT"
            or rec.get("role") == "user"
        )
        if is_user and approval_re.search(str(rec.get("content") or "")):
            return True
    return False


def _nearest_existing_dir(path: Path, fallback: Path) -> Path:
    cur = path.parent
    for _ in range(12):
        if cur.exists() and cur.is_dir():
            return cur
        if cur.parent == cur:
            break
        cur = cur.parent
    return fallback


def check_anti_bloat_and_plan(payload: Dict[str, Any], agents_dir: Path, repo_root: Path) -> Dict[str, str]:
    """Validate write_file / edit_file against anti-bloat, branch, and plan-approval rules."""
    tool_call = payload.get("toolCall") or {}
    tool_name = str(tool_call.get("name") or "")
    args = tool_call.get("args") or {}
    path = str(args.get("Path") or "")
    if not path:
        return _allow()

    bloat_res = _check_anti_bloat(tool_name, args, path, payload, repo_root)
    if bloat_res.get("decision") == "deny":
        return bloat_res

    base_cwd = Path(payload["cwd"]) if payload.get("cwd") else repo_root
    raw_path = Path(path)
    resolved_target = raw_path if raw_path.is_absolute() else (base_cwd / raw_path)

    # Out-of-repo scratch files are not governed by this repository's plan lock.
    if not is_within_repo(str(resolved_target), repo_root):
        return _allow()

    if is_plan_exempt_path(str(resolved_target), repo_root):
        return _allow()

    git_dir = _nearest_existing_dir(resolved_target, base_cwd)
    branch = get_git_branch(git_dir)
    if branch in PROTECTED_BRANCHES:
        return _deny(
            f"Branch Rule Violation: Production code edits are forbidden on '{branch}'. "
            "Switch to a feature/<name> branch first."
        )

    memory_dir = agents_dir / "memory"
    approved, _ = is_plan_approved(memory_dir, branch)
    if not approved and _detect_transcript_approval(payload):
        approved = True
        write_plan_approval(memory_dir, branch, "implementation_plan.md")

        def _mark_approved(state: Dict[str, Any]) -> bool:
            state["branch"] = branch
            state["planApproved"] = True
            state["approvedPlanPath"] = "implementation_plan.md"
            return True

        mutate_state(memory_dir, _mark_approved)

    if not approved:
        return _deny(
            f"Plan-Approval Gate: No approved implementation plan detected for editing '{path}'. "
            "Author implementation_plan.md and obtain explicit user approval ([Approved]) "
            "or set .agents/memory/plan-approved.flag before modifying production code."
        )

    return _allow()
