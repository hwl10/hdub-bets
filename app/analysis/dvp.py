"""Defense vs position: how much of a stat each team allows to one position group.

Method (same for both leagues): for every game, add up the stat for all opposing
players at that position, then average those per-game totals for each defense.
Rank 1 = allows the MOST (softest matchup); the last rank = toughest.

The league-specific SQL that produces the per-team averages lives in each league's
API module; this file only ranks them.
"""


def rank_defense(per_team: dict[str, tuple[float, int]], team: str) -> dict | None:
    """per_team: {team: (avg_allowed_per_game, games)}. Returns the given team's rank info."""
    if team not in per_team:
        return None
    order = sorted(per_team, key=lambda t: (-per_team[t][0], t))
    avg, games = per_team[team]
    league_avg = sum(v[0] for v in per_team.values()) / len(per_team)
    return {
        "team": team,
        "rank": order.index(team) + 1,
        "of": len(order),
        "avg_allowed": round(avg, 1),
        "games": games,
        "league_avg": round(league_avg, 1),
        "diff_pct": round(100 * (avg - league_avg) / league_avg) if league_avg else None,
    }


def tier(rank: int, of: int) -> str:
    """'soft' (top third allows most), 'tough' (bottom third), else 'neutral'."""
    if rank <= of / 3:
        return "soft"
    if rank > 2 * of / 3:
        return "tough"
    return "neutral"
