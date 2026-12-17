"""Gamification. Pure functions: change the formulas HERE (see Feature Modification Guide).
XP is derived from already-validated production logs and never alters production records."""
import math


def xp_for_update(good_pieces: int, rejected_pieces: int, complexity: int, on_time: bool = True) -> int:
    """XP = good pieces x process complexity x quality multiplier (+10% if before deadline).
    Quality multiplier = good / (good + rejected). Rejects earn nothing, so mass-rejecting cannot farm XP,
    and quantity alone cannot either because bad quality shrinks the multiplier."""
    if good_pieces <= 0:
        return 0
    total = good_pieces + max(rejected_pieces, 0)
    quality = good_pieces / total
    xp = good_pieces * max(complexity, 1) * quality * (1.1 if on_time else 1.0)
    return max(int(round(xp)), 0)


def level_for_xp(xp: int) -> int:
    """Level n starts at 100*(n-1)^2 XP: L2=100, L3=400, L4=900 ..."""
    return int(math.sqrt(max(xp, 0) / 100)) + 1


def xp_to_next_level(xp: int) -> int:
    lvl = level_for_xp(xp)
    return 100 * lvl * lvl - xp
