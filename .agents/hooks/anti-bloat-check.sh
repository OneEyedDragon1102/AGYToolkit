#!/usr/bin/env bash
# Anti-Bloat Sentinel: Blocks AI emojis in code and monolithic file dumps
set -euo pipefail

INPUT_JSON=$(cat)
if [ -z "$INPUT_JSON" ]; then
  echo '{"decision": "allow"}'
  exit 0
fi

PY_BIN=$(command -v python3 || command -v python)
"$PY_BIN" - <<<"$INPUT_JSON" <<'PY'
import json, os, re, sys
from pathlib import Path

try:
    data = json.load(sys.stdin)
    tool = data.get("toolCall", {}).get("name")
    args = data.get("toolCall", {}).get("args", {})

    if tool in ("write_file", "edit_file"):
        path = args.get("Path", "")
        ext = os.path.splitext(path)[1].lower()
        code_exts = {".java", ".ts", ".tsx", ".js", ".jsx", ".mts", ".cts", ".py", ".go", ".rs", ".cpp", ".c", ".cs", ".json", ".yml", ".yaml", ".sql", ".sh", ".ps1", ".toml", ".properties"}

        if ext in code_exts:
            chunks = []
            if tool == "write_file" and args.get("Content"):
                chunks.append(str(args["Content"]))
            elif tool == "edit_file":
                if args.get("Replacement"):
                    chunks.append(str(args["Replacement"]))
                for ed in args.get("Edits") or []:
                    if isinstance(ed, dict) and ed.get("Replacement"):
                        chunks.append(str(ed["Replacement"]))

            emoji_regex = re.compile(r"[\U00010000-\U0010ffff\u2600-\u26ff\u2700-\u27bf]")
            for chunk in chunks:
                if emoji_regex.search(chunk):
                    print(json.dumps({"decision": "deny", "reason": f"Anti-Bloat Sentinel: Emojis detected in production code ({path}). Remove all emojis before proceeding."}))
                    sys.exit(0)

            if tool == "write_file" and args.get("Content") and not args.get("Append", False):
                lines = str(args["Content"]).splitlines()
                if len(lines) > 600:
                    print(json.dumps({"decision": "deny", "reason": f"Anti-Bloat Sentinel: Monolithic file detected ({len(lines)} lines in {path})."}))
                    sys.exit(0)
            elif tool == "edit_file":
                target_path = Path(path)
                if not target_path.is_absolute() and data.get("cwd"):
                    target_path = Path(data["cwd"]) / path
                if target_path.exists():
                    existing = len(target_path.read_text(encoding="utf-8", errors="ignore").splitlines())
                    delta = 0
                    if args.get("Target") is not None and args.get("Replacement") is not None:
                        delta += len(str(args["Replacement"]).splitlines()) - len(str(args["Target"]).splitlines())
                    for ed in args.get("Edits") or []:
                        if isinstance(ed, dict):
                            t_cnt = len(str(ed.get("Target", "")).splitlines()) if ed.get("Target") is not None else 0
                            r_cnt = len(str(ed.get("Replacement", "")).splitlines()) if ed.get("Replacement") is not None else 0
                            delta += (r_cnt - t_cnt)
                    if existing + delta > 600:
                        print(json.dumps({"decision": "deny", "reason": f"Anti-Bloat Sentinel: Edit pushes {path} to {existing + delta} lines (max 600)."}))
                        sys.exit(0)

    print(json.dumps({"decision": "allow"}))
except Exception:
    print(json.dumps({"decision": "allow"}))
PY
