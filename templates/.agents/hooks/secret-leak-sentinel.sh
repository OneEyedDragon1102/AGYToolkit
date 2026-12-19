#!/usr/bin/env bash
# Secret & Leak Sentinel: Deterministic Pre-Commit Gate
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
if tc.get("name") != "run_command":
    print('{"decision": "allow"}')
    sys.exit(0)

cmd = (tc.get("args", {}).get("CommandLine") or "").strip()
work_dir = payload.get("cwd") or os.getcwd()
m = re.search(r'git\s+-C\s+"([^"]+)"|git\s+-C\s+([^\s;]+)', cmd)
if m:
    cand = m.group(1) or m.group(2)
    if cand and os.path.exists(cand):
        work_dir = cand

if re.search(r'git\s+(?:-C\s+\S+\s+)?add\s+.*\.env($|\s)', cmd) and not re.search(r'\.env\.(example|template|sample)', cmd):
    print(json.dumps({"decision": "deny", "reason": "Secret & Leak Sentinel: Staging plaintext .env files is forbidden. Use .env.example or environment variables."}))
    sys.exit(0)

if re.search(r'git\s+(?:-C\s+\S+\s+)?commit', cmd):
    staged = subprocess.run(["git", "-C", work_dir, "diff", "--cached", "--name-only"], capture_output=True, text=True).stdout.splitlines()
    sensitive_patterns = [
        r"^\.env$", r"^\.env\.(local|prod|stage|staging|dev|test)$",
        r"\.pem$", r"\.key$", r"id_rsa$", r"id_ed25519$", r"\.p12$", r"\.pfx$", r"\.keystore$",
        r"(^|/)credentials\.json$", r"(^|/)service[-_]account\.json$"
    ]
    for f in staged:
        norm = f.strip()
        if any(re.search(pat, norm) for pat in sensitive_patterns) and not re.search(r"\.(example|template|sample)$", norm):
            print(json.dumps({"decision": "deny", "reason": f"Secret & Leak Sentinel: Staged sensitive file ({norm}) detected."}))
            sys.exit(0)

    diff = subprocess.run(["git", "-C", work_dir, "diff", "--cached", "-U0"], capture_output=True, text=True).stdout
    added = [line for line in diff.splitlines() if re.match(r'^\+[^+]', line)]
    for line in added:
        if "privateKeyPattern" not in line and re.search(r"-----BEGIN[ A-Z0-9_-]+PRIVATE KEY-----", line):
            print(json.dumps({"decision": "deny", "reason": "Secret & Leak Sentinel: Staged private key block detected."}))
            sys.exit(0)
        if re.search(r"\bAKIA[0-9A-Z]{16}\b", line) or re.search(r"(?i)aws_secret_access_key\s*[:=]\s*['\"][A-Za-z0-9/+=]{30,}['\"]", line):
            print(json.dumps({"decision": "deny", "reason": "Secret & Leak Sentinel: Staged AWS credentials detected."}))
            sys.exit(0)
        m_cred = re.search(r"(?i)(password|passwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token)\s*[:=]\s*['\"]([^'\"\r\n]+)['\"]", line)
        if m_cred:
            val = m_cred.group(2).strip()
            ignored = {"", "change_me", "your_password", "todo", "dummy", "test", "example", "placeholder", "xxx"}
            if not (val.startswith("$") or val.startswith("<") or val.startswith("{{") or val.startswith("%") or val.lower() in ignored) and len(val) >= 3:
                print(json.dumps({"decision": "deny", "reason": "Secret & Leak Sentinel: Hardcoded credential or plaintext password detected in staged diff."}))
                sys.exit(0)
        m_host = re.search(r"(?i)(C:\\{1,2}Users\\{1,2}([a-zA-Z0-9_-]+)|[/\\]home[/\\]([a-zA-Z0-9_-]+))", line)
        if m_host:
            user = (m_host.group(2) or m_host.group(3) or "").lower()
            if user and user not in {"username", "user", "runner", "circleci", "root", "node", "app", "ubuntu"}:
                print(json.dumps({"decision": "deny", "reason": f"Secret & Leak Sentinel: Local host filesystem path leak detected ({m_host.group(1)})."}))
                sys.exit(0)

print('{"decision": "allow"}')
PY
