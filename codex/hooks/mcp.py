"""Relebo's memory as tools of the session, with no command in sight (2026-11-17): a
local MCP server over stdio, with no dependency beyond Python, that hands the agent
`remember`, `search_memories` and `report_memory_issue` and carries each to the engine with
this device's token. The session the calls belong to is the one the hooks noted for this
folder (user_prompt and session_start write it), so a label of the turn is found.

Beside them go the person's work tools (2026-11-20): their workspaces, workflows and runs.
Those are the engine's own list, asked for when the tools are listed, never copied here.

Claude Code starts it from the plugin's .mcp.json; Codex keeps the scripts (keep.py,
search.py, feedback.py, work.py) until its plugins carry MCP servers too.
"""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _client
import _work

PROTOCOL = "2025-06-18"
SERVER = {"name": "relebo", "version": _client.version()}
NO_SESSION = (
    "no Relebo session is noted for this folder yet: the memory's labels live in the turn "
    "the hooks opened; send one message first"
)
NOT_CONNECTED = "this device is not connected to Relebo"
ENGINE_SAID = "the engine answered %s"
NO_NUMBER = "get_memory needs memory_id, the number the index gave: nothing was opened"

TOOLS = [
    {
        "name": "remember",
        "description": (
            "Your call on a label the memory listed under «what the person's words carry» "
            "(R1, R2…). Keep a signal with text: the memory's own words, complete enough to be "
            "read alone. A rule or a preference comes back "
            "waiting for the person's yes: put it to them with the label and call again with "
            "confirmed when they say yes, or drop when they say no. A question listed there is "
            "answered with confirmed (yes), drop (no) or the person's choice in said. A new "
            "place: confirmed and places (one per place: name, description, repo owner/name). "
            "drop alone leaves a label as nothing to keep. "
            "With no label, text keeps what you decide to keep yourself: say its kind (fact, "
            "preference, convention, guard, or observed for what you found or did), give "
            "quote (the person's own words, copied from their message) for all but observed, "
            "and source (the file or the command) for what you observed. forget retires, by "
            "number, the memories the person takes back, and corrects with text says one "
            "better; with quote it is done, without it it waits under a label for the person's yes (call again with that label and confirmed). undo takes back, by number, what you kept in this "
            "session. move with place takes one memory, by number, to the known place it "
            "belongs to when it was born in another: one of the person's own or one you kept "
            "in this session. place names the known place a memory belongs to when it is not this one; scope everywhere only when the person said it holds in all their projects, workspace when it holds in every project of the place's team; risk (1 to 5) for a guard; title names it. kind ban is what is never done. In a repository of several places (a client and its product) give place always, the widest one it holds in. In places, space is the shared space a team's place is registered in, which you put to the person with the place; left out, only they see it. When the answer says what you kept is like another memory, never leave two that say the same: undo yours, or correct the older one and undo yours. When the person asks the memory to be quiet, keep nothing in that turn. A request to do something now is not kept, only what stays true after it. When you acted by a memory given to you in full in this turn, or found one false or out of date, one call with nothing else in it says so before the turn ends, by number: used (you acted by them), wrong (false or out of date: you are told to put it to the person). One that is absurd or leaves out the case in front of you is proposed said better: corrects with its number and the new text, which waits under a label for the person's yes. One that was only beside the point needs no call and is left as it was; not_here is only for a convention that stopped an action it did not apply to; a guard or a ban that did not apply is proposed said better with corrects, and the person's yes changes it. questions, alone in its call, only when the answer to keeping a rule asks for it: the rule's own questions for the gate as you word them, kept only when they pass the test that answer tells of. session is this session's id, as the memory's block gives it. The answer is what happened, the only truth about what "
            "was kept."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "label": {"type": "string", "description": "R1, R2… as listed"},
                "text": {"type": "string"},
                "kind": {
                    "type": "string",
                    "enum": [
                        "fact",
                        "preference",
                        "convention",
                        "guard",
                        "ban",
                        "observed",
                    ],
                },
                "place": {
                    "type": "string",
                    "description": "the known place it belongs to, by name, when it is not "
                    "the one this session stands in",
                },
                "scope": {
                    "type": "string",
                    "enum": ["everywhere", "workspace"],
                    "description": "everywhere only when the person said it holds in all their "
                    "projects; workspace when it holds in every project of the team the place "
                    "belongs to",
                },
                "risk": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 5,
                    "description": "for a guard: how much is lost if it is skipped",
                },
                "title": {"type": "string", "description": "a short name for the memory"},
                "forget": {
                    "type": "array",
                    "items": {"type": "integer"},
                    "description": "numbers of the memories the person's words retire",
                },
                "corrects": {
                    "type": "integer",
                    "description": "number of the memory the person's words say better (text)",
                },
                "move": {
                    "type": "integer",
                    "description": "number of the memory that belongs to another place: it "
                    "goes to the one named in place",
                },
                "used": {
                    "type": "array",
                    "items": {"type": "integer"},
                    "description": "numbers of the memories given in full this turn that "
                    "you acted by",
                },
                "not_here": {
                    "type": "array",
                    "items": {"type": "integer"},
                    "description": "numbers of the conventions that stopped an action they did "
                    "not apply to; never a guard or a ban, which is proposed said better with "
                    "corrects, nor one that was only beside the point",
                },
                "wrong": {
                    "type": "array",
                    "items": {"type": "integer"},
                    "description": "numbers of the ones that are false or out of date",
                },
                "quote": {
                    "type": "string",
                    "description": "the person's own words, copied from their message",
                },
                "source": {
                    "type": "string",
                    "description": "for observed: the file or the command it comes from",
                },
                "undo": {
                    "type": "array",
                    "items": {"type": "integer"},
                    "description": "numbers of memories you kept in this session, to take back",
                },
                "session": {"type": "string", "description": "this session's id"},
                "questions": {
                    "type": "object",
                    "description": "a rule's own questions for the gate, worded by you "
                    "when the answer to keeping it asks for them; alone in its call",
                    "properties": {
                        "rule": {"type": "integer", "description": "the rule's number"},
                        "does": {"type": "string"},
                        "glance": {"type": "boolean"},
                        "met": {"type": "string"},
                        "variants": {"type": "array", "items": {"type": "string"}},
                        "neighbours": {"type": "array", "items": {"type": "string"}},
                        "said_met": {"type": "string"},
                        "said_unmet": {"type": "string"},
                    },
                    "required": ["rule", "does", "glance", "variants", "neighbours"],
                },
                "confirmed": {"type": "boolean"},
                "drop": {"type": "boolean"},
                "said": {"type": "string", "description": "the person's choice, in their words"},
                "places": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "description": {"type": "string"},
                            "repo": {"type": "string", "description": "owner/name"},
                            "space": {
                                "type": "string",
                                "description": "the shared space a team's place is "
                                "registered in, by name; left out, the person's own",
                            },
                        },
                        "required": ["name"],
                    },
                },
            },
        },
    },
    {
        "name": "search_memories",
        "description": (
            "Look through the person's memory by words before saying what Relebo holds or does "
            "not: one line per matching memory, with its number, kind, where it lives and its "
            "words. Use it when the person asks what is kept, when you are about to say that "
            "something is already known or saved, and when the thread above says something was "
            "kept: the thread is not the memory."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "workspace_id": {"type": "integer"},
                "session": {"type": "string", "description": "this session's id"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_memory",
        "description": (
            "Open one memory in full by the number the memory's index gave it («Also "
            "remembered here, by name»): its kind and its words. Use it when a name in that "
            "index bears on what you are about to do or say."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "memory_id": {"type": "integer"},
                "session": {"type": "string", "description": "this session's id"},
            },
            "required": ["memory_id"],
        },
    },
    {
        "name": "report_memory_issue",
        "description": (
            "Send Relebo's maintainers the detail of something the memory did wrong or "
            "doubtfully: a rule kept as a fact, the same thing kept twice, a yes taken for the "
            "wrong question, words not read, a place born wrong. Say what happened, why it looks "
            "wrong and the ids, and name the memories involved. The person hears from you one "
            "plain line."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "memory_ids": {"type": "array", "items": {"type": "integer"}},
                "session": {"type": "string", "description": "this session's id"},
            },
            "required": ["text"],
        },
    },
]


def call(name: str, arguments: dict, cwd: str) -> str:
    """One tool call carried to the engine; what comes back is what happened."""
    if not _client.identified():
        return NOT_CONNECTED
    session = str(arguments.get("session") or "").strip() or _client.session_for(cwd)
    if name == "remember":
        if not session:
            return NO_SESSION
        body = {"origin_id": session}
        for key in (
            "label",
            "text",
            "kind",
            "said",
            "quote",
            "source",
            "place",
            "scope",
            "title",
        ):
            if arguments.get(key):
                body[key] = str(arguments[key])
        for key in ("undo", "forget", "used", "not_here", "wrong"):
            body[key] = [int(i) for i in arguments.get(key) or []]
        for key in ("corrects", "move"):
            if arguments.get(key) is not None:
                body[key] = int(arguments[key])
        if arguments.get("risk"):
            body["risk"] = int(arguments["risk"])
        for key in ("confirmed", "drop"):
            if arguments.get(key):
                body[key] = True
        if isinstance(arguments.get("questions"), dict):
            body["questions"] = arguments["questions"]
        body["places"] = [
            {
                "name": str(p.get("name") or ""),
                "description": str(p.get("description") or ""),
                "repo": str(p.get("repo") or ""),
                "space": str(p.get("space") or ""),
            }
            for p in arguments.get("places") or []
            if isinstance(p, dict) and str(p.get("name") or "").strip()
        ]
        path = "/memory/sessions/act"
    elif name == "search_memories":
        body = {"origin_id": session, "query": str(arguments.get("query") or "")}
        if arguments.get("workspace_id") is not None:
            body["workspace_id"] = int(arguments["workspace_id"])
        path = "/memory/search"
    elif name == "get_memory":
        try:
            body = {"origin_id": session, "memory_id": int(arguments.get("memory_id"))}
        except (TypeError, ValueError):
            return NO_NUMBER
        path = "/memory/fetch"
    elif name == "report_memory_issue":
        body = {
            "origin_id": session,
            "text": str(arguments.get("text") or ""),
            "memory_ids": [int(i) for i in arguments.get("memory_ids") or []],
        }
        path = "/memory/sessions/feedback"
    else:
        # not one of the memory's: the engine knows whether it is a work tool
        return _work.call(name, arguments)
    reply = _client.post_reply(path, body, timeout=_client.TIMEOUT_S)
    if not reply.ok:
        _client.log("mcp " + name + " refused: " + str(reply.status))
        return ENGINE_SAID % reply.status
    return (reply.body or {}).get("context") or "nothing happened"


def answer(request: dict, cwd: str):
    """The JSON-RPC answer to one request, or None for a notification."""
    method = request.get("method") or ""
    rid = request.get("id")
    if rid is None:
        return None
    if method == "initialize":
        result = {
            "protocolVersion": PROTOCOL,
            "capabilities": {"tools": {}},
            "serverInfo": SERVER,
        }
    elif method == "tools/list":
        result = {
            "tools": TOOLS
            + [
                {
                    "name": tool["name"],
                    "description": str(tool.get("description") or ""),
                    "inputSchema": tool.get("input_schema") or {"type": "object"},
                }
                for tool in _work.tools()
            ]
        }
    elif method == "tools/call":
        params = request.get("params") or {}
        text = call(str(params.get("name") or ""), params.get("arguments") or {}, cwd)
        result = {"content": [{"type": "text", "text": text}], "isError": False}
    elif method == "ping":
        result = {}
    else:
        return {
            "jsonrpc": "2.0",
            "id": rid,
            "error": {"code": -32601, "message": "method not found: " + method},
        }
    return {"jsonrpc": "2.0", "id": rid, "result": result}


def serve(stdin, stdout, cwd: str) -> None:
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except ValueError:
            continue
        if not isinstance(request, dict):
            continue
        replied = answer(request, cwd)
        if replied is not None:
            stdout.write(json.dumps(replied) + "\n")
            stdout.flush()


if __name__ == "__main__":
    serve(sys.stdin, sys.stdout, os.getcwd())
