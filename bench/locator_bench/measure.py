#!/usr/bin/env python3
"""Runs each benchmark workload once per process, alternating which variant goes first each round.

usage: measure.py <binaries-dir> <summary-file> <rounds> <workload> ...

A workload is `editor:<lines>` (Join Lines over every line of a buffer, through the editor),
`editor:backspace:<presses>`, `editor:move_line_up:<presses>` or
`text:<pattern>:<edits>` (edits applied to a `text::Buffer`, see text_bench). Writes every run to
results.tsv and appends a Markdown table of medians to the summary file. Exits with an error if the
variants leave different text.
"""

import os
import platform
import re
import statistics
import subprocess
import sys

VARIANTS = ["before", "after"]
PATTERN = re.compile(r"BENCH .*?ms=([0-9.]+) heap_mb=([0-9.]+) hash=([0-9a-f]+)")


def run(binaries_dir, variant, workload):
    suffix = ".exe" if os.name == "nt" else ""
    kind, _, rest = workload.partition(":")
    binary = os.path.join(binaries_dir, f"{variant}-{kind}{suffix}")
    env = dict(os.environ)
    if kind == "editor":
        action, _, count = rest.rpartition(":")
        env["BENCH_ACTION"], env["BENCH_LINES"] = action or "join", count
        command = [binary, "--exact", "bench_bottom_up_edits", "--nocapture", "--test-threads=1"]
    else:
        pattern, _, edits = rest.partition(":")
        command = [binary, pattern, edits]
    process = subprocess.run(
        command, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8"
    )
    match = PATTERN.search(process.stdout)
    if process.returncode != 0 or not match:
        sys.exit(f"{binary} failed for {workload}\n{process.stdout}")
    return float(match.group(1)), float(match.group(2)), match.group(3)


def main():
    binaries_dir, summary_path, rounds = sys.argv[1], sys.argv[2], int(sys.argv[3])
    workloads = sys.argv[4:]

    rows = []
    with open("results.tsv", "w", encoding="utf-8") as results:
        results.write("round\tworkload\tvariant\tms\theap_mb\thash\n")
        for round_index in range(rounds):
            order = VARIANTS if round_index % 2 == 0 else VARIANTS[::-1]
            for workload in workloads:
                for variant in order:
                    millis, heap, digest = run(binaries_dir, variant, workload)
                    rows.append((round_index, workload, variant, millis, heap, digest))
                    results.write(f"{round_index}\t{workload}\t{variant}\t{millis}\t{heap}\t{digest}\n")
                    results.flush()
            print(f"round {round_index + 1}/{rounds} done", flush=True)

    summary = [
        f"{platform.platform()}, {platform.machine()}, {os.cpu_count()} CPUs, {rounds} runs per variant",
        "",
        "| Workload | Before (ms) | After (ms) | After faster | Before heap (MB) | After heap (MB) |",
        "|---|---|---|---|---|---|",
    ]
    for workload in workloads:
        selected = [row for row in rows if row[1] == workload]
        digests = {row[5] for row in selected}
        if len(digests) != 1:
            sys.exit(f"{workload}: the variants left different text: {digests}")
        times = {variant: [row[3] for row in selected if row[2] == variant] for variant in VARIANTS}
        heaps = {variant: [row[4] for row in selected if row[2] == variant] for variant in VARIANTS}
        faster = sum(after < before for before, after in zip(times["before"], times["after"]))
        summary.append(
            f"| {workload} | {statistics.median(times['before']):.2f} | {statistics.median(times['after']):.2f} "
            f"| {faster}/{rounds} | {statistics.median(heaps['before']):.2f} | {statistics.median(heaps['after']):.2f} |"
        )
    output = "\n".join(summary) + "\n"
    print(output)
    with open(summary_path, "a", encoding="utf-8") as file:
        file.write(output)


main()
