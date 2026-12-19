"""Unit tests for the AGYToolkit Agent Registry (Markdown Hybrid Specs)."""

import unittest
from agy_toolkit.agents import (
    load_agent,
    list_agents,
    validate_agent_spec,
    parse_frontmatter,
    REQUIRED_FIELDS,
)


class TestAgentRegistry(unittest.TestCase):
    def test_all_16_specialist_agents_exist(self):
        expected_16 = [
            "orchestrator",
            "planner-architect",
            "spring-boot-engineer",
            "node-ts-engineer",
            "python-automation-lead",
            "go-engineer",
            "tdd-specialist",
            "security-auditor",
            "code-reviewer",
            "anti-bloat-sentinel",
            "git-craftsman",
            "frontend-ui-engineer",
            "database-architect",
            "docs-librarian",
            "context-budget-guard",
            "dependency-curator",
        ]
        available_agents = list_agents()
        available_names = [a["name"] for a in available_agents]
        self.assertEqual(len(available_agents), 16)
        for name in expected_16:
            self.assertIn(name, available_names)

    def test_load_orchestrator_markdown(self):
        agent = load_agent("orchestrator")
        self.assertEqual(agent["name"], "orchestrator")
        self.assertEqual(agent["role"], "Master Project Conductor")
        self.assertFalse(agent["enableWriteTools"])
        self.assertTrue(agent["enableSubagentTools"])
        self.assertEqual(agent["recommendedWorkspace"], "inherit")
        self.assertIn("Handoff Contract", agent["systemPrompt"])
        self.assertIn("Definition of Done", agent["systemPrompt"])

    def test_load_spring_boot_engineer_markdown(self):
        agent = load_agent("spring-boot-engineer")
        self.assertEqual(agent["name"], "spring-boot-engineer")
        self.assertTrue(agent["enableWriteTools"])
        self.assertFalse(agent["enableSubagentTools"])
        self.assertEqual(agent["recommendedWorkspace"], "branch")
        self.assertIn("hexagonal architecture", agent["systemPrompt"])
        self.assertIn("Definition of Done", agent["systemPrompt"])

    def test_read_only_agents(self):
        for name in ["code-reviewer", "security-auditor", "context-budget-guard"]:
            agent = load_agent(name)
            self.assertFalse(agent["enableWriteTools"], f"{name} should be read-only")

    def test_sdlc_agents_contracts(self):
        frontend = load_agent("frontend-ui-engineer")
        self.assertIn("accessibility", frontend["systemPrompt"].lower())
        self.assertTrue(frontend["enableWriteTools"])

        db = load_agent("database-architect")
        self.assertIn("migration", db["systemPrompt"].lower())
        self.assertTrue(db["enableWriteTools"])

    def test_parse_frontmatter(self):
        content = """---
name: sample-agent
role: Sample Role
enableWriteTools: true
enableSubagentTools: false
---
# Sample Body
Body line 1
"""
        meta, body = parse_frontmatter(content)
        self.assertEqual(meta["name"], "sample-agent")
        self.assertEqual(meta["role"], "Sample Role")
        self.assertTrue(meta["enableWriteTools"])
        self.assertFalse(meta["enableSubagentTools"])
        self.assertIn("# Sample Body", body)

    def test_anti_bloat_validation(self):
        emoji_char = chr(0x1F680)
        invalid_spec = {
            "name": "bloated-agent",
            "role": "Bloated Engineer",
            "description": "An agent with emojis",
            "systemPrompt": f"Hello world {emoji_char}",
            "enableWriteTools": True,
            "enableSubagentTools": False,
            "enableMCPTools": False,
            "recommendedWorkspace": "inherit",
        }
        errors = validate_agent_spec(invalid_spec)
        self.assertTrue(any("emojis" in e.lower() for e in errors))

    def test_persona_skills_binding_and_validation(self):
        node_agent = load_agent("node-ts-engineer")
        self.assertIsInstance(node_agent.get("skills"), list)
        self.assertIn("tdd-node-ts", node_agent["skills"])
        self.assertIn("concurrency-auditor", node_agent["skills"])

        meta, _ = parse_frontmatter("---\nname: x\nskills: tdd-go, api-contract-checker\n---\nbody")
        self.assertEqual(meta["skills"], ["tdd-go", "api-contract-checker"])

        bad_spec = {
            "name": "bad-skill-agent",
            "role": "Test",
            "description": "Test",
            "systemPrompt": "Clean",
            "enableWriteTools": False,
            "enableSubagentTools": False,
            "enableMCPTools": False,
            "recommendedWorkspace": "inherit",
            "skills": ["nonexistent-skill-xyz"],
        }
        errors = validate_agent_spec(bad_spec, available_skills={"tdd-node-ts"})
        self.assertTrue(any("unknown bound skills" in e.lower() for e in errors))


if __name__ == "__main__":
    unittest.main()
