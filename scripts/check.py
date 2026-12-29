"""Run the repository's credential-free infrastructure checks."""

import argparse
import subprocess

TOFU_ROOTS = (
    "-chdir=tofu/digitalocean/blog",
    "-chdir=tofu/digitalocean/production",
    "-chdir=tofu/digitalocean/opensearch",
    "-chdir=tofu/digitalocean/website",
)
KUSTOMIZE_PATHS = ("clusters/production", "infrastructure/production", "apps/production")


def run(*args, quiet=False):
    subprocess.run(
        args,
        check=True,
        stdout=subprocess.DEVNULL if quiet else None,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("check", choices=("tofu", "kustomize"))
    args = parser.parse_args()

    if args.check == "tofu":
        run("tofu", "fmt", "-check", "-recursive", "tofu")
        for root in TOFU_ROOTS:
            run("tofu", root, "init", "-backend=false", "-input=false", "-lockfile=readonly")
            run("tofu", root, "validate")
    else:
        for path in KUSTOMIZE_PATHS:
            run("kubectl", "kustomize", path, quiet=True)
            print(f"Rendered {path}", flush=True)


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError) as error:
        raise SystemExit(str(error))
