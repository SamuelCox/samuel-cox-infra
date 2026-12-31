"""Run the promoted routing contract in an isolated network, never against production."""
import concurrent.futures
import http.client
import json
import os
from pathlib import Path
import runpy
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import uuid

ROOT = Path(__file__).resolve().parent.parent
FILES = ROOT / "tofu/digitalocean/website/files"
BASE = "/api/v1/blogs"
SOURCE = "b959fa3e86eb133318271f468a15f66215e69d097099e3e4fd336251d194425a"


def image(work):
    digest = (ROOT / "blog/image.txt").read_text().strip()
    if os.getenv("GITHUB_ACTIONS"):
        return "ghcr.io/samuelcox/blog-service@" + digest
    if digest != "sha256:18aec3e629f1d763a2482d782518c2eb62a704a9de4ff2153489b3b8b0f9ebf4":
        raise ValueError("Update the test source revision for this release")
    source = Path(os.getenv("BLOG_SOURCE", ROOT.parent / "blog-service"))
    archive = work / "source.tar"
    subprocess.run(["git", "-C", source, "archive", "-o", archive, SOURCE], check=True)
    tag = "infra-blog-test:" + SOURCE
    with archive.open("rb") as stream:
        subprocess.run(["docker", "build", "-q", "-t", tag, "-"], stdin=stream, check=True)
    return tag


def configure(work):
    keys = work / "keys"
    runpy.run_path(str(ROOT / "scripts/blog-tls.py"))["generate"](keys)
    tls = json.loads((keys / "runtime.json").read_text())
    (keys / "runtime.json").unlink()
    for role in ("origin", "reader", "publisher"):
        name = "tls" if role == "origin" else role
        for ext, field in (("crt", "cert"), ("key", "key")):
            (keys / f"{name}.{ext}").write_text(tls[role][field])
    for ca in ("servers", "clients"):
        (keys / (ca + ".pem")).write_text(tls[ca])
    subprocess.run(["openssl", "genrsa", "-out", work / "signing.key", "2048"], check=True)
    subprocess.run(["openssl", "rsa", "-in", work / "signing.key", "-pubout",
                    "-out", keys / "signing.pem"], check=True)
    keys.chmod(0o755)
    origin = (ROOT / "blog/nginx.conf").read_text()
    for role, addr in runpy.run_path(str(ROOT / "blog/install.py"))["ADDRESSES"].items():
        origin = origin.replace(addr + ":8443", role + ":8443")
    origin = origin.replace("BLOG_PRIVATE_IP", "0.0.0.0").replace("WEBSITE_PRIVATE_IP", "all")
    # Terminate TLS for the isolated, single-node search fixture.
    (work / "origin.conf").write_text(origin + """
server {
    listen 9443 ssl;
    ssl_certificate /etc/blog/tls.crt;
    ssl_certificate_key /etc/blog/tls.key;
    location / { proxy_pass http://search:9200; }
}
""")
    caddy = (FILES / "Caddyfile").read_text()
    (work / "Caddyfile").write_text("blog-origin {\n\ttls /keys/tls.crt /keys/tls.key\n" +
                                   caddy[caddy.index("\tencode"):])
    upstream = (FILES / "blog-private.caddy.example").read_text().replace("10.0.0.10", "blog-origin")
    (work / "upstream").write_text(upstream.replace("/etc/caddy/blog-", "/keys/blog-")
                                   .replace("/keys/blog-client.", "/keys/website."))
    shutil.copy(ROOT / "scripts/blog-e2e.yaml", work / "compose.yaml")


def exercise(keys, public, private):
    contexts = {}
    for role in ("website", "author", None):
        ctx = ssl.create_default_context(cafile=str(keys / "servers.pem"))
        if role:
            ctx.load_cert_chain(keys / (role + ".pem"), keys / (role + ".key"))
        contexts[role] = ctx

    def request(host=public, method="GET", path=BASE, client=None, headers=None):
        with socket.create_connection((host, 443), timeout=6) as raw:
            with contexts[client].wrap_socket(raw, server_hostname="blog-origin") as sock:
                conn = http.client.HTTPSConnection("blog-origin")
                conn.sock = sock
                conn.request(method, path, headers=headers or {})
                with conn.getresponse() as response:
                    return response.status, response.read()

    def check(expected, *args, **kwargs):
        code, body = request(*args, **kwargs)
        if code != expected:
            raise AssertionError((args, kwargs, expected, code, body[:250]))
        return body

    deadline = time.monotonic() + 150
    while True:
        try:
            result = request()
            if result[0] == 200:
                break
        except OSError as exc:
            result = str(exc)
        if time.monotonic() >= deadline:
            raise RuntimeError(f"Stack did not become ready: {result}")
        time.sleep(1)
    for path in (BASE, BASE + "/search?q=test"):
        if json.loads(check(200, path=path)) != {"items": []}:
            raise AssertionError("Expected a fresh empty index")
    missing = BASE + "/00000000-0000-4000-8000-000000000001"
    if json.loads(check(404, path=missing))["status"] != 404:
        raise AssertionError("Expected the service's missing-document response")
    for method in ("POST", "PUT"):
        check(404, public, method)
    check(404, path="/api/v1/health/ready")
    check(404, path="/health/ready")
    check(400, private)
    check(403, private, "POST", client="website", headers={"Authorization": "Bearer test"})
    check(401, private, "POST", client="author")
    check(403, private, "PUT", client="author")
    print("Public reads, missing ID, blocked writes, mTLS and JWT checks passed", flush=True)
    with concurrent.futures.ThreadPoolExecutor(12) as pool:
        codes = list(pool.map(lambda _: request(path=BASE + "/search?q=test")[0], range(48)))
    if set(codes) != {200, 429}:
        raise AssertionError(f"Expected bounded reads, got {codes}")
    check(401, private, "POST", client="author")
    print("Read throttling and publisher isolation passed")


def main():
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        os.environ["TEST_IMAGE"] = image(work)
        configure(work)
        subprocess.run([sys.executable, ROOT / "scripts/test-blog.py", "BlogTest.test_public_egress_budget"], check=True)
        compose = ["docker", "compose", "-p", "blogtest-" + uuid.uuid4().hex[:12],
                   "-f", work / "compose.yaml"]

        shutil.copy(__file__, work / "test.py")
        try:
            subprocess.run([*compose, "run", "--rm", "tests"], check=True, timeout=600)
        except Exception:
            subprocess.run([*compose, "logs", "--tail=6"])
            raise
        finally:
            subprocess.run([*compose, "down", "-v", "-t", "1"], check=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["--client"]:
        exercise(Path("/keys"), "website", "blog-origin")
    else:
        main()
