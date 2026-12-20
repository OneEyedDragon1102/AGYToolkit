"""AGYToolkit Doctor - Diagnostic health and governance audit engine."""

import json
from pathlib import Path
from typing import List, Optional

from agy_toolkit.doctor_toolchain import CheckResult, DoctorReport, audit_toolchain
from agy_toolkit.exclusions import is_memory_excluded


def audit_governance(target_path: Path) -> List[CheckResult]:
    """Audit AGYToolkit governance integrity inside target project directory."""
    results = []
    target = Path(target_path).resolve()

    if not target.exists():
        return [
            CheckResult(
                category="Workspace",
                name="Directory Exists",
                status="FAIL",
                details=f"Target path does not exist: {target}",
                remediation="Provide a valid directory path.",
            )
        ]

    # 1. Check rules
    gemini_file = target / "GEMINI.md"
    if gemini_file.exists():
        results.append(
            CheckResult(
                category="Governance",
                name="Project Rules (GEMINI.md)",
                status="PASS",
                details=f"Found ({gemini_file.stat().st_size} bytes)",
            )
        )
    else:
        results.append(
            CheckResult(
                category="Governance",
                name="Project Rules (GEMINI.md)",
                status="WARN",
                details="Missing GEMINI.md in workspace root",
                remediation="Run 'agy-toolkit init' to scaffold rules.",
            )
        )

    agents_file = target / "AGENTS.md"
    if agents_file.exists():
        results.append(
            CheckResult(
                category="Governance",
                name="Agent Instructions (AGENTS.md)",
                status="PASS",
                details=f"Found ({agents_file.stat().st_size} bytes)",
            )
        )
    else:
        results.append(
            CheckResult(
                category="Governance",
                name="Agent Instructions (AGENTS.md)",
                status="WARN",
                details="Missing AGENTS.md in workspace root",
                remediation="Run 'agy-toolkit init' to scaffold agent rules.",
            )
        )

    # 2. Check hooks.json
    valid_hook_events = {
        "SessionStart",
        "PreToolUse",
        "PostToolUse",
        "PreInvocation",
        "PostInvocation",
        "Stop",
    }
    hooks_json = target / ".agents" / "hooks.json"
    if hooks_json.exists():
        try:
            with open(hooks_json, "r", encoding="utf-8") as f:
                data = json.load(f)
            events = []
            if isinstance(data, dict):
                if "hooks" in data and isinstance(data["hooks"], dict):
                    events = sorted(data["hooks"].keys())
                else:
                    found_events = set()
                    for hook_cfg in data.values():
                        if isinstance(hook_cfg, dict):
                            for k in hook_cfg.keys():
                                if k != "enabled":
                                    found_events.add(k)
                    events = sorted(found_events)
            invalid_events = [e for e in events if e not in valid_hook_events]
            if invalid_events:
                results.append(
                    CheckResult(
                        category="Governance",
                        name="Lifecycle Hooks Config (hooks.json)",
                        status="FAIL",
                        details=f"Invalid hook events: {', '.join(invalid_events)}",
                        remediation="Use valid Antigravity hook events in .agents/hooks.json.",
                    )
                )
            else:
                results.append(
                    CheckResult(
                        category="Governance",
                        name="Lifecycle Hooks Config (hooks.json)",
                        status="PASS",
                        details=f"Valid JSON with events: {', '.join(events)}",
                    )
                )
        except Exception as e:
            results.append(
                CheckResult(
                    category="Governance",
                    name="Lifecycle Hooks Config (hooks.json)",
                    status="FAIL",
                    details=f"Invalid JSON: {e}",
                    remediation="Re-scaffold or fix .agents/hooks.json.",
                )
            )
    else:
        results.append(
            CheckResult(
                category="Governance",
                name="Lifecycle Hooks Config (hooks.json)",
                status="WARN",
                details="Missing .agents/hooks.json",
                remediation="Run 'agy-toolkit init' to configure lifecycle hooks.",
            )
        )

    # 3. Check hook scripts (deterministic Python hook proxy)
    hooks_dir = target / ".agents" / "hooks"
    expected_hooks = [
        "hook_proxy.py",
        "hook_state.py",
        "hook_guards.py",
    ]
    if hooks_dir.exists():
        found_hooks = [h for h in expected_hooks if (hooks_dir / h).exists()]
        if len(found_hooks) == len(expected_hooks):
            results.append(
                CheckResult(
                    category="Governance",
                    name="Lifecycle Hook Scripts",
                    status="PASS",
                    details=f"All {len(expected_hooks)} core hook proxy modules present",
                )
            )
        else:
            missing = sorted(set(expected_hooks) - set(found_hooks))
            results.append(
                CheckResult(
                    category="Governance",
                    name="Lifecycle Hook Scripts",
                    status="FAIL",
                    details=f"Missing scripts: {', '.join(missing)}",
                    remediation="Re-run 'agy-toolkit update' to restore hook proxy scripts.",
                )
            )
    else:
        results.append(
            CheckResult(
                category="Governance",
                name="Lifecycle Hook Scripts",
                status="WARN",
                details="Directory .agents/hooks/ missing",
                remediation="Run 'agy-toolkit init' to scaffold hook scripts.",
            )
        )

    # 3b. Check file-triggered stack rule packs
    stack_rules_dir = target / ".agents" / "rules" / "stacks"
    expected_stack_rules = ["ts-tsx.md", "java-spring.md", "python.md", "go.md", "infra-config.md"]
    if stack_rules_dir.exists():
        found_rules = [r for r in expected_stack_rules if (stack_rules_dir / r).exists()]
        if len(found_rules) == len(expected_stack_rules):
            results.append(
                CheckResult(
                    category="Governance",
                    name="Scoped Stack Rules",
                    status="PASS",
                    details=f"All {len(expected_stack_rules)} file-triggered stack rules present",
                )
            )
        else:
            missing_rules = sorted(set(expected_stack_rules) - set(found_rules))
            results.append(
                CheckResult(
                    category="Governance",
                    name="Scoped Stack Rules",
                    status="WARN",
                    details=f"Missing stack rules: {', '.join(missing_rules)}",
                    remediation="Run 'agy-toolkit update' to install file-triggered stack rules.",
                )
            )
    else:
        results.append(
            CheckResult(
                category="Governance",
                name="Scoped Stack Rules",
                status="WARN",
                details="Directory .agents/rules/stacks/ missing",
                remediation="Run 'agy-toolkit update' to install file-triggered stack rules.",
            )
        )

    # 4. Check specialist agents
    tmpl_agents_dir = Path(__file__).resolve().parent.parent.parent.parent / "templates" / ".agents" / "agents"
    expected_agent_count = len(list(tmpl_agents_dir.glob("*.md"))) if tmpl_agents_dir.exists() else 16
    agents_dir = target / ".agents" / "agents"
    if agents_dir.exists():
        agent_count = len(list(agents_dir.glob("*.md")))
        if agent_count >= expected_agent_count:
            results.append(
                CheckResult(
                    category="Agents",
                    name="Specialist Agents Matrix",
                    status="PASS",
                    details=f"{agent_count} specialist agents registered in .agents/agents/",
                )
            )
        else:
            results.append(
                CheckResult(
                    category="Agents",
                    name="Specialist Agents Matrix",
                    status="WARN",
                    details=f"Only {agent_count}/{expected_agent_count} specialist agents found",
                    remediation="Run 'agy-toolkit update' to install complete agent matrix.",
                )
            )
    else:
        results.append(
            CheckResult(
                category="Agents",
                name="Specialist Agents Matrix",
                status="WARN",
                details="Directory .agents/agents/ missing",
                remediation="Run 'agy-toolkit init' to scaffold specialist agents.",
            )
        )

    # 5. Check progressive skills
    tmpl_skills_dir = Path(__file__).resolve().parent.parent.parent.parent / "templates" / ".agents" / "skills"
    expected_skill_count = len(list(tmpl_skills_dir.glob("*/SKILL.md"))) if tmpl_skills_dir.exists() else 31
    skills_dir = target / ".agents" / "skills"
    if skills_dir.exists():
        skill_count = len(list(skills_dir.glob("*/SKILL.md")))
        if skill_count >= expected_skill_count:
            results.append(
                CheckResult(
                    category="Skills",
                    name="Progressive Skills Catalog",
                    status="PASS",
                    details=f"{skill_count} progressive skills installed in .agents/skills/",
                )
            )
        else:
            results.append(
                CheckResult(
                    category="Skills",
                    name="Progressive Skills Catalog",
                    status="WARN",
                    details=f"Found {skill_count}/{expected_skill_count} progressive skills",
                    remediation="Run 'agy-toolkit update' to install all skills.",
                )
            )
    else:
        results.append(
            CheckResult(
                category="Skills",
                name="Progressive Skills Catalog",
                status="WARN",
                details="Directory .agents/skills/ missing",
                remediation="Run 'agy-toolkit init' to scaffold progressive skills.",
            )
        )

    # 6. Check memory system & budgets
    active_sess = target / ".agents" / "memory" / "active-session.md"
    if active_sess.exists():
        size = active_sess.stat().st_size
        if size <= 1024:
            results.append(
                CheckResult(
                    category="Memory",
                    name="Active Session Budget",
                    status="PASS",
                    details=f"{size} bytes (within 1024 byte budget)",
                )
            )
        else:
            results.append(
                CheckResult(
                    category="Memory",
                    name="Active Session Budget",
                    status="FAIL",
                    details=f"{size} bytes exceeds 1024 byte limit by {size - 1024} bytes",
                    remediation="Trim active-session.md or trigger memory flush.",
                )
            )
    else:
        results.append(
            CheckResult(
                category="Memory",
                name="Active Session Budget",
                status="WARN",
                details="Missing .agents/memory/active-session.md",
                remediation="Run 'agy-toolkit init' to initialize session memory.",
            )
        )

    decisions = target / ".agents" / "memory" / "decisions.md"
    if decisions.exists():
        size = decisions.stat().st_size
        if size <= 3072:
            results.append(
                CheckResult(
                    category="Memory",
                    name="Decisions Log Budget",
                    status="PASS",
                    details=f"{size} bytes (within 3072 byte budget)",
                )
            )
        else:
            results.append(
                CheckResult(
                    category="Memory",
                    name="Decisions Log Budget",
                    status="FAIL",
                    details=f"{size} bytes exceeds 3072 byte limit by {size - 3072} bytes",
                    remediation="Offload older decisions to docs/adr/ and summarize decisions.md.",
                )
            )
    else:
        results.append(
            CheckResult(
                category="Memory",
                name="Decisions Log Budget",
                status="WARN",
                details="Missing .agents/memory/decisions.md",
                remediation="Run 'agy-toolkit init' to initialize decisions register.",
            )
        )

    # 7. Check gitignore / local git exclude exclusions
    if is_memory_excluded(target):
        results.append(
            CheckResult(
                category="Memory",
                name="Gitignore Memory Exclusions",
                status="PASS",
                details="AGYToolkit memory/local files are excluded from git",
            )
        )
    elif (target / ".gitignore").exists() or (target / ".git").exists():
        results.append(
            CheckResult(
                category="Memory",
                name="Gitignore Memory Exclusions",
                status="FAIL",
                details="Memory files are not excluded in .gitignore or .git/info/exclude",
                remediation="Add .agents/ to .git/info/exclude or .agents/memory/ exclusions to .gitignore.",
            )
        )
    else:
        results.append(
            CheckResult(
                category="Memory",
                name="Gitignore Memory Exclusions",
                status="WARN",
                details="No .gitignore or .git directory found to verify memory exclusions",
                remediation="Initialize git and add .agents/memory/ exclusions to .gitignore.",
            )
        )

    return results


def run_doctor(target_path: Optional[Path] = None) -> DoctorReport:
    """Run full diagnostic audit of toolchain and target workspace governance."""
    target = Path(target_path or ".").resolve()
    report = DoctorReport(target_dir=str(target))

    # Toolchain checks
    report.results.extend(audit_toolchain())

    # Governance checks
    report.results.extend(audit_governance(target))

    return report


def print_doctor_report(report: DoctorReport):
    """Render doctor audit findings to stdout."""
    print("=" * 75)
    print(" [AGYToolkit Doctor] Diagnostic Environment & Governance Report")
    print(f" Target Workspace: {report.target_dir}")
    print("=" * 75)

    current_cat = None
    for r in report.results:
        if r.category != current_cat:
            current_cat = r.category
            print(f"\n[{current_cat}]")

        status_tag = f"[{r.status}]"
        print(f"  {status_tag:<8} {r.name:<34} : {r.details}")
        if r.remediation:
            print(f"           Remediation: {r.remediation}")

    print("\n" + "=" * 75)
    print(
        f" Audit Summary: {report.passed_count} Passed | "
        f"{report.warning_count} Warnings | "
        f"{report.failure_count} Failures"
    )
    if report.is_healthy:
        print(" Status: HEALTHY - Workspace is ready for governed autonomous operations.")
    else:
        print(" Status: ATTENTION REQUIRED - Resolve failure items above before starting tasks.")
    print("=" * 75)
