#!/usr/bin/env python3
"""Sets the terminal crate to main's selection text (before) or the pull request's (after).

Before: `make_content` builds the selected text on every sync. After: `Terminal::selection_text`
builds it on the first read after a sync. Edits the text in place so that CRLF checkouts on
Windows work too.
"""

import sys

ALACRITTY = "crates/terminal/src/alacritty.rs"
TERMINAL = "crates/terminal/src/terminal.rs"
CHANGES = [
    (
        ALACRITTY,
        "    }));\n"
        "\n"
        "    let selection_text = if content.selection.is_some() {\n"
        "        term.selection_to_string()\n"
        "    } else {\n"
        "        None\n"
        "    };\n"
        "\n"
        "    let grid = term.grid();\n",
        "    }));\n\n    let grid = term.grid();\n",
    ),
    (
        ALACRITTY,
        "        selection_text,\n        selection: content\n",
        "        selection_text: Default::default(),\n        selection: content\n",
    ),
    (
        TERMINAL,
        "    borrow::Cow,\n    cmp::{self, min},\n",
        "    borrow::Cow,\n    cell::OnceCell,\n    cmp::{self, min},\n",
    ),
    (
        TERMINAL,
        "    pub selection_text: Option<String>,\n",
        "    selection_text: OnceCell<Option<String>>,\n",
    ),
    (
        TERMINAL,
        "    pub fn last_content(&self) -> &Content {\n"
        "        &self.last_content\n"
        "    }\n"
        "\n"
        "    pub fn set_cursor_shape(",
        "    pub fn last_content(&self) -> &Content {\n"
        "        &self.last_content\n"
        "    }\n"
        "\n"
        "    /// Built on first use after each sync, since copying a large selection on every frame is slow.\n"
        "    pub fn selection_text(&self) -> Option<&str> {\n"
        "        self.last_content\n"
        "            .selection_text\n"
        "            .get_or_init(|| selection_text(&self.term.lock_unfair()))\n"
        "            .as_deref()\n"
        "    }\n"
        "\n"
        "    pub fn set_cursor_shape(",
    ),
    (
        TERMINAL,
        '            assert_eq!(terminal.last_content.selection_text.as_deref(), Some("old"));\n',
        '            assert_eq!(terminal.selection_text(), Some("old"));\n',
    ),
    (
        TERMINAL,
        "            assert!(terminal.last_content.selection_text.is_none());\n",
        "            assert!(terminal.selection_text().is_none());\n",
    ),
    (
        TERMINAL,
        "        assert_eq!(terminal.entity_id(), entity_id);\n"
        "    }\n"
        "\n"
        "    #[gpui::test]\n"
        "    async fn test_replace_display_output_discards_superseded_resizes(",
        "        assert_eq!(terminal.entity_id(), entity_id);\n"
        "    }\n"
        "\n"
        "    #[gpui::test]\n"
        "    async fn test_selection_text_is_built_on_demand(cx: &mut TestAppContext) {\n"
        '        let (terminal, cx) = init_terminal_test_with_window(cx, b"one two");\n'
        "        terminal.update_in(cx, |terminal, window, cx| {\n"
        "            assert_eq!(terminal.selection_text(), None);\n"
        "            let range = Range::new(Point::new(0, 0), Point::new(0, 2));\n"
        "            terminal.set_selection(Some(Selection::simple_range(range)));\n"
        "            terminal.sync(MouseInputMode::ReportToTerminal, window, cx);\n"
        "            assert!(terminal.last_content.selection_text.get().is_none());\n"
        '            assert_eq!(terminal.selection_text(), Some("one"));\n'
        "\n"
        '            terminal.write_output(b"\\rsix", cx);\n'
        "            terminal.sync(MouseInputMode::ReportToTerminal, window, cx);\n"
        '            assert_eq!(terminal.selection_text(), Some("six"));\n'
        "        });\n"
        "    }\n"
        "\n"
        "    #[gpui::test]\n"
        "    async fn test_replace_display_output_discards_superseded_resizes(",
    ),
]


def main():
    variant = sys.argv[1] if len(sys.argv) == 2 else ""
    if variant not in ("before", "after"):
        sys.exit("usage: set_variant.py before|after")
    for path in (ALACRITTY, TERMINAL):
        with open(path, encoding="utf-8", newline="") as file:
            original = file.read()
        newline = "\r\n" if "\r\n" in original else "\n"
        source = original
        for change_path, before, after in CHANGES:
            if change_path != path:
                continue
            before, after = before.replace("\n", newline), after.replace("\n", newline)
            old, new = (after, before) if variant == "before" else (before, after)
            if source.count(old) == 0 and source.count(new) == 1:
                continue
            if source.count(old) != 1:
                sys.exit(f"expected one {old!r} in {path}")
            source = source.replace(old, new)
        if source != original:
            with open(path, "w", encoding="utf-8", newline="") as file:
                file.write(source)
    print(f"the terminal crate is set to {variant}")


main()
