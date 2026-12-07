"""Open one memory in full by the number the memory's index gave it («Also remembered
here, by name»), from the agent's hand: its kind and its words (2026-12-07: the index named
a call no script made).

    python3 get.py --session <session id> <number>
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _client

HOOK = "get"
NOT_OPENED = "not opened: %s"


def main(argv: list) -> int:
    session, number = "", ""
    rest = list(argv)
    while rest:
        arg = rest.pop(0)
        if arg == "--session" and rest:
            session = rest.pop(0)
        else:
            number = arg.lstrip("#")
    if not number.isdigit() or int(number) < 1:
        print(__doc__)
        return 2
    if not _client.identified():
        print(NOT_OPENED % "this device is not connected to Relebo")
        return 1
    body = {"origin_id": session, "memory_id": int(number)}
    reply = _client.post_reply("/memory/fetch", body, timeout=_client.TIMEOUT_S)
    if not reply.ok:
        _client.log(HOOK + " refused: " + str(reply.status))
        print(NOT_OPENED % ("the engine answered " + str(reply.status)))
        return 1
    print((reply.body or {}).get("context") or NOT_OPENED % "the engine answered nothing")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
