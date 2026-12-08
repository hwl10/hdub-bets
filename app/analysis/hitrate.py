"""Hit-rate math. League-agnostic: works on plain lists of numbers.

Rules:
- Over  = stat > line.  Under = stat < line.
- Push  = stat == line (only possible with whole-number lines). Pushes are shown
  but left out of the hit-rate %, like a sportsbook refunding the bet.
"""
from statistics import mean, median


def window(values: list[float], line: float) -> dict:
    overs = sum(v > line for v in values)
    pushes = sum(v == line for v in values)
    decided = len(values) - pushes
    return {
        "n": len(values),
        "overs": overs,
        "pushes": pushes,
        "pct": round(100 * overs / decided) if decided else None,
    }


def summarize(values_newest_first: list[float], line: float | None) -> dict:
    """Hit rates for L5 / L10 / L20 / all, plus average and median."""
    v = values_newest_first
    out = {
        "avg": round(mean(v), 1) if v else None,
        "median": median(v) if v else None,
        "avg_l10": round(mean(v[:10]), 1) if v else None,
    }
    if line is not None:
        out["windows"] = {
            "l5": window(v[:5], line),
            "l10": window(v[:10], line),
            "l20": window(v[:20], line),
            "season": window(v, line),
        }
    return out
