#!/usr/bin/env bash
# SessionStart hook: injects workspace governance, git branch, and memory status
set -euo pipefail

INPUT_JSON=$(cat)
PY_BIN=$(command -v python3 || command -v python || true)

if [ -z "$PY_BIN" ]; then
  echo '{"injectSteps":[]}'
  exit 0
fi

HOOKS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AGENTS_DIR="$(dirname "$HOOKS_DIR")"
REPO_ROOT="$(dirname "$AGENTS_DIR")"

"$PY_BIN" - "$AGENTS_DIR" "$REPO_ROOT" <<'PY' <<<"$INPUT_JSON"
import json, subprocess, sys
from pathlib import Path

agents_dir = Path(sys.argv[1])
repo_root = Path(sys.argv[2])
try:
    payload = json.loads(sys.stdin.read() or "{}")
except Exception:
    payload = {}

ws = repo_root
ws_paths = payload.get("workspacePaths") or []
if ws_paths and ws_paths[0]:
    ws = Path(ws_paths[0])

def git_out(args):
    try:
        res = subprocess.run(["git", "-C", str(ws), *args], capture_output=True, text=True)
        return res.stdout.strip()
    except Exception:
        return ""

branch = git_out(["branch", "--show-current"]) or "unknown"
dirty = len([l for l in git_out(["status", "--porcelain"]).splitlines() if l.strip()])
sess = agents_dir / "memory" / "active-session.md"
dec = agents_dir / "memory" / "decisions.md"
sess_b = sess.stat().st_size if sess.exists() else 0
dec_b = dec.stat().st_size if dec.exists() else 0

msg = (
    f"AGYToolkit Governance Active | Branch: {branch} | Uncommitted files: {dirty} | "
    f"Memory: active-session={sess_b}/1024B, decisions={dec_b}/3072B. "
    "Mandatory protocol: (1) Run 'agy-toolkit doctor' before feature work; "
    "(2) Follow .agents/agents/orchestrator.md (register specialists via define_subagent and delegate via invoke_subagent instead of solo coding); "
    "(3) Read bound .agents/skills/*/SKILL.md files before TDD, review, security, and staging gates; "
    "(4) Never edit or commit directly on main."
)
print(json.dumps({"injectSteps": [{"systemMessage": {"systemMessage": msg}}]}))
PY
