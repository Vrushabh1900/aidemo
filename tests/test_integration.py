import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class HookIntegrationTests(unittest.TestCase):
    def test_installed_hooks_validate_real_commit(self):
        project = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(project / "whacktool", root / "whacktool", ignore=shutil.ignore_patterns("__pycache__"))

            def run(*args):
                return subprocess.run(args, cwd=root, text=True, capture_output=True)

            self.assertEqual(run("git", "init").returncode, 0)
            self.assertEqual(run("git", "config", "user.name", "Test User").returncode, 0)
            self.assertEqual(run("git", "config", "user.email", "test@example.com").returncode, 0)
            installed = run(sys.executable, "-m", "whacktool", "install-hooks")
            self.assertEqual(installed.returncode, 0, installed.stderr)
            (root / "guide.md").write_text("# Guide\n", encoding="utf-8")
            self.assertEqual(run("git", "add", "guide.md").returncode, 0)
            invalid = run("git", "commit", "-m", "add guide")
            self.assertNotEqual(invalid.returncode, 0)
            valid = run("git", "commit", "-m", "scribble: add guide")
            self.assertEqual(valid.returncode, 0, valid.stderr)
            self.assertIn("scribble: add guide", run("git", "log", "-1", "--format=%s").stdout)
            (root / "notes.md").write_text("# Notes\n", encoding="utf-8")
            self.assertEqual(run("git", "add", "notes.md").returncode, 0)
            suggested = run("git", "-c", "core.editor=true", "commit")
            self.assertEqual(suggested.returncode, 0, suggested.stderr)
            self.assertEqual(run("git", "log", "-1", "--format=%s").stdout.strip(), "scribble: update notes")
