#!/usr/bin/env python3
"""Sets crates/editor/src/fold.rs to main's gutter checks (before) or the pull request's (after).

Edits the text in place so that CRLF checkouts on Windows work too.
"""

import sys

PATH = "crates/editor/src/fold.rs"
CHANGES = [
    (
        "            }\n        }\n\n        is_foldable |= ",
        "            }\n        }\n\n        if !folded && !row_contains_cursor && !self.gutter_hovered {\n            return None;\n        }\n\n        is_foldable |= ",
    ),
    (
        "        if folded || (is_foldable && (row_contains_cursor || self.gutter_hovered)) {",
        "        if folded || is_foldable {",
    ),
    (
        "    ) -> Option<AnyElement> {\n        let folded = self.is_line_folded(buffer_row);\n        if let Crease::Inline",
        "    ) -> Option<AnyElement> {\n        if let Crease::Inline",
    ),
    (
        "            let render_trailer = render_trailer.as_ref()?;\n            Some(render_trailer(",
        "            let render_trailer = render_trailer.as_ref()?;\n            let folded = self.is_line_folded(buffer_row);\n            Some(render_trailer(",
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
