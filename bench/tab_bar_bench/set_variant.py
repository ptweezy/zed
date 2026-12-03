#!/usr/bin/env python3
"""Sets crates/workspace/src/pane.rs to main's tab menu scans (before) or the pull request's (after).

Edits the text in place so that CRLF checkouts on Windows work too.
"""

import sys

PATH = "crates/workspace/src/pane.rs"
CHANGES = [
    (
        "        let total_items = self.items.len();\n"
        "        let has_multibuffer_items = self\n"
        "            .items\n"
        "            .iter()\n"
        "            .any(|item| item.buffer_kind(cx) == ItemBufferKind::Multibuffer);\n"
        "        let has_items_to_left = ix > 0;\n"
        "        let has_items_to_right = ix < total_items - 1;\n"
        "        let has_clean_items = self.items.iter().any(|item| !item.is_dirty(cx));\n",
        "        let total_items = self.items.len();\n"
        "        let has_items_to_left = ix > 0;\n"
        "        let has_items_to_right = ix < total_items - 1;\n",
    ),
    (
        "                    if let Some(pane) = pane.upgrade() {\n"
        "                        menu = menu\n",
        "                    if let Some(pane) = pane.upgrade() {\n"
        "                        let items = &pane.read(cx).items;\n"
        "                        let has_multibuffer_items = items\n"
        "                            .iter()\n"
        "                            .any(|item| item.buffer_kind(cx) == ItemBufferKind::Multibuffer);\n"
        "                        let has_clean_items = items.iter().any(|item| !item.is_dirty(cx));\n"
        "                        menu = menu\n",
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
