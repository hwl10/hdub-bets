"""The "process" behind a stat: volume (opportunity) and efficiency (conversion).

League-agnostic like hitrate.py: it works on plain lists of numbers and row dicts.
Which stats count as volume or efficiency for each prop is defined per league in
app/props/nba.py.

Why this exists: a hit rate is history, not probability. Looking at how much
opportunity a player gets (minutes, shots) and whether his
efficiency is running far from his normal level tells you more about what
drove those results.
"""
from statistics import mean

TREND_MIN_GAMES = 5     # no trend arrow until this many games this season
TREND_REL = 0.10        # L5 must differ from the season average by at least 10%...
                        # ...AND by the metric's own min_change (e.g. 2 minutes)


def avg_of(values: list) -> float | None:
    """Average of the non-missing values (missing = None)."""
    vals = [v for v in values if v is not None]
    return round(mean(vals), 2) if vals else None


def _window(values: list) -> dict:
    return {"avg": avg_of(values), "n": sum(v is not None for v in values)}


def trend(recent: float | None, baseline: float | None, min_change: float,
          rel: float = TREND_REL) -> str | None:
    """'up' / 'down' when recent differs from baseline by both rel% and min_change, else 'flat'."""
    if recent is None or baseline is None:
        return None
    diff = recent - baseline
    if abs(diff) >= min_change and abs(diff) >= rel * abs(baseline):
        return "up" if diff > 0 else "down"
    return "flat"


def volume_windows(values_newest_first: list, season_n: int, min_change: float) -> dict:
    """L5 / L10 / season averages for one volume stat, plus trend and last-10 sparkline.

    `values_newest_first` is this season's games; `season_n` is how
    many of the leading values belong to the current season.
    """
    v = values_newest_first
    season = v[:season_n]
    out = {"l5": _window(v[:5]), "l10": _window(v[:10]), "season": _window(season)}
    enough = out["season"]["n"] >= TREND_MIN_GAMES and out["l5"]["n"] >= TREND_MIN_GAMES
    out["trend"] = trend(out["l5"]["avg"], out["season"]["avg"], min_change) if enough else None
    out["spark"] = v[:10][::-1]          # oldest → newest
    return out


def build_volume(rows_newest_first: list[dict], season_n: int, metrics: dict[str, dict]) -> list[dict]:
    """One entry per volume metric. metrics: {key: {label, col, min_change, unit?, scale?}}."""
    out = []
    for key, m in metrics.items():
        scale = m.get("scale", 1)
        vals = [None if r.get(m["col"]) is None else r[m["col"]] * scale for r in rows_newest_first]
        out.append({"key": key, "label": m["label"], "unit": m.get("unit", ""),
                    **volume_windows(vals, season_n, m["min_change"])})
    return out


def efficiency_flag(recent_made: float, recent_att: float, base_made: float, base_att: float, *,
                    min_recent: float, min_base: float, gap: float, pct: bool = True) -> dict:
    """Compare a recent rate to the player's normal rate, both from totals.

    Rates are total made ÷ total attempts (not an average of per-game %), so a
    2-for-2 night doesn't count as much as a 10-for-20 one.

    status: 'hot' / 'cold' when the gap is at least `gap`, 'normal' otherwise,
            'small' when either sample is below its minimum (no judgement made).
    """
    scale = 100 if pct else 1
    recent = round(scale * recent_made / recent_att, 1) if recent_att else None
    normal = round(scale * base_made / base_att, 1) if base_att else None
    if recent_att < min_recent or base_att < min_base:
        status = "small"
    elif recent - normal >= gap:
        status = "hot"
    elif normal - recent >= gap:
        status = "cold"
    else:
        status = "normal"
    return {"status": status, "recent": recent, "normal": normal,
            "recent_att": recent_att, "base_att": base_att,
            "min_recent": min_recent, "min_base": min_base, "gap": gap}


def build_efficiency(recent_rows: list[dict], base_rows: list[dict], checks: dict[str, dict]) -> list[dict]:
    """checks: {key: {label, made, att, att_label, pct, gap, min_recent, min_base}}."""
    def total(rows, col):
        return sum(r.get(col) or 0 for r in rows)

    out = []
    for key, c in checks.items():
        flag = efficiency_flag(total(recent_rows, c["made"]), total(recent_rows, c["att"]),
                               total(base_rows, c["made"]), total(base_rows, c["att"]),
                               min_recent=c["min_recent"], min_base=c["min_base"],
                               gap=c["gap"], pct=c.get("pct", True))
        out.append({"key": key, "label": c["label"], "att_label": c["att_label"],
                    "pct": c.get("pct", True), **flag})
    return out
