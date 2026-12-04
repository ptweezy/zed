"""Builds the agent_ui release test binary once and runs alternating base/fix streaming runs.

Usage: measure.py <summary-file> <runs>
"""

import json
import os
import re
import statistics
import subprocess
import sys

summary_path, runs = sys.argv[1], int(sys.argv[2])
build = subprocess.run(
    [
        "cargo", "test", "-p", "agent_ui", "--release", "--lib", "--no-run",
        "--message-format=json",
        "--config", "profile.release.codegen-units=16",
        "--config", "profile.release.lto=false",
    ],
    stdout=subprocess.PIPE, check=True, text=True,
)
binary = None
for line in build.stdout.splitlines():
    try:
        message = json.loads(line)
    except json.JSONDecodeError:
        continue
    if message.get("reason") == "compiler-artifact" and message["target"]["name"] == "agent_ui" and message.get("executable"):
        binary = message["executable"]
print("binary", binary, flush=True)

cases = [("10", {"LINES": "100", "STRIDE": "10"}), ("4", {"LINES": "100", "STRIDE": "4"})]
rows = {}
meta = {}
with open("results.tsv", "w") as results:
    for run in range(runs):
        for stride, case_env in cases:
            for variant in ["fix", "base"]:
                env = dict(os.environ, **case_env)
                if variant == "base":
                    env["BENCH_BASE"] = "1"
                output = subprocess.run(
                    [binary, "inline_assistant::tests::bench_streaming_rewrite", "--ignored", "--nocapture", "--test-threads=1"],
                    env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                ).stdout
                match = re.search(r"BENCH .*", output)
                if not match:
                    print(output)
                    sys.exit(f"no BENCH line for stride={stride} variant={variant}")
                line = match.group(0)
                print(run, line, flush=True)
                results.write(line + "\n")
                fields = dict(re.findall(r"(\w+)=(\S+)", line))
                rows.setdefault((stride, variant), []).append(float(fields["per_chunk_us"]))
                meta[(stride, variant)] = fields

lines = ["| Deleted hunks | Editors created | Median ms per chunk | Min ms | Fix faster | Same text and layout |", "|---|---|---|---|---|---|"]
for stride, _ in cases:
    base, fix = rows[(stride, "base")], rows[(stride, "fix")]
    base_meta, fix_meta = meta[(stride, "base")], meta[(stride, "fix")]
    wins = sum(1 for before, after in zip(base, fix) if after < before)
    same = base_meta["hash"] == fix_meta["hash"] and base_meta["layout_hash"] == fix_meta["layout_hash"]
    lines.append(
        f"| {base_meta['deleted_blocks']} | {base_meta['editors_created']} → {fix_meta['editors_created']} "
        f"| {statistics.median(base) / 1000:.2f} → {statistics.median(fix) / 1000:.2f} "
        f"| {min(base) / 1000:.2f} → {min(fix) / 1000:.2f} | {wins}/{len(base)} | {same} |"
    )
report = "\n".join(lines) + "\n"
print(report)
with open(summary_path, "a") as summary:
    summary.write(report)
