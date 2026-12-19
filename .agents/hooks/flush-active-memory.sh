#!/usr/bin/env bash
# PostToolUse hook: tracks touched file extensions for stack rules and records modified files in active-session.md
set -euo pipefail

INPUT_JSON=$(cat)
if [ -z "$INPUT_JSON" ]; then
  echo "{}"
  exit 0
fi

PY_BIN=$(command -v python3 || command -v python || true)
if [ -z "$PY_BIN" ]; then
  echo "{}"
  exit 0
fi

HOOKS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AGENTS_DIR="$(dirname "$HOOKS_DIR")"

"$PY_BIN" - "$AGENTS_DIR" <<<"$INPUT_JSON" <<'PY'
import json, os, re, sys
from pathlib import Path

agents_dir = Path(sys.argv[1])
try:
    payload = json.loads(sys.stdin.read() or "{}")
except Exception:
    print("{}")
    sys.exit(0)

tc = payload.get("toolCall", {})
tool = tc.get("name")
file_path = tc.get("args", {}).get("Path", "")

if tool in ("write_file", "edit_file", "read_file") and file_path:
    ext = os.path.splitext(file_path)[1].lower()
    stack_map = {
        ".ts": "ts-tsx", ".tsx": "ts-tsx", ".mts": "ts-tsx", ".cts": "ts-tsx",
        ".java": "java-spring", ".py": "python", ".go": "go",
        ".yml": "infra-config", ".yaml": "infra-config", ".sql": "infra-config",
        ".ps1": "infra-config", ".sh": "infra-config",
    }
    if ext in stack_map and payload.get("artifactDirectoryPath"):
        scratch = Path(payload["artifactDirectoryPath"]) / "scratch"
        scratch.mkdir(parents=True, exist_ok=True)
        touched_file = scratch / ".touched_stacks.json"
        try:
            touched = json.loads(touched_file.read_text(encoding="utf-8")) if touched_file.exists() else []
        except Exception:
            touched = []
        if not isinstance(touched, list):
            touched = []
        target_stack = stack_map[ext]
        if target_stack not in touched:
            touched.append(target_stack)
            touched_file.write_text(json.dumps(touched), encoding="utf-8")

    active_sess = agents_dir / "memory" / "active-session.md"
    if tool in ("write_file", "edit_file") and active_sess.exists():
        content = active_sess.read_text(encoding="utf-8")
        fname = Path(file_path).name
        if not re.search(re.escape(fname), content) and "## Modified Files" in content:
            updated = content.replace("## Modified Files", f"## Modified Files\n- `{fname}`", 1)
            if len(updated.encode("utf-8")) <= 1024:
                active_sess.write_text(updated, encoding="utf-8")

print("{}")
PY
