"""Shot-chart zones (NBA). The page filters shots and adds up zones itself (shot-chart.js).

We group the NBA's shot zones into 10 areas that read well on a half court:
  ra (restricted area), paint, mid_l / mid_c / mid_r, c3_l / c3_r (corner 3s),
  ab3_l / ab3_c / ab3_r (above-the-break 3s). Backcourt heaves get no zone.
"Left" is the left side as you face the hoop (negative x in the NBA's coordinates).
"""

ZONES = ["ra", "paint", "mid_l", "mid_c", "mid_r", "c3_l", "c3_r", "ab3_l", "ab3_c", "ab3_r"]


def zone_key(basic: str, area: str) -> str | None:
    basic, area = (basic or "").lower(), (area or "").lower()
    side = "l" if area.startswith("left") else "r" if area.startswith("right") else "c"
    if basic.startswith("restricted"):
        return "ra"
    if basic.startswith("in the paint"):
        return "paint"
    if basic.startswith("mid"):
        return f"mid_{side}"
    if basic.startswith("left corner"):
        return "c3_l"
    if basic.startswith("right corner"):
        return "c3_r"
    if basic.startswith("above the break"):
        return f"ab3_{side}" if "back court" not in area else None
    return None

