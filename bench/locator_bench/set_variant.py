#!/usr/bin/env python3
"""Sets crates/text/src/locator.rs to main's `Locator::between` (before) or the pull request's (after).

Edits the text in place so that CRLF checkouts on Windows work too.
"""

import sys

PATH = "crates/text/src/locator.rs"
BEFORE = (
    "            // This shift is essential! It optimizes for the common case of sequential typing.\n"
    "            let mid = lhs + ((rhs.saturating_sub(lhs)) >> 48);\n"
)
AFTER = (
    "            let gap = rhs.saturating_sub(lhs);\n"
    "            // This shift is essential! It optimizes for the common case of sequential typing.\n"
    "            let mid = match gap >> 48 {\n"
    "                // Take the slot just below `rhs` before resorting to another digit. Otherwise\n"
    "                // every edit in a run that moves backwards, like holding backspace, would get\n"
    "                // a locator one digit longer than the last.\n"
    "                0 if gap > 1 => rhs - 1,\n"
    "                step => lhs + step,\n"
    "            };\n"
)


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
    if source.count(new) != 1:
        if source.count(old) != 1:
            sys.exit(f"expected one of {old!r} in {PATH}")
        source = source.replace(old, new)
    if source != original:
        with open(PATH, "w", encoding="utf-8", newline="") as file:
            file.write(source)
    print(f"{PATH} is set to {variant}")


main()
