"""The sales tax service: one small web service, the standard library only.

    POST /tax, form body amount=100.00&province=QC
                                         the tax lines and the total; any website may read it. The amount
                                         is never in the address (a platform's request log keeps addresses):
                                         GET /tax, or an address with a query, is refused, never calculated
    GET /count                           how many calculations this copy answered; needs the key
                                         (header "Authorization: Bearer <key>")
    GET /version                         the commit the service was built from

Settings come from the environment: STATS_KEY (the key for the count, required: the service will not start
without it), COMMIT (the commit, fixed into the image at build time), PORT (8080 by default).
The log holds the method, the path without its query, and the status: never an amount, never the key.
Only POST /tax counts, so a HEAD or a GET is never counted as a calculation.
"""
import hmac
import json
import os
import sys
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import salestax

LONGEST = 2000          # characters: the longest address, and the longest body, the service reads
FORM = "application/x-www-form-urlencoded"
IN_THE_BODY = ("Send the amount in the body, never in the address: a calculation is asked with POST /tax "
               "and a form body (amount, province), like amount=100.00&province=QC.")
NOTE = ("This count is of this running copy only. It starts again at zero each time the copy starts; "
        "other copies count on their own.")


class Copy:
    """What one running copy knows: its key, its commit, when it started, how many calculations it answered."""

    def __init__(self, key, commit):
        if not key:
            raise ValueError("STATS_KEY is missing: the service needs the key for the count.")
        self.key = key.encode()
        self.commit = commit or "unknown"
        self.started = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        self.calculations = 0
        self.lock = threading.Lock()

    def counted(self):
        with self.lock:
            self.calculations += 1

    def holds_key(self, header):
        given = header or ""
        if not given.startswith("Bearer "):
            return False
        return hmac.compare_digest(given[len("Bearer "):].encode(), self.key)


class Handler(BaseHTTPRequestHandler):
    server_version = "sales-tax"
    sys_version = ""
    copy: Copy

    # --- answers -------------------------------------------------------------------------------------------

    def answer(self, status, body, allow=None):
        data = json.dumps(body, indent=2).encode() + b"\n"
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("X-Content-Type-Options", "nosniff")
        if allow:
            self.send_header("Allow", allow)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def refuse(self, status, message, allow=None):
        self.answer(status, {"error": message}, allow)

    def send_error(self, code, message=None, explain=None):
        """Every error of http.server itself (a malformed request, a line too long) in the same plain form."""
        words = {400: "The request is malformed.", 414: "The address is too long.",
                 431: "The request's headers are too long.", 501: "This method is not allowed."}
        self.close_connection = True
        self.refuse(405 if code == 501 else code, words.get(code, "The request was refused."))

    # --- the log: never the query (it holds the amount), never a header (one holds the key) -----------------

    def log_request(self, code="-", size="-"):
        path = urlsplit(getattr(self, "path", "") or "").path[:100]
        sys.stderr.write(f"{self.command or '-'} {path} {code}\n")

    def log_error(self, *args):
        pass                        # its text can quote the request line, query included: log_request is enough

    # --- routes --------------------------------------------------------------------------------------------

    def body(self):
        """The request's body, at most LONGEST characters, or None once a refusal is sent."""
        if len(self.path) > LONGEST:
            self.refuse(414, f"The address is too long: at most {LONGEST} characters.")
            return None
        if self.headers.get("Transfer-Encoding"):
            self.close_connection = True
            self.refuse(411, "Send the body with a Content-Length.")
            return None
        size = self.headers.get("Content-Length")
        if size is None:
            return b""
        if not (size.isascii() and size.isdigit()):
            self.close_connection = True
            self.refuse(400, "The request is malformed.")
            return None
        if int(size) > LONGEST:
            self.close_connection = True
            self.refuse(413, f"The request is too long: at most {LONGEST} characters.")
            return None
        return self.rfile.read(int(size))

    def do_GET(self):
        if self.body() is None:
            return
        where = urlsplit(self.path)
        if where.path == "/tax":
            return self.refuse(405, IN_THE_BODY, allow="POST, OPTIONS")
        if where.path == "/count":
            return self.count()
        if where.path == "/version":
            return self.answer(200, {"commit": self.copy.commit})
        return self.refuse(404, "Not found: this service answers POST /tax, GET /count and GET /version.")

    do_HEAD = do_GET

    def do_POST(self):
        body = self.body()
        if body is None:
            return
        where = urlsplit(self.path)
        if where.path != "/tax":
            if where.path in ("/count", "/version"):
                return self.not_allowed()
            return self.refuse(404, "Not found: this service answers POST /tax, GET /count and GET /version.")
        if where.query or self.path.endswith("?"):
            return self.refuse(400, IN_THE_BODY)
        kind = (self.headers.get("Content-Type") or FORM).split(";")[0].strip().lower()
        if kind != FORM:
            return self.refuse(415, f"Send the body as {FORM}, like amount=100.00&province=QC.")
        try:
            text = body.decode("utf-8")
        except UnicodeDecodeError:
            return self.refuse(400, "The body must be UTF-8 text, like amount=100.00&province=QC.")
        self.tax(text)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST")
        self.send_header("Access-Control-Max-Age", "86400")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def not_allowed(self):
        self.close_connection = True
        self.refuse(405, "This method is not allowed here: POST /tax, GET /count, GET /version.")

    do_PUT = do_PATCH = do_DELETE = not_allowed

    def tax(self, query):
        asked = parse_qs(query, keep_blank_values=True)
        for name in ("amount", "province"):
            if len(asked.get(name, [])) > 1:
                return self.refuse(400, f"Give {name} once.")
        try:
            body = salestax.calculate(asked.get("amount", [None])[0], asked.get("province", [None])[0])
        except salestax.Refused as refused:
            return self.refuse(400, str(refused))
        self.copy.counted()
        self.answer(200, body)

    def count(self):
        if not self.copy.holds_key(self.headers.get("Authorization")):
            return self.refuse(401, "The count needs the key: send the header Authorization: Bearer <key>.")
        with self.copy.lock:
            seen = self.copy.calculations
        self.answer(200, {"calculations": seen, "started": self.copy.started, "note": NOTE})


def make_server(key, commit, port=8080, host="0.0.0.0"):
    """A running copy's server, not yet serving. Raises ValueError when the key is missing."""
    copy = Copy(key, commit)
    handler = type("CopyHandler", (Handler,), {"copy": copy})
    server = ThreadingHTTPServer((host, port), handler)
    server.daemon_threads = True
    return server


def main():
    try:
        server = make_server(os.environ.get("STATS_KEY"), os.environ.get("COMMIT"),
                             int(os.environ.get("PORT") or 8080))
    except ValueError as missing:
        sys.stderr.write(f"Not started: {missing}\n")
        return 1
    sys.stderr.write(f"Serving on port {server.server_address[1]}\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
