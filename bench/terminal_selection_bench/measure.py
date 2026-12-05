#!/usr/bin/env python3
"""Runs the terminal sync benchmark once per process, alternating which variant goes first each round.

usage: measure.py <binaries-dir> <summary-file> <rounds> <scrollback-lines>[:iterations] ...

Each workload is a 120x40 display-only terminal whose scrollback is full. Each run times `sync` with
no selection, with one screen selected and with everything selected. Writes every run to results.tsv
and appends a Markdown table of medians to the summary file. Exits with an error if the variants
select different text.
"""

import os
import platform
import re
import statistics
import subprocess
import sys

VARIANTS = ["before", "after"]
TIMING = re.compile(r"BENCH (.+?): n=\d+ min=[0-9.]+ median=([0-9.]+) ")
TEXT_BYTES = re.compile(r"BENCH Select All text: (\d+) bytes")
SURVIVED = re.compile(r"BENCH Select All gone after (?:Some\()?(\w+)\)? new output lines")
LABELS = [
    "sync, no selection",
    "sync, one screen selected",
    "sync, Select All",
    "scroll one line + sync, Select All",
    "one new output line + sync, Select All",
    "one new output line + sync, no selection",
    "selection text built once (Select All)",
]


def run(binary, history, iterations):
    env = dict(os.environ, BENCH_HISTORY=str(history), BENCH_ITERS=str(iterations))
    command = [
        binary,
        "--exact",
        "tests::selection_bench::bench_sync_with_selection",
        "--ignored",
        "--nocapture",
        "--test-threads=1",
    ]
    process = subprocess.run(
        command, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8"
    )
    timings = {label: float(median) for label, median in TIMING.findall(process.stdout)}
    text_bytes = TEXT_BYTES.search(process.stdout)
    survived = SURVIVED.search(process.stdout)
    missing = [label for label in LABELS if label not in timings]
    if process.returncode != 0 or missing or not text_bytes or not survived:
        sys.exit(f"{binary} failed for {history} lines (missing {missing})\n{process.stdout}")
    return timings, text_bytes.group(1), survived.group(1)


def main():
    binaries_dir, summary_path, rounds = sys.argv[1], sys.argv[2], int(sys.argv[3])
    workloads = []
    for spec in sys.argv[4:]:
        history, _, iterations = spec.partition(":")
        workloads.append((int(history), int(iterations or 300)))
    suffix = ".exe" if os.name == "nt" else ""
    binaries = {variant: os.path.join(binaries_dir, variant + suffix) for variant in VARIANTS}

    rows = []
    checks = {}
    with open("results.tsv", "w", encoding="utf-8") as results:
        results.write("round\tscrollback_lines\tvariant\tcase\tmedian_us\n")
        for round_index in range(rounds):
            order = VARIANTS if round_index % 2 == 0 else VARIANTS[::-1]
            for history, iterations in workloads:
                for variant in order:
                    timings, text_bytes, survived = run(binaries[variant], history, iterations)
                    checks.setdefault(history, set()).add((text_bytes, survived))
                    for label in LABELS:
                        rows.append((round_index, history, variant, label, timings[label]))
                        results.write(f"{round_index}\t{history}\t{variant}\t{label}\t{timings[label]}\n")
                    results.flush()
            print(f"round {round_index + 1}/{rounds} done", flush=True)

    summary = [f"{platform.platform()}, {platform.machine()}, {os.cpu_count()} CPUs, {rounds} runs per variant", ""]
    for history, iterations in workloads:
        if len(checks[history]) != 1:
            sys.exit(f"{history} lines: the variants disagree on the selection: {checks[history]}")
        text_bytes, survived = next(iter(checks[history]))
        summary += [
            f"Scrollback of {history:,} lines, {iterations} iterations per run. Select All copies "
            f"{int(text_bytes):,} bytes and is gone after {survived} new output lines.",
            "",
            "| Case | Before (us) | After (us) | After faster |",
            "|---|---|---|---|",
        ]
        for label in LABELS:
            times = {
                variant: [row[4] for row in rows if row[1:4] == (history, variant, label)]
                for variant in VARIANTS
            }
            faster = sum(after < before for before, after in zip(times["before"], times["after"]))
            summary.append(
                f"| {label} | {statistics.median(times['before']):.1f} "
                f"| {statistics.median(times['after']):.1f} | {faster}/{rounds} |"
            )
        summary.append("")
    output = "\n".join(summary) + "\n"
    print(output)
    with open(summary_path, "a", encoding="utf-8") as file:
        file.write(output)


main()
