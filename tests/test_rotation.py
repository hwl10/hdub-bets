"""Rotation check: who counts as a rotation player vs bench / inactive."""
from app.analysis.rotation import rotation_status
from app.props.nba import NBA_ROTATION as R

KW = dict(min_games=R["min_games"], min_usage=R["min_minutes"], regular_usage=R["regular_minutes"])


def test_regular_rotation_player():
    s = rotation_status([24, 22, None, 25, 19], 21, **KW)
    assert s == {"in_rotation": True, "recent_played": 4, "recent_of": 5}


def test_deep_bench_and_garbage_time():
    assert not rotation_status([None, None, None, None, None], 4, **KW)["in_rotation"]   # inactive
    assert not rotation_status([3, None, 2, None, 4], 5, **KW)["in_rotation"]            # garbage time only
    assert not rotation_status([12, None, None, None, None], 9, **KW)["in_rotation"]     # one game


def test_starter_back_from_injury_still_counts():
    assert rotation_status([None, None, None, None, None], 32, **KW)["in_rotation"]
