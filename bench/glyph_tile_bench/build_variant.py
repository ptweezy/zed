#!/usr/bin/env python3
"""Builds the realistic_ui and editor_render benchmarks and copies the binaries to the given directory."""

import json
import os
import shutil
import subprocess
import sys

BUILDS = [
    ("realistic_ui", ["-p", "gpui_platform", "--features", "bench-support", "--bench", "realistic_ui"]),
    ("editor_render", ["-p", "benchmarks", "--bench", "editor_render"]),
]


def main():
    destination = sys.argv[1]
    os.makedirs(destination, exist_ok=True)
    suffix = ".exe" if os.name == "nt" else ""
    selected = os.environ.get("BENCHES", "realistic_ui,editor_render").split(",")
    for name, arguments in BUILDS:
        if name not in selected:
            continue
        command = ["cargo", "bench", "--locked", "--profile", "release-fast", "--no-run",
                   "--message-format=json-render-diagnostics", *arguments]
        process = subprocess.run(command, stdout=subprocess.PIPE, text=True, check=True)
        executables = []
        for line in process.stdout.splitlines():
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                continue
            if (
                message.get("reason") == "compiler-artifact"
                and message["target"]["name"] == name
                and message.get("executable")
            ):
                executables.append(message["executable"])
        if len(executables) != 1:
            sys.exit(f"expected one {name} executable, found {executables}")
        target = os.path.join(destination, name + suffix)
        shutil.copy2(executables[0], target)
        print(f"{executables[0]} -> {target}", flush=True)


main()
