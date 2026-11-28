"""The sales tax service, through its addresses, as a caller uses it. Spec: .fleet/features/sales-tax/spec.md.

Each test starts its own copy on a free port, with a made-up key. Set SERVICE_ADDRESS (and STATS_KEY, the
key that copy holds) to run the same tests against a copy already running, a container for instance: the
tests that need a fresh copy, or to read the log, are then skipped.
"""
import contextlib
import http.client
import io
import socket
import json
import os
import subprocess
import sys
import threading
import unittest
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import server  # noqa: E402

MADE_UP_KEY = "made-up-key-not-real"
OUTSIDE = os.environ.get("SERVICE_ADDRESS")
NOTE = ("This count is of this running copy only. It starts again at zero each time the copy starts; "
        "other copies count on their own.")


class Copy:
    """One running copy: started here, or the one at SERVICE_ADDRESS."""

    def __init__(self):
        self.log = io.StringIO()
        if OUTSIDE:
            where = urlsplit(OUTSIDE)
            self.host, self.port, self.key, self.httpd = where.hostname, where.port, os.environ["STATS_KEY"], None
            return
        self.httpd = server.make_server(MADE_UP_KEY, "made-up-commit", port=0, host="127.0.0.1")
        self.host, self.port, self.key = "127.0.0.1", self.httpd.server_address[1], MADE_UP_KEY
        self.thread = threading.Thread(target=self.httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.redirect = contextlib.redirect_stderr(self.log)
        self.redirect.__enter__()
        self.thread.start()

    def stop(self):
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.redirect.__exit__(None, None, None)

    def ask(self, path, method="GET", headers=None, body=None):
        link = http.client.HTTPConnection(self.host, self.port, timeout=10)
        link.request(method, path, body=body, headers=headers or {})
        reply = link.getresponse()
        raw = reply.read()
        link.close()
        data = json.loads(raw) if raw else None
        return reply.status, data, reply

    def tax(self, amount=None, province=None):
        parts = []
        if province is not None:
            parts.append(f"province={province}")
        if amount is not None:
            parts.append(f"amount={amount}")
        return self.form("&".join(parts))

    def form(self, body, path="/tax", headers=None):
        """A calculation as a browser's form sends it: POST, the amount in the body, never in the address."""
        return self.ask(path, method="POST", body=body.encode(),
                        headers={"Content-Type": "application/x-www-form-urlencoded", **(headers or {})})

    def raw(self, request):
        """Bytes sent as they are, for what http.client will not send; the status line read back."""
        with socket.create_connection((self.host, self.port), timeout=10) as link:
            link.sendall(request)
            seen = b""
            while chunk := link.recv(4000):
                seen += chunk
        head, _, body = seen.partition(b"\r\n\r\n")
        return int(head.split()[1]), json.loads(body) if body else None

    def count(self, key=None):
        return self.ask("/count", headers={"Authorization": f"Bearer {key}"} if key is not None else {})


class WithACopy(unittest.TestCase):
    def setUp(self):
        self.copy = Copy()

    def tearDown(self):
        self.copy.stop()

    def counted(self):
        status, data, _ = self.copy.count(self.copy.key)
        self.assertEqual(status, 200)
        return data["calculations"]

    def assertRefused(self, reply, status=400, says=None):
        code, data, _ = reply
        self.assertEqual(code, status)
        self.assertEqual(list(data), ["error"])          # a plain message, and no tax
        if says:
            self.assertIn(says, data["error"])


def line(tax, rate, amount):
    return {"tax": tax, "rate": rate, "amount": amount}


# For 100.00, from FR1's table.
TABLE = {
    "AB": ([line("GST", "5%", "5.00")], "105.00"),
    "NT": ([line("GST", "5%", "5.00")], "105.00"),
    "NU": ([line("GST", "5%", "5.00")], "105.00"),
    "YT": ([line("GST", "5%", "5.00")], "105.00"),
    "BC": ([line("GST", "5%", "5.00"), line("PST", "7%", "7.00")], "112.00"),
    "MB": ([line("GST", "5%", "5.00"), line("PST", "7%", "7.00")], "112.00"),
    "SK": ([line("GST", "5%", "5.00"), line("PST", "6%", "6.00")], "111.00"),
    "QC": ([line("GST", "5%", "5.00"), line("QST", "9.975%", "9.98")], "114.98"),
    "ON": ([line("HST", "13%", "13.00")], "113.00"),
    "NS": ([line("HST", "14%", "14.00")], "114.00"),
    "NB": ([line("HST", "15%", "15.00")], "115.00"),
    "NL": ([line("HST", "15%", "15.00")], "115.00"),
    "PE": ([line("HST", "15%", "15.00")], "115.00"),
}


class US1TheTaxOfAnAmount(WithACopy):
    def test_100_in_qc_gives_gst_and_qst_and_114_98(self):
        status, data, _ = self.copy.tax("100.00", "QC")
        self.assertEqual(status, 200)
        self.assertEqual(data, {"amount": "100.00", "province": "QC",
                                "lines": [line("GST", "5%", "5.00"), line("QST", "9.975%", "9.98")],
                                "total": "114.98", "rates_from": "2026-11-28"})

    def test_100_in_on_gives_hst_13(self):
        status, data, _ = self.copy.tax("100.00", "ON")
        self.assertEqual((status, data["lines"], data["total"]), (200, [line("HST", "13%", "13.00")], "113.00"))

    def test_each_of_the_13_codes_matches_the_table(self):
        for code, (lines, total) in TABLE.items():
            with self.subTest(code=code):
                status, data, _ = self.copy.tax("100.00", code)
                self.assertEqual(status, 200)
                self.assertEqual((data["province"], data["lines"], data["total"]), (code, lines, total))

    def test_exactly_13_codes(self):
        self.assertEqual(len(TABLE), 13)
        self.assertRefused(self.copy.tax("100.00", "CA"), says="province is not known")

    def test_0_in_bc_gives_zero_lines(self):
        status, data, _ = self.copy.tax("0", "BC")
        self.assertEqual(status, 200)
        self.assertEqual((data["amount"], data["lines"], data["total"]),
                         ("0.00", [line("GST", "5%", "0.00"), line("PST", "7%", "0.00")], "0.00"))

    def test_lower_case_code_gives_the_same_answer(self):
        self.assertEqual(self.copy.tax("100.00", "qc")[1], self.copy.tax("100.00", "QC")[1])
        self.assertEqual(self.copy.tax("100.00", "Qc")[1]["province"], "QC")

    def test_unknown_code_is_refused(self):
        self.assertRefused(self.copy.tax("100.00", "XX"), says="province is not known")

    def test_missing_code_is_refused(self):
        self.assertRefused(self.copy.tax("100.00"), says="province is missing")
        self.assertRefused(self.copy.tax("100.00", ""), says="province is missing")

    def test_missing_amount_is_refused(self):
        self.assertRefused(self.copy.tax(province="QC"), says="amount is missing")
        self.assertRefused(self.copy.tax("", "QC"), says="amount is missing")

    def test_amounts_not_written_as_digits_and_one_dot_are_refused(self):
        for amount in ["ten", "-5", "10.123", "1%20000", "1,000", "+5", "100.", ".5", "1.2.3", "%20100",
                       "1e3", "%D9%A1%D9%A0%D9%A0", "0x10", "NaN", "Infinity"]:
            with self.subTest(amount=amount):
                self.assertRefused(self.copy.tax(amount, "QC"), says="digits and at most one dot")

    def test_amount_past_the_cap_is_refused(self):
        self.assertRefused(self.copy.tax("1000000000", "QC"), says="at most 999999999.99")
        self.assertRefused(self.copy.tax("999999999.991", "QC"))

    def test_the_largest_amount_is_answered(self):
        status, data, _ = self.copy.tax("999999999.99", "QC")
        self.assertEqual(status, 200)
        # GST 49999999.9995 -> 50000000.00; QST 99749999.999 -> 99750000.00
        self.assertEqual(data["lines"], [line("GST", "5%", "50000000.00"), line("QST", "9.975%", "99750000.00")])
        self.assertEqual(data["total"], "1149749999.99")

    def test_one_decimal_or_none_is_read_as_cents(self):
        self.assertEqual(self.copy.tax("100.5", "ON")[1]["amount"], "100.50")
        self.assertEqual(self.copy.tax("100", "ON")[1]["amount"], "100.00")
        self.assertEqual(self.copy.tax("100.5", "ON")[1]["total"], "113.57")    # 13.065 -> 13.07

    def test_half_a_cent_rounds_up(self):
        status, data, _ = self.copy.tax("0.10", "QC")
        self.assertEqual(data["lines"], [line("GST", "5%", "0.01"), line("QST", "9.975%", "0.01")])
        self.assertEqual(data["total"], "0.12")

    def test_qst_is_on_the_amount_before_tax(self):
        # 9.975% of 200.00 is 19.95; on the amount with GST (210.00) it would be 20.95.
        self.assertEqual(self.copy.tax("200", "QC")[1]["lines"][1]["amount"], "19.95")

    def test_amount_given_twice_is_refused(self):
        self.assertRefused(self.copy.form("province=QC&amount=1&amount=2"), says="Give amount once")

    def test_province_given_twice_is_refused(self):
        self.assertRefused(self.copy.form("province=QC&amount=1&province=ON"), says="Give province once")
        self.assertRefused(self.copy.form("province=QC&amount=1&province=QC"), says="Give province once")

    def test_a_body_length_that_is_not_digits_is_refused(self):
        for size in [b"ten", b"-5", b"1e3", b"+12", b"\xd9\xa1\xd9\xa2", b"\xb2"]:   # \xb2 is "²": isdigit()
            with self.subTest(size=size):
                status, data = self.copy.raw(b"POST /tax HTTP/1.1\r\nHost: x\r\nContent-Type: "
                                             b"application/x-www-form-urlencoded\r\nContent-Length: " + size +
                                             b"\r\nConnection: close\r\n\r\namount=1&province=QC")
                self.assertEqual((status, list(data)), (400, ["error"]))

    def test_risk_an_amount_in_the_address_is_never_calculated(self):
        before = self.counted()
        for method, path, body in [("GET", "/tax?amount=100.00&province=QC", None),
                                   ("HEAD", "/tax?amount=100.00&province=QC", None),
                                   ("GET", "/tax", None),
                                   ("POST", "/tax?amount=100.00&province=QC", b""),
                                   ("POST", "/tax?amount=100.00&province=QC", b"amount=100.00&province=QC"),
                                   ("POST", "/tax?province=QC", b"amount=100.00"),
                                   ("POST", "/tax?", b"amount=100.00&province=QC")]:
            with self.subTest(method=method, path=path):
                status, data, _ = self.copy.ask(path, method=method, body=body, headers={
                    "Content-Type": "application/x-www-form-urlencoded"} if body is not None else {})
                self.assertIn(status, (400, 405))
                if method != "HEAD":
                    self.assertEqual(list(data), ["error"])
                    self.assertIn("in the body", data["error"])
        self.assertEqual(self.counted(), before)

    def test_get_tax_says_to_send_the_amount_in_the_body(self):
        status, data, reply = self.copy.ask("/tax?amount=100.00&province=QC")
        self.assertEqual(status, 405)
        self.assertEqual(data["error"], "Send the amount in the body, never in the address: a calculation is "
                                        "asked with POST /tax and a form body (amount, province), "
                                        "like amount=100.00&province=QC.")
        self.assertEqual(reply.getheader("Allow"), "POST, OPTIONS")

    def test_a_body_of_another_kind_is_refused(self):
        for kind in ["application/json", "text/plain", "multipart/form-data; boundary=x"]:
            with self.subTest(kind=kind):
                self.assertRefused(self.copy.ask("/tax", method="POST", body=b"amount=100&province=QC",
                                                 headers={"Content-Type": kind}), status=415, says="form")
        self.assertRefused(self.copy.ask("/tax", method="POST", body=b"amount=\xff&province=QC",
                                         headers={"Content-Type": "application/x-www-form-urlencoded"}),
                           says="UTF-8")

    def test_a_form_with_a_charset_or_no_type_is_read(self):
        for headers in [{"Content-Type": "application/x-www-form-urlencoded;charset=UTF-8"}, {}]:
            with self.subTest(headers=headers):
                status, data, _ = self.copy.ask("/tax", method="POST", body=b"amount=100.00&province=QC",
                                                headers=headers)
                self.assertEqual((status, data["total"]), (200, "114.98"))

    def test_an_address_the_service_does_not_have_answers_not_found_in_the_same_form(self):
        self.assertRefused(self.copy.form("amount=100&province=QC", path="/taxes"), status=404, says="Not found")
        self.assertRefused(self.copy.ask("/"), status=404, says="Not found")

    def test_another_method_is_refused_in_the_same_form(self):
        self.assertRefused(self.copy.ask("/tax", method="PUT", body=b"amount=100&province=QC"), status=405)
        self.assertRefused(self.copy.ask("/tax", method="PROPFIND"), status=405)
        self.assertRefused(self.copy.form("amount=100&province=QC", path="/version"), status=405)
        self.assertRefused(self.copy.form("amount=100&province=QC", path="/count"), status=405)

    def test_risk_too_long_an_address_is_refused(self):
        self.assertRefused(self.copy.form("amount=1&province=QC", path="/tax?pad=" + "x" * 2000), status=414,
                           says="too long")
        self.assertRefused(self.copy.ask("/version?pad=" + "x" * 2000), status=414)

    def test_risk_too_long_a_body_is_refused(self):
        self.assertRefused(self.copy.tax("1" + "0" * 2000, "QC"), status=413, says="too long")
        self.assertRefused(self.copy.form("amount=100&province=QC&pad=" + "x" * 1980), status=413)
        status, data, _ = self.copy.form("amount=100&province=QC&pad=" + "x" * 1970)   # 2000 exactly
        self.assertEqual(status, 200)

    def test_the_version_page_names_the_commit(self):
        status, data, _ = self.copy.ask("/version")
        self.assertEqual(status, 200)
        self.assertEqual(data["commit"], os.environ.get("COMMIT", "made-up-commit"))


class US2FromAVisitorsBrowser(WithACopy):
    def test_any_other_address_may_read_the_answer(self):
        status, data, reply = self.copy.form("amount=100.00&province=QC",
                                             headers={"Origin": "https://quote.example.test"})
        self.assertEqual((status, data["total"]), (200, "114.98"))
        self.assertEqual(reply.getheader("Access-Control-Allow-Origin"), "*")

    def test_a_refusal_can_be_read_too(self):
        _, _, reply = self.copy.form("amount=ten&province=QC", headers={"Origin": "https://example.test"})
        self.assertEqual(reply.getheader("Access-Control-Allow-Origin"), "*")

    def test_a_preflight_is_answered(self):
        status, _, reply = self.copy.ask("/tax", method="OPTIONS",
                                         headers={"Origin": "https://example.test",
                                                  "Access-Control-Request-Method": "POST"})
        self.assertEqual(status, 204)
        self.assertEqual(reply.getheader("Access-Control-Allow-Origin"), "*")
        self.assertIn("POST", reply.getheader("Access-Control-Allow-Methods"))


class US3TheCount(WithACopy):
    def test_three_calculations_then_the_count(self):
        if OUTSIDE:
            self.skipTest("needs a copy that just started")
        for code in ("QC", "ON", "BC"):
            self.assertEqual(self.copy.tax("100", code)[0], 200)
        status, data, reply = self.copy.count(self.copy.key)
        self.assertEqual(status, 200)
        self.assertEqual(data["calculations"], 3)
        self.assertEqual(data["note"], NOTE)
        self.assertRegex(data["started"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertEqual(reply.getheader("Cache-Control"), "no-store")

    def test_refused_calls_are_not_counted(self):
        before = self.counted()
        self.copy.tax("100", "QC")
        self.copy.tax("ten", "QC")
        self.copy.tax("100", "XX")
        self.copy.ask("/nowhere")
        self.copy.form("amount=100&province=QC&pad=" + "x" * 2000)
        self.copy.ask("/tax?amount=100&province=QC")
        self.assertEqual(self.counted(), before + 1)

    def test_a_head_request_is_never_counted(self):
        before = self.counted()
        for path in ["/tax", "/tax?amount=100&province=QC", "/version", "/count"]:
            self.copy.ask(path, method="HEAD")
        self.assertEqual(self.counted(), before)

    def test_risk_no_key_is_refused_and_shows_no_number(self):
        self.copy.tax("100", "QC")
        self.assertRefused(self.copy.count(), status=401, says="needs the key")

    def test_risk_a_wrong_key_is_refused_and_shows_no_number(self):
        self.copy.tax("100", "QC")
        for header in [f"Bearer {self.copy.key}x", f"Bearer {self.copy.key[:-1]}", "Bearer ", self.copy.key,
                       f"Basic {self.copy.key}", f"bearer {self.copy.key}", "Bearer " + "x" * 3000]:
            with self.subTest(header=header[:30]):
                self.assertRefused(self.copy.ask("/count", headers={"Authorization": header}), status=401)

    def test_the_count_is_never_cached(self):
        _, _, reply = self.copy.count(self.copy.key)
        self.assertEqual(reply.getheader("Cache-Control"), "no-store")
        _, _, reply = self.copy.count("wrong")
        self.assertEqual(reply.getheader("Cache-Control"), "no-store")

    def test_risk_the_key_is_never_in_an_answer(self):
        for method, path in [("GET", "/count"), ("GET", "/version"), ("POST", "/tax"), ("GET", "/tax"),
                             ("GET", "/nowhere")]:
            for key in [self.copy.key, "wrong"]:
                link = http.client.HTTPConnection(self.copy.host, self.copy.port, timeout=10)
                link.request(method, path, body=b"amount=1&province=QC" if method == "POST" else None,
                             headers={"Authorization": f"Bearer {key}",
                                      "Content-Type": "application/x-www-form-urlencoded"})
                reply = link.getresponse()
                seen = reply.read().decode() + str(reply.getheaders())
                link.close()
                self.assertNotIn(self.copy.key, seen)


class US3ACopyThatStartsAgain(unittest.TestCase):
    @unittest.skipIf(OUTSIDE, "starts its own copies")
    def test_a_new_copy_starts_at_zero_with_its_own_start_time(self):
        first = Copy()
        try:
            first.tax("100", "QC")
            started = first.count(first.key)[1]["started"]
        finally:
            first.stop()
        import time
        time.sleep(1.1)
        second = Copy()
        try:
            data = second.count(second.key)[1]
            self.assertEqual(data["calculations"], 0)
            self.assertGreater(data["started"], started)
        finally:
            second.stop()


class TheLog(WithACopy):
    @unittest.skipIf(OUTSIDE, "reads the log of its own copy")
    def test_risk_the_log_holds_no_amount_and_no_key(self):
        self.copy.tax("4321.98", "QC")
        self.copy.tax("8765.4x", "QC")
        self.copy.count(self.copy.key)
        self.copy.count(self.copy.key + "x")
        self.copy.form("amount=5555.55&province=QC&pad=" + "x" * 2000)
        self.copy.ask("/tax?amount=6666.66&province=QC&" + "y" * 70000)          # past http.server's own cap
        self.copy.ask("/tax?amount=7777.77", method="PROPFIND")
        self.copy.ask("/tax?amount=1111.11&province=QC")
        self.copy.form("amount=9999.11&province=QC", path="/tax?amount=9999.22")
        self.copy.ask("/tax", method="POST", body=b"amount=4444.44&province=QC", headers={"Content-Type": "text/plain"})
        for raw in [b"GET /tax?amount=3333.33 HTTP/1.1 extra\r\n\r\n", b"GET /tax?amount=2222.22 HTTP/9.9\r\n\r\n"]:
            with socket.create_connection((self.copy.host, self.copy.port), timeout=10) as link:
                link.sendall(raw)
                self.assertIn(b"The request", link.recv(4000) + link.recv(4000))
        log = self.copy.log.getvalue()
        self.assertIn("POST /tax 200", log)
        for never in ["4321", "8765", "5555", "6666", "7777", "3333", "2222", "1111", "9999", "4444",
                      "amount", MADE_UP_KEY]:
            self.assertNotIn(never, log)


class Starting(unittest.TestCase):
    @unittest.skipIf(OUTSIDE, "starts its own copy")
    def test_risk_with_no_key_the_service_does_not_start(self):
        env = {k: v for k, v in os.environ.items() if k != "STATS_KEY"}
        for value in [None, ""]:
            if value is not None:
                env["STATS_KEY"] = value
            done = subprocess.run([sys.executable, str(ROOT / "server.py")], env={**env, "PORT": "0"},
                                  capture_output=True, text=True, timeout=10)
            self.assertEqual(done.returncode, 1)
            self.assertIn("STATS_KEY is missing", done.stderr)


if __name__ == "__main__":
    unittest.main()
