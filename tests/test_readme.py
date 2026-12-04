import tempfile
import unittest
from pathlib import Path

from whacktool.readme import START, END, generated, update


class ReadmeTests(unittest.TestCase):
    def test_preserves_manual_content_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text("# My notes\n\nKeep this paragraph.\n", encoding="utf-8")
            (root / "problem-statement.md").write_text("# Payment Router\n\n## Problem Statement\n\nRoute payment transactions through a secure processing flow.\n", encoding="utf-8")
            (root / "app.py").write_text("print('hello')\n", encoding="utf-8")
            self.assertTrue(update(root))
            content = (root / "README.md").read_text(encoding="utf-8")
            self.assertIn("Keep this paragraph.", content)
            self.assertIn("Fintech project", content)
            self.assertIn("## Transaction workflow", content)
            self.assertIn(START, content)
            self.assertIn(END, content)
            self.assertFalse(update(root))

    def test_ai_project_has_relevant_sections(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "problem-statement.md").write_text("# Predictor\n\n## Problem Statement\n\nTrain a prediction model on a dataset for accurate forecasts.\n", encoding="utf-8")
            self.assertIn("## Evaluation", generated(root))
