"""Exercise complete HTTP request parsing without a local socket permission."""

import json
from io import BytesIO
from types import SimpleNamespace

from driftlock.workbench import Handler, recount


class Connection:
    def __init__(self, incoming):
        self.incoming = BytesIO(incoming)
        self.out = BytesIO()

    def makefile(self, *args):
        return self.incoming

    def sendall(self, chunk):
        self.out.write(chunk)


def request(method, path, payload=None, host="127.0.0.1:8765", origin="http://127.0.0.1:8765"):
    body = json.dumps(payload).encode() if payload is not None else b""
    head = f"{method} {path} HTTP/1.0\r\nHost: {host}\r\nOrigin: {origin}\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n"
    conn = Connection(head.encode() + body)
    Handler(conn, ("127.0.0.1", 10000), SimpleNamespace(server_port=8765))
    headers, content = conn.out.getvalue().split(b"\r\n\r\n", 1)
    return int(headers.split()[1]), content


def test_static_and_edited_comparison():
    for resource in ("/", "/ui.css", "/ui.js"):
        status, body = request("GET", resource)
        assert status == 200 and len(body) > 1000
    status, body = request("POST", "/compare", {"example": True})
    data = json.loads(body)
    assert status == 200 and recount(data)["A"] == 0
    arms = [{"policy": r["policy"], "edits": r["edits"]} for r in data["runs"]]
    arms[1]["edits"]["1"] = {"apply": "hold"}
    status, content = request("POST", "/compare", {"tape": data["tape"], "arms": arms})
    assert status == 200 and recount(json.loads(content)) == {"A": 0, "B": 0}


def test_invalid_requests_rejected():
    assert request("GET", "/../pyproject.toml")[0] == 404
    assert request("POST", "/compare", {"example": True}, origin="https://example.com")[0] == 403
    assert request("POST", "/compare", {"example": True}, host="example.com")[0] == 403
    assert request("POST", "/compare", {"arms": []})[0] == 400
