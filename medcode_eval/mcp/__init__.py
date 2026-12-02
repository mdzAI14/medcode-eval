"""The ICD-10-CM rules checker as an MCP server, for ICD-10-CM FY2027 (October 1, 2026 release).

Usage (from the repo root):
    venv/bin/python -m medcode_eval.mcp [--root DIR] [--order REL] [--tabular REL]

Transport: JSON-RPC 2.0 over stdin and stdout, one UTF-8 message per line;
stdout carries responses only. One tool, check_codes, which returns
medcode_eval.checker.report() for the codes given. Exit 0 at the end of
stdin, 2 for a usage or setup problem. Code facts come from
refdata/icd10cm_fy2027/ only, read through medcode_eval.checker; the files
are loaded once, before the first request is read.
"""

import argparse
import json
import os
import sys
from pathlib import Path

from medcode_eval.checker import (DEFAULT_PATHS, REPO_ROOT, SetupError, UsageError,
                                  load, report)

PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
SERVER_INFO = {"name": "icd10cm-checker", "version": "0.1.0"}
INSTRUCTIONS = (
    "check_codes checks ICD-10-CM codes in claim order against the ICD-10-CM FY2027 "
    "(October 1, 2026 release) files: codes not in the code set, headers that are not "
    "billable, a manifestation code listed first, and excludes1 and code-first pairs. "
    "It reads the notes of the code set, not the medical record: a valid code that the "
    "record does not support is not a finding.")
DESCRIPTION = (
    "Check ICD-10-CM codes (FY2027, October 1, 2026 release) in claim order. Returns the "
    "code set, the codes as given and as normalised, and the findings: rule, level (error "
    "or review), codes, message and the source lines in the reference files. An error "
    "finding means a code cannot be reported as written; a review finding points to a "
    "note that may or may not apply.")
TOOL = {
    "name": "check_codes",
    "description": DESCRIPTION,
    "inputSchema": {
        "type": "object",
        "properties": {"codes": {
            "type": "array", "items": {"type": "string"}, "minItems": 1,
            "description": "ICD-10-CM codes in claim order; the first is first-listed. "
                           "Dotted or undotted, any case."}},
        "required": ["codes"]}}
ARGUMENT_ERROR = "codes must be a non-empty list of strings"


def _result(rid, result):
    return {"jsonrpc": "2.0", "id": rid, "result": result}


def _error(rid, code, message):
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}}


def _tool_error(message):
    return {"content": [{"type": "text", "text": f"error: {message}"}], "isError": True}


def call_tool(params, data):
    """tools/call: a result dict, or None when the tool name is unknown."""
    if params.get("name") != TOOL["name"]:
        return None
    arguments = params.get("arguments")
    codes = arguments.get("codes") if isinstance(arguments, dict) else None
    if not (isinstance(codes, list) and codes and all(isinstance(c, str) for c in codes)):
        return _tool_error(ARGUMENT_ERROR)
    try:
        doc = report(codes, data=data)
    except UsageError as exc:
        return _tool_error(exc)
    return {"content": [{"type": "text", "text": json.dumps(doc, indent=2)}],
            "structuredContent": doc, "isError": False}


def handle(msg, data):
    """The response to one parsed message, or None for a notification."""
    if not isinstance(msg, dict):
        return _error(None, -32600, "invalid request")
    if "id" not in msg:
        return None
    rid = msg["id"]
    try:
        method = msg.get("method")
        params = msg.get("params") or {}
        if method == "initialize":
            asked = params.get("protocolVersion")
            version = asked if asked in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0]
            return _result(rid, {"protocolVersion": version,
                                 "capabilities": {"tools": {"listChanged": False}},
                                 "serverInfo": SERVER_INFO, "instructions": INSTRUCTIONS})
        if method == "ping":
            return _result(rid, {})
        if method == "tools/list":
            return _result(rid, {"tools": [TOOL]})
        if method == "tools/call":
            result = call_tool(params, data)
            if result is None:
                return _error(rid, -32602, f"unknown tool: {params.get('name')}")
            return _result(rid, result)
        return _error(rid, -32601, f"method not found: {method}")
    except Exception as exc:  # one bad request must not stop the server
        return _error(rid, -32603, f"internal error: {type(exc).__name__}: {exc}")


def serve(data, stdin, stdout):
    """Answer each line of stdin (bytes) on stdout (bytes) until EOF."""
    for raw in iter(stdin.readline, b""):
        if not raw.strip():
            continue
        try:
            msg = json.loads(raw.decode("utf-8"))
        except ValueError:
            response = _error(None, -32700, "parse error")
        else:
            response = handle(msg, data)
        if response is None:
            continue
        try:
            stdout.write((json.dumps(response) + "\n").encode("utf-8"))
            stdout.flush()
        except BrokenPipeError:
            return 0
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m medcode_eval.mcp",
                                 description="Serve the ICD-10-CM checker over MCP (stdio).")
    ap.add_argument("--root", type=Path, default=REPO_ROOT, metavar="DIR",
                    help="directory the reference paths are relative to (default: the repo)")
    ap.add_argument("--order", metavar="REL",
                    help=f"order file (default: {DEFAULT_PATHS['order']})")
    ap.add_argument("--tabular", metavar="REL",
                    help=f"tabular XML (default: {DEFAULT_PATHS['tabular']})")
    try:
        args = ap.parse_args(argv)
    except SystemExit as exc:
        return 2 if exc.code else 0
    if args.order is None and args.tabular is None:
        paths = DEFAULT_PATHS
    else:
        paths = {"order": Path(args.order or DEFAULT_PATHS["order"]),
                 "tabular": Path(args.tabular or DEFAULT_PATHS["tabular"])}
    try:
        data = load(args.root, paths)
    except SetupError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    out = sys.stdout.buffer
    sys.stdout = sys.stderr  # a stray print must not reach the protocol stream
    code = serve(data, sys.stdin.buffer, out)
    # every response is flushed already; after a broken pipe the flush at exit must not fail
    os.dup2(os.open(os.devnull, os.O_WRONLY), out.fileno())
    return code
