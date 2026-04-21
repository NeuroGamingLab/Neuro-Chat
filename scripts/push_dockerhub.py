#!/usr/bin/env python3
"""
Tag and push local Compose-built images to Docker Hub.

Prerequisites:
  docker login   # e.g. docker login -u <user>

Defaults match images produced by `docker compose build` from this repo:
  harnessing-collective-intelligence-main-neurochat
  harnessing-collective-intelligence-main-ollama
  harnessing-collective-intelligence-main-harness

Remote names on Docker Hub:
  <user>/harness-neurochat:<tag>
  <user>/harness-ollama:<tag>
  <user>/harness-cli:<tag>

Override user with DOCKERHUB_USER or --user; tag with --tag or DOCKERHUB_TAG.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time

_PUSH_HINT = """
If push fails with "use of closed network connection" or proxy errors (e.g. port 3128):
  • Large layers often drop through HTTP proxies — retry, or push on a stable network.
  • In practice, Wi‑Fi (without VPN/proxy issues) may work when other links fail for huge layers.
  • Docker Desktop → Settings → Resources / Proxies: try disabling proxy for registry pushes,
    or ensure the proxy allows long uploads to registry-1.docker.io.
  • Temporarily: unset HTTP_PROXY HTTPS_PROXY NO_PROXY in the shell if you intend direct push.
  • Re-run this script; use --retries to increase attempts per image.
"""


# (local_image_name, remote_repository_suffix) — suffix is appended after <user>/
DEFAULT_PUSH_MAP: tuple[tuple[str, str], ...] = (
    ("harnessing-collective-intelligence-main-neurochat:latest", "harness-neurochat"),
    ("harnessing-collective-intelligence-main-ollama:latest", "harness-ollama"),
    ("harnessing-collective-intelligence-main-harness:latest", "harness-cli"),
)


def run(cmd: list[str], *, dry_run: bool) -> None:
    if dry_run:
        print("+", " ".join(cmd))
        return
    subprocess.run(cmd, check=True)


def docker_push(remote: str, *, dry_run: bool, retries: int) -> None:
    if dry_run:
        print("+", "docker", "push", remote)
        return
    last_err: subprocess.CalledProcessError | None = None
    for attempt in range(1, retries + 1):
        try:
            subprocess.run(["docker", "push", remote], check=True)
            return
        except subprocess.CalledProcessError as e:
            last_err = e
            if attempt < retries:
                wait = min(30, 2**attempt)
                print(f"  push failed (attempt {attempt}/{retries}), retrying in {wait}s…", file=sys.stderr)
                time.sleep(wait)
    assert last_err is not None
    print(_PUSH_HINT, file=sys.stderr)
    raise last_err


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument(
        "--user",
        default=os.environ.get("DOCKERHUB_USER", "aiengineeringlab"),
        help="Docker Hub namespace (default: env DOCKERHUB_USER or aiengineeringlab)",
    )
    p.add_argument(
        "--tag",
        default=os.environ.get("DOCKERHUB_TAG", "latest"),
        help="Image tag to push (default: env DOCKERHUB_TAG or latest)",
    )
    p.add_argument(
        "--dry-run",
        action="store_true",
        help="Print docker tag/push commands without running them",
    )
    p.add_argument(
        "--retries",
        type=int,
        default=int(os.environ.get("DOCKER_PUSH_RETRIES", "5")),
        metavar="N",
        help="Retry each docker push up to N times on failure (default: 5 or DOCKER_PUSH_RETRIES)",
    )
    args = p.parse_args()

    user = args.user.strip()
    if not user:
        print("error: --user / DOCKERHUB_USER must be non-empty", file=sys.stderr)
        return 2

    tag = args.tag.strip()
    if not tag:
        print("error: --tag must be non-empty", file=sys.stderr)
        return 2

    retries = max(1, args.retries)

    for local_name, remote_suffix in DEFAULT_PUSH_MAP:
        remote = f"{user}/{remote_suffix}:{tag}"
        print(f"\n{local_name} -> {remote}")
        run(["docker", "tag", local_name, remote], dry_run=args.dry_run)
        docker_push(remote, dry_run=args.dry_run, retries=retries)

    if args.dry_run:
        print("\n(dry-run: no changes made)")
    else:
        print("\nDone.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
