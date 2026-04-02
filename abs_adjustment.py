"""
Computes ABS (Automated Ball-Strike / robot umpire) rule impact adjustment per player.

The 2026 MLB season uses ABS, which enforces a consistent strike zone.
Winners: elite-stuff pitchers, disciplined hitters.
Losers: framing-dependent pitchers, high-chase hitters.
"""


def compute_abs_adjustment(player_stats: dict, player_type: str) -> float:
    """
    Returns +/- adjustment to composite_score based on ABS impact.

    Pitcher formula:
      SwStr% * 0.5 - Shadow_K% * 0.8
      (high whiff rate = ABS winner; reliance on shadow zone = ABS loser)

    Batter formula:
      BB% * 0.4 - O-Swing% * 0.5
      (disciplined, patient hitters benefit; chasers lose edge-call advantage)
    """
    if player_type == "pitcher":
        shadow_pct = player_stats.get("Shadow%", player_stats.get("Shadow_K%", 0)) or 0
        swstr_pct = player_stats.get("SwStr%", 0) or 0
        return float(swstr_pct) * 0.5 - float(shadow_pct) * 0.8
    else:  # batter
        o_swing = player_stats.get("O-Swing%", 0) or 0
        bb_pct = player_stats.get("BB%", 0) or 0
        return float(bb_pct) * 0.4 - float(o_swing) * 0.5


def abs_flag(adj: float) -> str:
    """Return 'ABS+', 'ABS-', or '' based on adjustment magnitude."""
    if adj > 0.5:
        return "ABS+"
    elif adj < -0.5:
        return "ABS-"
    return ""
