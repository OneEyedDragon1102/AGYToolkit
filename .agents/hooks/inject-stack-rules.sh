#!/usr/bin/env bash
# PreInvocation hook: injects file-triggered stack rules once per touched stack per conversation
set -euo pipefail

INPUT_JSON=$(cat)
if [ -z "$INPUT_JSON" ]; then
  echo '{"injectSteps":[],"terminationBehavior":""}'
  exit 0
fi

PY_BIN=$(command -v python3 || command -v python || true)
if [ -z "$PY_BIN" ]; then
  echo '{"injectSteps":[],"terminationBehavior":""}'
  exit 0
fi

HOOKS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AGENTS_DIR="$(dirname "$HOOKS_DIR")"

"$PY_BIN" - "$AGENTS_DIR" <<<"$INPUT_JSON" <<'PY'
import json, sys
from pathlib import Path

agents_dir = Path(sys.argv[1])
try:
    payload = json.loads(sys.stdin.read() or "{}")
except Exception:
    print('{"injectSteps":[],"terminationBehavior":""}')
    sys.exit(0)

art_dir = payload.get("artifactDirectoryPath")
if not art_dir:
    print('{"injectSteps":[],"terminationBehavior":""}')
    sys.exit(0)

scratch = Path(art_dir) / "scratch"
touched_file = scratch / ".touched_stacks.json"
if not touched_file.exists():
    print('{"injectSteps":[],"terminationBehavior":""}')
    sys.exit(0)

try:
    touched = json.loads(touched_file.read_text(encoding="utf-8"))
except Exception:
    touched = []

state_file = scratch / ".hook_state.json"
try:
    injected = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else []
except Exception:
    injected = []

steps = []
rules_dir = agents_dir / "rules" / "stacks"
for stack in touched:
    if not stack or stack in injected:
        continue
    rule_path = rules_dir / f"{stack}.md"
    if rule_path.exists():
        body = rule_path.read_text(encoding="utf-8")
        steps.append({"systemMessage": {"systemMessage": f"[AGYToolkit Scoped Rule Activated: {stack}]\n{body}"}})
        injected.append(stack)

if steps:
    state_file.write_text(json.dumps(injected), encoding="utf-8")

print(json.dumps({"injectSteps": steps, "terminationBehavior": ""}))
PY
