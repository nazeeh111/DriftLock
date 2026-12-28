"""Loopback-only branch editor. No project files, commands or remote URLs are user-addressable."""

import json
from dataclasses import asdict, replace
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .diagnosis import branches, example
from .replay import run, verify
from .response import ERROR_LIMIT, LEAK_LIMIT
from .scenario import Tape, generate

WEB = Path(__file__).with_name("web")
FILES = {
    "/": ("index.html", "text/html"),
    "/ui.css": ("ui.css", "text/css"),
    "/ui.js": ("ui.js", "text/javascript"),
}
SCHEMA = "driftlock/branches/1"


@lru_cache(maxsize=40)
def simulate(tape, policy, edits):
    return run(tape, policy, json.loads(edits))


def compare(request):
    if type(request) is not dict:
        raise ValueError("Expected an experiment object")
    if request.get("example"):
        tape = example()
        arms = branches()
    else:
        if "tape" in request:
            tape = Tape.from_dict(request["tape"])
        else:
            tape = generate(**request["design"])
        arms = request["arms"]
    # JSON.stringify removes signed zero. Give exported runs a portable input identity.
    tape = replace(
        tape, knots=tuple(tuple(v if v != 0 else 0.0 for v in row) for row in tape.knots)
    )
    if len(tape.knots) > 2048 or len(tape.demand.requests) > 64:
        raise ValueError("Use the CLI for more than 64 batches or 2048 knots")
    if len(arms) != 2 or any(
        type(a) is not dict or type(a.get("edits", {})) is not dict for a in arms
    ):
        raise ValueError("Select two policies and supply edits by batch")
    runs = [
        simulate(tape, a["policy"], json.dumps(a.get("edits", {}), sort_keys=True)) for a in arms
    ]
    return {
        "schema": SCHEMA,
        "limits": [ERROR_LIMIT, LEAK_LIMIT],
        "tape": asdict(tape),
        "runs": runs,
    }


def recount(data):
    portable = data["schema"] == "driftlock/portable/1"
    if data["schema"] != SCHEMA and not portable:
        return verify(data)
    if len(data["runs"]) != 2:
        raise ValueError("Expected two branches")
    result = {}
    for label, record in zip("AB", data["runs"], strict=True):
        if portable:
            tape = Tape.from_dict(data["tape"])
            # Browser exports omit unspent categories and the native content IDs.
            from .replay import audit

            charges = dict(record["charges"])
            expected = audit(tape.demand, record["events"])
            for key in (
                "check",
                "diagnostic",
                "program",
                "settle",
                "decision",
                "update",
                "assessment",
                "idle",
                "work",
                "diagnostic_shots",
                "check_shots",
            ):
                expected[key] += 0
            for key, v in expected.items():
                if v == 0:
                    charges.setdefault(key, 0)
            record = {
                **record,
                "path_id": tape.path_id,
                "tape_id": tape.identity,
                "charges": charges,
            }
        single = {**data, "schema": "driftlock/1", "runs": [record]}
        result[label] = verify(single)[record["policy"]]
    return result


class Handler(BaseHTTPRequestHandler):
    def _respond(self, code, data, kind="application/json"):
        payload = data if isinstance(data, bytes) else json.dumps(data, allow_nan=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'",
        )
        self.end_headers()
        self.wfile.write(payload)

    def _local(self):
        hosts = {f"{host}:{self.server.server_port}" for host in ("127.0.0.1", "localhost")}
        host = self.headers.get("Host")
        return host in hosts and self.headers.get("Origin", "http://" + host) == "http://" + host

    def do_GET(self):
        if not self._local() or self.path not in FILES:
            return self._respond(404, {"error": "Unknown path"})
        filename, kind = FILES[self.path]
        self._respond(200, (WEB / filename).read_bytes(), kind)

    def do_POST(self):
        if (
            not self._local()
            or self.path != "/compare"
            or self.headers.get_content_type() != "application/json"
        ):
            return self._respond(403, {"error": "Local JSON requests only"})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 1 <= size <= 1_000_000:
                raise ValueError("Invalid request size")
            request = json.loads(self.rfile.read(size))
            result = compare(request)
        except (
            ValueError,
            KeyError,
            IndexError,
            TypeError,
            AttributeError,
            OverflowError,
            RecursionError,
        ) as exc:
            return self._respond(400, {"error": str(exc) or "Invalid experiment"})
        self._respond(200, result)


def serve(port):
    if not 0 <= port <= 65535:
        raise ValueError("Port must be in 0..65535")
    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as httpd:
        print(f"http://127.0.0.1:{httpd.server_port}/", flush=True)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
