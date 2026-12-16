"""What every hook of the Relebo plugin shares: who this device is to the engine, how it
posts, and where it keeps what is only this device's. Stdlib only: hooks run on the system
python3, which may be 3.9, so annotations stay postponed.

Identity is a Relebo token (rlb_…) the person approved once from the web, kept in
~/.relebo/token.json. A plugin option or RELEBO_TOKEN wins over the file. Nothing else: the
desktop app's machine key is gone."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import tempfile
import urllib.error
import urllib.request
import uuid
from pathlib import Path

RELEBO_DIR = Path.home() / ".relebo"
# the token the person approved for this device, and the engine it was approved at
TOKEN_FILE = RELEBO_DIR / "token.json"
# a code asked for and not yet decided: what to poll and what to show the person meanwhile
PENDING_FILE = RELEBO_DIR / "device.json"
# this device's id, one per plugin installed on it, made once and kept through logouts: a
# sign-in that sends it makes the engine retire the token the last sign-in from here left, so
# the device is listed once
DEVICE_FILE = RELEBO_DIR / "device_id.json"
# the shape the engine accepts (AuthServerC.DEVICE_ID_PATTERN); anything else is remade
DEVICE_ID_SHAPE = re.compile(r"^[A-Za-z0-9_-]{16,64}$")
MEMORY_DIR = RELEBO_DIR / "memory"
LOG_FILE = MEMORY_DIR / "hooks.log"
PLACES_FILE = MEMORY_DIR / "places.json"
# the session each folder is in, noted by the hooks for the plugin's MCP server, which has
# no session of its own (2026-11-17)
SESSIONS_DIR = MEMORY_DIR / "sessions"
# the hosted engine; a device that never installed anything of Relebo reaches this one
DEFAULT_ENGINE = "https://api.relebo.ai"
# which of Relebo's own clients these hooks run as: Codex sets RELEBO_CLIENT=codex
CLIENT_ID = os.environ.get("RELEBO_CLIENT") or "claude-code"
# how long a hook waits for the engine before the session goes on without it. A hook is
# Claude Code's wait: on 2026-11-08 five actions at once each waited forty seconds on a
# saturated engine and the session stood still for minutes. An unanswered hook is designed
# to be harmless (the action goes through with a note, the recall is skipped), so the wait
# is short where the person feels it and longer only where the answer carries work
TIMEOUT_S = 30.0
# the close reads the turn against the rules; its answer may send the agent back
END_TIMEOUT_S = 45.0
# the memory reads a place's files with its model before answering: longer than a recall
ABOUT_TIMEOUT_S = 45.0
# a hook that gates an action waits less: the person is waiting on the other side
GATE_TIMEOUT_S = 15.0
# asking for a code or polling it must never make a session start slow
LOGIN_TIMEOUT_S = 10.0

# Part 8, criterion 5: with the engine down every hook lets the session go on and the agent
# reads one line saying what the memory did not do, as the gate's own note does
# (pre_tool.UNREACHED_NOTE). The turn's end has no agent left to read it: the person does
UNREACHED_NOTES = {
    "SessionStart": (
        "Relebo's memory did not answer at the start of this session: nothing of this place "
        "was recalled. Keep to what the person and the project say, and if an action is one "
        "of weight (it publishes, deploys or deletes), say so to the person in a line."
    ),
    "UserPromptSubmit": (
        "Relebo's memory could not read this message in time: it is kept on this machine and "
        "read before the next one, and nothing was recalled for it. Keep to what you were "
        "given, and if an action is one of weight (it publishes, deploys or deletes), say so "
        "to the person in a line."
    ),
    "PostToolUse": (
        "Relebo's memory did not answer after this action: what it did was not recorded, and "
        "nothing was recalled for it."
    ),
    "Stop": "Relebo's memory did not answer at the end of this turn: what it taught was not read.",
}
STOP_EVENT = "Stop"


def read_json(path: Path) -> dict:
    try:
        found = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def write_json(path: Path, data: dict) -> None:
    """Only this user may read it, and a crash mid-write leaves the old file, not half of one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            out.write(json.dumps(data, indent=2, sort_keys=True))
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    except OSError:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def _session_file(cwd: str) -> Path:
    return SESSIONS_DIR / (hashlib.sha1(cwd.encode("utf-8")).hexdigest()[:16] + ".json")


def note_session(cwd: str, session_id: str) -> None:
    """The session this folder is in now: what the MCP server's calls belong to."""
    if cwd and session_id:
        try:
            write_json(_session_file(cwd), {"cwd": cwd, "session_id": session_id})
        except OSError:
            pass


def session_for(cwd: str) -> str:
    return str(read_json(_session_file(cwd)).get("session_id") or "") if cwd else ""


def remove(path: Path) -> None:
    try:
        path.unlink()
    except OSError:
        pass


def device_id() -> str:
    """This device's id, made the first time it is asked for. "" when it cannot be
    kept: the sign-in then goes without one, as plugins before it did."""
    kept = str(read_json(DEVICE_FILE).get("device_id") or "")
    if DEVICE_ID_SHAPE.match(kept):
        return kept
    try:
        write_json(DEVICE_FILE, {"device_id": str(uuid.uuid4())})
    except OSError:
        return ""
    # two hooks making it at once: whichever write landed is the one both send
    kept = str(read_json(DEVICE_FILE).get("device_id") or "")
    return kept if DEVICE_ID_SHAPE.match(kept) else ""


def token() -> str:
    return (
        os.environ.get("CLAUDE_PLUGIN_OPTION_TOKEN")
        or os.environ.get("RELEBO_TOKEN")
        or read_json(TOKEN_FILE).get("access_token", "")
    )


def token_source() -> str | None:
    """Where the token in use comes from: "option" (the plugin's setting), "env"
    (RELEBO_TOKEN), "file" (token.json), or None when there is none. A token set outside
    this device's files is not this device's to throw away."""
    if os.environ.get("CLAUDE_PLUGIN_OPTION_TOKEN"):
        return "option"
    if os.environ.get("RELEBO_TOKEN"):
        return "env"
    if read_json(TOKEN_FILE).get("access_token"):
        return "file"
    return None


def engine_url() -> str:
    return (
        os.environ.get("CLAUDE_PLUGIN_OPTION_ENGINE_URL")
        or os.environ.get("RELEBO_ENGINE_URL")
        or read_json(TOKEN_FILE).get("engine_url")
        or read_json(PENDING_FILE).get("engine_url")
        or DEFAULT_ENGINE
    ).rstrip("/")


def version() -> str:
    """The plugin's own version, from its manifest; "0" when the manifest is not there."""
    manifest = Path(__file__).resolve().parents[1] / ".claude-plugin" / "plugin.json"
    return str(read_json(manifest).get("version") or "0")


def user_agent() -> str:
    """Who is calling, as the engine's front sees it: the plugin, by name, version and the
    client it runs as. Python's own default ("Python-urllib/3.9") is refused by Cloudflare
    with a 403 before the engine sees the call (2026-10-15, twenty calls in a row)."""
    return "Relebo/" + version() + " (" + CLIENT_ID + ")"


def headers() -> dict:
    found = {"Content-Type": "application/json", "User-Agent": user_agent()}
    bearer = token()
    if bearer:
        found["Authorization"] = "Bearer " + bearer
    return found


def identified() -> bool:
    return bool(token())


class Reply:
    """What the engine answered: the status, the body when it was JSON, and the code a
    refusal carried. Status 0 means the engine was not reached at all."""

    def __init__(self, status: int, body) -> None:
        self.status = status
        self.body = body if isinstance(body, dict) else None

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300 and self.body is not None

    @property
    def detail(self) -> dict:
        """A refusal's detail: {"code", "message", ...} however FastAPI wrapped it."""
        if not self.body:
            return {}
        detail = self.body.get("detail")
        if isinstance(detail, dict):
            return detail
        if isinstance(detail, str):
            return {"code": "", "message": detail}
        return self.body

    @property
    def error_code(self) -> str:
        """An OAuth error ("authorization_pending") or a refused token's cause ("token_revoked")."""
        return str(self.body.get("error") or self.detail.get("code") or "") if self.body else ""


def _call(request: urllib.request.Request, timeout: float, path: str) -> Reply:
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return Reply(response.status, _parse(response.read()))
    except urllib.error.HTTPError as error:
        body = _parse(error.read())
        log("call " + path + " answered " + str(error.code) + ": " + json.dumps(body)[:300])
        return Reply(error.code, body)
    except (urllib.error.URLError, ValueError, OSError) as error:
        log("call " + path + " failed: " + str(error)[:300])
        return Reply(0, None)


def _parse(raw: bytes):
    try:
        return json.loads(raw.decode("utf-8")) if raw else {}
    except ValueError:
        return {}


def post_reply(path: str, body: dict, timeout: float = TIMEOUT_S) -> Reply:
    data = json.dumps(body, ensure_ascii=False, default=str).encode("utf-8")
    request = urllib.request.Request(
        engine_url() + path, data=data, headers=headers(), method="POST"
    )
    return _call(request, timeout, path)


def get_reply(path: str, timeout: float = TIMEOUT_S) -> Reply:
    request = urllib.request.Request(engine_url() + path, headers=headers(), method="GET")
    return _call(request, timeout, path)


def post(path: str, body: dict, timeout: float = TIMEOUT_S) -> dict | None:
    """POST to the engine; None on any failure. Hooks never raise."""
    reply = post_reply(path, body, timeout)
    return reply.body if reply.ok else None


def get(path: str, timeout: float = TIMEOUT_S) -> dict | None:
    reply = get_reply(path, timeout)
    return reply.body if reply.ok else None


def log(line: str) -> None:
    try:
        MEMORY_DIR.mkdir(parents=True, exist_ok=True)
        with LOG_FILE.open("a", encoding="utf-8") as handle:
            handle.write(line.rstrip() + "\n")
    except OSError:
        pass


def read_payload() -> dict:
    """What Claude Code handed the hook; a stdin that is not JSON, or not there, is empty."""
    try:
        found = json.load(sys.stdin)
    except (ValueError, OSError):
        return {}
    return found if isinstance(found, dict) else {}


# whether this hook already printed its one answer: Claude Code reads one JSON object, so a
# note after an answer would make both unreadable
_said = [False]


def _say(output: dict) -> None:
    print(json.dumps(output))
    _said[0] = True


def context(event: str, text: str) -> None:
    if text:
        _say({"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}})


def unreached(event: str, hook: str, why: str = "") -> None:
    """The engine did not answer (down, a timeout, a refusal that is no login's): one line in
    the log and one line for whoever reads this event, never an error. The hook still exits 0:
    the plugin never stops the agent for the engine's fall."""
    log(hook + " engine did not answer; the session goes on with a note" + (": " + why if why else ""))
    if _said[0]:
        return
    note = UNREACHED_NOTES.get(event, "")
    if event == STOP_EVENT:
        _say({"systemMessage": note})
    else:
        context(event, note)


def permission(decision: str, reason: str, text: str = "") -> None:
    """deny sends the action back to the agent with the reason; ask puts it to the person;
    allow lets it through on the reason, past the runtime's own permission system."""
    output = {
        "hookEventName": "PreToolUse",
        "permissionDecision": decision,
        "permissionDecisionReason": reason,
    }
    if text:
        output["additionalContext"] = text
    _say({"hookSpecificOutput": output})


def send_back(reason: str) -> None:
    """A Stop hook's way of keeping the turn open: the agent reads the reason and goes on."""
    _say({"decision": "block", "reason": reason})


def run(hook: str, body, event: str = "") -> None:
    """A hook must never crash a session: whatever goes wrong is one line in the log, the
    event's note when the hook names its event and has said nothing yet, and exit 0. The
    action gate is the exception and says so itself."""
    try:
        body()
    except SystemExit:
        raise
    except BaseException as error:  # noqa: BLE001 - the one place a hook swallows everything
        log(hook + " " + type(error).__name__ + ": " + str(error)[:300])
        if event:
            unreached(event, hook)
        sys.exit(0)
