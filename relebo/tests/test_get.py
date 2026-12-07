"""Codex's hand on a memory the index names: the script that opens it by its number."""

import contextlib
import io
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks"))

import _client  # noqa: E402
import get  # noqa: E402


class GetTest(unittest.TestCase):
    def setUp(self) -> None:
        self.saved = (_client.identified, _client.post_reply)
        _client.identified = lambda: True
        self.sent = []

        def post(path, body, timeout=0):
            self.sent.append((path, body))
            return _client.Reply(200, {"context": "- [ban] #2 nunca un secreto"})

        _client.post_reply = post

    def tearDown(self) -> None:
        _client.identified, _client.post_reply = self.saved

    def run_script(self, argv: list) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = get.main(argv)
        return code, out.getvalue()

    def test_the_number_is_asked_of_the_engine_with_the_session(self) -> None:
        code, printed = self.run_script(["--session", "s-77", "#2"])
        assert code == 0 and "nunca un secreto" in printed
        assert self.sent == [("/memory/fetch", {"origin_id": "s-77", "memory_id": 2})]

    def test_without_a_number_nothing_is_asked(self) -> None:
        code, _ = self.run_script(["--session", "s-77", "relebo"])
        assert code == 2 and self.sent == []


if __name__ == "__main__":
    unittest.main()
