#!/usr/bin/env python3
"""Runs the multibuffer sync benchmark once per process, alternating which variant goes first each round.

usage: measure.py <binaries-dir> <summary-file> <rounds> <excerpts>[:one] ...

Each workload is one buffer with a one-line excerpt every 10 lines. Each sync follows one transaction
that inserts a character in every excerpt, or in only the first excerpt with ":one". Writes every run
to results.tsv and appends a Markdown table of medians to the summary file. Exits with an error if the
variants leave different multibuffer text.
"""

import os
import platform
import re
import statistics
import subprocess
import sys

VARIANTS = ["before", "after"]
PATTERN = re.compile(r"BENCH excerpts=(\d+) edits_per_sync=(\d+) median_us=([0-9.]+) hash=([0-9a-f]+)")


def run(binary, excerpts, one):
    env = dict(os.environ, EXCERPTS=str(excerpts), STRIDE="10", ITERS="200" if one else "20")
    env["EDIT_EVERY"] = str(excerpts) if one else "1"
    command = [
        binary,
        "--exact",
        "multi_buffer_tests::bench_sync_many_edited_excerpts",
        "--ignored",
        "--nocapture",
        "--test-threads=1",
    ]
    process = subprocess.run(
        command, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8"
    )
    match = PATTERN.search(process.stdout)
    if process.returncode != 0 or not match:
        sys.exit(f"{binary} failed for {excerpts} excerpts\n{process.stdout}")
    return int(match.group(1)), int(match.group(2)), float(match.group(3)), match.group(4)


def main():
    binaries_dir, summary_path, rounds = sys.argv[1], sys.argv[2], int(sys.argv[3])
    workloads = []
    for spec in sys.argv[4:]:
        excerpts, _, one = spec.partition(":")
        workloads.append((int(excerpts), one == "one"))
    suffix = ".exe" if os.name == "nt" else ""
    binaries = {variant: os.path.join(binaries_dir, variant + suffix) for variant in VARIANTS}

    rows = []
    with open("results.tsv", "w", encoding="utf-8") as results:
        results.write("round\texcerpts\tone\tvariant\tactual_excerpts\tedits_per_sync\tmedian_us\thash\n")
        for round_index in range(rounds):
            order = VARIANTS if round_index % 2 == 0 else VARIANTS[::-1]
            for excerpts, one in workloads:
                for variant in order:
                    actual, edits, micros, digest = run(binaries[variant], excerpts, one)
                    rows.append((round_index, excerpts, one, variant, actual, edits, micros, digest))
                    results.write(
                        f"{round_index}\t{excerpts}\t{one}\t{variant}\t{actual}\t{edits}\t{micros}\t{digest}\n"
                    )
                    results.flush()
            print(f"round {round_index + 1}/{rounds} done", flush=True)

    summary = [
        f"{platform.platform()}, {platform.machine()}, {os.cpu_count()} CPUs, {rounds} runs per variant",
        "",
        "| Excerpts | Edits per sync | Before (us) | After (us) | After faster |",
        "|---|---|---|---|---|",
    ]
    for excerpts, one in workloads:
        selected = [row for row in rows if row[1:3] == (excerpts, one)]
        digests = {row[7] for row in selected}
        if len(digests) != 1:
            sys.exit(f"{excerpts} excerpts: the variants left different text: {digests}")
        times = {variant: [row[6] for row in selected if row[3] == variant] for variant in VARIANTS}
        faster = sum(after < before for before, after in zip(times["before"], times["after"]))
        summary.append(
            f"| {selected[0][4]:,} | {selected[0][5]:,} "
            f"| {statistics.median(times['before']):.1f} | {statistics.median(times['after']):.1f} "
            f"| {faster}/{rounds} |"
        )
    output = "\n".join(summary) + "\n"
    print(output)
    with open(summary_path, "a", encoding="utf-8") as file:
        file.write(output)


main()
