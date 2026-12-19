#!/usr/bin/env bash
# Stop hook: enforces testing, review, and active-session memory updates before agent concludes turn
set -euo pipefail

INPUT_JSON=$(cat)
if [ -z "$INPUT_JSON" ]; then
  echo '{"decision": "allow"}'
  exit 0
fi

PY_BIN=$(command -v python3 || command -v python || true)
if [ -z "$PY_BIN" ]; then
  echo '{"decision": "allow"}'
  exit 0
fi

HOOKS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AGENTS_DIR="$(dirname "$HOOKS_DIR")"
REPO_ROOT="$(dirname "$AGENTS_DIR")"

"$PY_BIN" - "$AGENTS_DIR" "$REPO_ROOT" <<<"$INPUT_JSON" <<'PY'
import json, re, subprocess, sys
from pathlib import Path

agents_dir = Path(sys.argv[1])
repo_root = Path(sys.argv[2])
try:
    payload = json.loads(sys.stdin.read() or "{}")
except Exception:
    print('{"decision": "allow"}')
    sys.exit(0)

if payload.get("continuationActive") is True:
    print('{"decision": "allow"}')
    sys.exit(0)

term = payload.get("terminationReason")
if term and term != "NO_TOOL_CALL":
    print('{"decision": "allow"}')
    sys.exit(0)

work_dir = Path(payload.get("cwd") or repo_root)
git_status = subprocess.run(["git", "-C", str(work_dir), "status", "--porcelain"], capture_output=True, text=True).stdout
if not any(re.search(r"\.(java|ts|tsx|js|jsx|py|go|rs|sql)$", line) for line in git_status.splitlines()):
    print('{"decision": "allow"}')
    sys.exit(0)

missing = []
active_sess = agents_dir / "memory" / "active-session.md"
if active_sess.exists():
    sess_text = active_sess.read_text(encoding="utf-8", errors="ignore")
    if re.search(r"\*\*Active Goal\*\*:\s*None", sess_text):
        missing.append("update .agents/memory/active-session.md")

tx_path = payload.get("transcriptPath")
if tx_path and Path(tx_path).exists():
    lines = Path(tx_path).read_text(encoding="utf-8", errors="ignore").splitlines()
    last_edit = -1
    last_test = -1
    code_ext_re = r"\.(java|ts|tsx|js|jsx|py|go|rs|sql)$"
    test_cmd_re = r"(pytest|unittest|vitest|npm\s+.*test|mvn\s+.*test|go\s+test)"
    for idx, line in enumerate(lines):
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except Exception:
            entry = None
        if isinstance(entry, dict) and isinstance(entry.get("tool_calls"), list):
            for tc in entry["tool_calls"]:
                name = tc.get("name")
                args = tc.get("args") or {}
                if name in ("write_file", "edit_file") and args.get("Path"):
                    p = str(args["Path"]).strip('"')
                    if re.search(code_ext_re, p):
                        last_edit = idx
                elif name == "run_command" and args.get("CommandLine"):
                    if re.search(test_cmd_re, str(args["CommandLine"])):
                        last_test = idx
        elif re.search(r'"Path"\s*:\s*"[^"]*\.(java|ts|tsx|js|jsx|py|go|rs|sql)"', line):
            last_edit = idx
        elif re.search(r'"name"\s*:\s*"run_command"', line) and re.search(test_cmd_re, line):
            last_test = idx
    if last_edit >= 0 and last_test < last_edit:
        missing.append("run isolated tests after the final code edit")

if missing:
    print(json.dumps({"decision": "continue", "reason": "AGYToolkit Stop Gate: Source code was modified. Before ending this turn, please: " + "; ".join(missing) + "."}))
else:
    print('{"decision": "allow"}')
PY
