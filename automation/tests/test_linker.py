"""Unit tests for agy_toolkit.linker global mounting engine."""

import tempfile
import unittest
from pathlib import Path

from agy_toolkit.linker import link_global, get_global_config_dir


class TestGlobalLinker(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.config_dir = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_get_global_config_dir(self):
        """Verify default global config path resolves under user home."""
        path = get_global_config_dir()
        self.assertTrue(str(path).endswith(".gemini\\config") or str(path).endswith(".gemini/config"))

    def test_link_global_dry_run(self):
        """Verify dry run calculates counts without writing to disk."""
        stats = link_global(mode="copy", dry_run=True, config_dir=self.config_dir)
        self.assertTrue(stats["dry_run"])
        self.assertEqual(stats["skills_linked"], 31)
        self.assertEqual(stats["agents_linked"], 16)
        # Verify nothing written
        self.assertFalse((self.config_dir / "skills").exists())

    def test_link_global_copy_mode(self):
        """Verify copy mode mounts all skills, agents, and stack rules."""
        stats = link_global(mode="copy", dry_run=False, config_dir=self.config_dir)
        self.assertEqual(stats["skills_linked"], 31)
        self.assertEqual(stats["agents_linked"], 16)
        self.assertEqual(stats["rules_linked"], 5)
        self.assertEqual(stats["hooks_linked"], 0)
        self.assertEqual(len(stats["errors"]), 0)

        skills = list((self.config_dir / "skills").glob("*/SKILL.md"))
        agents = list((self.config_dir / "agents").glob("*.md"))
        rules = list((self.config_dir / "rules" / "stacks").glob("*.md"))
        self.assertEqual(len(skills), 31)
        self.assertEqual(len(agents), 16)
        self.assertEqual(len(rules), 5)

    def test_link_global_with_hooks(self):
        """Verify optional global hooks mounting when include_hooks=True."""
        stats = link_global(mode="copy", dry_run=False, config_dir=self.config_dir, include_hooks=True)
        self.assertEqual(stats["hooks_linked"], 22)
        self.assertTrue((self.config_dir / "hooks.json").exists())
        self.assertTrue((self.config_dir / "hooks" / "hook_proxy.py").exists())
        self.assertTrue((self.config_dir / "hooks" / "hook_state.py").exists())
        self.assertTrue((self.config_dir / "hooks" / "hook_guards.py").exists())

    def test_link_global_symlink_mode(self):
        """Verify symlink mode succeeds or safely falls back to copy on Windows."""
        stats = link_global(mode="symlink", dry_run=False, config_dir=self.config_dir)
        self.assertEqual(stats["skills_linked"], 31)
        self.assertEqual(stats["agents_linked"], 16)
        self.assertEqual(len(stats["errors"]), 0)


if __name__ == "__main__":
    unittest.main()
