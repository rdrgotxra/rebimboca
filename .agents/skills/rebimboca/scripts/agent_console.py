"""Expose the Rebimboca console over local HTTP for agents.

The child process owns the interactive asyncio shell and the window.
This bridge forwards code to its stdin, so windows stay open and share
one namespace between commands.
"""

import argparse
import json
import os
import queue
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


class Console:
    """Forward code to an interactive Rebimboca shell."""

    def __init__(self):
        import rebimboca

        startup = Path(rebimboca.__file__).with_name("__main__.py")
        env = dict(os.environ)
        env["PYTHONSTARTUP"] = str(startup)
        env["PYTHONIOENCODING"] = "utf-8"
        self._process = subprocess.Popen(
            [sys.executable, "-q", "-m", "asyncio"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            env=env,
        )
        self._lines = queue.Queue()
        self._lock = threading.Lock()
        self._reader = threading.Thread(target=self._read, daemon=True)
        self._reader.start()

    def _read(self):
        for line in self._process.stdout:
            self._lines.put(line)
        self._lines.put(None)

    def execute(self, code):
        """Run code in the child shell and return its printed output."""
        sentinel = f"@@REBIMBOCA_{id(code)}@@"
        with self._lock:
            if self._process.poll() is not None:
                raise RuntimeError("Rebimboca console is closed")
            self._process.stdin.write(f"exec({code!r})\n")
            self._process.stdin.write(f"print({sentinel!r})\n")
            self._process.stdin.flush()
            output = []
            while True:
                line = self._lines.get()
                if line is None:
                    raise RuntimeError("Rebimboca console exited")
                if sentinel in line:
                    break
                output.append(line)
            return "".join(output)

    def close(self):
        """Close the child shell and wait briefly for it to exit."""
        if self._process.poll() is None:
            self._process.stdin.close()
            try:
                self._process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._process.terminate()


def make_handler(console):
    """Build the HTTP handler bound to one console."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/health":
                self._respond(200, "ok")
            else:
                self._respond(404, "not found")

        def do_POST(self):
            if self.path != "/exec":
                self._respond(404, "not found")
                return
            length = int(self.headers.get("Content-Length", "0"))
            code = self.rfile.read(length).decode("utf-8-sig")
            try:
                output = console.execute(code)
            except RuntimeError as error:
                output = f"{type(error).__name__}: {error}"
            self._respond(200, output)

        def _respond(self, status, text):
            data = text.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, format, *args):
            return

    return Handler


def main():
    """Serve console commands on localhost until interrupted."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--host", default="127.0.0.1")
    args = parser.parse_args()
    console = Console()
    server = ThreadingHTTPServer((args.host, args.port), make_handler(console))
    print(
        json.dumps({"url": f"http://{args.host}:{args.port}/exec"}),
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        console.close()


if __name__ == "__main__":
    main()
