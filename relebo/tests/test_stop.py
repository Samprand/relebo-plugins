"""The end of a turn is held once, and only once, to ask the agent what became of the
memories it was given in full (2026-12-01): never when it already said, when nothing was
given, when the stop is already one the hook held, or when the device is not connected. The
turn is closed once, at the stop that goes through, with the answer the person read. Runs on
the system python3:

    python3 -m unittest discover plugins/claude-code/relebo/tests
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

HOOKS = Path(__file__).resolve().parents[1] / "hooks"


class _Engine(BaseHTTPRequestHandler):
    """An engine that answers what the turn touched and was given, and takes its end."""

    unsaid: list = []
    ends: list = []

    def log_message(self, *args) -> None:  # quiet
        return

    def _answer(self, body: dict) -> None:
        raw = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:  # noqa: N802 - the server's name
        self._answer({"touched": [], "unsaid": type(self).unsaid})

    def do_POST(self) -> None:  # noqa: N802 - the server's name
        sent = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
        if self.path.endswith("/memory/sessions/end"):
            type(self).ends.append(sent)
        self._answer({"context": "", "send_back": ""})


class StopTest(unittest.TestCase):
    def setUp(self) -> None:
        _Engine.unsaid, _Engine.ends = [], []
        self.server = HTTPServer(("127.0.0.1", 0), _Engine)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        os.environ["HOME"] = tempfile.mkdtemp(prefix="relebo-home-")
        self.place = tempfile.mkdtemp(prefix="relebo-place-")
        os.environ["RELEBO_ENGINE_URL"] = "http://127.0.0.1:%d" % self.server.server_address[1]
        os.environ["RELEBO_TOKEN"] = "rlb_good"
        for name in ("CLAUDE_PLUGIN_OPTION_TOKEN", "CLAUDE_PLUGIN_OPTION_ENGINE_URL", "RELEBO_CLIENT"):
            os.environ.pop(name, None)

    def tearDown(self) -> None:
        self.server.shutdown()
        os.environ.pop("RELEBO_TOKEN", None)

    def _stop(self, **payload) -> list:
        done = subprocess.run(
            [sys.executable, str(HOOKS / "stop.py")],
            input=json.dumps({"session_id": "s1", "cwd": self.place, **payload}),
            capture_output=True,
            text=True,
            env=dict(os.environ),
            timeout=30,
            check=False,
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        return [json.loads(line) for line in done.stdout.splitlines() if line.strip()]

    def test_given_in_full_and_nothing_said_holds_the_stop_once_and_closes_at_the_next(self) -> None:
        _Engine.unsaid = [7, 9]
        said = self._stop(last_assistant_message="Hecho: quedó en la rama.")
        self.assertEqual(len(said), 1, said)
        self.assertEqual(said[0]["decision"], "block")
        self.assertIn("#7, #9", said[0]["reason"])
        self.assertEqual(_Engine.ends, [])
        # the agent said nothing still: the stop the hook held is never held again
        again = self._stop(last_assistant_message="Dicho.", stop_hook_active=True)
        self.assertEqual(again, [])
        self.assertEqual(len(_Engine.ends), 1)
        self.assertEqual(_Engine.ends[0]["answer"], "Hecho: quedó en la rama.\n\nDicho.")

    def test_nothing_given_or_already_said_never_holds_the_stop(self) -> None:
        self.assertEqual(self._stop(last_assistant_message="Hecho."), [])
        self.assertEqual([end["answer"] for end in _Engine.ends], ["Hecho."])

    def test_an_answer_kept_for_a_stop_that_never_came_is_not_carried_to_another_turn(self) -> None:
        _Engine.unsaid = [7]
        self._stop(last_assistant_message="Primera.")
        _Engine.unsaid = []
        self.assertEqual(self._stop(last_assistant_message="Otra."), [])
        self.assertEqual([end["answer"] for end in _Engine.ends], ["Otra."])

    def test_codex_which_has_no_remember_tool_is_never_held(self) -> None:
        _Engine.unsaid = [7]
        os.environ["RELEBO_CLIENT"] = "codex"
        try:
            self.assertEqual(self._stop(last_assistant_message="Hecho."), [])
        finally:
            os.environ.pop("RELEBO_CLIENT", None)
        self.assertEqual([end["answer"] for end in _Engine.ends], ["Hecho."])

    def test_a_device_not_connected_never_holds_the_stop(self) -> None:
        _Engine.unsaid = [7]
        os.environ.pop("RELEBO_TOKEN", None)
        self.assertEqual(self._stop(last_assistant_message="Hecho."), [])
        self.assertEqual(_Engine.ends, [])


if __name__ == "__main__":
    unittest.main()
