#!/usr/bin/env python3
"""Runs the fold gutter benchmark once per process, alternating which variant goes first each round.

usage: measure.py <binaries-dir> <summary-file> <rounds> <top> ...

Writes every run to results.tsv and appends a Markdown table of medians to the summary file.
Exits with an error if the variants render toggles or trailers on different rows.
"""

import os
import platform
import re
import statistics
import subprocess
import sys

VARIANTS = ["before", "after"]
PATTERN = re.compile(
    r"BENCH rows=(\d+) visible=(\d+) folded=(\d+) toggle_us=([0-9.]+) trailer_us=([0-9.]+) "
    r"frame_us=([0-9.]+) hash=([0-9a-f]+)"
)


def run(binary, top):
    env = dict(os.environ, BENCH_TOP=str(top), BENCH_ROWS="60", BENCH_FRAMES="300")
    command = [binary, "--exact", "bench_fold_gutter", "--nocapture", "--test-threads=1"]
    process = subprocess.run(
        command, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8"
    )
    match = PATTERN.search(process.stdout)
    if process.returncode != 0 or not match:
        sys.exit(f"{binary} failed for top {top}\n{process.stdout}")
    visible, folded = int(match.group(2)), int(match.group(3))
    toggle, trailer, frame = (float(match.group(index)) for index in (4, 5, 6))
    return visible, folded, toggle, trailer, frame, match.group(7)


def main():
    binaries_dir, summary_path, rounds = sys.argv[1], sys.argv[2], int(sys.argv[3])
    tops = [int(top) for top in sys.argv[4:]]
    suffix = ".exe" if os.name == "nt" else ""
    binaries = {variant: os.path.join(binaries_dir, variant + suffix) for variant in VARIANTS}

    rows = []
    with open("results.tsv", "w", encoding="utf-8") as results:
        results.write("round\ttop\tvariant\tvisible\tfolded\ttoggle_us\ttrailer_us\tframe_us\thash\n")
        for round_index in range(rounds):
            order = VARIANTS if round_index % 2 == 0 else VARIANTS[::-1]
            for top in tops:
                for variant in order:
                    result = run(binaries[variant], top)
                    rows.append((round_index, top, variant) + result)
                    results.write("\t".join(str(value) for value in (round_index, top, variant) + result) + "\n")
                    results.flush()
            print(f"round {round_index + 1}/{rounds} done", flush=True)

    summary = [
        f"{platform.platform()}, {platform.machine()}, {os.cpu_count()} CPUs, {rounds} runs per variant",
        "",
        "| Top row | Visible rows | Gutter calls, before (µs) | After (µs) | Frame, before (µs) | After (µs) | Frame faster |",
        "|---|---|---|---|---|---|---|",
    ]
    for top in tops:
        selected = [row for row in rows if row[1] == top]
        hashes = {row[8] for row in selected}
        if len(hashes) != 1:
            sys.exit(f"top {top}: the variants render different rows: {hashes}")
        def series(variant, index):
            return [row[index] for row in selected if row[2] == variant]
        gutter = {variant: [a + b for a, b in zip(series(variant, 5), series(variant, 6))] for variant in VARIANTS}
        frame = {variant: series(variant, 7) for variant in VARIANTS}
        faster = sum(after < before for before, after in zip(frame["before"], frame["after"]))
        summary.append(
            f"| {top} | {selected[0][3]} | {statistics.median(gutter['before']):.1f} "
            f"| {statistics.median(gutter['after']):.1f} | {statistics.median(frame['before']):.0f} "
            f"| {statistics.median(frame['after']):.0f} | {faster}/{rounds} |"
        )
    output = "\n".join(summary) + "\n"
    print(output)
    with open(summary_path, "a", encoding="utf-8") as file:
        file.write(output)


main()
