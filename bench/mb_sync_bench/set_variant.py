#!/usr/bin/env python3
"""Sets crates/multi_buffer/src/multi_buffer.rs to main's sync (before) or the pull request's (after).

Edits the text in place so that CRLF checkouts on Windows work too.
"""

import sys

PATH = "crates/multi_buffer/src/multi_buffer.rs"
CHANGES = [
    (
        "            let buffer_id = buffer.remote_id();\n\n            buffer_snapshots.insert(",
        "            let buffer_id = buffer.remote_id();\n            let buffer_snapshot = buffer.snapshot();\n\n            buffer_snapshots.insert(",
    ),
    (
        "                    buffer_snapshot: buffer.snapshot(),\n                    status: BufferStatus::new(buffer),",
        "                    buffer_snapshot: buffer_snapshot.clone(),\n                    status: BufferStatus::new(buffer),",
    ),
    (
        "                        old_excerpt.path_key_index,\n                        &buffer.snapshot(),",
        "                        old_excerpt.path_key_index,\n                        &buffer_snapshot,",
    ),
]


def main():
    variant = sys.argv[1]
    if variant not in ("before", "after"):
        sys.exit("usage: set_variant.py before|after")
    with open(PATH, encoding="utf-8", newline="") as file:
        original = file.read()
    newline = "\r\n" if "\r\n" in original else "\n"
    source = original
    for before, after in CHANGES:
        before, after = before.replace("\n", newline), after.replace("\n", newline)
        old, new = (after, before) if variant == "before" else (before, after)
        if source.count(old) == 0 and source.count(new) == 1:
            continue
        if source.count(old) != 1:
            sys.exit(f"expected one {old!r} in {PATH}")
        source = source.replace(old, new)
    if source != original:
        with open(PATH, "w", encoding="utf-8", newline="") as file:
            file.write(source)
    print(f"{PATH} is set to {variant}")


main()
