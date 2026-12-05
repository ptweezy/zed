#!/usr/bin/env python3
"""Builds the editor benchmark test and the text benchmark with the release profile.

usage: build_variant.py <binaries-dir> <variant>

Copies the binaries to <binaries-dir>/<variant>-editor and <binaries-dir>/<variant>-text.
"""

import json
import os
import shutil
import subprocess
import sys


def build(command, target_name):
    process = subprocess.run(command, stdout=subprocess.PIPE, text=True, check=True)
    executables = []
    for line in process.stdout.splitlines():
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            continue
        if (
            message.get("reason") == "compiler-artifact"
            and message["target"]["name"] == target_name
            and message.get("executable")
        ):
            executables.append(message["executable"])
    if len(executables) != 1:
        sys.exit(f"expected one {target_name} executable, found {executables}")
    return executables[0]


def main():
    binaries_dir, variant = sys.argv[1], sys.argv[2]
    suffix = ".exe" if os.name == "nt" else ""
    os.makedirs(binaries_dir, exist_ok=True)
    builds = {
        "editor": build(
            [
                "cargo",
                "test",
                "--release",
                "-p",
                "editor",
                "--test",
                "bench_bottom_up_edits",
                "--no-run",
                "--message-format=json-render-diagnostics",
            ],
            "bench_bottom_up_edits",
        ),
        "text": build(
            [
                "cargo",
                "build",
                "--release",
                "--manifest-path",
                "bench/locator_bench/text_bench/Cargo.toml",
                "--message-format=json-render-diagnostics",
            ],
            "text_bench",
        ),
    }
    for kind, executable in builds.items():
        destination = os.path.join(binaries_dir, f"{variant}-{kind}{suffix}")
        shutil.copy2(executable, destination)
        print(f"{executable} -> {destination}")


main()
