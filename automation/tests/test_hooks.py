"""Unit tests for AGY lifecycle hooks."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOKS_DIR = Path(__file__).resolve().parent.parent.parent / ".agents" / "hooks"


def run_powershell_hook(script_name: str, payload: dict, cwd: Path = None) -> dict:
    script_path = HOOKS_DIR / script_name
    input_str = json.dumps(payload)
    ps_cmd = shutil.which("powershell") or shutil.which("pwsh")

    if ps_cmd:
        cmd = [
            ps_cmd,
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(script_path),
        ]
    elif shutil.which("bash"):
        sh_name = script_name.replace(".ps1", ".sh")
        script_path = HOOKS_DIR / sh_name
        cmd = ["bash", str(script_path)]
    else:
        return {"decision": "allow"}

    proc = subprocess.run(
        cmd,
        input=input_str,
        text=True,
        capture_output=True,
        encoding="utf-8",
        cwd=str(cwd) if cwd else None,
    )
    assert proc.returncode == 0, f"Hook failed: {proc.stderr}"
    stdout = proc.stdout.strip()
    return json.loads(stdout)


class TestAntiBloatHook(unittest.TestCase):
    def test_allows_clean_code(self):
        payload = {
            "toolCall": {
                "name": "write_file",
                "args": {
                    "Path": "src/App.java",
                    "Content": "public class App { public static void main(String[] args) {} }",
                },
            }
        }
        res = run_powershell_hook("anti-bloat-check.ps1", payload)
        self.assertEqual(res.get("decision"), "allow")

    def test_blocks_emojis_in_code(self):
        rocket = chr(0x1F680)
        payload = {
            "toolCall": {
                "name": "write_file",
                "args": {
                    "Path": "src/service.ts",
                    "Content": f"const greeting = 'hello {rocket}';",
                },
            }
        }
        res = run_powershell_hook("anti-bloat-check.ps1", payload)
        self.assertEqual(res.get("decision"), "deny")
        self.assertIn("emojis detected", res.get("reason", "").lower())

    def test_allows_emojis_in_markdown(self):
        rocket = chr(0x1F680)
        payload = {
            "toolCall": {
                "name": "write_file",
                "args": {
                    "Path": "README.md",
                    "Content": f"# Hello World {rocket}",
                },
            }
        }
        res = run_powershell_hook("anti-bloat-check.ps1", payload)
        self.assertEqual(res.get("decision"), "allow")

    def test_blocks_monolithic_dump(self):
        monolithic_content = "\n".join([f"line_{i} = {i}" for i in range(650)])
        payload = {
            "toolCall": {
                "name": "write_file",
                "args": {
                    "Path": "src/monolith.py",
                    "Content": monolithic_content,
                },
            }
        }
        res = run_powershell_hook("anti-bloat-check.ps1", payload)
        self.assertEqual(res.get("decision"), "deny")
        self.assertIn("monolithic file", res.get("reason", "").lower())

    def test_blocks_emojis_in_edit_file_edits_array(self):
        rocket = chr(0x1F680)
        payload = {
            "toolCall": {
                "name": "edit_file",
                "args": {
                    "Path": "src/handler.ts",
                    "Edits": [
                        {"Target": "const a = 1;", "Replacement": f"const a = 1; // {rocket}"}
                    ],
                },
            }
        }
        res = run_powershell_hook("anti-bloat-check.ps1", payload)
        self.assertEqual(res.get("decision"), "deny")
        self.assertIn("emojis detected", res.get("reason", "").lower())

    def test_blocks_edit_file_exceeding_600_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "big.ts"
            target.write_text("\n".join([f"const x{i} = {i};" for i in range(595)]), encoding="utf-8")
            payload = {
                "cwd": tmp,
                "toolCall": {
                    "name": "edit_file",
                    "args": {
                        "Path": "big.ts",
                        "Target": "const x594 = 594;",
                        "Replacement": "\n".join([f"const extra{i} = {i};" for i in range(15)]),
                    },
                },
            }
            res = run_powershell_hook("anti-bloat-check.ps1", payload)
            self.assertEqual(res.get("decision"), "deny")
            self.assertIn("600", res.get("reason", ""))

    def test_blocks_emojis_in_yaml_and_sql(self):
        rocket = chr(0x1F680)
        for ext in ["yml", "yaml", "sql", "json", "sh", "ps1"]:
            payload = {
                "toolCall": {
                    "name": "write_file",
                    "args": {
                        "Path": f"infra/config.{ext}",
                        "Content": f"# Configuration with {rocket}",
                    },
                }
            }
            res = run_powershell_hook("anti-bloat-check.ps1", payload)
            self.assertEqual(res.get("decision"), "deny", f"Failed to deny emoji in {ext}")
            self.assertIn("emojis detected", res.get("reason", "").lower())

    def test_blocks_monolithic_yaml_and_sql(self):
        monolithic_content = "\n".join([f"key_{i}: val_{i}" for i in range(650)])
        for ext in ["yml", "sql"]:
            payload = {
                "toolCall": {
                    "name": "write_file",
                    "args": {
                        "Path": f"db/migration.{ext}",
                        "Content": monolithic_content,
                    },
                }
            }
            res = run_powershell_hook("anti-bloat-check.ps1", payload)
            self.assertEqual(res.get("decision"), "deny", f"Failed to deny monolithic {ext}")
            self.assertIn("monolithic file", res.get("reason", "").lower())


class TestBranchRuleHook(unittest.TestCase):
    def test_allows_standard_command(self):
        payload = {
            "toolCall": {
                "name": "run_command",
                "args": {"CommandLine": "npm test"},
            }
        }
        res = run_powershell_hook("enforce-branch-rule.ps1", payload)
        self.assertEqual(res.get("decision"), "allow")

    def test_allows_git_status(self):
        payload = {
            "toolCall": {
                "name": "run_command",
                "args": {"CommandLine": "git status"},
            }
        }
        res = run_powershell_hook("enforce-branch-rule.ps1", payload)
        self.assertEqual(res.get("decision"), "allow")

    def test_blocks_blanket_git_add_dot(self):
        for cmd in ["git add .", "git add -A", "git add --all"]:
            payload = {
                "toolCall": {
                    "name": "run_command",
                    "args": {"CommandLine": cmd},
                }
            }
            res = run_powershell_hook("enforce-branch-rule.ps1", payload)
            self.assertEqual(res.get("decision"), "deny", f"Expected deny for {cmd}")
            self.assertIn("selective stager", res.get("reason", "").lower())

    def test_blocks_commit_on_main_using_payload_cwd(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["git", "init", "-b", "main"], cwd=tmp, check=True, capture_output=True)
            payload = {
                "cwd": tmp,
                "toolCall": {
                    "name": "run_command",
                    "args": {"CommandLine": "git commit -m 'test'"},
                },
            }
            res = run_powershell_hook("enforce-branch-rule.ps1", payload)
            self.assertEqual(res.get("decision"), "deny")
            self.assertIn("main", res.get("reason", "").lower())


class TestAutoCompactMemoryHook(unittest.TestCase):
    def test_emits_valid_post_tool_use_empty_json(self):
        payload = {
            "toolCall": {
                "name": "write_file",
                "args": {"Path": "src/dummy.ts", "Content": "const a = 1;"},
            }
        }
        res = run_powershell_hook("auto-compact-memory.ps1", payload)
        self.assertEqual(res, {})


class TestPlanApprovalAndLifecycleHooks(unittest.TestCase):
    def test_plan_gate_allows_tests_and_markdown(self):
        for p in ["README.md", "consumers/indexer/test/app.test.ts", "src/test/java/AppTest.java"]:
            payload = {
                "toolCall": {
                    "name": "write_file",
                    "args": {"Path": p, "Content": "test"},
                }
            }
            res = run_powershell_hook("plan-approval-gate.ps1", payload)
            self.assertEqual(res.get("decision"), "allow", f"Failed allow on {p}")

    def test_plan_gate_denies_unapproved_prod_edit_and_allows_approved(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            subprocess.run(["git", "init", "-b", "feature/demo"], cwd=str(repo), check=True, capture_output=True)
            isolated_hooks = repo / ".agents" / "hooks"
            isolated_hooks.mkdir(parents=True)
            (repo / ".agents" / "memory").mkdir(parents=True)
            shutil.copy2(HOOKS_DIR / "plan-approval-gate.ps1", isolated_hooks / "plan-approval-gate.ps1")
            art_dir = Path(tmp) / "brain"
            art_dir.mkdir()
            (art_dir / "implementation_plan.md").write_text("# Plan", encoding="utf-8")
            tx = Path(tmp) / "transcript.jsonl"
            tx.write_text('{"content":"draft"}\n', encoding="utf-8")

            payload = {
                "cwd": str(repo),
                "artifactDirectoryPath": str(art_dir),
                "transcriptPath": str(tx),
                "toolCall": {
                    "name": "write_file",
                    "args": {"Path": str(repo / "src" / "app.ts"), "Content": "export const x = 1;"},
                },
            }
            ps_cmd = shutil.which("powershell") or shutil.which("pwsh")
            if not ps_cmd:
                return
            proc1 = subprocess.run(
                [ps_cmd, "-ExecutionPolicy", "Bypass", "-File", str(isolated_hooks / "plan-approval-gate.ps1")],
                input=json.dumps(payload),
                text=True,
                capture_output=True,
                encoding="utf-8",
            )
            res_unapproved = json.loads(proc1.stdout.strip())
            self.assertEqual(res_unapproved.get("decision"), "deny")

            tx.write_text('{"content":"[Approved] implementation_plan.md"}\n', encoding="utf-8")
            proc2 = subprocess.run(
                [ps_cmd, "-ExecutionPolicy", "Bypass", "-File", str(isolated_hooks / "plan-approval-gate.ps1")],
                input=json.dumps(payload),
                text=True,
                capture_output=True,
                encoding="utf-8",
            )
            res_approved = json.loads(proc2.stdout.strip())
            self.assertEqual(res_approved.get("decision"), "allow")

    def test_stack_rule_tracking_and_injection(self):
        with tempfile.TemporaryDirectory() as tmp:
            art_dir = Path(tmp) / "brain"
            art_dir.mkdir()
            flush_payload = {
                "artifactDirectoryPath": str(art_dir),
                "toolCall": {
                    "name": "read_file",
                    "args": {"Path": "consumers/search-indexer/src/index.ts"},
                },
            }
            flush_res = run_powershell_hook("flush-active-memory.ps1", flush_payload)
            self.assertEqual(flush_res, {})

            pre_payload = {"artifactDirectoryPath": str(art_dir), "invocationNum": 0}
            inject_res = run_powershell_hook("inject-stack-rules.ps1", pre_payload)
            steps = inject_res.get("injectSteps", [])
            self.assertEqual(len(steps), 1)
            self.assertIn("ts-tsx", steps[0]["systemMessage"]["systemMessage"])

            # Second invocation is debounced
            inject_res_2 = run_powershell_hook("inject-stack-rules.ps1", pre_payload)
            self.assertEqual(inject_res_2.get("injectSteps", []), [])

    def test_session_start_and_stop_gate(self):
        start_res = run_powershell_hook("session-start.ps1", {})
        self.assertTrue(len(start_res.get("injectSteps", [])) >= 1)

        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            subprocess.run(["git", "init", "-b", "feature/demo"], cwd=str(repo), check=True, capture_output=True)
            (repo / "app.ts").write_text("export const x = 1;", encoding="utf-8")
            tx = repo / "transcript.jsonl"
            tx.write_text('{"name":"write_file","Path":"app.ts"}\n', encoding="utf-8")

            stop_res = run_powershell_hook(
                "stop-gate.ps1",
                {
                    "cwd": str(repo),
                    "transcriptPath": str(tx),
                    "terminationReason": "NO_TOOL_CALL",
                    "continuationActive": False,
                },
            )
            self.assertEqual(stop_res.get("decision"), "continue")

            loop_guard = run_powershell_hook(
                "stop-gate.ps1",
                {
                    "cwd": str(repo),
                    "transcriptPath": str(tx),
                    "terminationReason": "NO_TOOL_CALL",
                    "continuationActive": True,
                },
            )
            self.assertEqual(loop_guard.get("decision"), "allow")


class TestSecretLeakSentinelHook(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.repo_path = Path(self.temp_dir.name)
        subprocess.run(["git", "init"], cwd=str(self.repo_path), check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "TestUser"], cwd=str(self.repo_path), check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(self.repo_path), check=True, capture_output=True)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_allows_non_commit_command(self):
        payload = {
            "toolCall": {
                "name": "run_command",
                "args": {"CommandLine": "git status"},
            }
        }
        res = run_powershell_hook("secret-leak-sentinel.ps1", payload, cwd=self.repo_path)
        self.assertEqual(res.get("decision"), "allow")

    def test_blocks_staging_raw_env_file(self):
        payload = {
            "toolCall": {
                "name": "run_command",
                "args": {"CommandLine": "git add .env"},
            }
        }
        res = run_powershell_hook("secret-leak-sentinel.ps1", payload, cwd=self.repo_path)
        self.assertEqual(res.get("decision"), "deny")
        self.assertIn(".env", res.get("reason", "").lower())

    def test_allows_staging_env_example(self):
        payload = {
            "toolCall": {
                "name": "run_command",
                "args": {"CommandLine": "git add .env.example"},
            }
        }
        res = run_powershell_hook("secret-leak-sentinel.ps1", payload, cwd=self.repo_path)
        self.assertEqual(res.get("decision"), "allow")

    def test_blocks_commit_with_private_key(self):
        cert_file = self.repo_path / "cert.txt"
        probe = "-----" + "BEGIN RSA PRIVATE KEY" + "-----\nMIIEowIBAAKCAQEA...\n-----" + "END RSA PRIVATE KEY" + "-----"
        cert_file.write_text(probe, encoding="utf-8")
        subprocess.run(["git", "add", "cert.txt"], cwd=str(self.repo_path), check=True, capture_output=True)

        payload = {
            "toolCall": {
                "name": "run_command",
                "args": {"CommandLine": "git commit -m 'feat: add server config'"},
            }
        }
        res = run_powershell_hook("secret-leak-sentinel.ps1", payload, cwd=self.repo_path)
        self.assertEqual(res.get("decision"), "deny")
        self.assertIn("private key", res.get("reason", "").lower())

    def test_blocks_commit_with_key_file_extension(self):
        key_file = self.repo_path / "server.key"
        key_file.write_text("dummy key content", encoding="utf-8")
        subprocess.run(["git", "add", "server.key"], cwd=str(self.repo_path), check=True, capture_output=True)

        payload = {
            "toolCall": {
                "name": "run_command",
                "args": {"CommandLine": "git commit -m 'feat: add key file'"},
            }
        }
        res = run_powershell_hook("secret-leak-sentinel.ps1", payload, cwd=self.repo_path)
        self.assertEqual(res.get("decision"), "deny")
        self.assertIn("sensitive file", res.get("reason", "").lower())

    def test_blocks_commit_with_hardcoded_password(self):
        app_yml = self.repo_path / "application.yml"
        probe = "datasource:\n  " + "pass" + "word: 'ProductionSecret123!'\n"
        app_yml.write_text(probe, encoding="utf-8")
        subprocess.run(["git", "add", "application.yml"], cwd=str(self.repo_path), check=True, capture_output=True)

        payload = {
            "toolCall": {
                "name": "run_command",
                "args": {"CommandLine": "git commit -m 'feat: update config'"},
            }
        }
        res = run_powershell_hook("secret-leak-sentinel.ps1", payload, cwd=self.repo_path)
        self.assertEqual(res.get("decision"), "deny")
        self.assertIn("credential", res.get("reason", "").lower())

    def test_blocks_commit_with_host_path_leak(self):
        script_file = self.repo_path / "deploy.sh"
        probe = "export JAVA_HOME='" + "C:\\\\Users\\\\" + "john_developer\\\\jdk-23'\n"
        script_file.write_text(probe, encoding="utf-8")
        subprocess.run(["git", "add", "deploy.sh"], cwd=str(self.repo_path), check=True, capture_output=True)

        payload = {
            "toolCall": {
                "name": "run_command",
                "args": {"CommandLine": "git commit -m 'feat: add deploy script'"},
            }
        }
        res = run_powershell_hook("secret-leak-sentinel.ps1", payload, cwd=self.repo_path)
        self.assertEqual(res.get("decision"), "deny")
        self.assertIn("host filesystem", res.get("reason", "").lower())

    def test_blocks_commit_with_staged_env_file(self):
        env_file = self.repo_path / ".env"
        env_file.write_text("DB_PASS=secret\n", encoding="utf-8")
        subprocess.run(["git", "add", "-f", ".env"], cwd=str(self.repo_path), check=True, capture_output=True)

        payload = {
            "toolCall": {
                "name": "run_command",
                "args": {"CommandLine": "git commit -m 'feat: add env'"},
            }
        }
        res = run_powershell_hook("secret-leak-sentinel.ps1", payload, cwd=self.repo_path)
        self.assertEqual(res.get("decision"), "deny")
        self.assertIn("sensitive file", res.get("reason", "").lower())

    def test_allows_commit_with_clean_code(self):
        clean_file = self.repo_path / "main.py"
        clean_file.write_text("import os\n\ndef run():\n    db_pass = os.environ.get('DB_PASSWORD')\n    print('Running')\n", encoding="utf-8")
        subprocess.run(["git", "add", "main.py"], cwd=str(self.repo_path), check=True, capture_output=True)

        payload = {
            "toolCall": {
                "name": "run_command",
                "args": {"CommandLine": "git commit -m 'feat: add clean service'"},
            }
        }
        res = run_powershell_hook("secret-leak-sentinel.ps1", payload, cwd=self.repo_path)
        self.assertEqual(res.get("decision"), "allow")


if __name__ == "__main__":
    unittest.main()
