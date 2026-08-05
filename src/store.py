"""Tiny JSON-file store for mesh state (members, join requests, contributions).

Kept intentionally simple: one file, atomic writes, no schema migrations. Swap
for Postgres/SQLite if this ever needed to scale.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from threading import Lock

from .state import ContributionCandidate, JoinRequest, Membership

_LOCK = Lock()
DEFAULT_STORE_PATH = Path(os.environ.get("MESH_STORE_PATH", "./data/mesh.json"))


def _resolve(path: Path | None) -> Path:
    """Resolve at call time so test patches to DEFAULT_STORE_PATH take effect."""
    return path if path is not None else DEFAULT_STORE_PATH


def _empty() -> dict:
    return {"members": {}, "join_requests": [], "contributions": []}


def _load(path: Path | None = None) -> dict:
    path = _resolve(path)
    if not path.exists():
        return _empty()
    return json.loads(path.read_text(encoding="utf-8"))


def _save(data: dict, path: Path | None = None) -> None:
    path = _resolve(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf-8") as tmp:
        json.dump(data, tmp, indent=2, default=str)
        tmp_path = Path(tmp.name)
    tmp_path.replace(path)


# ---- Members --------------------------------------------------------------

def list_members(path: Path | None = None) -> list[Membership]:
    with _LOCK:
        data = _load(path)
    return [Membership(**m) for m in data["members"].values()]


def get_member(handle: str, path: Path | None = None) -> Membership | None:
    with _LOCK:
        data = _load(path)
    raw = data["members"].get(handle)
    return Membership(**raw) if raw else None


def upsert_member(m: Membership, path: Path | None = None) -> None:
    with _LOCK:
        data = _load(path)
        data["members"][m.handle] = m.model_dump(mode="json")
        _save(data, path)


# ---- Join requests --------------------------------------------------------

def list_join_requests(path: Path | None = None) -> list[JoinRequest]:
    with _LOCK:
        data = _load(path)
    return [JoinRequest(**r) for r in data["join_requests"]]


def add_join_request(req: JoinRequest, path: Path | None = None) -> None:
    with _LOCK:
        data = _load(path)
        data["join_requests"].append(req.model_dump(mode="json"))
        _save(data, path)


def remove_join_request(handle: str, path: Path | None = None) -> JoinRequest | None:
    with _LOCK:
        data = _load(path)
        removed = None
        remaining = []
        for r in data["join_requests"]:
            if r["handle"] == handle and removed is None:
                removed = JoinRequest(**r)
            else:
                remaining.append(r)
        data["join_requests"] = remaining
        _save(data, path)
    return removed


# ---- Contributions --------------------------------------------------------

def list_contributions(
    status: str | None = None, path: Path | None = None
) -> list[ContributionCandidate]:
    with _LOCK:
        data = _load(path)
    out = [ContributionCandidate(**c) for c in data["contributions"]]
    if status:
        out = [c for c in out if c.status == status]
    return out


def add_contribution(c: ContributionCandidate, path: Path | None = None) -> int:
    """Append and return the contribution's index (used as a stable id)."""
    with _LOCK:
        data = _load(path)
        data["contributions"].append(c.model_dump(mode="json"))
        idx = len(data["contributions"]) - 1
        _save(data, path)
    return idx


def update_contribution_status(
    idx: int, status: str, note: str = "", path: Path | None = None
) -> ContributionCandidate | None:
    with _LOCK:
        data = _load(path)
        if idx < 0 or idx >= len(data["contributions"]):
            return None
        data["contributions"][idx]["status"] = status
        data["contributions"][idx]["manager_note"] = note
        _save(data, path)
        return ContributionCandidate(**data["contributions"][idx])
