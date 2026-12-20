# Binding Architectural Decisions Register

- **2026-10-25 [GOV]**: Zero emojis in source code files, logs, and comments; strictly enforce modular file cap (<600 lines per file).
- **2026-10-26 [ARCH]**: Universal 15-specialist agent matrix with Single Responsibility Principle and explicit workspace isolation tiers (`inherit`, `branch`, `share`).
- **2026-10-28 [SKILLS]**: 28 progressive SDLC skills organized across 5 tracks, loaded dynamically on demand to maintain zero idle token footprint.
- **2026-11-02 [DIST]**: Implemented `doctor` diagnostic health auditor and `link-global` machine-wide mounting utility into `~/.gemini/config/`.
- **2026-11-02 [BUS]**: Multi-agent IPC event bus utilizing `.agents/memory/volatile-bus/` with atomic JSON envelopes and TTL expiration pruning.
- **2026-11-02 [CI]**: Comprehensive 5-job concurrent zero-cost CI pipeline on GitHub Actions across Ubuntu, Windows, and macOS for Python 3.10 and 3.12.
- **2026-11-02 [PLAN]**: Local master plan (`PLAN.md`) and engineering backlog (`BACKLOG.md`) maintained in repo root and strictly gitignored.
- **2026-12-09 [GOV]**: Bound skills directly to all 16 persona specs, added file-triggered stack rules (`.agents/rules/stacks/*.md`) activated via `PreInvocation`, and hardened `SessionStart`/`PreToolUse`/`PostToolUse`/`Stop` hooks to strict Antigravity protojson contracts.
- **2026-12-19 [HOOKS]**: Replaced per-hook PowerShell invocations with a unified Python hook proxy (`hook_proxy.py`, `hook_state.py`, `hook_guards.py`), cross-process file locking, branch-scoped JSON `plan-approved.flag`, scoped `Stop` gate, test-file bloat exemption (1200 lines), and Windows sandbox-first fail-fast policy.
