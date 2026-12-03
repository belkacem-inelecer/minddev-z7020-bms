import argparse
import hmac
import json
import os
import sys
from collections import deque
from pathlib import Path
from time import monotonic, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock
from urllib.request import Request, urlopen


def serve(host, port, token):
    session = {"sample": None, "ack": None}
    lock = Lock()
    history = deque(maxlen=300)
    started = monotonic()

    class Relay(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            # pythonw launches without a standard error stream.
            if sys.stderr is not None:
                super().log_message(format, *args)

        def respond(self, status, value):
            body = json.dumps(value).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def authorized(self):
            expected = ("Bearer " + token).encode()
            supplied = self.headers.get("Authorization", "").encode()
            if hmac.compare_digest(supplied, expected):
                return True
            self.respond(401, {"error": "Unauthorized"})
            return False

        def do_GET(self):
            if self.path in ("/dashboard", "/telemetry"):
                if self.headers.get("Host", "").split(":")[0] not in ("127.0.0.1", "localhost"):
                    return self.respond(404, {"error": "Open this page on the relay PC"})
                if self.path == "/dashboard":
                    body = Path(__file__).with_name("bms_dashboard.html").read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if not self.authorized():
                    return
                with lock:
                    events = list(history)
                return self.respond(200, {"samples": events, "now": time()})
            if not self.authorized():
                return
            key = self.path.removeprefix("/")
            with lock:
                value = session.get(key)
            if key not in session:
                return self.respond(404, {"error": "Unknown endpoint"})
            self.respond(200, {key: value})

        def do_POST(self):
            if not self.authorized():
                return
            key = self.path.removeprefix("/")
            if key not in session:
                return self.respond(404, {"error": "Unknown endpoint"})
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 16384:
                    raise ValueError()
                value = json.loads(self.rfile.read(size))
                if not isinstance(value, dict) or type(value.get("id")) is not int or value["id"] < 1:
                    raise ValueError()
                if key == "sample":
                    for field in ("battery_mv", "current_ma", "ntc_uv"):
                        if type(value.get(field)) is not int:
                            raise ValueError()
                    if not 0 <= value["ntc_uv"] < 2**22:
                        raise ValueError()
                elif value.get("status") != "received":
                    raise ValueError()
            except (ValueError, UnicodeError):
                return self.respond(400, {"error": "Invalid payload"})
            with lock:
                if key == "sample":
                    if session["sample"] != value:
                        session.update(sample=value, ack=None)
                elif session["sample"] and session["sample"]["id"] == value["id"]:
                    if session["ack"] is None and "board_reply" in value:
                        history.append({
                            "sample": session["sample"],
                            "reply": value,
                            "seconds": monotonic() - started,
                            "received_at": time(),
                        })
                    session["ack"] = value
                else:
                    return self.respond(409, {"error": "Sample ID does not match"})
            self.respond(200, {key: value})

    return ThreadingHTTPServer((host, port), Relay)


def request(base, token, route, payload=None):
    headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}
    body = None if payload is None else json.dumps(payload).encode()
    with urlopen(Request(base.rstrip("/") + "/" + route, body, headers), timeout=5) as response:
        return json.load(response)[route]


def acknowledge(base, token):
    sample = request(base, token, "sample")
    if sample is None:
        raise SystemExit("No sample is waiting. Post one from MATLAB first.")
    reply = request(base, token, "ack", {"id": sample["id"], "status": "received"})
    print(f"Received {sample}; returned {reply}")
    return reply


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["serve", "acknowledge"])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=int(os.getenv("PORT", "8080")))
    parser.add_argument("--url", default="http://127.0.0.1:8080")
    args = parser.parse_args()
    token = os.environ.get("BMS_RELAY_TOKEN")
    if not token:
        parser.error("Set BMS_RELAY_TOKEN.")
    if args.mode == "serve":
        with serve(args.host, args.port, token) as server:
            server.serve_forever()
    else:
        acknowledge(args.url, token)


if __name__ == "__main__":
    main()

