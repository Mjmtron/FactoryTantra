"""V4.0 in-app Help Centre API. One shared, version-controlled content library (JSON files in app/help/content) is read by both the
desktop app and the Android app, so a guide is written once. Guides are filtered by the caller's role: non-owners see the guides
written for their own role (plus 'all'); the owner sees everything."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import current_user
from app.models import User

router = APIRouter(prefix="/help", tags=["help"])
ROOT = Path(__file__).resolve().parents[1] / "help" / "content"
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,60}$")


@lru_cache(maxsize=1)
def _load() -> dict:
    out = {"guides": {}, "tutorials": {}}
    for kind in ("guides", "tutorials"):
        for f in sorted((ROOT / kind).glob("*.json")):
            j = json.loads(f.read_text(encoding="utf-8"))
            out[kind][j["id"]] = j
    return out


def reload_content() -> None:      # used by tests
    _load.cache_clear()


def _allowed(user: User, g: dict) -> bool:
    roles = set(g.get("roles") or ["all"])
    return user.role.name == "owner" or "all" in roles or user.role.name in roles


def _summary(g: dict) -> dict:
    return {k: g.get(k) for k in ("id", "title", "description", "roles", "module", "version", "tags")}


def _text(g: dict) -> str:
    parts = [g["title"], g["description"], g["module"], " ".join(g.get("tags", [])), " ".join(g.get("errors", [])),
             " ".join(s["title"] + " " + s["body"] for s in g.get("steps", []))]
    return " ".join(parts).lower()


@router.get("/guides")
def guides(q: str = "", role: str = "", module: str = "", user: User = Depends(current_user)):
    """Searchable list. q matches feature names, roles, tags, common problems, error messages and step text."""
    items = [g for g in _load()["guides"].values() if _allowed(user, g)]
    if role:
        items = [g for g in items if role in g.get("roles", []) or "all" in g.get("roles", [])]
    if module:
        items = [g for g in items if g["module"] == module]
    words = [w for w in re.split(r"\s+", q.lower().strip()) if w]
    if words:
        scored = []
        for g in items:
            t, title = _text(g), g["title"].lower()
            if all(w in t for w in words):
                scored.append((-(sum(3 for w in words if w in title) + sum(2 for w in words if w in " ".join(g.get("tags", [])).lower()) + sum(2 for w in words if w in " ".join(g.get("errors", [])).lower())), g["title"], g))
        items = [x[2] for x in sorted(scored, key=lambda x: (x[0], x[1]))]
    else:
        order = {"owner": 0, "admin": 1, "employee": 2, "developer": 3, "all": 4}
        items.sort(key=lambda g: (order.get((g.get("roles") or ["all"])[0], 9), g["title"]))
    return [_summary(g) for g in items]


@router.get("/guides/{gid}")
def guide(gid: str, user: User = Depends(current_user)):
    g = _load()["guides"].get(gid) if ID_RE.match(gid) else None
    if not g or not _allowed(user, g):
        raise HTTPException(404, "Guide not found")
    return g


@router.get("/tutorials")
def tutorials(user: User = Depends(current_user)):
    return [{"id": t["id"], "title": t["title"], "roles": t.get("roles", ["all"])} for t in _load()["tutorials"].values()
            if user.role.name == "owner" or "all" in t.get("roles", ["all"]) or user.role.name in t.get("roles", [])]


@router.get("/tutorials/{tid}")
def tutorial(tid: str, user: User = Depends(current_user)):
    t = _load()["tutorials"].get(tid) if ID_RE.match(tid) else None
    if not t or not (user.role.name == "owner" or "all" in t.get("roles", ["all"]) or user.role.name in t.get("roles", [])):
        raise HTTPException(404, "Tutorial not found")
    return t
