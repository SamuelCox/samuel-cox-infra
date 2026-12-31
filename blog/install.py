"""Install one promoted release on the dedicated blog Droplet. Read credentials from age."""

import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import socket
import ssl
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = Path("/etc/blog")
ADDRESSES = {"reader": "172.30.90.2", "publisher": "172.30.90.3", "initializer": "172.30.90.4"}


def run(*command, **options):
    return subprocess.run(command, text=True, check=True, **options)


def private(address):
    ip = ipaddress.IPv4Address(address)
    if not any(ip in ipaddress.IPv4Network(cidr) for cidr in
               ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
        raise ValueError("Expected a private IPv4 address")
    return str(ip)


def image_ref():
    digest = (HERE / "image.txt").read_text().strip()
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", digest):
        raise ValueError("Pin the verified GHCR manifest digest in blog/image.txt")
    return "ghcr.io/samuelcox/blog-service@" + digest


def load_image(data):
    image = data["image_id"]
    if data["image"] != image_ref() or not re.fullmatch("sha256:[a-f0-9]{64}", image):
        raise ValueError("Invalid release image")
    loaded = run("docker", "load", "--input", "image.tar", capture_output=True)
    if "Loaded image ID: " + image not in loaded.stdout.splitlines():
        raise ValueError("Unexpected image in release archive")
    return image


def prepare_host(data, database):
    networks = run("docker", "network", "ls", "--format", "{{.Name}}", capture_output=True)
    if "blog" not in networks.stdout.splitlines():
        run("docker", "network", "create", "--subnet", "172.30.90.0/29",
            "-o", "com.docker.network.bridge.name=blog0",
            "-o", "com.docker.network.bridge.enable_icc=false", "blog")
    rules = (HERE / "filter.nft").read_text().replace("DATABASE_IP", database)
    run("nft", "-c", "-f", "-", input=rules)
    (ROOT / "filter.nft").write_text(rules)
    dropin = Path("/etc/systemd/system/docker.service.d")
    dropin.mkdir(exist_ok=True)
    (dropin / "blog.conf").write_text("[Service]\nExecStartPre=/usr/sbin/nft -f /etc/blog/filter.nft\n")
    run("systemctl", "daemon-reload")
    run("nft", "-f", ROOT / "filter.nft")
    (ROOT / "servers.pem").write_text(data["tls"]["servers"])


def database_ca():
    # Managed OpenSearch serves a public chain, distinct from the project CA.
    pem = Path("/etc/ssl/certs/ISRG_Root_X1.pem").read_text()
    fingerprint = hashlib.sha256(ssl.PEM_cert_to_DER_cert(pem)).hexdigest()
    if fingerprint != "96bcec06264976f37460779acf28c5a7cfe8a3c0aae11a8ffcee05c0bddf08c6":
        raise ValueError("Unexpected OpenSearch root certificate")
    return pem


def start(role, data, database, image):
    name = "blog-" + role
    ip = ADDRESSES[role]
    user = data["users"][role]
    if user["username"] != "blog_" + role or not user["password"]:
        raise ValueError("Unexpected database credentials")
    settings = {
        "Auth": {"Issuer": "urn:samuelcox:author", "Audience": "urn:samuelcox:blog:" + role,
                 "PublicKeyFile": "/run/blog/author.pem"},
        "OpenSearch": {"Endpoint": "https://" + data["host"] + ":25060",
                       "Username": user["username"], "Password": user["password"],
                       "CaFile": "/run/blog/database.pem"},
        "Kestrel": {"Endpoints": {"Https": {"Url": "https://+:8443", "Certificate": {
            "Path": "/run/blog/tls.crt", "KeyPath": "/run/blog/tls.key"}}}},
    }
    folder = ROOT / role
    folder.mkdir(exist_ok=True)
    os.chown(folder, 1654, 1654)
    for filename, value in {
        "appsettings.json": json.dumps(settings), "author.pem": data["author"],
        "database.pem": database_ca(), "tls.crt": data["tls"][role]["cert"],
        "tls.key": data["tls"][role]["key"],
    }.items():
        path = folder / filename
        path.write_text(value)
        os.chown(path, 1654, 1654)
    existing = run("docker", "ps", "-a", "--format", "{{.Names}}", capture_output=True)
    if name in existing.stdout.splitlines():
        run("docker", "rm", "-f", name)
    run("docker", "run", "-d", "--name", name, "--pull", "never",
        "--network", "blog", "--ip", ip, "--add-host", data["host"] + ":" + database,
        "--read-only", "--user", "1654:1654", "--cap-drop=ALL", "--security-opt=no-new-privileges",
        "--memory=300m", "--pids-limit=128", "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=16m",
        "--log-opt", "max-size=5m", "--log-opt", "max-file=2",
        "--restart", "no" if role == "initializer" else "unless-stopped",
        "-v", str(folder) + ":/run/blog:ro",
        "-v", str(folder / "appsettings.json") + ":/app/appsettings.Production.json:ro", image)
    for _ in range(20):
        probe = subprocess.run(["curl", "--noproxy", "*", "--silent", "--fail", "--max-time", "5",
                                "--cacert", ROOT / "servers.pem", "--resolve", f"{name}:8443:{ip}",
                                f"https://{name}:8443/health/ready"], stdout=subprocess.DEVNULL)
        if probe.returncode == 0:
            return
        time.sleep(2)
    raise RuntimeError(f"{name} not ready. Check the alias, permissions and TLS.")


def main():
    os.umask(0o077)
    data = json.load(sys.stdin)
    if data["revision"] != sys.argv[1]:
        raise ValueError("Credentials and release revisions differ")
    origin, website = private(data["origin"]), private(data["website"])
    if data["port"] != 25060 or not re.fullmatch(r"private-[a-z0-9.-]+\.db\.ondigitalocean\.com", data["host"]):
        raise ValueError("Expected the managed private OpenSearch endpoint on port 25060")
    database = private(socket.gethostbyname(data["host"]))
    if len({database, origin, website}) != 3:
        raise ValueError("Expected separate database, website and blog hosts")
    if "initializer" in data["users"] and (ROOT / "publisher").exists():
        raise ValueError("Initializer is only for the first deployment")
    image = load_image(data)
    prepare_host(data, database)
    if "initializer" in data["users"]:
        try:
            start("initializer", data, database, image)
        finally:
            subprocess.run(["docker", "rm", "-f", "blog-initializer"], check=True)
            shutil.rmtree(ROOT / "initializer")
        return
    for role in ("reader", "publisher"):
        start(role, data, database, image)
    for filename, value in {
        "clients.pem": data["tls"]["clients"], "tls.key": data["tls"]["origin"]["key"],
        "tls.crt": data["tls"]["origin"]["cert"],
    }.items():
        (ROOT / filename).write_text(value)
    config = (HERE / "nginx.conf").read_text().replace("BLOG_PRIVATE_IP", origin)
    Path("/etc/nginx/conf.d/blog.conf").write_text(config.replace("WEBSITE_PRIVATE_IP", website))
    run("nginx", "-t")
    run("systemctl", "enable", "nginx")
    run("systemctl", "reload-or-restart", "nginx")


if __name__ == "__main__":
    main()
