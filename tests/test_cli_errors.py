"""CLI behaviour on bad input and under isolated Python (python -I)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..", "skills", "ai-spend-tracker")
SCRIPTS = os.path.join(ROOT, "scripts")


def run(script, *args):
    return subprocess.run([sys.executable, "-I", os.path.join(SCRIPTS, script), *args],
                          capture_output=True, text=True)


class CliErrors(unittest.TestCase):
    def test_missing_file_is_a_short_message_not_a_traceback(self):
        r = run("track.py", "--events", "/nonexistent.csv", "--allow-unpriced", "--out", os.devnull)
        self.assertEqual(r.returncode, 2)
        self.assertIn("cannot continue", r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_malformed_json_is_a_short_message(self):
        with tempfile.TemporaryDirectory() as d:
            bad = os.path.join(d, "bad.json")
            with open(bad, "w") as f:
                f.write("{bad")
            r = run("track.py", "--anthropic-cost-json", bad, "--out", os.path.join(d, "o.html"))
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("Traceback", r.stderr)

    def test_bad_date_is_a_short_message(self):
        r = run("track.py", "--as-of", "notadate", "--out", os.devnull)
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("Traceback", r.stderr)

    def test_set_prices_runs_under_isolated_python(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "p.json")
            with open(path, "w") as f:
                json.dump({"as_of": None, "models": {}}, f)
            r = run("set_prices.py", "--path", path, "--source", "typed by the user",
                    "--models", '{"m": {"input_per_mtok": "3", "output_per_mtok": "15"}}')
            self.assertEqual(r.returncode, 0, r.stderr)
            with open(path) as f:
                self.assertIn("m", json.load(f)["models"])


if __name__ == "__main__":
    unittest.main()
