---
stack: infra-config
extensions: .yml, .yaml, .json, .sql, .sh, .ps1
---

# Infrastructure, Config, SQL & Script Rules

1. **Zero Secret Leakage**: Never commit plaintext passwords, tokens, keys, `.env` files, or local host user paths (`C:\Users\<user>`, `/home/<user>`). Use `.env.example` placeholders and environment variables.
2. **Idempotent & Modular Migrations**: Keep SQL migrations additive, indexed on foreign keys/lookups, and modular (<=600 lines).
3. **PowerShell 5.1 & POSIX Parity**: Windows `.ps1` scripts must work under Windows PowerShell 5.1 (avoid `.NET` Core-only methods like `String.EnumerateRunes()`); `.sh` scripts must use `set -euo pipefail` where appropriate.
