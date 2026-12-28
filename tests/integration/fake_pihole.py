"""A loopback-only fake Pi-hole API for integration tests.

Only the HTTP endpoints used by the existing action handler are implemented.
This is not a replacement for live Pi-hole acceptance testing.
"""
import json
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import unquote

DOMAINS_PATH = "/api/domains/deny/exact"
FAKE_SID = "test-session-only"


class FakePiHole:
    def __init__(self, domains, auth_failures=0):
        self.rules = {
            domain: {
                "domain": domain,
                "type": "deny",
                "kind": "exact",
                "enabled": False,
                "comment": "Keep this comment",
                "groups": [0, 2],
            }
            for domain in domains
        }
        self.auth_failures = auth_failures
        self.auth_attempts = 0
        self.logout_count = 0
        self.writes = []


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    @property
    def fake(self):
        return self.server.fake

    def json_response(self, status, data=None):
        body = b"" if data is None else json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def read_json(self):
        return json.loads(self.rfile.read(int(self.headers["Content-Length"])))

    def authenticated(self):
        if self.headers.get("X-FTL-SID") == FAKE_SID:
            return True
        self.json_response(401, {"error": "invalid session"})
        return False

    def do_POST(self):
        if self.path != "/api/auth":
            self.json_response(404, {})
            return
        self.fake.auth_attempts += 1
        password = self.read_json().get("password")
        if self.fake.auth_failures:
            self.fake.auth_failures -= 1
            self.json_response(503, {"error": "simulated outage"})
        elif password != "fake-password":
            self.json_response(401, {"session": {"valid": False}})
        else:
            self.json_response(200, {"session": {"valid": True, "sid": FAKE_SID}})

    def do_GET(self):
        if not self.authenticated():
            return
        if self.path == DOMAINS_PATH:
            self.json_response(200, {"domains": list(self.fake.rules.values())})
        else:
            self.json_response(404, {})

    def do_PUT(self):
        if not self.authenticated():
            return
        if not self.path.startswith(DOMAINS_PATH + "/"):
            self.json_response(404, {})
            return
        domain = unquote(self.path[len(DOMAINS_PATH) + 1:])
        if domain not in self.fake.rules:
            self.json_response(404, {})
            return
        payload = self.read_json()
        if (
            payload.get("type") != "deny"
            or payload.get("kind") != "exact"
            or not isinstance(payload.get("enabled"), bool)
            or "comment" not in payload
            or "groups" not in payload
        ):
            self.json_response(400, {"error": "invalid domain update"})
            return

        self.fake.rules[domain].update(payload)
        self.fake.writes.append((domain, payload["enabled"]))
        self.json_response(200, {
            "domains": [self.fake.rules[domain]],
            "processed": {"success": [{"item": domain}], "errors": []},
        })

    def do_DELETE(self):
        if not self.authenticated():
            return
        if self.path == "/api/auth":
            self.fake.logout_count += 1
            self.json_response(204)
        else:
            self.json_response(404, {})


@contextmanager
def fake_pihole(domains, auth_failures=0):
    fake = FakePiHole(domains, auth_failures)
    # An OS-assigned port avoids collisions with local services.
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.fake = fake
    thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    try:
        yield fake, f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
