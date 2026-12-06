#!/usr/bin/env python3
"""Checks out the changed files as of the base commit ("before") or of HEAD ("after")."""

import subprocess
import sys

BASE = "7c643f4538453dab53a963456a0eed06f12fc8c2"
FILES = [
    "crates/gpui/src/window.rs",
]


def main():
    variant = sys.argv[1]
    if variant == "before":
        subprocess.run(["git", "fetch", "-q", "--depth", "1", "origin", BASE], check=True)
        revision = BASE
    elif variant == "after":
        revision = "HEAD"
    else:
        sys.exit(f"unknown variant {variant}")
    subprocess.run(["git", "checkout", "-q", revision, "--", *FILES], check=True)
    changed = subprocess.run(
        ["git", "diff", "--stat", "HEAD", "--", *FILES], stdout=subprocess.PIPE, text=True, check=True
    ).stdout
    if (variant == "before") != bool(changed.strip()):
        sys.exit(f"{variant}: unexpected difference from HEAD:\n{changed}")
    print(f"{variant}: {revision}\n{changed}")


main()
