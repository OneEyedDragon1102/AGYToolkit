"""Git exclusion helpers for keeping AGYToolkit governance local-only."""

from pathlib import Path
from typing import List

MEMORY_IGNORE_ENTRIES: List[str] = [
    ".agents/memory/active-session.md",
    ".agents/memory/volatile-bus/*",
    "!.agents/memory/volatile-bus/.gitignore",
    "!.agents/memory/volatile-bus/.gitkeep",
    ".agents/memory/knowledge.db*",
    ".agents/memory/plan-approved.flag",
    ".agents/memory/governance-state.json",
    ".agents/memory/.governance.lock",
    ".agents/memory/.tmp_*.agy",
]

LOCAL_ONLY_ENTRIES: List[str] = [
    ".agents/",
    "AGENTS.md",
    "GEMINI.md",
]


def _read_exclusion_lines(target_dir: Path) -> List[str]:
    """Read non-comment lines from .gitignore and .git/info/exclude."""
    lines: List[str] = []
    for rel_path in (Path(".gitignore"), Path(".git") / "info" / "exclude"):
        candidate = target_dir / rel_path
        if candidate.exists() and candidate.is_file():
            for raw in candidate.read_text(encoding="utf-8", errors="ignore").splitlines():
                stripped = raw.strip()
                if stripped and not stripped.startswith("#"):
                    lines.append(stripped)
    return lines


def is_agents_dir_excluded(target_dir: Path) -> bool:
    """Return True if the entire .agents directory is already excluded from git."""
    lines = _read_exclusion_lines(target_dir)
    return any(line in {".agents", ".agents/", ".agents/*", "/.agents", "/.agents/"} for line in lines)


def is_memory_excluded(target_dir: Path) -> bool:
    """Return True if AGYToolkit memory files are ignored via .gitignore or .git/info/exclude."""
    if is_agents_dir_excluded(target_dir):
        return True
    joined = "\n".join(_read_exclusion_lines(target_dir))
    return (
        ".agents/memory/active-session.md" in joined
        and ".agents/memory/volatile-bus/*" in joined
    )


def ensure_exclusions(target_dir: Path, local_only: bool = False) -> bool:
    """Ensure AGYToolkit files are ignored without dirtying .gitignore if already covered."""
    if not local_only and is_agents_dir_excluded(target_dir):
        return False

    if local_only:
        git_entry = target_dir / ".git"
        git_dir = None
        if git_entry.is_dir():
            git_dir = git_entry
        elif git_entry.is_file():
            raw = git_entry.read_text(encoding="utf-8", errors="ignore").strip()
            if raw.startswith("gitdir:"):
                cand = Path(raw.split(":", 1)[1].strip())
                git_dir = cand if cand.is_absolute() else (target_dir / cand).resolve()
        if git_dir is not None and git_dir.exists():
            git_info_dir = git_dir / "info"
            git_info_dir.mkdir(parents=True, exist_ok=True)
            exclude_file = git_info_dir / "exclude"
            existing = exclude_file.read_text(encoding="utf-8", errors="ignore") if exclude_file.exists() else ""
            to_add = [entry for entry in LOCAL_ONLY_ENTRIES if entry not in existing]
            if to_add:
                with open(exclude_file, "a", encoding="utf-8") as f:
                    f.write("\n# AGYToolkit Local Developer Tooling (Local only)\n")
                    for entry in to_add:
                        f.write(f"{entry}\n")
                return True
            return False

    gitignore_path = target_dir / ".gitignore"
    existing = gitignore_path.read_text(encoding="utf-8", errors="ignore") if gitignore_path.exists() else ""
    to_add = [entry for entry in MEMORY_IGNORE_ENTRIES if entry not in existing]
    if not to_add:
        return False

    with open(gitignore_path, "a", encoding="utf-8") as f:
        f.write("\n# AGYToolkit Local Session Memory (Gitignored)\n")
        for entry in to_add:
            f.write(f"{entry}\n")
    return True
