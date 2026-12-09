import html
import json
import os
import sys
import tempfile
import unittest
from datetime import date
from decimal import Decimal

ROOT = os.path.join(os.path.dirname(__file__), "..", "skills", "ai-spend-tracker")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "adapters"))

import analyze  # noqa: E402
import anthropic  # noqa: E402
import build_report  # noqa: E402
import claude_team_csv  # noqa: E402
import forecast  # noqa: E402
import generic_csv  # noqa: E402
import normalize  # noqa: E402

PRICING = {"as_of": "2026-12-01", "models": {
    "m1": {"input_per_mtok": "10", "output_per_mtok": "40", "cache_read_per_mtok": "1"}}}


def write(dirpath, name, text):
    path = os.path.join(dirpath, name)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


def ev(ts="2026-11-02T00:00:00Z", model="m1", rid="r", **kw):
    return normalize.make_event("t", ts, "p", model, request_id=rid, **kw)


class CostTests(unittest.TestCase):
    def test_calculated_cost_is_exact_decimal(self):
        e = normalize.price_event(ev(input_tokens=1_000_000, output_tokens=500_000), PRICING)
        self.assertEqual(e["cost_amount"], Decimal("30"))
        self.assertEqual(e["cost_confidence"], "calculated")
        self.assertIsInstance(e["cost_amount"], Decimal)

    def test_unpriced_model_is_not_zero(self):
        e = normalize.price_event(ev(model="unknown", input_tokens=1000), PRICING)
        self.assertIsNone(e["cost_amount"])
        self.assertEqual(e["cost_confidence"], "unverified")

    def test_missing_rate_for_a_token_type_leaves_cost_empty(self):
        e = normalize.price_event(ev(cache_creation_tokens=5000, input_tokens=10), PRICING)
        self.assertIsNone(e["cost_amount"])

    def test_empty_price_table_prices_nothing(self):
        e = normalize.price_event(ev(input_tokens=1000), {"as_of": None, "models": {}})
        self.assertIsNone(e["cost_amount"])

    def test_reported_cost_stays_actual_and_is_not_repriced(self):
        e = normalize.price_event(ev(input_tokens=1_000_000, cost_amount=Decimal("1.5")), PRICING)
        self.assertEqual(e["cost_amount"], Decimal("1.5"))
        self.assertEqual(e["cost_confidence"], "actual")


class UnitTests(unittest.TestCase):
    def test_cents_to_dollars(self):
        self.assertEqual(normalize.cents_to_dollars("123.45"), Decimal("1.2345"))
        self.assertEqual(normalize.cents_to_dollars("0"), Decimal("0"))
        self.assertIsNone(normalize.cents_to_dollars("abc"))

    def test_anthropic_cost_report_converts_cents(self):
        with tempfile.TemporaryDirectory() as d:
            path = write(d, "c.json", json.dumps({"data": [{"starting_at": "2026-11-02T00:00:00Z", "results": [
                {"amount": "123.78912", "currency": "USD", "description": "m - Input Tokens", "workspace_id": "w1"},
                {"amount": "5", "currency": "EUR", "description": "x"}]}]}))
            events, report = anthropic.read_file(path)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["cost_amount"], Decimal("1.2378912"))
        self.assertEqual(report["rows_skipped"], 1)


class DedupTests(unittest.TestCase):
    def test_same_request_twice_counts_once(self):
        a, b = ev(rid="x", input_tokens=1), ev(rid="x", input_tokens=1)
        kept, dropped = normalize.deduplicate([a, b])
        self.assertEqual((len(kept), dropped), (1, 1))

    def test_reimporting_same_file_adds_zero_events(self):
        with tempfile.TemporaryDirectory() as d:
            path = write(d, "u.csv", "timestamp,model,input_tokens\n2026-11-02,m1,100\n2026-11-03,m1,200\n")
            first, _ = generic_csv.read_file(path)
            again, _ = generic_csv.read_file(path)
        kept, dropped = normalize.deduplicate(first + again)
        self.assertEqual((len(kept), dropped), (2, 2))

    def test_no_request_id_distinguishes_different_rows(self):
        a = normalize.make_event("t", "2026-11-02T00:00:00Z", "p", "m1", input_tokens=1)
        b = normalize.make_event("t", "2026-11-02T00:00:00Z", "p", "m1", input_tokens=2)
        self.assertEqual(len(normalize.deduplicate([a, b])[0]), 2)


class ImportTests(unittest.TestCase):
    def test_generic_csv_skips_and_reports_bad_rows(self):
        with tempfile.TemporaryDirectory() as d:
            path = write(d, "u.csv", "timestamp,model,input_tokens,mystery\n2026-11-02,m1,5,x\nnot-a-date,m1,6,y\n")
            events, report = generic_csv.read_file(path)
        self.assertEqual((len(events), report["rows_skipped"]), (1, 1))
        self.assertEqual(report["unrecognized_columns"], ["mystery"])

    def test_claude_team_csv_needs_period_and_known_columns(self):
        with tempfile.TemporaryDirectory() as d:
            good = write(d, "g.csv", "Email,Model,Prompt Tokens,Completion Tokens,Net Spend\na@x.com,m1,10,5,1.25\n")
            events, _ = claude_team_csv.read_file(good, "2026-11-01", "2026-11-30")
            self.assertEqual(events[0]["cost_amount"], Decimal("1.25"))
            self.assertEqual(events[0]["aggregated_period"][1][:10], "2026-11-30")
            bad = write(d, "b.csv", "foo,bar\n1,2\n")
            with self.assertRaises(ValueError):
                claude_team_csv.read_file(bad, "2026-11-01", "2026-11-30")
            with self.assertRaises(ValueError):
                claude_team_csv.read_file(good, "", "")


def phases():
    return [
        {"project": "A", "phase": "p1", "start": date(2026, 11, 1), "end": date(2026, 11, 10)},
        {"project": "B", "phase": "q1", "start": date(2026, 11, 5), "end": date(2026, 11, 20)},
    ]


class AttributionTests(unittest.TestCase):
    def test_single_covering_phase_is_assigned(self):
        out = analyze.attribute([ev(ts="2026-11-02T00:00:00Z")], phases())[0]
        self.assertEqual((out["project"], out["phase"]), ("A", "p1"))

    def test_overlapping_phases_leave_event_unattributed(self):
        out = analyze.attribute([ev(ts="2026-11-07T00:00:00Z")], phases())[0]
        self.assertIsNone(out["project"])

    def test_outside_every_phase_is_unattributed(self):
        out = analyze.attribute([ev(ts="2026-12-30T00:00:00Z")], phases())[0]
        self.assertIsNone(out["project"])

    def test_export_project_is_kept_and_phase_added(self):
        out = analyze.attribute([ev(ts="2026-11-07T00:00:00Z", project="B")], phases())[0]
        self.assertEqual((out["project"], out["phase"]), ("B", "q1"))

    def test_aggregated_range_needs_to_fit_inside_one_phase(self):
        inside = ev(ts="2026-11-12T00:00:00Z", cost_amount=Decimal(1)); inside["aggregated_period"] = ["2026-11-12", "2026-11-18"]
        spanning = ev(ts="2026-11-01T00:00:00Z", cost_amount=Decimal(1), rid="s"); spanning["aggregated_period"] = ["2026-11-01", "2026-11-30"]
        a, b = analyze.attribute([inside, spanning], phases())
        self.assertEqual(a["project"], "B")
        self.assertIsNone(b["project"])

    def test_totals_and_unpriced_counts(self):
        events = [ev(rid="1", cost_amount=Decimal("2"), project="A"), ev(rid="2", model="zzz", input_tokens=5, project="A")]
        result = analyze.analyze(events, phases())
        self.assertEqual(result["by_project"]["A"]["cost"], Decimal("2"))
        self.assertEqual(result["by_project"]["A"]["unpriced_events"], 1)
        self.assertEqual(result["unpriced_models"], {"zzz": 1})


class ForecastTests(unittest.TestCase):
    def test_budget_over_and_projection(self):
        events = [ev(rid=str(i), ts="2026-11-%02dT00:00:00Z" % (i + 1), cost_amount=Decimal(10), project="A") for i in range(5)]
        events += [ev(rid="b", ts="2026-11-01T00:00:00Z", cost_amount=Decimal(10), project="B")]
        result = analyze.analyze(events, [])
        rows = {r["project"]: r for r in forecast.budget_warnings(result, {"A": Decimal(40), "B": Decimal(100), "C": Decimal(5)}, date(2026, 11, 5))}
        self.assertEqual(rows["A"]["status"], "over")
        self.assertEqual(rows["B"]["status"], "ok")
        self.assertEqual(rows["B"]["projected_day"], 50)  # $10 in 5 days -> $2/day -> 45 days left + 5 elapsed
        self.assertEqual(rows["C"]["status"], "no_data")

    def test_estimate_refuses_with_too_little_history(self):
        result = analyze.analyze([ev(cost_amount=Decimal(5), project="A")], phases())
        self.assertEqual(forecast.estimate_planned_work(result, phases(), 10)["status"], "too_little_history")

    def test_estimate_range_is_ordered(self):
        ph, events = [], []
        for i, daily in enumerate((2, 5, 9)):
            start = date(2026, 1, 1 + i * 10)
            ph.append({"project": "P", "phase": "f%d" % i, "start": start, "end": date(2026, 1, 5 + i * 10)})
            events.append(ev(rid="x%d" % i, ts="2026-01-%02dT00:00:00Z" % (1 + i * 10), cost_amount=Decimal(daily * 5), project="P"))
        est = forecast.estimate_planned_work(analyze.analyze(events, ph), ph, 10)
        self.assertEqual(est["status"], "ok")
        self.assertEqual((est["low"], est["likely"], est["high"]), (Decimal(20), Decimal(50), Decimal(90)))


class LanguageTests(unittest.TestCase):
    def test_all_languages_have_identical_keys(self):
        keys = {l: set(build_report.load_texts(l)) for l in ("en", "fr", "ar")}
        self.assertEqual(keys["en"], keys["fr"])
        self.assertEqual(keys["en"], keys["ar"])

    def test_no_translation_is_empty(self):
        for lang in ("fr", "ar"):
            for key, value in build_report.load_texts(lang).items():
                self.assertTrue(value.strip(), (lang, key))

    def test_money_format_and_digits(self):
        self.assertEqual(build_report.money(Decimal("1234.5"), "en"), "$1,234.50")
        self.assertEqual(build_report.money(Decimal("1234.5"), "fr"), "1 234,50 $")
        self.assertEqual(build_report.money(Decimal("0.005"), "en"), "$0.01")

    def test_report_rtl_demo_label_and_always_present_section(self):
        result = analyze.analyze([ev(cost_amount=Decimal(1), project="A")], [])
        full = {"as_of": "2026-12-01", "models": {"m1": {}}}
        for lang in ("en", "fr", "ar"):
            page = build_report.build(result, lang, full, [], demo=True)
            tx = build_report.load_texts(lang)
            self.assertIn(html.escape(tx["demo_banner"]), page)
            self.assertIn(html.escape(tx["not_measured"]), page)
        self.assertIn('dir="rtl"', build_report.build(result, "ar", full, []))
        self.assertIn('dir="ltr"', build_report.build(result, "en", full, []))

    def test_unpriced_shows_label_never_zero(self):
        result = analyze.analyze([ev(model="zzz", input_tokens=5, project="A")], [])
        page = build_report.build(result, "en", PRICING, [])
        self.assertIn("unpriced", page)
        self.assertNotIn("$0.00", page.split("By model")[1])


if __name__ == "__main__":
    unittest.main()
