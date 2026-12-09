"""Creative tests: properties that must hold for ANY input, not just hand-picked examples.

All randomness is seeded, so a failure can be replayed. Standard library only.
"""
import ast
import csv
import glob
import html
import io
import os
import random
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

ROOT = os.path.join(os.path.dirname(__file__), "..")
SKILL = os.path.join(ROOT, "skills", "ai-spend-tracker")
sys.path.insert(0, os.path.join(SKILL, "scripts"))
sys.path.insert(0, os.path.join(SKILL, "adapters"))

import analyze  # noqa: E402
import build_report  # noqa: E402
import claude_team_csv  # noqa: E402
import generic_csv  # noqa: E402
import normalize  # noqa: E402
import track  # noqa: E402

PRICING = {"as_of": "2026-12-01", "source": "test", "models": {
    "m1": {"input_per_mtok": "3", "output_per_mtok": "15"}}}
PHASES = [
    {"project": "A", "phase": "one", "start": date(2026, 10, 1), "end": date(2026, 10, 31)},
    {"project": "A", "phase": "two", "start": date(2026, 11, 1), "end": date(2026, 11, 30)},
    {"project": "B", "phase": "one", "start": date(2026, 11, 15), "end": date(2026, 12, 15)},
]


def random_events(rng, count):
    """Events with a mix of actual cost, tokens-only and unpriced models."""
    events = []
    for i in range(count):
        day = date(2026, 10, 1) + timedelta(days=rng.randrange(0, 70))
        ts = "%sT%02d:00:00Z" % (day.isoformat(), rng.randrange(24))
        kind = rng.choice(["cost", "tokens", "unpriced"])
        fields = {"project": rng.choice([None, None, "A", "B"])}
        if kind == "cost":
            fields.update(cost_amount=Decimal(rng.randrange(1, 10000)) / 100, cost_confidence="actual")
        else:
            fields.update(input_tokens=rng.randrange(1, 10 ** 6), output_tokens=rng.randrange(1, 10 ** 5))
        model = "m1" if kind != "unpriced" else "ghost"
        events.append(normalize.make_event("t", ts, rng.choice(["p1", "p2"]), model,
                                           request_id="r%d" % i, **fields))
    return normalize.price_all(events, PRICING)


class Conservation(unittest.TestCase):
    """Money never appears or disappears while it is sliced into buckets."""

    def test_every_slicing_adds_up_to_the_total(self):
        for seed in range(25):
            rng = random.Random(seed)
            result = analyze.analyze(random_events(rng, rng.randrange(1, 120)), PHASES)
            total = result["total"]["cost"]
            self.assertEqual(total, sum(b["cost"] for b in result["by_provider"].values()), seed)
            self.assertEqual(total, sum(b["cost"] for b in result["by_model"].values()), seed)
            self.assertEqual(total, sum(b["cost"] for b in result["by_project"].values())
                             + result["unattributed"]["cost"], seed)
            self.assertEqual(result["total"]["events"], len(result["events"]), seed)

    def test_unpriced_is_never_counted_as_zero_cost_spend(self):
        rng = random.Random(7)
        result = analyze.analyze(random_events(rng, 200), PHASES)
        ghost = result["by_model"]["ghost"]
        self.assertEqual(ghost["cost"], 0)
        self.assertEqual(ghost["unpriced_events"], ghost["events"])
        self.assertIn("ghost", result["unpriced_models"])


class Metamorphic(unittest.TestCase):
    """Change the input in a way that must not change the answer, and check it does not."""

    def test_event_order_does_not_matter(self):
        rng = random.Random(1)
        events = random_events(rng, 150)
        base = analyze.analyze(events, PHASES)
        for seed in range(5):
            shuffled = events[:]
            random.Random(seed).shuffle(shuffled)
            again = analyze.analyze(shuffled, PHASES)
            self.assertEqual(base["total"]["cost"], again["total"]["cost"])
            self.assertEqual({k: v["cost"] for k, v in base["by_phase"].items()},
                             {k: v["cost"] for k, v in again["by_phase"].items()})

    def test_importing_the_same_file_twice_changes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "u.csv")
            with open(path, "w", newline="") as f:
                w = csv.writer(f)
                w.writerow(["timestamp", "provider", "model", "request_id", "cost", "project"])
                for i in range(20):
                    w.writerow(["2026-11-%02dT10:00:00Z" % (i + 1), "p", "m1", "req%d" % i, "1.10", "A"])
            once, _ = generic_csv.read_file(path)
            twice, _ = generic_csv.read_file(path)
            kept, dropped = normalize.deduplicate(once + twice)
            self.assertEqual(len(kept), 20)
            self.assertEqual(dropped, 20)

    def test_money_does_not_drift(self):
        """A thousand payments of 0.10 must total exactly 100.00 (floats would not)."""
        events = [normalize.make_event("t", "2026-11-01T00:00:00Z", "p", "m1", request_id="x%d" % i,
                                       cost_amount=Decimal("0.10")) for i in range(1000)]
        self.assertEqual(analyze.analyze(events, [])["total"]["cost"], Decimal("100.00"))

    def test_attribution_is_never_guessed_in_overlaps(self):
        """On 20 Nov two phases of different projects overlap: an event with no project stays unattributed."""
        e = normalize.make_event("t", "2026-11-20T10:00:00Z", "p", "m1", request_id="o", cost_amount=Decimal("5"))
        result = analyze.analyze([e], PHASES)
        self.assertEqual(result["unattributed"]["events"], 1)
        self.assertEqual(result["by_project"], {})


class DateParsing(unittest.TestCase):
    """Our parser must agree with Python's on well-formed input, on every Python version."""

    def test_differential_against_datetime_fromisoformat(self):
        rng = random.Random(3)
        for _ in range(500):
            moment = datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=rng.randrange(0, 86400 * 400))
            offset = rng.choice([0, 60, -300, 330])
            local = moment.astimezone(timezone(timedelta(minutes=offset)))
            text = local.isoformat(timespec=rng.choice(["seconds", "microseconds"]))
            self.assertEqual(normalize.to_utc_iso(text), moment.strftime("%Y-%m-%dT%H:%M:%SZ"), text)

    def test_forms_that_older_pythons_reject_are_still_read(self):
        for text, expected in [
            ("2026-12-01T09:00:00.5Z", "2026-12-01T09:00:00Z"),
            ("2026-12-01T09:00:00.123456789Z", "2026-12-01T09:00:00Z"),
            ("2026-12-01T09:00:00+0100", "2026-12-01T08:00:00Z"),
            ("2026-12-01 09:00:00+01:00", "2026-12-01T08:00:00Z"),
            ("2026-12-01", "2026-12-01T00:00:00Z"),
        ]:
            self.assertEqual(normalize.to_utc_iso(text), expected, text)

    def test_impossible_dates_are_refused_not_guessed(self):
        for text in ["2026-13-01", "2026-02-30", "2026-12-01T25:00:00Z", "yesterday", "12/01/2026", ""]:
            self.assertIsNone(normalize.to_utc_iso(text), text)


class Fuzz(unittest.TestCase):
    """Throw rubbish at the importers: they must report it, never crash."""

    ALPHABET = list('abc,;"\n\r\t 0123456789.-:TZé€ \u0000/\\{}[]') + ["timestamp", "model", "cost", ","]

    def test_generic_csv_survives_random_files(self):
        with tempfile.TemporaryDirectory() as d:
            for seed in range(60):
                rng = random.Random(seed)
                text = "".join(rng.choice(self.ALPHABET) for _ in range(rng.randrange(0, 400)))
                path = os.path.join(d, "f.csv")
                with open(path, "w", encoding="utf-8", newline="") as f:
                    f.write(text)
                try:
                    events, report = generic_csv.read_file(path)
                except (ValueError, csv.Error):
                    continue  # a catchable refusal is acceptable here; the command line turns it into a message
                self.assertEqual(report["rows_read"], len(events))

    def test_the_command_line_never_prints_a_traceback(self):
        with tempfile.TemporaryDirectory() as d:
            for seed in range(25):
                rng = random.Random(100 + seed)
                path = os.path.join(d, "f.csv")
                with open(path, "wb") as f:
                    f.write(bytes(rng.randrange(256) for _ in range(rng.randrange(0, 300))))
                err = io.StringIO()
                old_out, old_err = sys.stdout, sys.stderr
                sys.stdout, sys.stderr = io.StringIO(), err
                try:
                    code = track.main(["--events", path, "--allow-unpriced", "--out", os.path.join(d, "o.html")])
                finally:
                    sys.stdout, sys.stderr = old_out, old_err
                self.assertIn(code, (0, 2, 3), seed)
                self.assertNotIn("Traceback", err.getvalue(), seed)


class UnreadableFiles(unittest.TestCase):
    """Files that are not really CSV (UTF-16 from Excel, NUL bytes) get a clear message on every Python."""

    def test_utf16_file_gets_a_clear_message_not_a_traceback(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "excel.csv")
            with open(path, "w", encoding="utf-16", newline="") as f:
                f.write("timestamp,provider,model,cost\n2026-11-01T10:00:00Z,p,m,1.5\n")
            err = io.StringIO()
            old_out, old_err = sys.stdout, sys.stderr
            sys.stdout, sys.stderr = io.StringIO(), err
            try:
                code = track.main(["--events", path, "--allow-unpriced", "--out", os.path.join(d, "o.html")])
            finally:
                sys.stdout, sys.stderr = old_out, old_err
            self.assertIn(code, (0, 2))
            self.assertNotIn("Traceback", err.getvalue())

    def test_nul_byte_in_the_middle_of_a_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "nul.csv")
            with open(path, "wb") as f:
                f.write(b"timestamp,provider,model,cost\n2026-11-01T10:00:00Z,p,m\x00,1.5\n")
            err = io.StringIO()
            old_out, old_err = sys.stdout, sys.stderr
            sys.stdout, sys.stderr = io.StringIO(), err
            try:
                code = track.main(["--events", path, "--allow-unpriced", "--out", os.path.join(d, "o.html")])
            finally:
                sys.stdout, sys.stderr = old_out, old_err
            self.assertIn(code, (0, 2))
            self.assertNotIn("Traceback", err.getvalue())


    def test_csv_error_from_an_older_python_is_handled(self):
        """Python 3.10 and older raise csv.Error on NUL bytes; simulate it so every version checks the handling."""
        original = generic_csv.read_file

        def old_python_behaviour(path):
            raise csv.Error("line contains NUL")
        generic_csv.read_file = old_python_behaviour
        err = io.StringIO()
        old_out, old_err = sys.stdout, sys.stderr
        sys.stdout, sys.stderr = io.StringIO(), err
        try:
            code = track.main(["--events", "x.csv", "--allow-unpriced", "--out", os.devnull])
        finally:
            sys.stdout, sys.stderr = old_out, old_err
            generic_csv.read_file = original
        self.assertEqual(code, 2)
        self.assertIn("CSV UTF-8", err.getvalue())
        self.assertNotIn("Traceback", err.getvalue())


class PrivacyCanary(unittest.TestCase):
    """The Claude Team export contains personal data. None of it may reach the report."""

    EMAILS = ["canary.alice@example.test", "canary.bob@example.test"]
    UUIDS = ["11111111-aaaa-bbbb-cccc-canarycanary1", "22222222-aaaa-bbbb-cccc-canarycanary2"]

    def make_csv(self, directory):
        path = os.path.join(directory, "spend.csv")
        with open(path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["User email", "Account UUID", "Product", "Model", "Prompt tokens",
                        "Completion tokens", "Net spend (USD)"])
            for email, uuid in zip(self.EMAILS, self.UUIDS):
                w.writerow([email, uuid, "Chat", "claude-x", 1000, 500, "12.34"])
        return path

    def test_no_email_or_account_id_in_any_language(self):
        with tempfile.TemporaryDirectory() as d:
            path = self.make_csv(d)
            events, report = claude_team_csv.read_file(path, "2026-11-01", "2026-11-30")
            self.assertEqual(len(events), 2)
            result = analyze.analyze(normalize.price_all(events, PRICING), [])
            for lang in ("en", "fr", "ar"):
                page = html.unescape(build_report.build(result, lang, PRICING, [report], None, None, None, False,
                                                        date(2026, 12, 9)))
                for secret in self.EMAILS + self.UUIDS:
                    self.assertNotIn(secret, page, "%s leaked in %s report" % (secret, lang))

    def test_account_uuid_is_not_stored_on_events(self):
        with tempfile.TemporaryDirectory() as d:
            events, _ = claude_team_csv.read_file(self.make_csv(d), "2026-11-01", "2026-11-30")
            for event in events:
                for value in event.values():
                    for uuid in self.UUIDS:
                        self.assertNotIn(uuid, str(value))


class PythonThirtyNineCompatibility(unittest.TestCase):
    """We only have newer Pythons here, so check the code against what 3.9 can read and run.

    The real 3.9 run happens in CI (.github/workflows/ci.yml); this catches the common
    slips earlier, on any machine.
    """

    FILES = (glob.glob(os.path.join(SKILL, "**", "*.py"), recursive=True)
             + glob.glob(os.path.join(ROOT, "tests", "*.py")))
    NEWER_NAMES = {"pairwise", "anext", "aiter", "tomllib", "ExceptionGroup", "TaskGroup", "StrEnum", "Self"}

    def test_files_were_found(self):
        self.assertGreater(len(self.FILES), 10)

    def test_every_file_parses_with_the_python_3_9_grammar(self):
        for path in self.FILES:
            with open(path, encoding="utf-8") as f:
                try:
                    ast.parse(f.read(), filename=path, feature_version=(3, 9))
                except SyntaxError as problem:
                    self.fail("%s is not valid Python 3.9: %s" % (path, problem))

    def test_no_features_that_arrived_after_3_9(self):
        for path in self.FILES:
            with open(path, encoding="utf-8") as f:
                tree = ast.parse(f.read())
            for node in ast.walk(tree):
                where = "%s:%s" % (os.path.relpath(path, ROOT), getattr(node, "lineno", "?"))
                if isinstance(node, ast.Call) and any(k.arg == "strict" for k in node.keywords) \
                        and getattr(node.func, "id", "") == "zip":
                    self.fail("zip(strict=) needs 3.10 at " + where)
                if isinstance(node, ast.Call) and any(k.arg == "slots" for k in node.keywords):
                    self.fail("dataclass(slots=) needs 3.10 at " + where)
                if isinstance(node, ast.Attribute) and node.attr in ("bit_count", "UTC"):
                    self.fail("%s needs 3.10 or later at %s" % (node.attr, where))
                if isinstance(node, (ast.Name, ast.Attribute)):
                    name = node.id if isinstance(node, ast.Name) else node.attr
                    if name in self.NEWER_NAMES:
                        self.fail("%s needs 3.10 or later at %s" % (name, where))
                if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
                    simple = (ast.Name, ast.Attribute, ast.Subscript)
                    none = lambda n: isinstance(n, ast.Constant) and n.value is None  # noqa: E731
                    if (isinstance(node.left, simple) or none(node.left)) and \
                            (isinstance(node.right, simple) or none(node.right)):
                        self.fail("X | Y type union needs 3.10 at " + where)


if __name__ == "__main__":
    unittest.main()
