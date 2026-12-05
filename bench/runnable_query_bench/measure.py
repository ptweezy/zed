#!/usr/bin/env python3
"""Measures whole-buffer `runnable_ranges` with main's Rust runnables query and with the anchored one.

usage: measure.py <binary> <summary-file> <rounds> <label>=<source file>[:<bytes>] ...

Run from the repository root. One binary reads either query file; each run is its own process and
reports the median of 7 collections; the variant that goes first alternates by round. Then collects
the runnables of every tracked Rust file once per variant and compares them. Writes results.tsv and
corpus-<variant>.txt to the current directory and appends Markdown to the summary file.
"""

import collections
import os
import platform
import re
import statistics
import subprocess
import sys

DIRECTORY = os.path.dirname(os.path.abspath(__file__))
VARIANTS = ["base", "head"]
BENCH_TEST = "crates/language/tests/bench_runnable_ranges.rs"


def bench(binary, test, env):
    process = subprocess.run(
        [binary, "--exact", test, "--nocapture", "--test-threads=1"],
        env=dict(os.environ, **env),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if process.returncode != 0:
        sys.exit(f"{test} failed with {env}\n{process.stdout[-4000:]}")
    return process.stdout


def run(binary, variant, path, max_bytes):
    env = {
        "BENCH_QUERY": os.path.join(DIRECTORY, f"{variant}.scm"),
        "BENCH_FILE": path,
        "BENCH_MODES": "full",
        "BENCH_ITERS": "7",
    }
    if max_bytes:
        env["BENCH_BYTES"] = max_bytes
    output = bench(binary, "bench_runnable_ranges", env)
    size = re.search(r"BENCH bytes=(\d+)", output)
    match = re.search(r"full_us=([0-9.]+) runnables=(\d+)", output)
    if not size or not match:
        sys.exit(f"no result for {variant} {path}\n{output[-4000:]}")
    return int(size[1]), float(match[1]), int(match[2])


def corpus(binary, variant, list_path):
    out = os.path.abspath(f"corpus-{variant}.txt")
    env = {
        "BENCH_QUERY": os.path.join(DIRECTORY, f"{variant}.scm"),
        "BENCH_CORPUS": list_path,
        "BENCH_OUT": out,
    }
    output = bench(binary, "bench_runnable_corpus", env)
    match = re.search(r"BENCH corpus files=(\d+) bytes=(\d+) runnables=(\d+) total_us=(\d+)", output)
    if not match:
        sys.exit(f"no corpus result for {variant}\n{output[-4000:]}")
    rows = collections.Counter()
    with open(out, encoding="utf-8", errors="replace") as file:
        for line in file:
            if line.startswith("R "):
                rows[line.rstrip("\n")] += 1
    return [int(value) for value in match.groups()], rows


def main():
    binary, summary_path, rounds = os.path.abspath(sys.argv[1]), sys.argv[2], int(sys.argv[3])
    summary = [
        f"{platform.platform()}, {platform.machine()}, {os.cpu_count()} CPUs, {rounds} runs per variant",
        "",
        "| File | Bytes | Runnables, main | This PR | main (ms) | This PR (ms) | Ratio | Runs faster |",
        "|---|---|---|---|---|---|---|---|",
    ]
    with open("results.tsv", "w", encoding="utf-8") as results:
        results.write("case\tround\tvariant\tbytes\trunnables\tmicros\n")
        for case in sys.argv[4:]:
            label, _, spec = case.partition("=")
            path, _, max_bytes = spec.partition(":")
            path = os.path.abspath(path)
            samples = {variant: [] for variant in VARIANTS}
            counts = {}
            wins = 0
            for index in range(rounds):
                order = VARIANTS if index % 2 == 0 else VARIANTS[::-1]
                pair = {}
                for variant in order:
                    size, micros, count = run(binary, variant, path, max_bytes)
                    samples[variant].append(micros)
                    counts[variant] = count
                    pair[variant] = micros
                    results.write(f"{label}\t{index}\t{variant}\t{size}\t{count}\t{micros:.1f}\n")
                    results.flush()
                wins += pair["head"] < pair["base"]
            base, head = (statistics.median(samples[variant]) for variant in VARIANTS)
            summary.append(
                f"| {label} | {size:,} | {counts['base']} | {counts['head']} | {base / 1000:.1f} | {head / 1000:.1f} | {base / head:.1f} | {wins}/{rounds} |"
            )
            print(summary[-1], flush=True)

    tracked = subprocess.run(
        ["git", "ls-files", "*.rs"], stdout=subprocess.PIPE, text=True, encoding="utf-8", check=True
    ).stdout.splitlines()
    list_path = os.path.abspath("corpus.txt")
    with open(list_path, "w", encoding="utf-8") as file:
        for path in tracked:
            if path != BENCH_TEST:
                file.write(os.path.abspath(path) + "\n")
    totals, rows = {}, {}
    for variant in VARIANTS:
        totals[variant], rows[variant] = corpus(binary, variant, list_path)
        print(variant, totals[variant], flush=True)
    only_base, only_head = rows["base"] - rows["head"], rows["head"] - rows["base"]
    detached = sum(count for row, count in only_base.items() if "rust-doc-test" in row and " detached " in row)
    summary += [
        "",
        f"Every tracked Rust file ({totals['base'][0]:,} files, {totals['base'][1] / 1e6:.1f} MB): "
        f"{totals['base'][3] / 1e6:.2f} s → {totals['head'][3] / 1e6:.2f} s; "
        f"runnables {totals['base'][2]:,} → {totals['head'][2]:,}; "
        f"only on main: {sum(only_base.values())} ({detached} doc tests for a later item); "
        f"only with this PR: {sum(only_head.values())}",
        "",
    ]
    output = "\n".join(summary) + "\n"
    print(output)
    with open(summary_path, "a", encoding="utf-8") as file:
        file.write(output)


main()
