"""Bending detection for customer Excel sheets.

Two independent, pure functions (no database, easy to test):

  normalize_bending(cell)            -> {"raw", "status", "required", "blank"}
        status "required" | "not_required" | "ambiguous"
        Blank / empty / NULL means "not required". Anything that is NOT clearly yes or clearly no is "ambiguous" and is never
        guessed: the import preview flags the row and the user decides.

  detect_bending_column(headers, rows)  -> {"column", "candidates", "needs_choice", "rejected"}
        Finds the column that most likely says "is bending needed?" whatever the customer called it, and refuses columns that only
        happen to contain the word (Bend Radius, Bending Angle ...) because their VALUES are not yes/no.
"""
import re
from decimal import Decimal

# ---------------------------------------------------------------------------------------------------- values
YES_TOKENS = {"1", "yes", "y", "true", "t", "bend", "bending", "bent", "required", "req", "reqd", "needed", "applicable",
              "yeah", "yep", "ok", "✓", "✔", "☑", "√", "tick", "present"}
NO_TOKENS = {"0", "no", "n", "false", "f", "not required", "not required for bending", "not applicable", "n/a", "na", "nil",
             "none", "null", "-", "--", "—", "–", "✗", "✘", "☐", "nope", "not req", "not needed", "no bend", "no bending"}
BLANK_TOKENS = {"", "nan", "null", "none", "nil", "n/a", "na", "-", "--", "—", "–"}   # "null"/"none" typed as text == empty
_FILLER = {"bending", "bend", "bent", "required", "req", "reqd", "needed", "need", "needs", "applicable", "for", "operation",
           "process", "is", "to", "be", "done", "with", "a", "the", "of"}
_NEG = {"no", "not", "without", "non", "nil", "never", "dont", "don't"}
_AFFIRM = {"yes", "y", "true", "yeah", "yep", "ok"}


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\u00a0", " ").strip().lower())


def normalize_bending(cell) -> dict:
    """Interpret one Excel cell. Case-insensitive, ignores surrounding / repeated spaces."""
    raw = None if cell is None else (cell if isinstance(cell, str) else str(cell))
    out = {"raw": raw.strip() if isinstance(raw, str) else raw, "status": "ambiguous", "required": None, "blank": False}

    def done(required: bool | None, blank=False):
        out["required"], out["blank"] = required, blank
        out["status"] = "ambiguous" if required is None else ("required" if required else "not_required")
        return out

    if cell is None:
        return done(False, blank=True)
    if isinstance(cell, bool):
        return done(bool(cell))
    if isinstance(cell, (int, float, Decimal)):
        if cell != cell:                      # NaN
            return done(False, blank=True)
        return done(True) if cell == 1 else done(False) if cell == 0 else done(None)
    text = _clean(str(cell))
    if text in ("",) or text in ("nan", "null", "none"):
        return done(False, blank=True)
    if text in BLANK_TOKENS and text not in ("n/a", "na"):
        return done(False, blank=True)
    if re.fullmatch(r"[01](\.0+)?", text):    # "1", "1.0", "0", "0.0" typed as text
        return done(text.startswith("1"))
    if text in YES_TOKENS:
        return done(True)
    if text in NO_TOKENS:
        return done(False)
    words = re.findall(r"[a-z']+|[✓✔✗✘]", text)
    if words:
        neg = [w for w in words if w in _NEG]
        aff = [w for w in words if w in _AFFIRM]
        core = [w for w in words if w in _FILLER]
        if len(neg) + len(aff) + len(core) == len(words):       # every word is understood
            if neg and aff:
                return done(None)
            if neg:
                return done(False) if len(neg) % 2 == 1 else done(None)
            if aff or core:
                return done(True)
    return done(None)


# ---------------------------------------------------------------------------------------------------- columns
# Normalised (letters+digits only) header names, best first.
BENDING_SYNONYMS = ["bending", "bend", "bendingrequired", "requiredbending", "bendrequired", "bendingstatus", "bendingprocess",
                    "bendoperation", "bendingyn", "bendingapplicable", "bendingoperation", "bendyn", "bendingreq", "bendreq",
                    "bendstatus", "bendprocess", "bendingneeded", "bendneeded", "isbending", "bendingreqd", "bends",
                    "requirebending", "withbending", "bendingflag", "bendflag", "bendingyesno", "bendyesno", "bendingrequiredyn",
                    "bendrequiredyn", "bendingrequirement", "bendrequirement"]
_NOT_A_FLAG = ("radius", "angle", "length", "width", "sequence", "seq", "die", "tool", "count", "qty", "quantity", "deg", "dimension",
               "thickness", "line", "machine", "time", "cost", "rate", "mm", "tonnage", "press", "allowance", "deduction", "factor",
               "no_of", "noof", "number", "nos", "remark", "note", "comment", "drawing", "program", "radii")
MIN_EXACT = 0.3
MIN_RECOGNISED = 0.6        # share of filled cells that must read as yes/no for a column to be a bending flag


def _norm(x) -> str:
    return "".join(ch for ch in str(x or "").lower() if ch.isalnum())


def detect_bending_column(headers: list[str], rows: list[list] | list[tuple]) -> dict:
    """headers: header cells; rows: data rows (lists of cell values, same positions as headers; a (row_no, values) pair is also accepted)."""
    data = [(r[1] if isinstance(r, tuple) and len(r) == 2 and isinstance(r[1], (list, tuple)) else r) for r in rows]
    cands, rejected = [], []
    for i, h in enumerate(headers):
        n = _norm(h)
        if not n or "bend" not in n and "bnd" not in n:
            continue
        exact = BENDING_SYNONYMS.index(n) if n in BENDING_SYNONYMS else None
        if exact is None and any(w in n for w in _NOT_A_FLAG):
            rejected.append({"header": h, "reason": "looks like a bend measurement, not a yes/no column"})
            continue
        cells = [(row[i] if i < len(row) else None) for row in data]
        filled = [c for c in cells if not normalize_bending(c)["blank"]]
        recognised = [c for c in filled if normalize_bending(c)["status"] != "ambiguous"]
        share = (len(recognised) / len(filled)) if filled else None
        # an exactly-named column ("Bending", "Bend Required" ...) keeps its place when some cells are unclear: those rows get
        # flagged for the user. A loosely-named column must read as yes/no for most of its cells.
        if share is not None and share < (MIN_EXACT if exact is not None else MIN_RECOGNISED):
            rejected.append({"header": h, "reason": f"only {len(recognised)} of {len(filled)} filled cells read as Yes/No"})
            continue
        score = (100 - exact * 2) if exact is not None else 40
        if share is None:
            score -= 8                          # an entirely blank column is a weak candidate (still means "not required")
        samples = []
        for c in filled:
            if str(c) not in samples:
                samples.append(str(c))
            if len(samples) == 4:
                break
        cands.append({"header": h, "index": i, "score": score, "filled": len(filled), "recognised": len(recognised),
                      "sample": samples})
    cands.sort(key=lambda c: (-c["score"], c["index"]))
    needs_choice = len(cands) >= 2 and cands[0]["score"] - cands[1]["score"] < 12 and \
        any(c["filled"] for c in cands[:2])
    # two columns that both carry real data and are both plausible: the user must say which one is the bending flag
    return {"column": cands[0]["header"] if cands else None, "candidates": cands, "needs_choice": bool(needs_choice),
            "rejected": rejected}


def workflow_label(required: bool | None) -> str:
    return "Includes bending" if required else "Skips bending"
