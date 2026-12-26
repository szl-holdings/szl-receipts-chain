import hashlib
import http.client
import importlib.util
import json
from pathlib import Path
import shlex
import subprocess
import threading
import unittest
from http.server import ThreadingHTTPServer

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("receipts_chain_server", ROOT / "server.py")
server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(server)

class RuntimeContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join(timeout=3)

    def request(self, method, path):
        conn = http.client.HTTPConnection("127.0.0.1", self.httpd.server_port, timeout=5)
        try:
            conn.request(method, path)
            r = conn.getresponse()
            return r.status, dict(r.getheaders()), r.read()
        finally:
            conn.close()

    def test_page_and_liveness(self):
        status, headers, page = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertEqual(page, (ROOT / "index.html").read_bytes())
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        status, _, body = self.request("GET", "/healthz")
        self.assertEqual(status, 200)
        info = json.loads(body)
        self.assertEqual(info["scope"], "PROCESS_LIVENESS")
        self.assertEqual(info["dataset_reachability"], "NOT_CHECKED_BY_HEALTHZ")
        self.assertEqual(info["page_sha256"], hashlib.sha256(page).hexdigest())

    def test_referenced_assets(self):
        for name, mime in (("szl-holo-v2.css", "text/css; charset=utf-8"),
                           ("szl-holo-v2.js", "text/javascript; charset=utf-8")):
            with self.subTest(asset=name):
                expected = (ROOT / name).read_bytes()
                self.assertIn(("./" + name).encode(), (ROOT / "index.html").read_bytes())
                status, headers, body = self.request("GET", "/" + name + "?v=2")
                self.assertEqual(status, 200)
                self.assertEqual(body, expected)
                self.assertEqual(headers["Content-Type"], mime)
                self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
                status, headers, body = self.request("HEAD", "/" + name)
                self.assertEqual(status, 200)
                self.assertEqual(int(headers["Content-Length"]), len(expected))
                self.assertEqual(body, b"")

    def test_no_arbitrary_file_serving(self):
        for path in ("/server.py", "/SPACE_LOCK.json", "/Dockerfile",
                     "/../server.py", "/%2e%2e/server.py", "/unknown"):
            with self.subTest(path=path):
                status, _, _ = self.request("GET", path)
                self.assertEqual(status, 404)

    def test_receipt_index_client(self):
        subprocess.run(
            ["node", "--test", str(ROOT / ".github/tests/receipt_index.test.mjs")],
            cwd=ROOT, timeout=30, check=True,
        )

    def test_container_copies_runtime_inputs(self):
        sources = set()
        for line in (ROOT / "Dockerfile").read_text(encoding="utf-8").splitlines():
            parts = shlex.split(line)
            if parts and parts[0].upper() == "COPY":
                sources.update(parts[1:-1])
        self.assertTrue({"index.html", "server.py", "szl-holo-v2.css",
                         "szl-holo-v2.js"}.issubset(sources))

if __name__ == "__main__":
    unittest.main(verbosity=2)
