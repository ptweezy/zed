#!/usr/bin/env python3
"""Switches kernel_options.rs between main ("before") and the pull request ("after"). Idempotent."""

import json
import pathlib
import sys

PATH = pathlib.Path(__file__).resolve().parents[2] / "crates/repl/src/components/kernel_options.rs"
PAIRS = json.loads('[["use std::sync::Arc;\\n", "use std::rc::Rc;\\nuse std::sync::Arc;\\n"], ["    selected_index: usize,\\n    on_select: OnSelect,\\n}", "    selected_index: usize,\\n    on_select: Rc<dyn Fn(KernelSpecification, &mut Window, &mut App)>,\\n}"], ["    fn render(self, window: &mut Window, cx: &mut App) -> impl IntoElement {\\n        let store = ReplStore::global(cx);\\n        store.update(cx, |store, cx| store.ensure_kernelspecs(cx));\\n        let store = store.read(cx);\\n\\n        let all_entries = build_grouped_entries(store, self.worktree_id);\\n        let selected_kernelspec = store.active_kernelspec(self.worktree_id, None, cx);\\n        let selected_index = all_entries\\n            .iter()\\n            .position(|entry| {\\n                if let KernelPickerEntry::Kernel { spec, .. } = entry {\\n                    selected_kernelspec.as_ref() == Some(spec)\\n                } else {\\n                    false\\n                }\\n            })\\n            .unwrap_or_else(|| KernelPickerDelegate::first_selectable_index(&all_entries));\\n\\n        let delegate = KernelPickerDelegate {\\n            on_select: self.on_select,\\n            all_entries: all_entries.clone(),\\n            filtered_entries: all_entries,\\n            selected_kernelspec,\\n            selected_index,\\n        };\\n\\n        let picker_view = cx.new(|cx| {\\n            Picker::list(delegate, window, cx)\\n                .list_measure_all()\\n                .popover()\\n        });\\n\\n        PopoverMenu::new(\\"kernel-switcher\\")\\n            .menu(move |_window, _cx| Some(picker_view.clone()))\\n            .trigger_with_tooltip(self.trigger, self.tooltip)\\n            .attach(gpui::Anchor::BottomLeft)\\n", "    fn render(self, _window: &mut Window, cx: &mut App) -> impl IntoElement {\\n        let store = ReplStore::global(cx);\\n        store.update(cx, |store, cx| store.ensure_kernelspecs(cx));\\n        let on_select: Rc<dyn Fn(KernelSpecification, &mut Window, &mut App)> =\\n            self.on_select.into();\\n        let worktree_id = self.worktree_id;\\n\\n        PopoverMenu::new(\\"kernel-switcher\\")\\n            .menu(move |window, cx| {\\n                let store = ReplStore::global(cx);\\n                let store = store.read(cx);\\n\\n                let all_entries = build_grouped_entries(store, worktree_id);\\n                let selected_kernelspec = store.active_kernelspec(worktree_id, None, cx);\\n                let selected_index = all_entries\\n                    .iter()\\n                    .position(|entry| {\\n                        if let KernelPickerEntry::Kernel { spec, .. } = entry {\\n                            selected_kernelspec.as_ref() == Some(spec)\\n                        } else {\\n                            false\\n                        }\\n                    })\\n                    .unwrap_or_else(|| KernelPickerDelegate::first_selectable_index(&all_entries));\\n\\n                let delegate = KernelPickerDelegate {\\n                    on_select: on_select.clone(),\\n                    all_entries: all_entries.clone(),\\n                    filtered_entries: all_entries,\\n                    selected_kernelspec,\\n                    selected_index,\\n                };\\n\\n                Some(cx.new(|cx| {\\n                    Picker::list(delegate, window, cx)\\n                        .list_measure_all()\\n                        .popover()\\n                }))\\n            })\\n            .trigger_with_tooltip(self.trigger, self.tooltip)\\n            .attach(gpui::Anchor::BottomLeft)\\n"]]')


def main():
    variant = sys.argv[1]
    text = PATH.read_text(encoding="utf-8")
    newline = "\r\n" if "\r\n" in text else "\n"
    text = text.replace("\r\n", "\n")
    for before, after in PAIRS:
        old, new = (after, before) if variant == "before" else (before, after)
        if text.count(new) == 1 and text.count(old) == 0:
            continue
        if text.count(old) != 1:
            sys.exit(f"snippet not found for {variant}: {old[:60]!r}")
        text = text.replace(old, new)
    PATH.write_text(text.replace("\n", newline), encoding="utf-8")
    print(f"{PATH.name} is set to {variant}")


main()
