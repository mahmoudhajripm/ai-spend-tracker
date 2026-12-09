import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from decimal import Decimal

SKILL = os.path.join(os.path.dirname(__file__), "..", "skills", "ai-spend-tracker")
sys.path.insert(0, os.path.join(SKILL, "scripts"))
import analyze  # noqa: E402
import build_report  # noqa: E402
import normalize  # noqa: E402
import set_prices  # noqa: E402

TRACK = os.path.join(SKILL, "scripts", "track.py")
EVENTS = os.path.join(SKILL, "data", "demo", "events.csv")
EMPTY = os.path.join(SKILL, "data", "pricing.json")


def run(*args):
    return subprocess.run([sys.executable, TRACK, *args], capture_output=True, text=True)


class StopAndAskTests(unittest.TestCase):
    def test_tokens_only_events_with_empty_prices_stop_with_a_clear_request(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "r.html")
            result = run("--events", EVENTS, "--pricing", EMPTY, "--out", out)
            self.assertEqual(result.returncode, 3)
            self.assertIn("PRICES NEEDED", result.stderr)
            self.assertIn("demo-large", result.stderr)
            self.assertFalse(os.path.exists(out))

    def test_allow_unpriced_still_produces_a_report_with_unpriced_labels(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "r.html")
            result = run("--events", EVENTS, "--pricing", EMPTY, "--allow-unpriced", "--out", out)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("unpriced", open(out, encoding="utf-8").read())

    def test_events_that_already_carry_cost_need_no_prices(self):
        with tempfile.TemporaryDirectory() as d:
            usage = os.path.join(d, "u.csv")
            with open(usage, "w") as f:
                f.write("timestamp,model,cost\n2026-11-02,m1,2.50\n")
            result = run("--events", usage, "--pricing", EMPTY, "--out", os.path.join(d, "r.html"))
            self.assertEqual(result.returncode, 0, result.stderr)


class SetPricesTests(unittest.TestCase):
    def test_writes_dated_table_with_source_and_merges(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "pricing.json")
            set_prices.update_table(path, {"a": {"input_per_mtok": "3", "output_per_mtok": "15"}}, "typed by the user", date(2026, 12, 9))
            table = set_prices.update_table(path, {"b": {"input_per_mtok": "1.5"}}, "https://example.com/p", date(2026, 12, 10))
            self.assertEqual(sorted(table["models"]), ["a", "b"])
            self.assertEqual((table["as_of"], table["source"]), ("2026-12-10", "https://example.com/p"))
            self.assertEqual(json.load(open(path))["models"]["a"]["output_per_mtok"], "15")

    def test_rejects_bad_prices(self):
        for bad in ({"a": {"input_per_mtok": "abc"}}, {"a": {"input_per_mtok": "-1"}},
                    {"a": {"surprise": "1"}}, {"a": {}}, {}, []):
            with self.assertRaises(ValueError):
                set_prices.validate_models(bad)

    def test_prices_set_this_way_drive_calculated_costs(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "pricing.json")
            set_prices.update_table(path, {"m1": {"input_per_mtok": "10", "output_per_mtok": "40"}}, "typed", date(2026, 12, 9))
            e = normalize.make_event("t", "2026-11-02T00:00:00Z", "p", "m1", request_id="r", input_tokens=1_000_000, output_tokens=1_000_000)
            e = normalize.price_event(e, normalize.load_pricing(path))
            self.assertEqual((e["cost_amount"], e["cost_confidence"]), (Decimal("50"), "calculated"))

    def test_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as d:
            script = os.path.join(SKILL, "scripts", "set_prices.py")
            bad = subprocess.run([sys.executable, script, "--path", os.path.join(d, "p.json"), "--source", "x", "--models", "{bad"], capture_output=True, text=True)
            self.assertEqual(bad.returncode, 2)
            good = subprocess.run([sys.executable, script, "--path", os.path.join(d, "p.json"), "--source", "typed by the user",
                                   "--models", '{"m": {"input_per_mtok": "1"}}'], capture_output=True, text=True)
            self.assertEqual(good.returncode, 0, good.stderr)


class PriceNotesTests(unittest.TestCase):
    def page(self, pricing, as_of, lang="en"):
        result = analyze.analyze([], [])
        return build_report.build(result, lang, pricing, [], as_of=as_of)

    def test_source_and_date_are_shown(self):
        page = self.page({"as_of": "2026-12-01", "source": "https://example.com/p", "models": {"m": {}}}, date(2026, 12, 9))
        self.assertIn("https://example.com/p", page)
        self.assertIn("2026-12-01", page)
        self.assertNotIn("days old", page)

    def test_old_prices_trigger_a_warning_in_every_language(self):
        for lang in ("en", "fr", "ar"):
            page = self.page({"as_of": "2026-06-01", "models": {"m": {}}}, date(2026, 12, 9), lang)
            self.assertIn("191", page)


if __name__ == "__main__":
    unittest.main()
