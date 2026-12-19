"""AGYToolkit Global Linker - Mounts skills and agents into ~/.gemini/config/ for machine-wide AGY discovery."""

import os
import shutil
from pathlib import Path
from typing import Dict, Any, Optional

TEMPLATES_DIR = Path(__file__).resolve().parent.parent.parent.parent / "templates"
TEMPLATES_SKILLS = TEMPLATES_DIR / ".agents" / "skills"
TEMPLATES_AGENTS = TEMPLATES_DIR / ".agents" / "agents"
TEMPLATES_RULES = TEMPLATES_DIR / ".agents" / "rules"
TEMPLATES_HOOKS = TEMPLATES_DIR / ".agents" / "hooks"
TEMPLATES_HOOKS_JSON = TEMPLATES_DIR / ".agents" / "hooks.json"


def get_global_config_dir() -> Path:
    """Resolve global Antigravity configuration directory."""
    return Path.home() / ".gemini" / "config"


def _mount_path(src: Path, dst: Path, mode: str) -> None:
    """Mount a directory or file via symlink (with copy fallback) or direct copy."""
    if mode == "symlink":
        try:
            if dst.exists() or dst.is_symlink():
                if dst.is_symlink() or dst.is_file():
                    dst.unlink()
                else:
                    shutil.rmtree(dst)
            os.symlink(src, dst, target_is_directory=src.is_dir())
            return
        except (OSError, NotImplementedError):
            pass

    if src.is_dir():
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(src, dst)
    else:
        shutil.copy2(src, dst)


def link_global(
    mode: str = "copy",
    dry_run: bool = False,
    config_dir: Optional[Path] = None,
    include_hooks: bool = False,
) -> Dict[str, Any]:
    """Mount SDLC skills, specialist agents, scoped rules, and optional hooks into ~/.gemini/config/."""
    base_dir = config_dir or get_global_config_dir()
    skills_dest = base_dir / "skills"
    agents_dest = base_dir / "agents"
    rules_dest = base_dir / "rules" / "stacks"
    hooks_dest = base_dir / "hooks"

    stats = {
        "config_dir": str(base_dir),
        "mode": mode,
        "dry_run": dry_run,
        "skills_linked": 0,
        "agents_linked": 0,
        "rules_linked": 0,
        "hooks_linked": 0,
        "errors": [],
    }

    if not dry_run:
        skills_dest.mkdir(parents=True, exist_ok=True)
        agents_dest.mkdir(parents=True, exist_ok=True)
        rules_dest.mkdir(parents=True, exist_ok=True)
        if include_hooks:
            hooks_dest.mkdir(parents=True, exist_ok=True)

    # 1. Mount Skills
    if TEMPLATES_SKILLS.exists():
        for skill_path in sorted(TEMPLATES_SKILLS.iterdir()):
            if not skill_path.is_dir():
                continue
            if dry_run:
                stats["skills_linked"] += 1
                continue
            try:
                _mount_path(skill_path, skills_dest / skill_path.name, mode)
                stats["skills_linked"] += 1
            except Exception as e:
                stats["errors"].append(f"Failed to link skill {skill_path.name}: {e}")

    # 2. Mount Agents
    if TEMPLATES_AGENTS.exists():
        for agent_file in sorted(TEMPLATES_AGENTS.glob("*.md")):
            if dry_run:
                stats["agents_linked"] += 1
                continue
            try:
                _mount_path(agent_file, agents_dest / agent_file.name, mode)
                stats["agents_linked"] += 1
            except Exception as e:
                stats["errors"].append(f"Failed to link agent {agent_file.name}: {e}")

    # 3. Mount Scoped Stack Rules
    stack_rules_src = TEMPLATES_RULES / "stacks"
    if stack_rules_src.exists():
        for rule_file in sorted(stack_rules_src.glob("*.md")):
            if dry_run:
                stats["rules_linked"] += 1
                continue
            try:
                _mount_path(rule_file, rules_dest / rule_file.name, mode)
                stats["rules_linked"] += 1
            except Exception as e:
                stats["errors"].append(f"Failed to link rule {rule_file.name}: {e}")

    # 4. Optionally Mount Global Hooks
    if include_hooks:
        if TEMPLATES_HOOKS_JSON.exists():
            if dry_run:
                stats["hooks_linked"] += 1
            else:
                try:
                    _mount_path(TEMPLATES_HOOKS_JSON, base_dir / "hooks.json", mode)
                    stats["hooks_linked"] += 1
                except Exception as e:
                    stats["errors"].append(f"Failed to link hooks.json: {e}")
        if TEMPLATES_HOOKS.exists():
            for hook_file in sorted(TEMPLATES_HOOKS.iterdir()):
                if not hook_file.is_file():
                    continue
                if dry_run:
                    stats["hooks_linked"] += 1
                    continue
                try:
                    _mount_path(hook_file, hooks_dest / hook_file.name, mode)
                    stats["hooks_linked"] += 1
                except Exception as e:
                    stats["errors"].append(f"Failed to link hook {hook_file.name}: {e}")

    return stats
