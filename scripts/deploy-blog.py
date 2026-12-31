"""Deliver one promoted revision and its encrypted Actions artifact over verified SSH."""

import argparse
import ipaddress
import json
from pathlib import Path
import re
import subprocess
import tempfile


def read(*args):
    return subprocess.check_output(args, text=True).strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", type=ipaddress.IPv4Address, help="Blog Droplet SSH address")
    parser.add_argument("run", type=int, help="Successful configure-blog Actions run ID")
    args = parser.parse_args()
    revision = read("git", "rev-parse", "HEAD")
    result = json.loads(read("gh", "run", "view", str(args.run), "--json",
                             "headSha,headBranch,workflowName,conclusion"))
    if result != {"headSha": revision, "headBranch": "main", "workflowName": "Deploy managed OpenSearch",
                  "conclusion": "success"}:
        parser.error("Expected a successful configure-blog run at the checked out main revision")
    if revision != read("gh", "api", "repos/{owner}/{repo}/git/ref/tags/production", "--jq", ".object.sha"):
        parser.error("This revision has not been promoted")
    if not re.fullmatch("sha256:[a-f0-9]{64}", read("git", "show", "HEAD:blog/image.txt")):
        parser.error("Missing image digest")
    target = "root@" + str(args.host)
    with tempfile.TemporaryDirectory() as directory:
        archive = Path(directory) / "blog.tar"
        subprocess.run(["git", "archive", "--format=tar", "-o", archive, "HEAD", "blog"], check=True)
        subprocess.run(["gh", "run", "download", str(args.run), "-n", "blog-runtime", "-D", directory],
                       check=True)
        remote = "/root/blog-" + revision
        ssh = ["ssh", "-o", "StrictHostKeyChecking=yes", target]
        subprocess.run([*ssh, "install -d -m 0700 " + remote], check=True)
        subprocess.run(["scp", "-o", "StrictHostKeyChecking=yes", archive, Path(directory) / "blog.age",
                        Path(directory) / "image.age", target + ":" + remote + "/"], check=True)
        subprocess.run([*ssh, "cd " + remote + " && tar xf blog.tar && "
                        "umask 077 && trap 'rm -f image.tar image.age blog.age' EXIT && "
                        "age -d -i /etc/blog/identity -o image.tar image.age && "
                        "age -d -i /etc/blog/identity blog.age | python3 blog/install.py " + revision],
                       check=True)


if __name__ == "__main__":
    main()
