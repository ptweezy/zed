#!/usr/bin/env python3
"""Sets the Selection arm of draw_invisibles in crates/editor/src/element.rs to a variant.

before: main. guard: skip when there are no selection ranges. filter: check each invisible
against the selections before computing its position. Handles CRLF checkouts.
"""

import sys

PATH = "crates/editor/src/element.rs"
BEFORE = """            ShowWhitespaceSetting::Selection => invisible_iter.for_each(|([start, _], paint)| {
                let invisible_point = DisplayPoint::new(row, start as u32);
                if !selection_ranges
                    .iter()
                    .any(|region| region.start <= invisible_point && invisible_point < region.end)
                {
                    return;
                }

                paint(window, cx);
            }),
"""
GUARD = "            ShowWhitespaceSetting::Selection if selection_ranges.is_empty() => (),\n" + BEFORE
FILTER = """            ShowWhitespaceSetting::Selection => self
                .invisibles
                .iter()
                .filter(|invisible| {
                    let (Invisible::Tab {
                        line_start_offset, ..
                    }
                    | Invisible::Whitespace {
                        line_start_offset, ..
                    }) = invisible;
                    let invisible_point = DisplayPoint::new(row, *line_start_offset as u32);
                    selection_ranges
                        .iter()
                        .any(|region| region.start <= invisible_point && invisible_point < region.end)
                })
                .map(extract_whitespace_info)
                .for_each(|(_, paint)| paint(window, cx)),
"""
VARIANTS = {"before": BEFORE, "guard": GUARD, "filter": FILTER}


def main():
    variant = sys.argv[1]
    if variant not in VARIANTS:
        sys.exit(f"usage: set_variant.py {'|'.join(VARIANTS)}")
    with open(PATH, encoding="utf-8", newline="") as file:
        original = file.read()
    newline = "\r\n" if "\r\n" in original else "\n"
    texts = {name: text.replace("\n", newline) for name, text in VARIANTS.items()}
    # GUARD contains BEFORE, so look for the longer variants first.
    current = next((name for name in ("guard", "filter", "before") if texts[name] in original), None)
    if current is None:
        sys.exit(f"no known variant in {PATH}")
    if original.count(texts[current]) != 1:
        sys.exit(f"expected one {current} block in {PATH}")
    source = original.replace(texts[current], texts[variant])
    if source != original:
        with open(PATH, "w", encoding="utf-8", newline="") as file:
            file.write(source)
    print(f"{PATH} is set to {variant}")


main()
