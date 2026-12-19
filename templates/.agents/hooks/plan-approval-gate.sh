#!/usr/bin/env bash
# Plan Approval & Branch Protection Gate for write_file / edit_file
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

tc = payload.get("toolCall", {})
tool = tc.get("name")
args = tc.get("args", {})
if tool not in ("write_file", "edit_file"):
    print('{"decision": "allow"}')
    sys.exit(0)

path = args.get("Path", "")
if not path or re.search(r"(\.md$|([/\\]|^)tests?([/\\]|$)|\.test\.[a-zA-Z]+$|\.spec\.[a-zA-Z]+$|Test\.java$|_test\.go$|\.agents([/\\]|$)|\.gitignore$|\.env\.(example|template|sample)$)", path):
    print('{"decision": "allow"}')
    sys.exit(0)

work_dir = Path(payload.get("cwd") or repo_root)
p_obj = Path(path)
if p_obj.is_absolute() and p_obj.parent.exists():
    work_dir = p_obj.parent

branch = ""
try:
    branch = subprocess.run(["git", "-C", str(work_dir), "branch", "--show-current"], capture_output=True, text=True).stdout.strip()
except Exception:
    pass

if branch in ("main", "master"):
    print(json.dumps({"decision": "deny", "reason": f"Branch Rule Violation: Production code edits are forbidden on '{branch}'. Switch to a feature/<name> branch first."}))
    sys.exit(0)

flag_path = agents_dir / "memory" / "plan-approved.flag"
has_approval = flag_path.exists()
if not has_approval and payload.get("artifactDirectoryPath"):
    plan_path = Path(payload["artifactDirectoryPath"]) / "implementation_plan.md"
    tx_path = Path(payload["transcriptPath"]) if payload.get("transcriptPath") else None
    if plan_path.exists() and tx_path and tx_path.exists():
        tx_text = tx_path.read_text(encoding="utf-8", errors="ignore")
        if re.search(r"\[Approved\]\s+implementation_plan\.md", tx_text):
            has_approval = True

if not has_approval:
    print(json.dumps({"decision": "deny", "reason": f"Plan-Approval Gate: No approved implementation plan detected for editing '{path}'. Author implementation_plan.md and obtain explicit user approval ([Approved]) or set .agents/memory/plan-approved.flag before modifying production code."}))
    sys.exit(0)

print('{"decision": "allow"}')
PY
