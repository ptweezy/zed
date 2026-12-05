#!/usr/bin/env python3
"""Sets crates/text/src/text.rs to main's ranged edit query (before) or the pull request's (after).

Edits the text in place so that CRLF checkouts on Windows work too.
"""

import sys

PATH = "crates/text/src/text.rs"
CHANGES = [
    (
        "        let mut cursor = self.fragments.filter(&None, move |summary| {\n"
        "            !since.observed_all(&summary.max_version)\n"
        "        });\n"
        "        cursor.next();\n"
        "        let fragments_cursor = Some(cursor);\n"
        "        let start_fragment_id = self.fragment_id_for_anchor(&range.start);\n"
        "        let (start, _, item) = self\n",
        "        let start_fragment_id = self.fragment_id_for_anchor(&range.start);\n"
        "        let mut cursor = self.fragments.filter(&None, move |summary| {\n"
        "            !since.observed_all(&summary.max_version) && summary.max_id >= *start_fragment_id\n"
        "        });\n"
        "        cursor.next();\n"
        "        let fragments_cursor = Some(cursor);\n"
        "        let (start, _, item) = self\n",
    ),
    (
        "        while let Some(fragment) = cursor.item() {\n"
        "            if fragment.id < *self.range.start.0 {\n"
        "                cursor.next();\n"
        "                continue;\n"
        "            } else if fragment.id > *self.range.end.0 {\n"
        "                break;\n"
        "            }\n",
        "        while let Some(fragment) = cursor.item() {\n"
        "            if fragment.id > *self.range.end.0 {\n"
        "                break;\n"
        "            }\n",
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
