"""server: `bom view`'s local web server, on 127.0.0.1 only. It reads Episode folders and never writes.

GET /                         the viewer (static/index.html)
GET /static/<file>            its CSS and JavaScript
GET /api/episodes             one summary per Episode folder it was started with
GET /api/episode/<id>         records.load for that folder
GET /api/frame/<id>/<NNNN>    shots/NNNN.png from that folder

<id> is a short hash of the folder's path: the browser never sends a path. Requests whose Host is not
this loopback address are refused, so another web page cannot read the episodes through the browser.
"""

from __future__ import annotations

import hashlib
import json
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import records

STATIC = Path(__file__).parent / "static"
TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".png": "image/png",
    ".json": "application/json",
}


def ident(folder: Path) -> str:
    return hashlib.sha256(str(folder).encode()).hexdigest()[:12]


def summary(folder: Path) -> dict:
    events, _ = records.lines(folder / "events.jsonl")
    head = next((e["data"] for e in events if e["kind"] == "episode_started"), {})
    end = next((e["data"] for e in events if e["kind"] == "ended"), None)
    reward = {}
    if (folder / "reward.json").is_file():
        try:
            reward = json.loads((folder / "reward.json").read_text())
        except json.JSONDecodeError:
            pass
    return {
        "id": ident(folder),
        "name": folder.name,
        "run": folder.parent.name,
        "task": head.get("task"),
        "seed": head.get("seed"),
        "policy": head.get("policy", "agent"),
        "actions": sum(e["kind"] == "tool_call" for e in events),
        "stop": end and end["reason"],
        "label": "masked" if "masked" in reward else reward.get("label"),
        "reward": reward.get("reward"),
    }


class Handler(BaseHTTPRequestHandler):
    def __init__(self, *a, folders: dict[str, Path], **kw):
        self.folders = folders
        super().__init__(*a, **kw)

    def log_message(self, *a):  # quiet: the terminal shows only the URL
        pass

    def send(self, code: int, body: bytes, kind: str = "application/json") -> None:
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self'; connect-src 'self'; object-src 'none'",
        )
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        host = f"127.0.0.1:{self.server.server_address[1]}"
        if self.headers.get("Host") not in (
            host,
            host.replace("127.0.0.1", "localhost"),
        ):
            return self.send(403, b'{"error": "wrong host"}')
        parts = self.path.split("?", 1)[0].strip("/").split("/")
        if parts == ["favicon.ico"]:
            return self.send(204, b"", "image/x-icon")
        if parts == [""]:
            return self.send(200, (STATIC / "index.html").read_bytes(), TYPES[".html"])
        if (
            parts[0] == "static"
            and len(parts) == 2
            and parts[1] in {p.name for p in STATIC.iterdir()}
        ):
            f = STATIC / parts[1]
            return self.send(
                200, f.read_bytes(), TYPES.get(f.suffix, "application/octet-stream")
            )
        if parts[:2] == ["api", "episodes"] and len(parts) == 2:
            return self.json([summary(f) for f in self.folders.values()])
        folder = (
            self.folders.get(parts[2])
            if len(parts) >= 3 and parts[0] == "api"
            else None
        )
        if folder and parts[1] == "episode" and len(parts) == 3:
            return self.json(records.load(folder))
        if folder and parts[1] == "frame" and len(parts) == 4:
            f = records.asset(folder, f"shots/{parts[3]}.png")
            if f:
                return self.send(200, f.read_bytes(), TYPES[".png"])
        self.send(404, b'{"error": "not found"}')

    def json(self, obj) -> None:
        self.send(200, json.dumps(obj).encode())


def make(folders: list[Path], port: int = 0) -> ThreadingHTTPServer:
    by_id = {ident(f): f for f in folders}
    return ThreadingHTTPServer(("127.0.0.1", port), partial(Handler, folders=by_id))
