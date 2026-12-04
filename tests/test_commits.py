import tempfile
import unittest
from pathlib import Path

from whacktool.commits import classify, commit_msg, describe


class CommitTests(unittest.TestCase):
    def test_docs_and_tests_get_distinct_categories(self):
        self.assertEqual(classify(["docs/setup.md"], "+new setup instructions")[0], "scribble")
        self.assertEqual(classify(["tests/test_api.py"], "+assert response.status == 200")[0], "checkpoint")

    def test_ambiguous_change_reports_alternatives(self):
        category, close = classify(["src/model.py", "tests/test_model.py"], "+train model\n+assert prediction")
        self.assertIn(category, close)
        self.assertGreater(len(close), 1)

    def test_commit_subject_format(self):
        with tempfile.TemporaryDirectory() as tmp:
            message = Path(tmp) / "message"
            message.write_text("brainwave: implement predictor\n", encoding="utf-8")
            self.assertEqual(commit_msg(str(message)), 0)
            message.write_text("add predictor\n", encoding="utf-8")
            self.assertEqual(commit_msg(str(message)), 1)

    def test_description_uses_path(self):
        self.assertEqual(describe(["src/login.py"], "unbreak"), "fix login")
        self.assertEqual(describe(["src/auth.py"], "newworld", "+def authenticate_user(request):"), "add authenticate user")
