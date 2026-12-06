#!/usr/bin/env python3
"""Runs each benchmark case in its own process, alternating which variant goes first each round.

usage: measure.py <binaries-dir> <summary-file> <rounds>

<binaries-dir> holds before/ and after/, each with the realistic_ui and editor_render benchmark
binaries (cases whose binary is missing are skipped). Writes every run to results.tsv and appends a Markdown table of medians of Criterion's
point estimates to the summary file. A case that fails is reported and skipped.
"""

import os
import platform
import re
import statistics
import subprocess
import sys
import tempfile

VARIANTS = ["before", "after"]
CASES = [
    ("realistic_ui", "RealisticUi/frame/full-refresh"),
    ("realistic_ui", "RealisticUi/frame/cursor-blink"),
    ("realistic_ui", "RealisticUi/frame/typing"),
    ("realistic_ui", "RealisticUi/frame/editor-scroll"),
    ("realistic_ui", "RealisticUi/frame/project-panel-navigation"),
    ("realistic_ui", "RealisticUi/frame/agent-streaming"),
    ("realistic_ui", "RealisticUi/frame/hover"),
    ("realistic_ui", "RealisticUi/frame/window-resize"),
    ("realistic_ui", "RealisticUi/frame/font-zoom"),
    ("editor_render", "editor_render"),
    ("editor_render", "editor_render_highlighted"),
    ("editor_render", "editor_render_highlighted_minimap"),
]
UNITS = {"ps": 1e-6, "ns": 1e-3, "µs": 1.0, "us": 1.0, "ms": 1e3, "s": 1e6}
TIME = re.compile(r"time:\s+\[\S+ \S+ (\S+) (\S+) \S+ \S+\]")


def run(binary, case, workdir):
    with tempfile.TemporaryDirectory(dir=workdir) as criterion_home:
        process = subprocess.run(
            [binary, "--bench", "^" + re.escape(case) + "$", "--warm-up-time", "1",
             "--measurement-time", "3", "--noplot"],
            cwd=workdir, env=dict(os.environ, CRITERION_HOME=criterion_home),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
            errors="replace",
        )
    matches = TIME.findall(process.stdout)
    if process.returncode != 0 or len(matches) != 1:
        return None, process.stdout[-2000:]
    return float(matches[0][0]) * UNITS[matches[0][1]], ""


def main():
    binaries_dir, summary_path, rounds = os.path.abspath(sys.argv[1]), sys.argv[2], int(sys.argv[3])
    suffix = ".exe" if os.name == "nt" else ""
    workdir = os.path.abspath("work")
    os.makedirs(workdir, exist_ok=True)
    cases = [
        (name, case) for name, case in CASES
        if os.path.exists(os.path.join(binaries_dir, "before", name + suffix))
    ]
    times = {case: {variant: [] for variant in VARIANTS} for _, case in cases}
    failed = {}
    with open("results.tsv", "w", encoding="utf-8") as results:
        results.write("round\tcase\tvariant\tmicros\n")
        for round_index in range(rounds):
            order = VARIANTS if round_index % 2 == 0 else VARIANTS[::-1]
            for binary_name, case in cases:
                if case in failed:
                    continue
                for variant in order:
                    binary = os.path.join(binaries_dir, variant, binary_name + suffix)
                    micros, output = run(binary, case, workdir)
                    if micros is None:
                        failed[case] = f"{variant}: {output}"
                        print(f"FAILED {case} ({variant})\n{output}", flush=True)
                        break
                    times[case][variant].append(micros)
                    results.write(f"{round_index}\t{case}\t{variant}\t{micros}\n")
                    results.flush()
            print(f"round {round_index + 1}/{rounds} done", flush=True)

    summary = [
        f"{platform.platform()}, {platform.machine()}, {os.cpu_count()} CPUs, {rounds} runs per variant",
        "",
        "| Case | Before (us) | After (us) | Change | After faster |",
        "|---|---|---|---|---|",
    ]
    for _, case in cases:
        if case in failed:
            summary.append(f"| {case} | failed | | | |")
            continue
        before, after = times[case]["before"], times[case]["after"]
        faster = sum(new < old for old, new in zip(before, after))
        before_median, after_median = statistics.median(before), statistics.median(after)
        summary.append(
            f"| {case} | {before_median:.1f} | {after_median:.1f} "
            f"| {100 * (after_median / before_median - 1):+.1f}% | {faster}/{rounds} |"
        )
    output = "\n".join(summary) + "\n"
    print(output)
    with open(summary_path, "a", encoding="utf-8") as file:
        file.write(output)


main()
