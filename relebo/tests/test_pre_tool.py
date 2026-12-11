"""What the gate answers becomes Claude Code's permission decision (Part 8): a hold goes back
to the agent as a denial with the rule, the correction and a note to repeat; a prohibition is
denied; an exempt ban is put to the person with "ask", in their own terminal, and is not kept
as a held action the agent could repeat past (Part 4, decided 2026-11-06)."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

HOOKS = Path(__file__).resolve().parents[1] / "hooks"
sys.path.insert(0, str(HOOKS))

import _client  # noqa: E402
import _held  # noqa: E402
import pre_tool  # noqa: E402


class PreToolTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = (
            _held.HELD_FILE,
            _client.identified,
            _client.post_reply,
            pre_tool._situation.action_of,
        )
        _held.HELD_FILE = Path(self.tmp.name) / "held.json"
        _client.identified = lambda: True
        pre_tool._situation.action_of = lambda payload: {
            "tool": "Bash",
            "command": payload["tool_input"]["command"],
        }
        self.payload = {
            "session_id": "s1",
            "tool_name": "Bash",
            "tool_input": {"command": "pnpm run deploy"},
            "cwd": self.tmp.name,
        }

    def tearDown(self) -> None:
        (
            _held.HELD_FILE,
            _client.identified,
            _client.post_reply,
            pre_tool._situation.action_of,
        ) = self.saved
        self.tmp.cleanup()

    def judged(self, answer: dict) -> dict:
        self.sent = []

        def post_reply(path, body, timeout=0):
            self.sent.append(dict(body))
            return _client.Reply(200, answer)

        _client.post_reply = post_reply
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            pre_tool.judge(self.payload)
        return json.loads(out.getvalue())["hookSpecificOutput"]

    def test_an_exempt_ban_is_put_to_the_person_and_is_not_kept_as_held(self) -> None:
        reason = "- nadie despliega a producción (tienes exención: confirma antes de seguir)"
        output = self.judged({"decision": "ask", "reason": reason})
        self.assertEqual(output["permissionDecision"], "ask")
        self.assertEqual(output["permissionDecisionReason"], reason)
        action = {"tool": "Bash", "command": "pnpm run deploy"}
        self.assertFalse(_held.repeats("s1", action))

    def test_a_judged_allow_lets_the_action_through_and_a_silent_answer_decides_nothing(self) -> None:
        """2026-11-08: an allow the memory judged goes past Claude Code's own permission system
        with its ground; an answer with no decision injects context and decides nothing."""
        reason = "La memoria juzgó la acción contra 4 reglas de este lugar y ninguna la frena"
        output = self.judged({"decision": "allow", "reason": reason, "context": "rules"})
        self.assertEqual(output["permissionDecision"], "allow")
        self.assertEqual(output["permissionDecisionReason"], reason)
        self.assertEqual(output["additionalContext"], "rules")
        self.assertFalse(_held.repeats("s1", {"tool": "Bash", "command": "pnpm run deploy"}))
        output = self.judged({"decision": None, "context": "rules"})
        self.assertNotIn("permissionDecision", output)
        self.assertEqual(output["additionalContext"], "rules")

    def test_a_hold_survives_the_allowed_actions_in_between_and_its_repeat_consumes_it(self) -> None:
        """2026-11-10: the person's yes often comes after a look around. A held action stays
        remembered through the actions the gate lets pass meanwhile, so the same command sent
        again is still read as its repeat; once repeated, it is forgotten."""
        held = {"tool": "Bash", "command": "pnpm run deploy"}
        self.judged({"decision": "hold", "reason": "- regla"})
        self.assertTrue(_held.repeats("s1", held))
        self.payload["tool_input"]["command"] = "git status"
        self.judged({"decision": "allow", "reason": "juzgada", "context": ""})
        self.judged({"decision": None, "context": "rules"})
        self.assertTrue(_held.repeats("s1", held))
        self.payload["tool_input"]["command"] = "pnpm run deploy"
        output = self.judged({"decision": "allow", "reason": "Retenida y repetida", "context": ""})
        self.assertEqual(output["permissionDecision"], "allow")
        self.assertFalse(_held.repeats("s1", held))

    def test_a_command_after_a_held_one_carries_it_and_the_exact_repeat_does_not(self) -> None:
        """2026-12-11: the gate asks whether a command is the held one written another way,
        so every command after a hold carries it until the hold is answered; the exact repeat
        is told by its signature and needs no words."""
        self.judged({"decision": "hold", "reason": "- regla"})
        self.assertNotIn("held_command", self.sent[0])
        self.payload["tool_input"]["command"] = "git status"
        self.judged({"decision": "allow", "reason": "juzgada", "context": ""})
        self.assertEqual(self.sent[0]["held_command"], "pnpm run deploy")
        self.assertFalse(self.sent[0]["repeats_held"])
        self.payload["tool_input"]["command"] = "cd app && pnpm run deploy"
        self.judged({"decision": "hold", "reason": "- regla"})
        self.assertEqual(self.sent[0]["held_command"], "pnpm run deploy")
        self.assertEqual(_held.held_command("s1"), "cd app && pnpm run deploy")
        self.judged({"decision": "allow", "reason": "Retenida y repetida", "context": ""})
        self.assertTrue(self.sent[0]["repeats_held"])
        self.assertNotIn("held_command", self.sent[0])
        self.assertEqual(_held.held_command("s1"), "")

    def test_a_hold_is_a_denial_to_the_agent_kept_for_the_repeat_and_a_ban_denies(self) -> None:
        output = self.judged({"decision": "hold", "reason": "- regla"})
        self.assertEqual(output["permissionDecision"], "deny")
        self.assertTrue(_held.repeats("s1", {"tool": "Bash", "command": "pnpm run deploy"}))
        output = self.judged({"decision": "deny", "reason": "Prohibido"})
        self.assertEqual(output["permissionDecision"], "deny")
        self.assertTrue(output["permissionDecisionReason"].startswith(pre_tool.DENIED))


if __name__ == "__main__":
    unittest.main()
