#!/usr/bin/env python3
"""Sets layout_inline_diagnostics in crates/editor/src/element.rs to main (before) or the early return (after).

Handles CRLF checkouts.
"""

import sys

PATH = "crates/editor/src/element.rs"
BEFORE = """    ) -> HashMap<DisplayRow, AnyElement> {
        let max_severity = match self
"""
AFTER = """    ) -> HashMap<DisplayRow, AnyElement> {
        if self.editor.read(cx).inline_diagnostics.is_empty() {
            return HashMap::default();
        }

        let max_severity = match self
"""


def main():
    variant = sys.argv[1]
    if variant not in ("before", "after"):
        sys.exit("usage: set_variant.py before|after")
    with open(PATH, encoding="utf-8", newline="") as file:
        original = file.read()
    newline = "\r\n" if "\r\n" in original else "\n"
    before, after = BEFORE.replace("\n", newline), AFTER.replace("\n", newline)
    old, new = (after, before) if variant == "before" else (before, after)
    source = original
    if not (source.count(old) == 0 and source.count(new) == 1):
        if source.count(old) != 1:
            sys.exit(f"expected one {old!r} in {PATH}")
        source = source.replace(old, new)
    if source != original:
        with open(PATH, "w", encoding="utf-8", newline="") as file:
            file.write(source)
    print(f"{PATH} is set to {variant}")


main()
