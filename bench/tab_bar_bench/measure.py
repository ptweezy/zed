#!/usr/bin/env python3
"""Runs the tab bar benchmark once per process, alternating which variant goes first each round.

usage: measure.py <binaries-dir> <summary-file> <rounds> <tabs>[d] ...

A trailing "d" edits every buffer first. Writes every run to results.tsv and appends a Markdown
table of medians to the summary file. Exits with an error if the variants open different tabs.
"""

import os
import platform
import re
import statistics
import subprocess
import sys

VARIANTS = ["before", "after"]
PATTERN = re.compile(
    r"BENCH tabs=(\d+) dirty=(\d+) notify_us=([0-9.]+) refresh_us=([0-9.]+) hash=([0-9a-f]+)"
)


def run(binary, case):
    tabs, dirty = case.rstrip("d"), "1" if case.endswith("d") else "0"
    env = dict(os.environ, BENCH_TABS=tabs, BENCH_DIRTY=dirty, BENCH_FRAMES="300")
    command = [binary, "--exact", "bench_tab_bar", "--nocapture", "--test-threads=1"]
    process = subprocess.run(
        command, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8"
    )
    match = PATTERN.search(process.stdout)
    if process.returncode != 0 or not match:
        sys.exit(f"{binary} failed for {case}\n{process.stdout}")
    return int(match.group(1)), int(match.group(2)), float(match.group(3)), float(match.group(4)), match.group(5)


def main():
    binaries_dir, summary_path, rounds = sys.argv[1], sys.argv[2], int(sys.argv[3])
    cases = sys.argv[4:]
    suffix = ".exe" if os.name == "nt" else ""
    binaries = {variant: os.path.join(binaries_dir, variant + suffix) for variant in VARIANTS}

    rows = []
    with open("results.tsv", "w", encoding="utf-8") as results:
        results.write("round\tcase\tvariant\ttabs\tdirty\tnotify_us\trefresh_us\thash\n")
        for round_index in range(rounds):
            order = VARIANTS if round_index % 2 == 0 else VARIANTS[::-1]
            for case in cases:
                for variant in order:
                    result = run(binaries[variant], case)
                    rows.append((round_index, case, variant) + result)
                    results.write("\t".join(str(value) for value in (round_index, case, variant) + result) + "\n")
                    results.flush()
            print(f"round {round_index + 1}/{rounds} done", flush=True)

    summary = [
        f"{platform.platform()}, {platform.machine()}, {os.cpu_count()} CPUs, {rounds} runs per variant",
        "",
        "| Tabs | Dirty | Notify, before (µs) | After (µs) | Faster | Refresh, before (µs) | After (µs) | Faster |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for case in cases:
        selected = [row for row in rows if row[1] == case]
        hashes = {row[7] for row in selected}
        if len(hashes) != 1:
            sys.exit(f"{case}: the variants open different tabs: {hashes}")
        def series(variant, index):
            return [row[index] for row in selected if row[2] == variant]
        cells = []
        for index in (5, 6):
            before, after = series("before", index), series("after", index)
            faster = sum(a < b for b, a in zip(before, after))
            cells.append(f"{statistics.median(before):.0f} | {statistics.median(after):.0f} | {faster}/{rounds}")
        summary.append(f"| {selected[0][3]} | {selected[0][4]} | {cells[0]} | {cells[1]} |")
    output = "\n".join(summary) + "\n"
    print(output)
    with open(summary_path, "a", encoding="utf-8") as file:
        file.write(output)


main()
