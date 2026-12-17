"""Adaptive XP engine - PURE functions (no database). Change the formula here; weights live in app_settings.

XP = effective_good_pieces x process_complexity x multiplier
multiplier = m_min + (m_max - m_min) x score          (bounded, so XP cannot inflate)
score = sum(weight_i x factor_i), every factor normalised to 0..1:
  quality      good / (good + rejected)
  complexity   complexity / 5
  productivity standard_minutes / actual_minutes, capped at 1   (None -> neutral)
  consistency  supplied by the caller from history             (None -> neutral)
  team         the employee's verified share of the shared task (None -> neutral, e.g. solo work)
Reworked pieces earn only `rework_factor` of normal XP, so repeated rework cannot be farmed."""
import copy

DEFAULT_CONFIG = {
    "weights": {"quality": 40, "complexity": 25, "productivity": 15, "consistency": 10, "team": 10},
    "multiplier_min": 0.5,
    "multiplier_max": 1.5,
    "neutral_factor": 0.7,        # used when a factor cannot be measured: never a penalty for missing data
    "rework_factor": 0.25,
    "require_verification": False,  # True: new XP is PENDING until someone with production.verify confirms it
    "max_complexity": 5,
}
FACTORS = ("quality", "complexity", "productivity", "consistency", "team")


def validate_config(cfg: dict) -> dict:
    """Return a complete, validated config (missing keys fall back to defaults). Raises ValueError."""
    out = copy.deepcopy(DEFAULT_CONFIG)
    for k, v in (cfg or {}).items():
        if k not in out:
            raise ValueError(f"Unknown setting: {k}")
        out[k] = {**out[k], **v} if k == "weights" else v
    w = out["weights"]
    if set(w) != set(FACTORS):
        raise ValueError(f"weights must contain exactly: {', '.join(FACTORS)}")
    if any((not isinstance(x, (int, float))) or x < 0 for x in w.values()):
        raise ValueError("weights must be non-negative numbers")
    if abs(sum(w.values()) - 100) > 0.01:
        raise ValueError(f"weights must add up to 100 (they add up to {sum(w.values()):g})")
    if not (0 < out["multiplier_min"] <= out["multiplier_max"] <= 3):
        raise ValueError("need 0 < multiplier_min <= multiplier_max <= 3")
    if not 0 <= out["neutral_factor"] <= 1 or not 0 <= out["rework_factor"] <= 1:
        raise ValueError("neutral_factor and rework_factor must be between 0 and 1")
    out["require_verification"] = bool(out["require_verification"])
    if not 1 <= int(out["max_complexity"]) <= 10:
        raise ValueError("max_complexity must be 1..10")
    return out


def clamp01(x: float) -> float:
    return max(0.0, min(1.0, x))


def compute_xp(good: int, rejected: int, rework: int, complexity: int, cfg: dict,
               productivity: float | None = None, consistency: float | None = None,
               team: float | None = None) -> dict:
    """Returns {xp, multiplier, score, factors, inputs}. Never negative; zero good pieces -> zero XP."""
    good, rejected, rework = max(good, 0), max(rejected, 0), max(rework, 0)
    cx = max(1, min(int(complexity or 1), int(cfg["max_complexity"])))
    nf = cfg["neutral_factor"]
    total = good + rejected
    factors = {
        "quality": (good / total) if total else 1.0,
        "complexity": cx / cfg["max_complexity"],
        "productivity": clamp01(productivity) if productivity is not None else nf,
        "consistency": clamp01(consistency) if consistency is not None else nf,
        "team": clamp01(team) if team is not None else nf,
    }
    w = cfg["weights"]
    score = sum(w[f] * factors[f] for f in FACTORS) / 100.0
    mult = cfg["multiplier_min"] + (cfg["multiplier_max"] - cfg["multiplier_min"]) * score
    rework_pieces = min(rework, good)
    effective_good = good - rework_pieces * (1 - cfg["rework_factor"])
    xp = int(round(effective_good * cx * mult)) if good > 0 else 0
    return {"xp": max(xp, 0), "multiplier": round(mult, 4), "score": round(score, 4),
            "factors": {k: round(v, 4) for k, v in factors.items()},
            "inputs": {"good": good, "rejected": rejected, "rework": rework, "complexity": cx}}
