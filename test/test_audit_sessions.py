import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "skills" / "token-audit" / "scripts" / "audit_sessions.py"


class TokenAuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="token-audit-test-")
        self.root = Path(self.tmp.name)
        self.gemini = self.root / ".gemini"
        self.brain = self.gemini / "antigravity" / "brain"
        self._build_fixtures()

    def tearDown(self):
        self.tmp.cleanup()

    def _write_session(self, sid, steps):
        log = self.brain / sid / ".system_generated" / "logs" / "transcript.jsonl"
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text("\n".join(json.dumps(s) for s in steps) + "\n", encoding="utf-8")

    def _build_fixtures(self):
        # Static config fixtures
        (self.gemini / "GEMINI.md").parent.mkdir(parents=True, exist_ok=True)
        (self.gemini / "GEMINI.md").write_text("# Rules\nBe concise.\n", encoding="utf-8")

        rule = self.gemini / "config" / "plugins" / "demo" / "rules" / "AGENTS.md"
        rule.parent.mkdir(parents=True, exist_ok=True)
        rule.write_text("# Demo rule\n", encoding="utf-8")

        sk = self.gemini / "config" / "skills" / "big-skill" / "SKILL.md"
        sk.parent.mkdir(parents=True, exist_ok=True)
        sk.write_text("---\nname: big-skill\ndescription: A sample skill description.\n---\n# Body\n", encoding="utf-8")

        mcp_cfg = self.gemini / "antigravity" / "mcp_config.json"
        mcp_cfg.parent.mkdir(parents=True, exist_ok=True)
        mcp_cfg.write_text(json.dumps({"mcpServers": {"heavy": {}, "github": {}}}), encoding="utf-8")

        heavy_dir = self.gemini / "antigravity" / "mcp" / "heavy"
        heavy_dir.mkdir(parents=True, exist_ok=True)
        for i in range(15):
            (heavy_dir / f"tool_{i}.json").write_text("{}", encoding="utf-8")

        # Session 1 (before split date): Plan Mode switch, solo meta turn, image >=150K, overwrite >80 lines
        self._write_session("sess-before-0001", [
            {"step_index": 0, "type": "USER_INPUT", "created_at": "2026-11-28T10:00:00Z", "content": "Fix bug"},
            {"step_index": 1, "type": "PLANNER_RESPONSE", "created_at": "2026-11-28T10:00:05Z", "model": "neon-xhigh", "input_tokens": 30000, "cache_read_tokens": 0, "output_tokens": 500, "tool_calls": [{"name": "read_file", "args": {"Path": "src/a.py"}}]},
            {"step_index": 2, "type": "GENERIC", "content": "x" * 2000},
            {"step_index": 3, "type": "PLANNER_RESPONSE", "created_at": "2026-11-28T10:00:20Z", "model": "hydrogen-xhigh", "input_tokens": 160000, "cache_read_tokens": 0, "output_tokens": 400, "tool_calls": [{"name": "read_file", "args": {"Path": "shot.png"}}]},
            {"step_index": 4, "type": "GENERIC", "content": "img"},
            {"step_index": 5, "type": "PLANNER_RESPONSE", "created_at": "2026-11-28T10:00:30Z", "model": "hydrogen-xhigh", "input_tokens": 2000, "cache_read_tokens": 160000, "output_tokens": 100, "tool_calls": [{"name": "update_focus", "args": {"focus": "Idle"}}]},
            {"step_index": 6, "type": "GENERIC", "content": "OK"},
            {"step_index": 7, "type": "PLANNER_RESPONSE", "created_at": "2026-11-28T10:00:40Z", "model": "hydrogen-xhigh", "input_tokens": 1000, "cache_read_tokens": 162000, "output_tokens": 1200, "tool_calls": [{"name": "write_file", "args": {"Path": "src/a.py", "Overwrite": True, "Content": "line\n" * 100}}]},
            {"step_index": 8, "type": "GENERIC", "content": "Written"},
        ])

        # Session 2 (after split date): lean session, low cost/turn
        self._write_session("sess-after-0002", [
            {"step_index": 0, "type": "USER_INPUT", "created_at": "2026-12-03T10:00:00Z", "content": "Quick check"},
            {"step_index": 1, "type": "PLANNER_RESPONSE", "created_at": "2026-12-03T10:00:05Z", "model": "neon-xhigh", "input_tokens": 20000, "cache_read_tokens": 0, "output_tokens": 200, "tool_calls": []},
        ])

    def _run(self, *extra_args):
        cmd = [
            sys.executable,
            str(SCRIPT),
            "--days", "0",
            "--brain-dir", str(self.brain),
            "--config-dir", str(self.gemini),
            *extra_args,
        ]
        return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=10)

    def test_json_audit_detects_all_signals_and_idle_mcp(self):
        res = self._run("--json")
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        s = data["summary"]
        self.assertEqual(s["sessions"], 2)
        self.assertEqual(s["turns"], 5)
        self.assertIn("model_switch_plan_mode", s["cache_drops"])
        self.assertEqual(s["waste"]["img_reads_ge150k"], 1)
        self.assertEqual(s["waste"]["solo_meta_turns"], 1)
        self.assertEqual(s["waste"]["wf_overwrite_gt80"], 1)

        heavy = next(m for m in data["static"]["mcp_servers"] if m["name"] == "heavy")
        self.assertEqual(heavy["tools"], 15)
        self.assertTrue(heavy["move_candidate"])

    def test_markdown_and_compare_date(self):
        res = self._run("--compare-date", "2026-12-01")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("# Antigravity Token Audit", res.stdout)
        self.assertIn("## Before vs After (2026-12-01)", res.stdout)
        self.assertIn("`heavy` (15 tools", res.stdout)

    def test_exclude_session(self):
        res = self._run("--json", "--exclude-session", "sess-after")
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual(data["summary"]["sessions"], 1)


if __name__ == "__main__":
    unittest.main()
