"""Normalized event format, de-duplication and cost engine.

Rules (see the spec):
- costs are Decimal values in dollars, never floats
- a model missing from the price table is "unpriced", never $0
- every event carries a cost_confidence: actual, calculated, estimated, unverified
"""
import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

CONFIDENCE = ("actual", "calculated", "estimated", "unverified")
TOKEN_FIELDS = ("input_tokens", "output_tokens", "cache_read_tokens", "cache_creation_tokens")
ATTR_FIELDS = ("project", "phase", "department", "employee", "agent", "task")


def to_decimal(value):
    """Parse a money value into Decimal. Returns None for empty or invalid input."""
    if value is None:
        return None
    text = str(value).strip().replace("$", "").replace(",", "")
    if text == "":
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def cents_to_dollars(value):
    """Convert a cents amount (as returned by the Anthropic cost API) to dollars."""
    amount = to_decimal(value)
    return None if amount is None else amount / Decimal(100)


def to_int(value):
    if value is None or str(value).strip() == "":
        return None
    try:
        return int(Decimal(str(value).strip().replace(",", "")))
    except (InvalidOperation, ValueError):
        return None


_ISO_RE = re.compile(
    r"^(\d{4})-(\d{2})-(\d{2})"
    r"(?:[T ](\d{2}):(\d{2})(?::(\d{2})(?:[.,](\d+))?)?\s*(Z|[+-]\d{2}(?::?\d{2})?)?)?$",
    re.IGNORECASE)


def to_utc_iso(value):
    """Return an ISO 8601 UTC string, or None if the value cannot be parsed.

    Parsed by hand so the result is the same on every Python version: datetime.fromisoformat
    is much stricter before 3.11 (odd fraction lengths, offsets like +0000) and would
    silently drop rows there. A value with no offset is read as UTC.
    """
    if value is None or str(value).strip() == "":
        return None
    match = _ISO_RE.match(str(value).strip())
    if not match:
        return None
    year, month, day, hour, minute, second, fraction, offset = match.groups()
    try:
        parsed = datetime(int(year), int(month), int(day), int(hour or 0), int(minute or 0),
                          int(second or 0), int(((fraction or "") + "000000")[:6]))
        zone = timezone.utc
        if offset and offset.upper() != "Z":
            digits = offset[1:].replace(":", "")
            delta = timedelta(hours=int(digits[:2]), minutes=int(digits[2:4] or 0))
            zone = timezone(delta if offset[0] == "+" else -delta)
        parsed = parsed.replace(tzinfo=zone)
    except ValueError:
        return None
    return parsed.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def make_event(source, timestamp_utc, provider, model, request_id=None, **fields):
    """Build one normalized event. Missing values stay None; nothing is guessed."""
    event = {
        "source": source,
        "timestamp_utc": timestamp_utc,
        "provider": (provider or "").strip(),
        "model": (model or "").strip(),
        "request_id": request_id or None,
        "cost_amount": None,
        "currency": None,
        "cost_confidence": "unverified",
    }
    for name in TOKEN_FIELDS:
        event[name] = fields.get(name)
    for name in ATTR_FIELDS:
        event[name] = (fields.get(name) or None)
    cost = fields.get("cost_amount")
    if cost is not None:
        event["cost_amount"] = cost
        event["currency"] = fields.get("currency") or "USD"
        event["cost_confidence"] = fields.get("cost_confidence") or "actual"
    event["event_id"] = event_hash(event)
    return event


def event_hash(event):
    """Stable hash. Uses the request id when present, else the event's own content."""
    if event.get("request_id"):
        parts = [event["source"], event["request_id"], event["timestamp_utc"]]
    else:
        parts = [
            event["provider"], event["model"], event["timestamp_utc"],
            *[str(event.get(f)) for f in TOKEN_FIELDS],
            str(event.get("project")), str(event.get("cost_amount")),
        ]
    return hashlib.sha256("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:16]


def deduplicate(events):
    """Drop events whose event_id was already seen. Returns (kept, dropped_count)."""
    seen, kept = set(), []
    for event in events:
        if event["event_id"] in seen:
            continue
        seen.add(event["event_id"])
        kept.append(event)
    return kept, len(events) - len(kept)


def load_pricing(path):
    """Load the dated price table. Prices are USD per million tokens, kept as strings."""
    with open(path, encoding="utf-8") as handle:
        table = json.load(handle)
    table.setdefault("as_of", None)
    table.setdefault("models", {})
    return table


def price_event(event, pricing):
    """Fill cost for events that have tokens but no cost. Never turns a missing price into $0.

    Returns the same event with cost_confidence 'calculated' when priced,
    or leaves cost empty and marks it 'unverified' when the model is unpriced.
    """
    if event["cost_amount"] is not None:
        return event
    model = pricing["models"].get(event["model"])
    has_tokens = any(event.get(f) is not None for f in TOKEN_FIELDS)
    if model is None or not has_tokens:
        event["cost_confidence"] = "unverified"
        return event
    per_million = Decimal(1_000_000)
    total = Decimal(0)
    rates = (
        ("input_tokens", "input_per_mtok"),
        ("output_tokens", "output_per_mtok"),
        ("cache_read_tokens", "cache_read_per_mtok"),
        ("cache_creation_tokens", "cache_creation_per_mtok"),
    )
    for token_field, rate_field in rates:
        count = event.get(token_field)
        if not count:
            continue
        rate = to_decimal(model.get(rate_field))
        if rate is None:
            # a token type with no price makes the whole figure unreliable
            event["cost_confidence"] = "unverified"
            return event
        total += Decimal(count) * rate / per_million
    event["cost_amount"] = total
    event["currency"] = "USD"
    event["cost_confidence"] = "calculated"
    return event


def price_all(events, pricing):
    return [price_event(e, pricing) for e in events]
