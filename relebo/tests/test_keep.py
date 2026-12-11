"""The keep command: the agent's call on a label, as the plugin sends it to the engine."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks"))

import keep  # noqa: E402


class KeepParsesTheCall(unittest.TestCase):
    def test_a_fact_with_its_label_and_text(self) -> None:
        body = keep.parse(["--session", "s1", "--label", "R1", "--text", "el deploy es desde main"])
        assert body["origin_id"] == "s1" and body["label"] == "R1"
        assert body["text"] == "el deploy es desde main" and body["places"] == []

    def test_a_place_and_the_persons_yes(self) -> None:
        body = keep.parse(
            [
                "--session", "s1", "--label", "R2", "--confirmed",
                "--place", "mpr", "--what", "Minnesota Public Radio",
                "--place", "mpr news mobile", "--what", "la app", "--repo", "Samprand/mpr-news-mobile",
            ]
        )
        assert body["confirmed"] is True
        assert body["places"] == [
            {"name": "mpr", "description": "Minnesota Public Radio"},
            {"name": "mpr news mobile", "description": "la app", "repo": "Samprand/mpr-news-mobile"},
        ]

    def test_a_rules_gate_questions_go_as_the_json_the_agent_worded(self) -> None:
        body = keep.parse(
            ["--session", "s1", "--questions", '{"rule": 7, "does": "El COMANDO x", "glance": false}']
        )
        assert body["questions"] == {"rule": 7, "does": "El COMANDO x", "glance": False}
        assert keep.parse(["--session", "s1", "--questions", "{not json"]) is None
        assert keep.parse(["--session", "s1", "--questions", "[1]"]) is None

    def test_drop_and_said(self) -> None:
        body = keep.parse(["--session", "s1", "--label", "R1", "--drop", "--said", "de Samprand"])
        assert body["drop"] is True and body["said"] == "de Samprand"

    def test_a_piece_of_work_and_a_state_are_no_longer_flags(self) -> None:
        assert keep.parse(["--session", "s1", "--label", "R1", "--work"]) is None
        assert keep.parse(["--session", "s1", "--corrects", "7", "--state", "done"]) is None

    def test_a_memory_is_moved_by_its_number_to_the_place_named(self) -> None:
        body = keep.parse(["--session", "s1", "--move", "412", "--in", "mpr news mobile"])
        assert body["move"] == 412 and body["place"] == "mpr news mobile"
        assert keep.parse(["--session", "s1", "--move", "esa"]) is None

    def test_what_became_of_the_memories_given_goes_alone_by_number(self) -> None:
        body = keep.parse(
            ["--session", "s1", "--used", "12", "--used", "31", "--not-here", "40", "--wrong", "7"]
        )
        assert body["used"] == [12, 31] and body["not_here"] == [40] and body["wrong"] == [7]
        assert keep.parse(["--session", "s1", "--used", "doce"]) is None

    def test_without_a_session_or_without_label_and_text_nothing_is_sent(self) -> None:
        assert keep.parse(["--label", "R1", "--text", "x"]) is None
        assert keep.parse(["--session", "s1"]) is None
        assert keep.parse(["--session", "s1", "--text", "my own words"]) is not None
        assert keep.parse(["--session", "s1", "--bogus"]) is None


if __name__ == "__main__":
    unittest.main()
