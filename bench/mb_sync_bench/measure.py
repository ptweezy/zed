#!/usr/bin/env python3
"""Runs the multibuffer sync benchmark once per process, alternating which variant goes first each round.

usage: measure.py <binaries-dir> <summary-file> <rounds> <stride>[:lang] ...

Each workload is a 20,000-line buffer with one-line excerpts every <stride> lines; ":lang" adds a
Rust grammar. Writes every run to results.tsv and appends a Markdown table of medians to the
summary file. Exits with an error if the variants leave different multibuffer text.
"""

import os
import platform
import re
import statistics
import subprocess
import sys

VARIANTS = ["before", "after"]
PATTERN = re.compile(r"BENCH excerpts=(\d+) median_us=([0-9.]+) hash=([0-9a-f]+)")


def run(binary, stride, lang):
    env = dict(os.environ, LINES="20000", STRIDE=str(stride), ITERS="300")
    env.pop("WITH_LANG", None)
    if lang:
        env["WITH_LANG"] = "1"
    command = [
        binary,
        "--exact",
        "multi_buffer_tests::bench_sync_many_excerpts",
        "--ignored",
        "--nocapture",
        "--test-threads=1",
    ]
    process = subprocess.run(
        command, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8"
    )
    match = PATTERN.search(process.stdout)
    if process.returncode != 0 or not match:
        sys.exit(f"{binary} failed for stride {stride}\n{process.stdout}")
    return int(match.group(1)), float(match.group(2)), match.group(3)


def main():
    binaries_dir, summary_path, rounds = sys.argv[1], sys.argv[2], int(sys.argv[3])
    workloads = []
    for spec in sys.argv[4:]:
        stride, _, lang = spec.partition(":")
        workloads.append((int(stride), lang == "lang"))
    suffix = ".exe" if os.name == "nt" else ""
    binaries = {variant: os.path.join(binaries_dir, variant + suffix) for variant in VARIANTS}

    rows = []
    with open("results.tsv", "w", encoding="utf-8") as results:
        results.write("round\tstride\tlang\tvariant\texcerpts\tmedian_us\thash\n")
        for round_index in range(rounds):
            order = VARIANTS if round_index % 2 == 0 else VARIANTS[::-1]
            for stride, lang in workloads:
                for variant in order:
                    excerpts, micros, digest = run(binaries[variant], stride, lang)
                    rows.append((round_index, stride, lang, variant, excerpts, micros, digest))
                    results.write(f"{round_index}\t{stride}\t{lang}\t{variant}\t{excerpts}\t{micros}\t{digest}\n")
                    results.flush()
            print(f"round {round_index + 1}/{rounds} done", flush=True)

    summary = [
        f"{platform.platform()}, {platform.machine()}, {os.cpu_count()} CPUs, {rounds} runs per variant",
        "",
        "| Excerpts | Rust grammar | Before (µs) | After (µs) | After faster |",
        "|---|---|---|---|---|",
    ]
    for stride, lang in workloads:
        selected = [row for row in rows if row[1:3] == (stride, lang)]
        digests = {row[6] for row in selected}
        if len(digests) != 1:
            sys.exit(f"stride {stride}: the variants left different text: {digests}")
        times = {variant: [row[5] for row in selected if row[3] == variant] for variant in VARIANTS}
        faster = sum(after < before for before, after in zip(times["before"], times["after"]))
        summary.append(
            f"| {selected[0][4]:,} | {'yes' if lang else 'no'} "
            f"| {statistics.median(times['before']):.1f} | {statistics.median(times['after']):.1f} "
            f"| {faster}/{rounds} |"
        )
    output = "\n".join(summary) + "\n"
    print(output)
    with open(summary_path, "a", encoding="utf-8") as file:
        file.write(output)


main()
