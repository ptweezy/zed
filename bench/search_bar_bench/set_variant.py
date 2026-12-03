#!/usr/bin/env python3
"""Sets crates/search/src/buffer_search.rs to main's per-render placeholders (before) or the pull request's (after).

Edits the text in place so that CRLF checkouts on Windows work too.
"""

import sys

PATH = "crates/search/src/buffer_search.rs"
CHANGES = [
    (
        "        } = self.supported_options(cx);\n"
        "\n"
        "        self.query_editor.update(cx, |query_editor, cx| {\n"
        "            if query_editor.placeholder_text(cx).is_none() {\n"
        "                query_editor.set_placeholder_text(\"Search…\", window, cx);\n"
        "            }\n"
        "        });\n"
        "\n"
        "        self.replacement_editor.update(cx, |editor, cx| {\n"
        "            editor.set_placeholder_text(\"Replace with…\", window, cx);\n"
        "        });\n"
        "\n"
        "        let mut color_override = None;\n",
        "        } = self.supported_options(cx);\n"
        "\n"
        "        let mut color_override = None;\n",
    ),
    (
        "            editor.set_use_selection_highlight(false);\n"
        "            editor\n",
        "            editor.set_use_selection_highlight(false);\n"
        "            editor.set_placeholder_text(\"Search…\", window, cx);\n"
        "            editor\n",
    ),
    (
        "            editor.set_offset_content(false, cx);\n"
        "            editor\n"
        "        });\n"
        "        cx.subscribe(&replacement_editor,",
        "            editor.set_offset_content(false, cx);\n"
        "            editor.set_placeholder_text(\"Replace with…\", window, cx);\n"
        "            editor\n"
        "        });\n"
        "        cx.subscribe(&replacement_editor,",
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
