#!/usr/bin/env bash
# Enforces branch isolation (no commits/pushes on main) and selective staging (no git add . / -A)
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

"$PY_BIN" - <<<"$INPUT_JSON" <<'PY'
import json, os, re, subprocess, sys

try:
    payload = json.load(sys.stdin)
except Exception:
    print('{"decision": "allow"}')
    sys.exit(0)

tc = payload.get("toolCall", {})
if tc.get("name") == "run_command":
    cmd = (tc.get("args", {}).get("CommandLine") or "").strip()
    work_dir = payload.get("cwd") or os.getcwd()
    m = re.search(r'git\s+-C\s+"([^"]+)"|git\s+-C\s+([^\s;]+)', cmd)
    if m:
        cand = m.group(1) or m.group(2)
        if cand and os.path.exists(cand):
            work_dir = cand

    if re.search(r'git\s+(?:-C\s+\S+\s+)?add\s+(?:[^\r\n;|&]*\s)?(\.(?:\s|$|[;|&])|-A(?:\s|$|[;|&])|--all(?:\s|$|[;|&]))', cmd):
        print(json.dumps({"decision": "deny", "reason": "Selective Stager Violation: Blanket 'git add .' or 'git add -A' is forbidden. Stage verified files explicitly by path."}))
        sys.exit(0)

    if re.search(r'git\s+(?:-C\s+\S+\s+)?commit|git\s+(?:-C\s+\S+\s+)?push\s+.*(?:\bmain\b|\bmaster\b)', cmd):
        branch = subprocess.run(["git", "-C", work_dir, "branch", "--show-current"], capture_output=True, text=True).stdout.strip()
        if branch in ("main", "master"):
            print(json.dumps({"decision": "deny", "reason": f"Branch Rule Violation: Direct commits or pushes to '{branch}' are strictly forbidden. Switch to a feature branch (feature/<name>)."}))
            sys.exit(0)

print('{"decision": "allow"}')
PY
