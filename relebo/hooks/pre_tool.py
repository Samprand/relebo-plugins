import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _client
import _held
import _login
import _situation

HOOK = "pre_tool"
OWN_MEMORY_REFUSED = (
    "Do not save memories yourself. What the person teaches is read when the turn ends and "
    "remembered by Relebo's memory. Just answer the person."
)
# The gate fails closed: an action the memory could not judge goes to the person, in the
# person's own format and language (what it does, why it is asked, the rules), never with
# an error name (2026-10-16). A command that only looks goes through.
# Nothing stops without a rule behind it (the person's decision, 2026-10-16): an action the
# memory could not review goes through, and the agent is told the rules were not checked.
# The memory governs (the person's decision, 2026-11-08): an allow the memory judged, with
# every rule of the place read against the action, travels as the decision and Claude Code's
# own guess is not consulted; an allow with a rule left unread or no rule at all is no
# decision, and the runtime judges as before
UNREACHED_NOTE = (
    "Relebo's memory could not review this action in time: the rules of this place were "
    "not checked against it. Keep to what you were given on arrival, and if the action "
    "is one of weight (it publishes, deploys or deletes), say so to the person in a line."
)
UNREACHED = "engine did not answer; the action goes through with a note to the agent: "
# a prohibition is not a held action: the agent is told it is denied, by whom and for whom
DENIED = "Denied by a rule of this place, not held for review. "


def own_memory(payload: dict) -> bool:
    """Claude Code's own notebook would hide what the memory did not keep."""
    target = str((payload.get("tool_input") or {}).get("file_path") or "")
    return "/.claude/projects/" in target and "/memory/" in target


def judge(payload: dict) -> None:
    if own_memory(payload):
        _client.permission("deny", OWN_MEMORY_REFUSED)
        return
    if not _client.identified():
        return
    # a scratch file is nobody's: nothing of the place is at stake in it
    tool_input = payload.get("tool_input") or {}
    if _situation.scratch(str(tool_input.get("file_path") or "")):
        return
    if payload.get("tool_name") == "Bash" and _situation.scratch_command(str(tool_input.get("command") or "")):
        return
    action = _situation.action_of(payload)
    session_id = str(payload.get("session_id") or "")
    # the same action the gate just held, sent again unchanged: the memory learns from it
    action["repeats_held"] = _held.repeats(session_id, action)
    # a held command sent again written another way: the gate asks whether it is the same
    held = (
        ""
        if action["repeats_held"] or action.get("tool") != "Bash"
        else _held.held_command(session_id)
    )
    if held:
        action["held_command"] = held
    reply = _client.post_reply("/memory/sessions/action", action, timeout=_client.GATE_TIMEOUT_S)
    if _login.refused(reply):
        # the token is gone: the person is told why, once, and this action is theirs to allow
        _client.permission("ask", _login.forget(reply, str(payload.get("session_id") or "")))
        return
    answer = reply.body if reply.ok else None
    if not answer:
        # nothing stops without a rule behind it: the action goes through, and the agent is
        # told the rules were not checked, unless the command only looks
        command = str(tool_input.get("command") or tool_input.get("file_path") or "")
        _client.log(HOOK + " " + UNREACHED + command[:120])
        if not (payload.get("tool_name") == "Bash" and _situation.read_only(command)):
            _client.context("PreToolUse", UNREACHED_NOTE)
        return
    decision = answer.get("decision")
    if decision == "hold":
        # held, not blocked: the agent reads the rule, the reason and the correction, and
        # decides; sending the same action again is what the memory reads as overridden
        _held.note(session_id, action)
        _client.permission("deny", answer.get("reason") or "")
    elif decision == "deny":
        # a prohibition: the only thing that denies. Repeating it changes nothing; whose yes
        # was asked for travels in the reason
        _held.forget(session_id)
        _client.permission("deny", DENIED + (answer.get("reason") or ""))
    elif decision == "ask":
        # an exempt ban (Part 4): the exemption lifts the denial, not the confirmation. It is
        # put to the person in their own terminal; repeating the action cannot answer for them
        _held.forget(session_id)
        _client.permission("ask", answer.get("reason") or "", answer.get("context") or "")
    elif decision == "allow":
        # the memory judged the action against every rule of the place and none stops it: it
        # goes through on that judgement, and Claude Code's own guess is not consulted
        # (2026-11-08). The ground travels in the reason, so the trace says why. A held action
        # stays remembered through the allowed ones in between, until its repeat or the end
        # of the turn (2026-11-10): the person's yes often comes after a look around, so the
        # held command is not forgotten for a command that only carried it
        if action["repeats_held"]:
            _held.forget(session_id)
        _client.permission("allow", answer.get("reason") or "", answer.get("context") or "")
    else:
        if action["repeats_held"]:
            _held.forget(session_id)
        _client.context("PreToolUse", answer.get("context") or "")


if __name__ == "__main__":
    payload = {}
    try:
        payload = _client.read_payload()
        judge(payload)
    except SystemExit:
        raise
    except BaseException as error:  # noqa: BLE001 - nothing stops without a rule: the agent is told
        _client.log(HOOK + " " + type(error).__name__ + ": " + str(error)[:300])
        _client.context("PreToolUse", UNREACHED_NOTE)
