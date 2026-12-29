"""Create dedicated short-lived origin credentials in a private, off-repository folder."""

import json
from pathlib import Path
import subprocess
import tempfile

HOME = Path.home() / ".samuelcox-blog"


def generate(destination):
    destination.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(dir=destination) as scratch:
        work = Path(scratch)

        def openssl(*args):
            subprocess.run(["openssl", *args], cwd=work, check=True)

        def pem(filename):
            return (work / filename).read_text()

        def issue(ca, name):
            client = ca == "clients"
            openssl("req", "-new", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256",
                    "-noenc", "-keyout", "leaf.key", "-subj", "/CN=" + name, "-out", "leaf.csr")
            extensions = "basicConstraints=critical,CA:false\nkeyUsage=critical,digitalSignature\n"
            extensions += "extendedKeyUsage=clientAuth\n" if client else (
                "extendedKeyUsage=serverAuth\nsubjectAltName=DNS:" + name + "\n"
            )
            (work / "extensions").write_text(extensions)
            openssl("x509", "-req", "-in", "leaf.csr", "-CA", ca + ".pem", "-CAkey", ca + ".key",
                    "-CAcreateserial", "-days", "90", "-extfile", "extensions", "-out", "leaf.crt")
            return {"key": pem("leaf.key"), "cert": pem("leaf.crt")}

        runtime = {}
        for ca in ("clients", "servers"):
            openssl("req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256",
                    "-noenc", "-keyout", ca + ".key", "-out", ca + ".pem", "-days", "100",
                    "-subj", "/CN=blog-" + ca, "-addext", "basicConstraints=critical,CA:true,pathlen:0",
                    "-addext", "keyUsage=critical,keyCertSign,cRLSign")
            runtime[ca] = pem(ca + ".pem")
        for role in ("reader", "publisher", "initializer", "origin"):
            runtime[role] = issue("servers", "blog-" + role)
        (destination / "runtime.json").write_text(json.dumps(runtime))
        (destination / "blog-ca.pem").write_text(runtime["servers"])
        for role in ("website", "author"):
            leaf = issue("clients", "blog-" + role)
            (destination / (role + ".pem")).write_text(leaf["cert"])
            (destination / (role + ".key")).write_text(leaf["key"])


if __name__ == "__main__":
    generate(HOME)
