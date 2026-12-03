#!/usr/bin/env python3
"""Switches the run indicator code between main ("before") and the pull request ("after"). Idempotent."""

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
PAIRS = json.loads('[["crates/editor/src/editor.rs", "        self.runnables\\n            .all_runnables()\\n            .filter_map(|tasks| {\\n", "        snapshot\\n            .buffer_snapshot()\\n            .range_to_buffer_ranges(range.start..range.end)\\n            .into_iter()\\n            .flat_map(|(buffer, buffer_range, _)| {\\n                let rows = buffer.offset_to_point(buffer_range.start.0).row\\n                    ..=buffer.offset_to_point(buffer_range.end.0).row;\\n                self.runnables.runnables_in_rows(buffer, rows)\\n            })\\n            .filter_map(|tasks| {\\n"], ["crates/editor/src/runnables.rs", "    pub fn all_runnables(&self) -> impl Iterator<Item = &RunnableTasks> {\\n        self.runnables\\n            .values()\\n            .flat_map(|(_, tasks)| tasks.values())\\n    }\\n\\n", "    pub fn runnables_in_rows(\\n        &self,\\n        buffer: &BufferSnapshot,\\n        rows: std::ops::RangeInclusive<BufferRow>,\\n    ) -> impl Iterator<Item = &RunnableTasks> {\\n        let entry = self.runnables.get(&buffer.remote_id());\\n        // Rows match the buffer only at the version they were computed for.\\n        let rows = match entry {\\n            Some((version, _)) if buffer.version().changed_since(version) => 0..=BufferRow::MAX,\\n            _ => rows,\\n        };\\n        entry\\n            .into_iter()\\n            .flat_map(move |(_, tasks)| tasks.range(rows.clone()).map(|(_, tasks)| tasks))\\n    }\\n\\n"], ["crates/editor/src/runnables.rs", "use language::{Buffer, BufferRow, Runnable};", "use language::{Buffer, BufferRow, BufferSnapshot, Runnable};"]]')


def main():
    variant = sys.argv[1]
    for path in sorted({path for path, _, _ in PAIRS}):
        file = ROOT / path
        text = file.read_text(encoding="utf-8")
        newline = "\r\n" if "\r\n" in text else "\n"
        text = text.replace("\r\n", "\n")
        for pair_path, before, after in PAIRS:
            if pair_path != path:
                continue
            old, new = (after, before) if variant == "before" else (before, after)
            if text.count(new) == 1 and text.count(old) == 0:
                continue
            if text.count(old) != 1:
                sys.exit(f"snippet not found in {path} for {variant}: {old[:60]!r}")
            text = text.replace(old, new)
        file.write_text(text.replace("\n", newline), encoding="utf-8")
    print(f"run indicators are set to {variant}")


main()
