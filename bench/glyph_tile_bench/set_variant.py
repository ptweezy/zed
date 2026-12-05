#!/usr/bin/env python3
"""Checks out the changed files as of the base commit ("before") or of HEAD ("after")."""

import subprocess
import sys

BASE = "c486b4eb19163ba5718b8062cf1b2926adb55fec"
FILES = [
    "crates/gpui/src/platform.rs",
    "crates/gpui/src/window.rs",
    "crates/gpui_apple/src/metal_atlas.rs",
    "crates/gpui_wgpu/src/wgpu_atlas.rs",
    "crates/gpui_windows/src/directx_atlas.rs",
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
