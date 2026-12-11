import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _client
import _held
import _login
import _situation
import _unread

HOOK = "stop"
EVENT = _client.STOP_EVENT
# the answer of a turn held to ask what became of what it was given: the turn closes at
# the stop that follows, and what the person read is this one, not the line after it
ASKED_FILE = _client.MEMORY_DIR / "asked.json"
SAY_OF_GIVEN = (
    "Relebo's memory stopped an action of yours in this turn by these rules and you have "
    "said nothing of them: %s. Call remember once, with nothing else in it: used for the "
    "ones that were right to stop it, not_here for the ones that did not apply to what you "
    "were doing, wrong for one that is false or out of date. One you leave out is left as "
    "it was, and if your remember tool has no such fields, say nothing. If one is absurd "
    "or leaves out the case you met, propose it said better in a second call, corrects "
    "with its number and the new text, and put the label it answers to the person in a "
    "line. Then finish, without repeating your answer."
)


def end(payload: dict) -> None:
    if not _client.identified():
        return
    origin_id = str(payload.get("session_id") or "")
    cwd = payload.get("cwd", "")
    root = _situation.root_of(cwd)
    # a hold the turn did not answer does not outlive it
    _held.forget(origin_id)
    # a prompt of this turn the engine could not read when it came is read before the turn
    # closes, so what the person said this turn is what the turn is read with
    _unread.flush(
        origin_id,
        {
            "folder": _situation.folder_of(cwd),
            "remote": _situation.remote_of(cwd),
            "root": str(root),
            "in_project": _situation.in_project(cwd),
        },
    )
    # what this turn touched, as the memory recorded it; what changed in each, as git shows it
    first = _client.get_reply("/memory/sessions/" + origin_id + "/touched")
    if _login.refused(first):
        # the turn is over; the cause is logged, and the next prompt shows the new code
        _client.log(HOOK + " " + _login.forget(first, origin_id))
        return
    touched = first.body if first.ok else {}
    answer = payload.get("last_assistant_message") or ""
    asked = _client.read_json(ASKED_FILE)
    # a stop the hook already held is never held again: Claude Code would loop. Codex runs
    # this hook too and has no remember tool: there the instruction is the only lever
    if (
        touched.get("unsaid")
        and not payload.get("stop_hook_active")
        and _client.CLIENT_ID == "claude-code"
    ):
        asked[origin_id] = answer
        if len(asked) > 20:
            for old in list(asked)[: len(asked) - 20]:
                asked.pop(old, None)
        _client.write_json(ASKED_FILE, asked)
        _client.send_back(SAY_OF_GIVEN % ", ".join("#" + str(i) for i in touched["unsaid"]))
        return
    before = asked.pop(origin_id, None)
    if before is not None:
        _client.write_json(ASKED_FILE, asked)
    if before and payload.get("stop_hook_active"):
        answer = before + "\n\n" + answer
    changed = {}
    for path in touched.get("touched") or []:
        lines = _situation.changed_lines(root, path)
        if lines:
            changed[path] = lines
    reply = _client.post_reply(
        "/memory/sessions/end",
        {
            "origin_id": origin_id,
            "answer": answer,
            "changed": changed,
            "root": str(root),
            "folder": root.name,
            "remote": _situation.remote_of(cwd),
        },
        timeout=_client.END_TIMEOUT_S,
    )
    if _login.refused(reply):
        _client.log(HOOK + " " + _login.forget(reply, origin_id))
        return
    if not reply.ok:
        # the turn is over and the agent will not read a note: the person does
        _client.unreached(EVENT, HOOK, "/memory/sessions/end " + str(reply.status))
        return
    if reply.body.get("send_back"):
        _client.send_back(reply.body["send_back"])


if __name__ == "__main__":
    payload = _client.read_payload()
    _client.run(HOOK, lambda: end(payload), EVENT)
