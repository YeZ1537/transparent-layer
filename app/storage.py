"""Persist the colour groups between launches."""

from __future__ import annotations

import json

from .theme import ROOT_DIR

STATE_PATH = ROOT_DIR / "state.json"
STATE_VERSION = 1


def load_state() -> dict | None:
    """Return the saved state, or ``None`` when missing / unreadable."""
    try:
        with STATE_PATH.open("r", encoding="utf-8") as handle:
            state = json.load(handle)
    except (OSError, ValueError):
        return None
    if not isinstance(state, dict) or state.get("version") != STATE_VERSION:
        return None
    return state


def save_state(state: dict) -> None:
    """Write the state atomically; failures are ignored on purpose."""
    payload = dict(state)
    payload["version"] = STATE_VERSION
    temp = STATE_PATH.with_name(STATE_PATH.name + ".tmp")
    try:
        with temp.open("w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        temp.replace(STATE_PATH)
    except OSError:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass
