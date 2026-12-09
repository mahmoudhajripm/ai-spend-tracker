"""Checks the skill folder against the Agent Skills rules and runs the demo end to end."""
import os
import re
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.join(os.path.dirname(__file__), "..")
SKILL = os.path.join(REPO, "skills", "ai-spend-tracker")


def frontmatter(text):
    match = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    assert match, "SKILL.md must start with YAML frontmatter"
    fields = {}
    for line in match.group(1).splitlines():
        if re.match(r"^[a-z-]+:", line):
            key, _, value = line.partition(":")
            fields[key] = value.strip()
    return fields


class SkillPackageTests(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8") as handle:
            self.text = handle.read()
        self.fields = frontmatter(self.text)

    def test_name_rules(self):
        name = self.fields["name"]
        self.assertRegex(name, r"^[a-z0-9]+(-[a-z0-9]+)*$")
        self.assertLessEqual(len(name), 64)
        self.assertEqual(name, os.path.basename(SKILL))

    def test_description_and_length_limits(self):
        self.assertTrue(1 <= len(self.fields["description"]) <= 1024)
        self.assertLessEqual(len(self.fields.get("compatibility", "x")), 500)
        self.assertLess(len(self.text.splitlines()), 500)

    def test_demo_runs_in_every_language(self):
        data = os.path.join(SKILL, "data", "demo")
        for lang in ("en", "fr", "ar"):
            with tempfile.TemporaryDirectory() as d:
                out = os.path.join(d, "r.html")
                run = subprocess.run([
                    sys.executable, os.path.join(SKILL, "scripts", "track.py"),
                    "--events", os.path.join(data, "events.csv"), "--phases", os.path.join(data, "phases.csv"),
                    "--budgets", os.path.join(data, "budgets.json"),
                    "--subscriptions", os.path.join(data, "subscriptions.csv"),
                    "--pricing", os.path.join(data, "pricing_demo.json"),
                    "--plan-days", "14", "--as-of", "2026-12-09", "--demo", "--lang", lang, "--out", out,
                ], capture_output=True, text=True)
                self.assertEqual(run.returncode, 0, run.stderr)
                with open(out, encoding="utf-8") as handle:
                    page = handle.read()
                self.assertIn("<table", page)

    def test_shipped_price_table_is_empty_and_undated(self):
        import json
        with open(os.path.join(SKILL, "data", "pricing.json"), encoding="utf-8") as handle:
            table = json.load(handle)
        self.assertEqual(table["models"], {})
        self.assertIsNone(table["as_of"])


if __name__ == "__main__":
    unittest.main()
