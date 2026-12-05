#!/usr/bin/env python3
"""Runs the runnable task listing benchmark once per process, alternating which variant goes first.

usage: measure.py <binary> <summary-file> <rounds> <tests> ...

A case of "all" keeps every test function of the file. Writes every run to results.tsv and appends a
Markdown table of medians to the summary file. Exits if the variants end in different states.
"""

import os
import platform
import re
import statistics
import subprocess
import sys

VARIANTS = ["base", "head"]
PATTERN = re.compile(
    r"BENCH variant=(\w+) runnables=(\d+) rows=(\d+) refresh_us=([0-9.]+) rows_us=([0-9.]+) ranges_us=([0-9.]+) hash=([0-9a-f]+)"
)


def run(binary, variant, case):
    env = dict(os.environ)
    env.pop("BENCH_BASE", None)
    if variant == "base":
        env["BENCH_BASE"] = "1"
    for name in ("BENCH_TAGGED", "BENCH_LANG", "BENCH_TESTS"):
        env.pop(name, None)
    if case == "tagged":
        env["BENCH_TAGGED"] = "1"
    elif case.startswith("ts:"):
        env["BENCH_LANG"] = "ts"
        env["BENCH_TESTS"] = case[3:]
    elif case != "all":
        env["BENCH_TESTS"] = case
    command = [binary, "--exact", "bench_runnable_tasks", "--nocapture", "--test-threads=1"]
    process = subprocess.run(
        command, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace"
    )
    match = PATTERN.search(process.stdout)
    if process.returncode != 0 or not match or match.group(1) != variant:
        sys.exit(f"{binary} failed for {variant} {case}\n{process.stdout[-4000:]}")
    calls = re.search(r"metadata_calls=(\d+)", process.stdout)
    return int(match.group(2)), float(match.group(4)), float(match.group(5)), float(match.group(6)), match.group(7), int(calls.group(1)) if calls else 0


def main():
    binary, summary_path, rounds = sys.argv[1], sys.argv[2], int(sys.argv[3])
    cases = sys.argv[4:]
    rows = []
    with open("results.tsv", "w", encoding="utf-8") as results:
        results.write("round\tcase\tvariant\trunnables\trefresh_us\trows_us\tranges_us\thash\tmetadata_calls\n")
        for round_index in range(rounds):
            order = VARIANTS if round_index % 2 == 0 else VARIANTS[::-1]
            for case in cases:
                for variant in order:
                    result = run(binary, variant, case)
                    rows.append((round_index, case, variant) + result)
                    results.write("\t".join(str(value) for value in (round_index, case, variant) + result) + "\n")
                    results.flush()
            print(f"round {round_index + 1}/{rounds} done", flush=True)

    summary = [
        f"{platform.platform()}, {platform.machine()}, {os.cpu_count()} CPUs, {rounds} runs per variant",
        "",
        "| Case | Runnables | Listing, main (µs) | This PR (µs) | Faster | Whole refresh, main (µs) | This PR (µs) | Faster | Runnable query (µs) | Metadata calls, main | This PR |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for case in cases:
        selected = [row for row in rows if row[1] == case]
        hashes = {row[7] for row in selected}
        if len(hashes) != 1:
            sys.exit(f"{case}: the variants end in different states: {hashes}")

        def series(variant, index):
            return [row[index] for row in selected if row[2] == variant]

        cells = []
        for index in (5, 4):
            before, after = series("base", index), series("head", index)
            faster = sum(a < b for b, a in zip(before, after))
            cells.append(f"{statistics.median(before):.0f} | {statistics.median(after):.0f} | {faster}/{rounds}")
        ranges = statistics.median([row[6] for row in selected])
        calls = [statistics.median(series(variant, 8)) for variant in VARIANTS]
        summary.append(f"| {case} | {selected[0][3]} | {cells[0]} | {cells[1]} | {ranges:.0f} | {calls[0]:.0f} | {calls[1]:.0f} |")
    output = "\n".join(summary) + "\n"
    print(output)
    with open(summary_path, "a", encoding="utf-8") as file:
        file.write(output)


main()
