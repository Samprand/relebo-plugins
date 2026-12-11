"""The last action the gate held in each session, kept on this device so the next action can
be told apart from a repeat of it (Part 8, second change): the same action sent again
unchanged is the signal `overridden` of the memory's learning, and nobody else can see it.
A held shell command is kept in words too (2026-12-11): the next command that is not it to
the letter carries it, and the gate asks whether it is the same action written another way.
Stdlib only, as every hook module."""

from __future__ import annotations

import hashlib
import json

import _client

HELD_FILE = _client.MEMORY_DIR / "held.json"


def signature(action: dict) -> str:
    """What makes two actions the same: the tool, the file or the command, and the lines it
    would write. A character changed is another action."""
    facets = {
        "tool": action.get("tool") or "",
        "path": action.get("path") or "",
        "command": action.get("command") or "",
        "written": action.get("written") or [],
    }
    return hashlib.sha256(json.dumps(facets, sort_keys=True).encode("utf-8")).hexdigest()


def _entry(session_id: str) -> dict:
    """What this device keeps of the session's held action. Until 2026-12-11 it kept the
    signature alone, as a string, and a device updated mid-session still has one."""
    kept = _client.read_json(HELD_FILE).get(session_id)
    if isinstance(kept, str):
        return {"signature": kept}
    return kept if isinstance(kept, dict) else {}


def repeats(session_id: str, action: dict) -> bool:
    kept = _entry(session_id).get("signature")
    return bool(kept) and kept == signature(action)


def held_command(session_id: str) -> str:
    """The shell command the gate held last in this session; empty when what it held was no
    command, or the device kept only its signature."""
    command = _entry(session_id).get("command")
    return command if isinstance(command, str) else ""


def note(session_id: str, action: dict) -> None:
    """The action just held, in place of the one before: the last held, nothing more."""
    kept = _client.read_json(HELD_FILE)
    entry = {"signature": signature(action)}
    if action.get("tool") == "Bash" and action.get("command"):
        entry["command"] = action["command"]
    kept[session_id] = entry
    # a device keeps the last held action of its last few sessions, not a history
    if len(kept) > 20:
        for old in list(kept)[: len(kept) - 20]:
            kept.pop(old, None)
    _client.write_json(HELD_FILE, kept)


def forget(session_id: str) -> None:
    kept = _client.read_json(HELD_FILE)
    if session_id in kept:
        kept.pop(session_id)
        _client.write_json(HELD_FILE, kept)
