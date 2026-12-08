"""Shared line helpers: one consistent shape for a player's line, whatever the source.

A "line info" dict looks like:
    {
      "line": 24.5,            # consensus line (most common across books)
      "over": -115, "under": -105,   # best available prices at that line (None if unknown)
      "open": 23.5,            # first line we saw (or the source's opening line)
      "books": [{"book", "line", "over", "under", "updated"}],
      "source": "The Odds API" | "ESPN (DraftKings)",
      "updated": "2026-12-01T05:10:00Z",
      "age_hours": 3.2, "stale": False,
      "implied_over": 52.4,    # what the prices imply, vig removed. A COMPARISON, not an edge.
    }
"""
from collections import Counter
from datetime import datetime, timezone

STALE_HOURS = 12      # lines older than this get a visible "stale" warning


def american_to_prob(price: float | None) -> float | None:
    """-110 → 0.524, +150 → 0.4. Includes the bookmaker's margin (vig)."""
    if price is None:
        return None
    price = float(price)
    if price == 0:
        return None
    return 100 / (price + 100) if price > 0 else -price / (-price + 100)


def implied_over(over: float | None, under: float | None) -> float | None:
    """Over probability implied by the two prices, with the vig removed (they sum to 100%).

    This is only a comparison point for the hit rates, never an "edge" calculation.
    """
    po, pu = american_to_prob(over), american_to_prob(under)
    if po is None or pu is None:
        return None
    return round(100 * po / (po + pu), 1)


def best_price(prices: list) -> float | None:
    """Best price for the bettor: the highest American number (+120 beats +110 beats -110)."""
    prices = [p for p in prices if p is not None]
    return max(prices) if prices else None


def parse_time(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        t = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def age_hours(ts: str | None, now: datetime | None = None) -> float | None:
    t = parse_time(ts)
    if not t:
        return None
    now = now or datetime.now(timezone.utc)
    return round((now - t).total_seconds() / 3600, 1)


def consensus(books: list[dict], source: str, now: datetime | None = None) -> dict | None:
    """Combine one player's lines from several books into a single line info dict.

    The consensus line is the most common line (ties → the lower line). Prices are
    the best over / under among books offering that exact line.
    """
    books = [b for b in books if b.get("line") is not None]
    if not books:
        return None
    counts = Counter(b["line"] for b in books)
    top = max(counts.values())
    line = min(v for v, c in counts.items() if c == top)
    at_line = [b for b in books if b["line"] == line]
    over, under = best_price([b.get("over") for b in at_line]), best_price([b.get("under") for b in at_line])
    updated = max((b["updated"] for b in books if b.get("updated")), default=None)
    age = age_hours(updated, now)
    return {
        "line": float(line), "over": over, "under": under,
        "open": None, "books": sorted(books, key=lambda b: b.get("book") or ""),
        "source": source, "updated": updated, "age_hours": age,
        "stale": age is not None and age > STALE_HOURS,
        "implied_over": implied_over(over, under),
    }
