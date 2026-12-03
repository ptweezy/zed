#!/usr/bin/env python3
"""Runs the editor frame benchmark once per process, rotating the variant order each round.

usage: measure.py <binaries-dir> <summary-file> <rounds> <variant,...> <top:select> ...
"""

import os
import platform
import re
import statistics
import subprocess
import sys

PATTERN = re.compile(r"BENCH top=(\d+) select=(\d+) visible=(\d+) frame_us=([0-9.]+)")


def run(binary, case):
    top, select = case.split(":")
    env = dict(os.environ, BENCH_TOP=top, BENCH_SELECT=select, BENCH_ROWS="60", BENCH_FRAMES="300")
    command = [binary, "--exact", "bench_editor_frame", "--nocapture", "--test-threads=1"]
    process = subprocess.run(
        command, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8"
    )
    match = PATTERN.search(process.stdout)
    if process.returncode != 0 or not match:
        sys.exit(f"{binary} failed for {case}\n{process.stdout}")
    return int(match.group(3)), float(match.group(4))


def main():
    binaries_dir, summary_path, rounds = sys.argv[1], sys.argv[2], int(sys.argv[3])
    variants = sys.argv[4].split(",")
    cases = sys.argv[5:]
    suffix = ".exe" if os.name == "nt" else ""
    rows = []
    with open("results.tsv", "w", encoding="utf-8") as results:
        results.write("round\tcase\tvariant\tvisible\tframe_us\n")
        for round_index in range(rounds):
            shift = round_index % len(variants)
            order = variants[shift:] + variants[:shift]
            for case in cases:
                for variant in order:
                    visible, frame = run(os.path.join(binaries_dir, variant + suffix), case)
                    rows.append((round_index, case, variant, visible, frame))
                    results.write(f"{round_index}\t{case}\t{variant}\t{visible}\t{frame}\n")
                    results.flush()
            print(f"round {round_index + 1}/{rounds} done", flush=True)

    summary = [
        f"{platform.platform()}, {platform.machine()}, {os.cpu_count()} CPUs, {rounds} runs per variant",
        "",
        "| Case | " + " | ".join(f"{variant} (µs)" for variant in variants) + " | "
        + " | ".join(f"{variant} faster" for variant in variants[1:]) + " |",
        "|---|" + "---|" * (2 * len(variants) - 1),
    ]
    for case in cases:
        series = {variant: [row[4] for row in rows if row[1] == case and row[2] == variant] for variant in variants}
        medians = [f"{statistics.median(series[variant]):.0f}" for variant in variants]
        faster = [
            f"{sum(after < before for before, after in zip(series[variants[0]], series[variant]))}/{rounds}"
            for variant in variants[1:]
        ]
        summary.append(f"| {case} | " + " | ".join(medians) + " | " + " | ".join(faster) + " |")
    output = "\n".join(summary) + "\n"
    print(output)
    with open(summary_path, "a", encoding="utf-8") as file:
        file.write(output)


main()
