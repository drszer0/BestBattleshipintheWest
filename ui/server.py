"""Serves the web page and a small JSON API. Standard library only.

Run from the project folder:  python ui/server.py
"""

import argparse
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ui.session import GameSession  # noqa: E402

STATIC = Path(__file__).resolve().parent / "static"
PAGES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}
ACTIONS = {
    "/api/place": lambda game, b: game.place(
        b.get("ship"), b.get("row"), b.get("column"), b.get("orientation")
    ),
    "/api/remove": lambda game, b: game.remove(b.get("ship")),
    "/api/randomize": lambda game, b: game.randomize(),
    "/api/clear": lambda game, b: game.clear(),
    "/api/start": lambda game, b: game.start(),
    "/api/fire": lambda game, b: game.fire(b.get("row"), b.get("column")),
    "/api/enemy": lambda game, b: game.enemy_turn(),
}


class GameServer(ThreadingHTTPServer):
    """Holds the one game in progress. Every browser tab shares it."""

    def __init__(self, port, host="127.0.0.1"):
        super().__init__((host, port), Handler)
        self.game = GameSession()
        self.lock = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/api/state":
            with self.server.lock:
                self._json(200, self.server.game.state())
        elif path in PAGES:
            name, content_type = PAGES[path]
            self._send(200, (STATIC / name).read_bytes(), content_type)
        else:
            self._json(404, {"error": "Not found."})

    def do_POST(self):
        # Requiring JSON stops other websites from posting to this server.
        content_type = self.headers.get("Content-Type", "")
        if not content_type.startswith("application/json"):
            return self._json(415, {"error": "Send JSON."})
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 <= length <= 10_000:
                raise ValueError("Request is too large.")
            body = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(body, dict):
                raise ValueError("Send a JSON object.")

            with self.server.lock:
                if self.path == "/api/new":
                    self.server.game = GameSession(
                        str(body.get("mode", "classic")),
                        str(body.get("strategy", "hunt")),
                    )
                elif self.path in ACTIONS:
                    ACTIONS[self.path](self.server.game, body)
                else:
                    return self._json(404, {"error": "Not found."})
                self._json(200, self.server.game.state())
        except ValueError as error:
            self._json(400, {"error": str(error)})

    def _json(self, status, data):
        self._send(status, json.dumps(data).encode(), "application/json")

    def _send(self, status, payload, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args):
        pass  # Keep the console quiet.


def start_in_background(port=8000):
    """For notebooks: serve without blocking the cell."""
    server = GameServer(port)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8000)
    port = parser.parse_args().port
    server = GameServer(port)
    print(f"Open http://localhost:{port}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
