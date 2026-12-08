"""Is a player part of the rotation right now? League-agnostic.

Used to hide bench / inactive players from the game page when they have no line.
We look at the team's most recent games: a player who keeps getting real minutes
is in the rotation. A regular whose season average is high also
counts, so a starter coming back from a short absence isn't hidden.
"""


def rotation_status(recent_usage: list[float | None], season_avg: float | None, *,
                    min_games: int, min_usage: float, regular_usage: float) -> dict:
    """recent_usage: the player's minutes in each of the team's last N games,
    None (or 0) when he didn't play.

    In the rotation when he played at least `min_games` of them averaging at least
    `min_usage`, or his season average is at least `regular_usage`.
    """
    played = [u for u in recent_usage if u]
    avg = sum(played) / len(played) if played else 0
    in_rot = (len(played) >= min_games and avg >= min_usage) or (season_avg or 0) >= regular_usage
    return {"in_rotation": in_rot, "recent_played": len(played), "recent_of": len(recent_usage)}
