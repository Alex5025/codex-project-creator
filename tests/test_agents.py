import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest


ROOT = Path(__file__).resolve().parents[1]
ENABLE = ROOT / "scripts" / "enable-agents.py"
CHECK = ROOT / "scripts" / "check-project-agents.py"


class TransferTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name).resolve()
        self.home = base / "codex-home"
        self.home.mkdir()
        self.target = base / "新專案 Demo"
        self.target.mkdir()
        self.config = self.target / ".codex/config.toml"
        self.roles = self.target / ".codex/global-agents"
        self.rules = self.target / "AGENTS.md"
        self.rules.write_text(
            "# 範例專案\n測試由 testing_reviewer 負責，文件管理可委派 notion_manager。\n",
            encoding="utf-8",
        )

    def cli(self, script, *args, fail=False):
        result = subprocess.run(
            [sys.executable, "-B", script, *args], cwd=ROOT,
            env={**os.environ, "CODEX_HOME": str(self.home)},
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, int(fail), result.stdout + result.stderr)
        return result.stdout + result.stderr

    def enable(self, *names, fail=False):
        return self.cli(ENABLE, self.target, *names, "--apply", fail=fail)

    def test_manifest(self):
        self.assertEqual(len(self.cli(ENABLE, "--list").splitlines()), 23)
        result = self.cli(CHECK, ROOT, "--files-only")
        self.assertIn("未驗證", result)
        self.assertFalse(any(self.home.iterdir()))

    def test_preview_and_idempotence(self):
        self.cli(ENABLE, self.target, "testing_reviewer")
        self.assertFalse(self.config.parent.exists())
        self.enable("testing_reviewer", "testing_reviewer")
        self.assertEqual([p.name for p in self.roles.iterdir()], ["testing-reviewer.toml"])
        self.cli(CHECK, self.target, "--files-only")
        before = {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in self.target.rglob("*") if p.is_file()}
        self.assertIn("無須改動", self.enable("testing_reviewer"))
        for path, expected in before.items():
            self.assertEqual((path.stat().st_mtime_ns, path.read_bytes()), expected)

    def test_keep_existing_settings(self):
        self.config.parent.mkdir()
        original = '# 請保留\n[features]\n'
        self.config.write_text(original, encoding="utf-8")
        self.enable("testing_reviewer")
        self.enable("notion_manager")
        text = self.config.read_text(encoding="utf-8")
        self.assertTrue(text.startswith(original))
        self.assertEqual(set(tomllib.loads(text)["agents"]), {"enabled", "testing_reviewer", "notion_manager"})
        self.cli(CHECK, self.target, "--files-only")

    def test_conflict_before_any_write(self):
        self.roles.mkdir(parents=True)
        existing = self.roles / "notion-manager.toml"
        existing.write_bytes(b"# custom")
        self.enable("testing_reviewer", "notion_manager", fail=True)
        self.assertEqual(existing.read_bytes(), b"# custom")
        self.assertFalse(self.config.exists())
        self.assertFalse((self.roles / "testing-reviewer.toml").exists())

    def test_disabled_and_invalid_config(self):
        self.config.parent.mkdir()
        for content in (b"[agents]\nenabled=false", b"[oops"):
            self.config.write_bytes(content)
            self.enable("testing_reviewer", fail=True)
            self.assertFalse(self.roles.exists())
            self.assertEqual(self.config.read_bytes(), content)

    def test_no_writes_through_symlink(self):
        self.config.parent.mkdir()
        self.roles.symlink_to(self.home, target_is_directory=True)
        self.enable("testing_reviewer", fail=True)
        self.assertFalse(any(self.home.iterdir()))
        self.assertFalse(self.config.exists())

    def test_invalid_assignment(self):
        for name in ("ios_environment", "initial_agent", "docker_reviewer", "../escape"):
            self.enable(name, fail=True)
        self.assertFalse(self.config.parent.exists())

    def test_tampered_role(self):
        self.enable("testing_reviewer")
        path = self.roles / "testing-reviewer.toml"
        path.write_bytes(path.read_bytes().replace(b"testing_reviewer", b"wrong_role"))
        self.cli(CHECK, self.target, "--files-only", fail=True)

    @unittest.skipUnless(shutil.which("codex"), "需要 Codex CLI")
    def test_isolated_load(self):
        # 僅信任本測試新建的空白資料夾，測試結束後自動移除整個隔離環境。
        self.enable("testing_reviewer")
        self.assertIn("停用", self.cli(CHECK, self.target, fail=True))
        key = json.dumps(str(self.target), ensure_ascii=False)
        (self.home / "config.toml").write_text(f'[projects.{key}]\ntrust_level = "trusted"\n', encoding="utf-8")
        self.assertIn("均已核對", self.cli(CHECK, self.target))
        self.assertFalse((self.home / "agents").exists())


if __name__ == "__main__":
    unittest.main()
