#!/usr/bin/env python3
"""Sets BlockMapWriter::fold_or_unfold_buffers to main's version (before) or to the one that
skips buffers whose folded state doesn't change (after)."""

import sys

PATH = "crates/editor/src/display_map/block_map.rs"
BEFORE = (
    "            if fold {\n"
    "                self.block_map.folded_buffers.insert(buffer_id);\n"
    "            } else {\n"
    "                self.block_map.folded_buffers.remove(&buffer_id);\n"
    "            }\n"
    "            ranges.extend(multi_buffer_snapshot.range_for_buffer(buffer_id));\n"
)
AFTER = (
    "            let changed = if fold {\n"
    "                self.block_map.folded_buffers.insert(buffer_id)\n"
    "            } else {\n"
    "                self.block_map.folded_buffers.remove(&buffer_id)\n"
    "            };\n"
    "            if changed {\n"
    "                ranges.extend(multi_buffer_snapshot.range_for_buffer(buffer_id));\n"
    "            }\n"
)


def main():
    variant = sys.argv[1]
    if variant not in ("before", "after"):
        sys.exit("usage: set_unfold_variant.py before|after")
    with open(PATH, encoding="utf-8", newline="") as file:
        original = file.read()
    newline = "\r\n" if "\r\n" in original else "\n"
    before, after = BEFORE.replace("\n", newline), AFTER.replace("\n", newline)
    old, new = (after, before) if variant == "before" else (before, after)
    source = original
    if source.count(new) != 1:
        if source.count(old) != 1:
            sys.exit(f"expected one of {old!r} in {PATH}")
        source = source.replace(old, new)
    if source != original:
        with open(PATH, "w", encoding="utf-8", newline="") as file:
            file.write(source)
    print(f"{PATH} is set to {variant}")


main()
