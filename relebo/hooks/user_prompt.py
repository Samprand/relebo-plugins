import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _check
import _client
import _login
import _places
import _situation
import _unread

HOOK = "user_prompt"
EVENT = "UserPromptSubmit"
LOCAL_PLACE = "On this machine, %s is at %s."
# after a report of what the memory did: how the agent sends the detail of what looked wrong
# to Relebo's maintainers, with this plugin's own script and this session for the trace
SIGNALS_HEADER = "[Relebo memory · what the person's words carry, by label, in order]"
REPORT_HEADER = "[Relebo memory · what it did with the person's last message]"
KEEPING_HEADER = "[Relebo memory · keeping is yours]"
# how the agent keeps, drops or answers a label of the memory's block: the plugin's own
# script, with the session (2026-11-17: the agent keeps by its own call)
KEEP_HOW = (
    "To keep, drop or answer a label, run: python3 %s --session %s --label R1 --text "
    '"<the memory\'s own words>" (the person\'s yes: --confirmed; '
    'a no or nothing to keep: --drop; their choice: --said "…"; a place: --place NAME --what '
    '"…" --repo owner/name, repeated). With no label, what you decide to keep yourself: '
    '--text "…" --kind fact|preference|convention|guard|ban|observed, with --quote "<their '
    'words>" or, for observed, --source "<file or command>". What it prints is '
    "what happened."
)
# two sessions open in one folder share the folder's note of «the session here», and the
# tools of one answered for the other (2026-12-01: a label kept in this session was
# «not open», and a rule proposed here waited in the other one). The session names itself
SESSION_HOW = (
    "This session is %s: pass it as session in every remember, search_memories and "
    "report_memory_issue call."
)
FEEDBACK_HOW = (
    "To send detail to Relebo's maintainers, run: python3 %s --session %s "
    '"<what happened, why it looks wrong, the ids>"'
)
# a prompt the harness writes in the person's turn and the person never typed: a subagent's
# report handed back, a background task's notice, a message from another session. The
# memory reads the person's words alone (2026-11-14: a subagent's route map became fourteen
# «whose» questions in the person's Pendientes)
NOT_THE_PERSON = (
    "<agent-message",
    "[Subagent hand-back]",
    "[SYSTEM NOTIFICATION - NOT USER INPUT]",
    "<task-notification>",
    "<agent-notification>",
)


def said_by_the_person(text: str) -> bool:
    """Whether a prompt is the person's own words, and not what the harness relayed."""
    head = text.lstrip()[:400]
    return not any(marker in head for marker in NOT_THE_PERSON)


def talk(payload: dict) -> None:
    session_id = str(payload.get("session_id") or "")
    if not _client.identified():
        # a code is waiting: one poll per prompt, and one short line while it waits
        _client.context("UserPromptSubmit", _login.poll(session_id))
        return
    cwd = payload.get("cwd", "")
    _client.note_session(cwd, session_id)
    root = str(_situation.root_of(cwd))
    place = {
        "folder": _situation.folder_of(cwd),
        "remote": _situation.remote_of(cwd),
        "root": root,
        "in_project": _situation.in_project(cwd),
    }
    # what the engine could not read when it came is read now, before this message, so
    # the person's words are never lost to the memory (2026-10-16: "el 8 descártalo")
    _unread.flush(session_id, place)
    text = payload.get("prompt") or ""
    if not said_by_the_person(text):
        _client.log(HOOK + " a relayed message, not the person's words: not sent")
        return
    reply = _client.post_reply(
        "/memory/sessions/prompt", {"origin_id": session_id, "text": text, **place}
    )
    if _login.refused(reply):
        _client.context("UserPromptSubmit", _login.forget(reply, session_id))
        return
    if not reply.ok:
        # kept to be read before the next call, and the agent is told nothing was recalled
        _unread.keep(session_id, text)
        _client.unreached(EVENT, HOOK, "/memory/sessions/prompt " + str(reply.status))
        return
    answer = reply.body
    # a session the words placed, from a folder that is no project, says nothing of where
    # that project is on this machine
    if answer.get("standing_id") is not None and answer.get("standing_id") == answer.get("home_id"):
        _places.note(answer.get("standing_id"), root)
    # a project named from here: where it is on this machine, if a session ever stood there
    local = []
    for named in answer.get("named") or []:
        path = _places.path_of(named.get("foundation_id"))
        if path:
            local.append(LOCAL_PLACE % (named.get("name"), path))
    parts = [answer.get("context") or ""] + local + [_check.send(session_id, cwd, answer)]
    context = answer.get("context") or ""
    here = Path(__file__).resolve().parent
    # Claude Code has the tools (the plugin's MCP server); Codex has the scripts
    if _client.CLIENT_ID != "codex" and "[Relebo memory" in context:
        parts.append(SESSION_HOW % session_id)
    if _client.CLIENT_ID == "codex":
        # Codex has no remember tool: the script is its call, with a label or without one
        if SIGNALS_HEADER in context or KEEPING_HEADER in context:
            parts.append(KEEP_HOW % (str(here / "keep.py"), session_id))
        if REPORT_HEADER in context:
            parts.append(FEEDBACK_HOW % (str(here / "feedback.py"), session_id))
    _client.context("UserPromptSubmit", "\n".join(part for part in parts if part))


if __name__ == "__main__":
    payload = _client.read_payload()
    _client.run(HOOK, lambda: talk(payload), EVENT)
