"""Unit tests for the AGYToolkit Project Scaffolder."""

import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from agy_toolkit.scaffolder import scaffold_project
from agy_toolkit.cli import main


class TestScaffolder(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.target = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_scaffold_project_creates_structure(self):
        res = scaffold_project(
            target_path=self.target,
            project_name="clash-of-clans-bot",
            stack="node-ts",
            mode="spike",
        )

        self.assertEqual(res["project_name"], "clash-of-clans-bot")
        self.assertEqual(res["mode"], "spike")
        self.assertEqual(res["agents_installed"], 16)
        self.assertEqual(res["skills_installed"], 31)
        self.assertTrue(res["memory_initialized"])

        # Verify filesystem
        agents_dir = self.target / ".agents" / "agents"
        self.assertTrue((agents_dir / "orchestrator.md").exists())
        self.assertTrue((agents_dir / "frontend-ui-engineer.md").exists())
        self.assertTrue((agents_dir / "database-architect.md").exists())

        skills_dir = self.target / ".agents" / "skills"
        self.assertTrue((skills_dir / "adr-architect" / "SKILL.md").exists())
        self.assertTrue((skills_dir / "skill-author" / "SKILL.md").exists())

        # Verify active session customized
        active_sess = (self.target / ".agents" / "memory" / "active-session.md").read_text(encoding="utf-8")
        self.assertIn("clash-of-clans-bot", active_sess)
        self.assertIn("SPIKE", active_sess)

        # Verify rules customized
        gemini_rules = (self.target / "GEMINI.md").read_text(encoding="utf-8")
        self.assertIn("clash-of-clans-bot", gemini_rules)
        self.assertIn("node-ts", gemini_rules)

        # Verify gitignore ignores active-session.md and hook proxy state
        gitignore = (self.target / ".gitignore").read_text(encoding="utf-8")
        self.assertIn(".agents/memory/active-session.md", gitignore)
        self.assertIn(".agents/memory/volatile-bus/*", gitignore)
        self.assertIn(".agents/memory/plan-approved.flag", gitignore)
        self.assertIn(".agents/memory/governance-state.json", gitignore)

    def test_cli_init_command(self):
        f = io.StringIO()
        with redirect_stdout(f):
            main(["init", str(self.target), "--name", "market-trader", "--stack", "spring-boot", "--mode", "feature"])

        out = f.getvalue()
        self.assertIn("Initializing Governance for: market-trader", out)
        self.assertIn("Success! Workspace provisioned", out)
        self.assertIn("31 progressive SDLC skills in .agents/skills/", out)
        self.assertTrue((self.target / "GEMINI.md").exists())

    def test_scaffold_local_exclude_keeps_gitignore_clean(self):
        (self.target / ".git").mkdir()
        (self.target / ".gitignore").write_text("target/\n", encoding="utf-8")
        scaffold_project(
            target_path=self.target,
            project_name="clean-app",
            stack="spring-boot",
            local_exclude=True,
        )
        self.assertEqual((self.target / ".gitignore").read_text(encoding="utf-8"), "target/\n")
        exclude_text = (self.target / ".git" / "info" / "exclude").read_text(encoding="utf-8")
        self.assertIn(".agents/", exclude_text)
        self.assertIn("AGENTS.md", exclude_text)


if __name__ == "__main__":
    unittest.main()
