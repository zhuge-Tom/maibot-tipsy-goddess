"""One private, authenticated game channel. Exchange only JSON over stdin/stdout."""

import hmac
import json
import os
import select
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

settings = json.loads(Path(__file__).with_name("relay.json").read_text("utf-8"))
key = Path(__file__).with_name("token").read_bytes().strip()
if len(key) != 64:
    raise SystemExit("Invalid token")
if os.geteuid() == 0:
    import pwd

    nobody = pwd.getpwnam("nobody")
    os.setgroups([])
    os.setgid(nobody.pw_gid)
    os.setuid(nobody.pw_uid)
os.chdir("/")


class Relay(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def handle(self):
        self.connection.settimeout(16)
        super().handle()

    def do_POST(self):
        if not hmac.compare_digest(
            self.headers.get("Authorization", "").encode(), b"Bearer " + key
        ):
            return self.send_error(403)
        if self.path != "/seat":
            return self.send_error(404)
        length = self.headers.get("Content-Length", "")
        if not length.isdecimal() or not 1 <= int(length) <= 2048:
            return self.send_error(400)
        body = json.loads(self.rfile.read(int(length)))
        if body.get("op") not in ("status", "next", "act", "start", "close"):
            return self.send_error(400)
        print(json.dumps(body, ensure_ascii=False), flush=True)
        if not select.select([sys.stdin], [], [], 21)[0]:
            raise SystemExit(1)
        response = sys.stdin.buffer.readline(65537)
        if not response.endswith(b"\n"):
            raise SystemExit(1)
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(response)))
        self.end_headers()
        self.wfile.write(response)


class Server(HTTPServer):
    def get_request(self):
        conn, addr = super().get_request()
        conn.settimeout(5)
        return conn, addr

    def handle_error(self, *args):
        pass


with Server((settings["host"], settings["port"]), Relay) as srv:
    print("TIPSY/1", flush=True)
    while True:
        fds = select.select([srv, sys.stdin], [], [], 10)[0]
        if sys.stdin in fds:
            break
        if srv in fds:
            srv.handle_request()
