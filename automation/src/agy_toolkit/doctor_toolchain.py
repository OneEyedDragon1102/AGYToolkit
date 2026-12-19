"""Toolchain audit checks and diagnostic report models for AGYToolkit Doctor."""

import subprocess
import sys
from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class CheckResult:
    """Single diagnostic check outcome."""

    category: str
    name: str
    status: str  # PASS, WARN, FAIL
    details: str
    remediation: Optional[str] = None


@dataclass
class DoctorReport:
    """Aggregated diagnostic audit report."""

    target_dir: str
    results: List[CheckResult] = field(default_factory=list)

    @property
    def passed_count(self) -> int:
        return sum(1 for r in self.results if r.status == "PASS")

    @property
    def warning_count(self) -> int:
        return sum(1 for r in self.results if r.status == "WARN")

    @property
    def failure_count(self) -> int:
        return sum(1 for r in self.results if r.status == "FAIL")

    @property
    def is_healthy(self) -> bool:
        return self.failure_count == 0

    def to_dict(self) -> Dict:
        return {
            "target_dir": self.target_dir,
            "passed": self.passed_count,
            "warnings": self.warning_count,
            "failures": self.failure_count,
            "is_healthy": self.is_healthy,
            "checks": [
                {
                    "category": r.category,
                    "name": r.name,
                    "status": r.status,
                    "details": r.details,
                    "remediation": r.remediation,
                }
                for r in self.results
            ],
        }


def _run_cmd(args: List[str]) -> Optional[str]:
    """Execute a command and return stdout/stderr if successful."""
    try:
        proc = subprocess.run(
            args,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=5,
        )
        out = (proc.stdout + " " + proc.stderr).strip()
        return out if proc.returncode == 0 else None
    except Exception:
        return None


def audit_toolchain() -> List[CheckResult]:
    """Audit local host developer tools and runtimes."""
    results: List[CheckResult] = []

    py_ver = sys.version.split()[0]
    in_venv = sys.prefix != sys.base_prefix
    if sys.version_info >= (3, 10):
        venv_str = " (active venv)" if in_venv else " (global env)"
        results.append(
            CheckResult(
                category="Toolchain",
                name="Python Runtime",
                status="PASS",
                details=f"Python {py_ver}{venv_str}",
            )
        )
    else:
        results.append(
            CheckResult(
                category="Toolchain",
                name="Python Runtime",
                status="FAIL",
                details=f"Python {py_ver} is below required >= 3.10",
                remediation="Install Python 3.12 or 3.10+.",
            )
        )

    toolchain_probes = [
        ("Node.js", ["node", "-v"], "Node.js not detected in PATH", "Install Node.js 20+ for TypeScript & MCP sidecars.", "WARN"),
        ("Java Development Kit", ["java", "-version"], "Java runtime not detected in PATH", "Install JDK 21 or 23 for Spring Boot microservices.", "WARN"),
        ("Apache Maven", ["mvn", "-v"], "Maven not detected in PATH", "Install Maven 3.9+ for Java builds.", "WARN"),
        ("Go Runtime", ["go", "version"], "Go runtime not detected in PATH", "Install Go 1.22+ for Go backend microservices.", "WARN"),
        ("Git Version Control", ["git", "--version"], "Git not detected in PATH", "Install Git 2.40+.", "FAIL"),
    ]

    for name, cmd, missing_msg, remediation, missing_status in toolchain_probes:
        out = _run_cmd(cmd)
        if out:
            first_line = out.splitlines()[0] if out else "Installed"
            results.append(CheckResult(category="Toolchain", name=name, status="PASS", details=first_line))
        else:
            results.append(
                CheckResult(
                    category="Toolchain",
                    name=name,
                    status=missing_status,
                    details=missing_msg,
                    remediation=remediation,
                )
            )

    return results
