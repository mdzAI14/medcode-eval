"""Model access for the pipeline: requests that may offer tools.

ToolBackend is medcode_eval.run.runner.RemoteBackend with two things
changed: a message's content may be a list of content blocks as well as a
string, and a request may carry tool definitions. The request itself, the
retries, the abort rules and the key handling are RemoteBackend.generate,
unchanged. RemoteBackend and the runs made with it are not touched.

A reply keeps its content blocks in memory ("content"), because a tool
call has to be answered with the assistant's content given back exactly as
it came, thinking blocks included. Only the text ("raw"), the counts of
the block types and the usual reply fields are meant to be stored; the
pipeline stores the names and inputs of the tool calls beside them.

ScriptedBackend is the stand-in for tests: a Python callable decides each
reply. No model is called.
"""

import json

from medcode_eval.run.runner import ROLES, RemoteBackend


def check_blocks(messages):
    """Raise ValueError unless messages is a non-empty list of role/content
    dicts with known roles, whose content is a string or a non-empty list
    of dicts that each have a string "type"."""
    if not isinstance(messages, list) or not messages:
        raise ValueError("messages must be a non-empty list")
    for m in messages:
        if not isinstance(m, dict) or set(m) != {"role", "content"} or m["role"] not in ROLES:
            raise ValueError(f"bad message {m!r}")
        c = m["content"]
        if isinstance(c, str):
            continue
        if (not isinstance(c, list) or not c
                or not all(isinstance(b, dict) and isinstance(b.get("type"), str) for b in c)):
            raise ValueError(f"bad message content {c!r}")
    return messages


def request_chars(messages, tools=None):
    """Characters of a request, for the spending stop: the messages and the
    tool definitions as JSON text."""
    return len(json.dumps(messages)) + (len(json.dumps(tools)) if tools else 0)


def text_of(content):
    """The text blocks of a content list, joined."""
    return "".join(b["text"] for b in content
                   if b.get("type") == "text" and isinstance(b.get("text"), str))


def tool_uses(content):
    """The tool_use blocks of a content list, in order."""
    return [b for b in content if b.get("type") == "tool_use"]


class ToolBackend(RemoteBackend):
    """RemoteBackend for messages with content blocks and requests with
    tools. call(messages, tools) returns RemoteBackend's reply fields plus
    "content", the reply's content blocks as received."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.tools = None

    def request_body(self, messages):
        check_blocks(messages)
        body = {"model": self.model, "max_tokens": self.max_tokens,
                "output_config": {"effort": self.effort},
                "messages": [dict(m) for m in messages]}
        if self.tools:
            body["tools"] = [dict(t) for t in self.tools]
        return body

    @staticmethod
    def _reply(data, attempt):
        out = RemoteBackend._reply(data, attempt)
        content = json.loads(data.decode("utf-8")).get("content") or []
        out["content"] = [b for b in content if isinstance(b, dict)]
        return out

    def call(self, messages, tools=None):
        self.tools = tools
        try:
            return self.generate(messages)
        finally:
            self.tools = None


class ScriptedBackend:
    """Replies with fn(messages, tools): a string (one text block) or a
    list of content blocks. For tests; no model is called."""

    name = "fake"

    def __init__(self, fn, model="fake"):
        self.fn = fn
        self.model = model

    def describe(self):
        return {"backend": self.name, "model": self.model, "model_digest": None,
                "server_version": None, "settings": {}}

    def call(self, messages, tools=None):
        check_blocks(messages)
        out = self.fn(json.loads(json.dumps(messages)), tools)
        content = [{"type": "text", "text": out}] if isinstance(out, str) else list(out)
        return {"raw": text_of(content), "content": content,
                "stop_reason": "tool_use" if tool_uses(content) else "end_turn"}
