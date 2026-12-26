"""Check the running Space image over loopback using expected bytes from the checkout."""

import argparse
import hashlib
import http.client
import json
from pathlib import Path
import time
import unittest


class PackagedHTTP(unittest.TestCase):
    def request(self, method, path):
        conn = http.client.HTTPConnection("127.0.0.1", args.port, timeout=3)
        try:
            conn.request(method, path)
            response = conn.getresponse()
            return response.status, response.headers, response.read()
        finally:
            conn.close()

    @classmethod
    def setUpClass(cls):
        deadline = time.monotonic() + 30
        while True:
            try:
                cls().request("GET", "/healthz")
                return
            except (ConnectionError, OSError):
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.25)

    def test_bytes_types_and_error_responses(self):
        page = (args.source / "index.html").read_bytes()
        cases = [
            ("/", 200, "text/html; charset=utf-8", page),
            ("/index.html", 200, "text/html; charset=utf-8", page),
            ("/missing-asset.css", 404, "text/plain; charset=utf-8", b"File not found"),
        ]
        for filename, mime in (("szl-holo-v2.css", "text/css"), ("szl-holo-v2.js", "text/javascript")):
            self.assertIn(("./" + filename).encode(), page)
            body = (args.source / filename).read_bytes()
            for suffix in ("", "?v=2"):
                cases.append(("/" + filename + suffix, 200, mime + "; charset=utf-8", body))
        for path, code, mime, expected in cases:
            for method in ("GET", "HEAD"):
                with self.subTest(path=path, method=method):
                    status, headers, actual = self.request(method, path)
                    self.assertEqual(status, code)
                    self.assertEqual(headers.get("Content-Type"), mime)
                    self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")
                    self.assertEqual(headers.get("Content-Length"), str(len(expected)))
                    self.assertEqual(actual, expected if method == "GET" else b"")

    def test_liveness_matches_served_page(self):
        expected = (args.source / "index.html").read_bytes()
        status, headers, body = self.request("GET", "/healthz")
        self.assertEqual(status, 200)
        self.assertEqual(headers.get_content_type(), "application/json")
        self.assertEqual(headers.get("Cache-Control"), "no-store")
        self.assertEqual(headers.get("Content-Length"), str(len(body)))
        payload = json.loads(body)
        self.assertEqual(payload["scope"], "PROCESS_LIVENESS")
        self.assertEqual(payload["dataset_reachability"], "NOT_CHECKED_BY_HEALTHZ")
        self.assertEqual(payload["page_sha256"], hashlib.sha256(expected).hexdigest())
        self.assertEqual(payload["page_bytes"], len(expected))
        status, headers, body = self.request("HEAD", "/healthz")
        self.assertEqual(status, 200)
        self.assertEqual(headers.get_content_type(), "application/json")
        self.assertEqual(body, b"")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("port", type=int)
    parser.add_argument("--source", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    unittest.main(argv=["packaged_http"], verbosity=2)
