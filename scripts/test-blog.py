"""Exercise the private TLS proxy with two local HTTPS test backends."""

import http.server
import json
from pathlib import Path
import re
import runpy
import shutil
import socket
import ssl
import subprocess
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
BLOG = HERE.parent / "blog"
install = runpy.run_path(str(BLOG / "install.py"))


class Backend(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(f"{self.server.role} {self.command} {self.path} {self.headers.get('Authorization')}".encode())

    do_POST = do_GET

    def log_message(self, *args):
        pass


class BlogTest(unittest.TestCase):
    def test_public_egress_budget(self):
        unit = (HERE.parent / "edge/public-egress.service").read_text()
        rate = re.search(r"^ExecStart=/usr/sbin/tc qdisc replace dev eth0 root handle 7: "
                         r"tbf rate (\d+)kbit burst 256kb latency 300ms$", unit, re.M)
        self.assertIsNotNone(rate)
        month = int(rate[1]) * 1000 * 31 * 86400 // 8 + 256 * 1024
        self.assertGreater(month, 0)
        self.assertLess(month, 800 * 1024**3)

    def test_release(self):
        self.assertRegex(install["image_ref"](), r"^ghcr.io/samuelcox/blog-service@sha256:[0-9a-f]{64}$")
        for address in ("203.0.113.10", "0.0.0.0", "127.0.0.1", "169.254.169.254", "10.1.2.3/24"):
            with self.assertRaises(ValueError):
                install["private"](address)
        self.assertEqual(install["private"]("10.1.2.3"), "10.1.2.3")

    def test_offline_image(self):
        load = install["load_image"]
        image = "sha256:" + "a" * 64
        data = {"image": install["image_ref"](), "image_id": image}
        with patch.dict(load.__globals__, run=lambda *args, **kw: subprocess.CompletedProcess(
                args, 0, "Loaded image ID: " + image + "\n")):
            self.assertEqual(load(data), image)
            for bad in ({"image": "latest"}, {"image_id": "latest"}, {"image_id": "sha256:" + "b" * 64}):
                with self.assertRaises(ValueError):
                    load(data | bad)

    def test_origin(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name) / "keys"
        runpy.run_path(str(HERE / "blog-tls.py"))["generate"](folder)
        tls = json.loads((folder / "runtime.json").read_text())
        self.assertEqual(set(tls), {"clients", "servers", "origin", "reader", "publisher", "initializer"})
        for ca in ("clients", "servers"):
            (folder / (ca + ".pem")).write_text(tls[ca])
        config = (BLOG / "nginx.conf").read_text()
        for role in ("reader", "publisher", "origin"):
            cert = folder / (role + ".crt")
            key = folder / (role + ".key")
            cert.write_text(tls[role]["cert"])
            key.write_text(tls[role]["key"])
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(cert, key)
            if role == "origin":
                continue
            server = http.server.HTTPServer(("127.0.0.1", 0), Backend)
            server.role = role
            server.socket = context.wrap_socket(server.socket, server_side=True)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            config = config.replace(install["ADDRESSES"][role] + ":8443", f"127.0.0.1:{server.server_port}")
        if not shutil.which("nginx"):
            self.skipTest("nginx required for proxy requests")
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        config = config.replace("BLOG_PRIVATE_IP:443", f"127.0.0.1:{port}").replace("WEBSITE_PRIVATE_IP", "127.0.0.1")
        config = config.replace("/etc/blog/", str(folder) + "/").replace("/tls.", "/origin.")
        (folder / "nginx.conf").write_text(
            "daemon off; pid nginx.pid; error_log stderr; events {} http { access_log off; "
            "client_body_temp_path body; proxy_temp_path proxy; fastcgi_temp_path fastcgi; "
            "uwsgi_temp_path uwsgi; scgi_temp_path scgi;\n" + config + "}\n")
        nginx = subprocess.Popen(["nginx", "-e", "stderr", "-p", str(folder), "-c", str(folder / "nginx.conf")])
        self.addCleanup(nginx.wait, 5)
        self.addCleanup(nginx.terminate)
        for _ in range(40):
            if nginx.poll() is not None:
                self.fail("nginx failed to start")
            try:
                socket.create_connection(("127.0.0.1", port), timeout=1).close()
                break
            except OSError:
                time.sleep(0.05)

        def request(client, method, path):
            args = ["curl", "--silent", "--noproxy", "*", "--max-time", "4", "--cacert", folder / "servers.pem",
                    "--resolve", f"blog-origin:{port}:127.0.0.1", "-X", method, "-H", "Authorization: Bearer test",
                    "--write-out", "%{http_code}", f"https://blog-origin:{port}{path}"]
            if client:
                args.extend(["--cert", folder / (client + ".pem"), "--key", folder / (client + ".key")])
            return subprocess.check_output(args, text=True)

        base = "/api/v1/blogs"
        for path in (base, base + "/search?q=hello", base + "/01234567-89ab-cdef-0123-456789abcdef"):
            self.assertEqual(request("website", "GET", path), f"reader GET {path} None200")
        self.assertEqual(request("author", "POST", base), f"publisher POST {base} Bearer test200")
        self.assertTrue(request(None, "GET", base).endswith("400"))
        for role, method, path in (("website", "POST", base), ("author", "GET", base),
                                   ("author", "PUT", base + "/id"), ("author", "DELETE", base),
                                   ("website", "GET", "/health/ready"), ("author", "POST", base + "/search")):
            self.assertTrue(request(role, method, path).endswith("403"))


if __name__ == "__main__":
    unittest.main()
