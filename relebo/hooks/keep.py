"""The agent's call on a label of the memory's block (R1, R2…): keep what the signal
carried, confirm or drop a proposal, answer a question. What happened is printed back,
line by line: the only truth about what was kept (decided 2026-11-17: «el agente manda a
guardar; si va a fallar, que el agente se entere»).

    python3 keep.py --session <id> --label R1 --text "<the memory's own words>"
        [--confirmed]                  the person said yes to this label
        [--drop]                       nothing to keep, or the person said no
        [--said "<their words>"]       the person's choice (whose, where)
        [--place NAME --what "<what it is>" --repo owner/name --space "<shared space>"]…
        a place, repeated; --space when it is a team's, else it is the person's own
    python3 keep.py --session <id> --text "<what you decide to keep>" --kind fact|preference|convention|guard|ban|observed
        [--quote "<the person's own words>"]   for everything but what you observed
        [--source "<file or command>"]         for what you observed
        [--in "<known place>"]                 the place it belongs to, when not this one
        [--everywhere]                         the person said it holds in all their projects
        [--risk 1..5]                          for a guard
        [--title "<short name>"]
    python3 keep.py --session <id> --forget 123 --quote "<their words>"    retire a memory
    python3 keep.py --session <id> --corrects 123 --text "<said better>" --quote "<their words>"
    python3 keep.py --session <id> --undo 123 [--undo 124]   take back what you kept here
    python3 keep.py --session <id> --move 123 --in "<known place>"
        a memory of the person's, or one you kept here, that belongs to another place
    python3 keep.py --session <id> [--used 123]… [--not-here 124]… [--wrong 125]…
        before the turn ends, only when you acted by a memory given in full in it, a
        rule stopped an action it did not apply to, or one is false or out of date
    python3 keep.py --session <id> --questions '<json>'
        a rule's own questions for the gate, when the answer to keeping it asks for them:
        {"rule": 123, "does": …, "glance": …, "met": …, "variants": […], "neighbours": […],
        "said_met": …, "said_unmet": …}
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _client

HOOK = "keep"
NOT_SENT = "not kept: %s"


def parse(argv: list):
    body: dict = {"places": []}
    rest = list(argv)
    while rest:
        arg = rest.pop(0)
        if arg == "--session" and rest:
            body["origin_id"] = rest.pop(0)
        elif arg == "--label" and rest:
            body["label"] = rest.pop(0)
        elif arg == "--text" and rest:
            body["text"] = rest.pop(0)
        elif arg == "--said" and rest:
            body["said"] = rest.pop(0)
        elif arg == "--kind" and rest:
            body["kind"] = rest.pop(0)
        elif arg == "--quote" and rest:
            body["quote"] = rest.pop(0)
        elif arg == "--source" and rest:
            body["source"] = rest.pop(0)
        elif arg == "--in" and rest:
            body["place"] = rest.pop(0)
        elif arg == "--everywhere":
            body["scope"] = "everywhere"
        elif arg == "--workspace":
            body["scope"] = "workspace"
        elif arg == "--risk" and rest and rest[0].isdigit():
            body["risk"] = int(rest.pop(0))
        elif arg == "--title" and rest:
            body["title"] = rest.pop(0)
        elif (
            arg in ("--undo", "--forget", "--used", "--not-here", "--wrong")
            and rest
            and rest[0].isdigit()
        ):
            body.setdefault(arg[2:].replace("-", "_"), []).append(int(rest.pop(0)))
        elif arg in ("--corrects", "--move") and rest and rest[0].isdigit():
            body[arg[2:]] = int(rest.pop(0))
        elif arg == "--questions" and rest:
            try:
                body["questions"] = json.loads(rest.pop(0))
            except ValueError:
                return None
            if not isinstance(body["questions"], dict):
                return None
        elif arg == "--confirmed":
            body["confirmed"] = True
        elif arg == "--drop":
            body["drop"] = True
        elif arg == "--place" and rest:
            body["places"].append({"name": rest.pop(0)})
        elif arg == "--what" and rest and body["places"]:
            body["places"][-1]["description"] = rest.pop(0)
        elif arg == "--repo" and rest and body["places"]:
            body["places"][-1]["repo"] = rest.pop(0)
        elif arg == "--space" and rest and body["places"]:
            body["places"][-1]["space"] = rest.pop(0)
        else:
            return None
    if not body.get("origin_id") or not (
        body.get("label")
        or body.get("text")
        or body.get("undo")
        or body.get("forget")
        or body.get("corrects")
        or body.get("move")
        or body.get("places")
        or body.get("used")
        or body.get("not_here")
        or body.get("wrong")
        or body.get("questions")
    ):
        return None
    return body


def main(argv: list) -> int:
    body = parse(argv)
    if body is None:
        print(__doc__)
        return 2
    if not _client.identified():
        print(NOT_SENT % "this device is not connected to Relebo")
        return 1
    reply = _client.post_reply("/memory/sessions/act", body, timeout=_client.TIMEOUT_S)
    if not reply.ok:
        _client.log(HOOK + " refused: " + str(reply.status))
        print(NOT_SENT % ("the engine answered " + str(reply.status)))
        return 1
    print((reply.body or {}).get("context") or "nothing happened")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
