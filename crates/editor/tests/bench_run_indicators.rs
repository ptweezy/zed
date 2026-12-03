//! Temporary benchmark for the runner workflow; not part of the pull request.
//!
//! Shows `editor_tests.rs` (684 `#[gpui::test]` functions) in an editor with a runnable on the `fn`
//! line of each test, as the Rust runnables query produces, scrolls to BENCH_TOP, and times drawing
//! the window after the editor notifies (keystroke, blink) and after a refresh.
use std::{path::PathBuf, sync::Arc, time::Instant};

use editor::{Editor, EditorMode, SelectionEffects};
use gpui::{App, AppContext as _, Focusable as _, TestAppContext, VisualTestContext, point, px, size};
use language::{Buffer, Point};
use multi_buffer::MultiBuffer;
use settings::{SettingsStore, WorktreeId};
use util::{
    paths::PathStyle,
    rel_path::{RelPath, rel_path},
};

struct BenchFile(Arc<RelPath>);

impl language::File for BenchFile {
    fn as_local(&self) -> Option<&dyn language::LocalFile> {
        None
    }

    fn disk_state(&self) -> language::DiskState {
        language::DiskState::New
    }

    fn path(&self) -> &Arc<RelPath> {
        &self.0
    }

    fn full_path(&self, _: &App) -> PathBuf {
        self.0.as_std_path().to_path_buf()
    }

    fn path_style(&self, _: &App) -> PathStyle {
        PathStyle::local()
    }

    fn file_name<'a>(&'a self, _: &'a App) -> &'a str {
        self.0.file_name().unwrap_or_default()
    }

    fn worktree_id(&self, _: &App) -> WorktreeId {
        WorktreeId::from_usize(0)
    }

    fn to_proto(&self, _: &App) -> rpc::proto::File {
        unimplemented!()
    }

    fn is_private(&self) -> bool {
        false
    }
}

fn env(name: &str, default: u32) -> u32 {
    std::env::var(name)
        .ok()
        .and_then(|value| value.parse().ok())
        .unwrap_or(default)
}

fn median_us(mut samples: Vec<std::time::Duration>) -> f64 {
    samples.sort();
    samples[samples.len() / 2].as_secs_f64() * 1e6
}

#[gpui::test]
fn bench_run_indicators(cx: &mut TestAppContext) {
    let top = env("BENCH_TOP", 3410);
    let max_runnables = env("BENCH_RUNNABLES", u32::MAX) as usize;
    let frames = env("BENCH_FRAMES", 300) as usize;
    let text =
        std::fs::read_to_string(concat!(env!("CARGO_MANIFEST_DIR"), "/tests/editor_tests_rs.txt"))
            .expect("read editor_tests_rs.txt");
    let mut runnables = Vec::new();
    let mut after_attribute = false;
    for (row, line) in text.lines().enumerate() {
        if line.trim_start().starts_with("#[gpui::test") {
            after_attribute = true;
        } else if after_attribute && let Some(column) = line.find("fn ") {
            after_attribute = false;
            runnables.push((row as u32, column as u32));
        }
    }
    runnables.truncate(max_runnables);

    cx.update(|cx| {
        assets::Assets.load_test_fonts(cx);
        let store = SettingsStore::test(cx);
        cx.set_global(store);
        theme_settings::init(theme::LoadThemes::JustBase, cx);
        release_channel::init(semver::Version::new(0, 0, 0), cx);
        editor::init(cx);
    });
    let rust = languages::language("rust", tree_sitter_rust::LANGUAGE.into());
    let buffer = cx.new(|cx| {
        let mut buffer = Buffer::local(text.clone(), cx).with_language(rust, cx);
        // Runnables are cleared for buffers without a file.
        buffer.file_updated(
            Arc::new(BenchFile(rel_path("editor_tests.rs").into())),
            cx,
        );
        buffer
    });
    let multibuffer = cx.new(|cx| MultiBuffer::singleton(buffer, cx));
    let window =
        cx.add_window(|window, cx| Editor::new(EditorMode::full(), multibuffer, None, window, cx));
    let editor = window.root(cx).unwrap();
    let cx = &mut VisualTestContext::from_window(*window, cx);
    cx.simulate_resize(size(px(1400.), px(1200.)));
    editor.update_in(cx, |editor, window, cx| {
        editor.set_scroll_position(point(0., top as f64), window, cx);
        editor.change_selections(SelectionEffects::no_scroll(), window, cx, |selections| {
            selections.select_ranges([Point::new(top + 10, 0)..Point::new(top + 10, 0)])
        });
    });
    cx.update(|window, cx| window.focus(&editor.focus_handle(cx), cx));
    cx.run_until_parked();
    editor.update(cx, |editor, cx| {
        for &(row, column) in &runnables {
            editor.bench_insert_runnable(row, column, cx);
        }
    });
    cx.run_until_parked();

    let notify_draw = |cx: &mut VisualTestContext| {
        editor.update(cx, |_, cx| cx.notify());
        cx.update(|window, cx| window.draw(cx).clear(cx));
    };
    let refresh_draw = |cx: &mut VisualTestContext| {
        cx.update(|window, cx| {
            window.refresh();
            window.draw(cx).clear(cx);
        })
    };
    for _ in 0..20 {
        refresh_draw(cx);
        notify_draw(cx);
    }
    let mut notify_times = Vec::with_capacity(frames);
    for _ in 0..frames {
        let start = Instant::now();
        notify_draw(cx);
        notify_times.push(start.elapsed());
    }
    let mut refresh_times = Vec::with_capacity(frames);
    for _ in 0..frames {
        let start = Instant::now();
        refresh_draw(cx);
        refresh_times.push(start.elapsed());
    }

    let rows = editor.update_in(cx, |editor, window, cx| {
        editor.bench_run_indicator_rows(top, top + 60, window, cx)
    });
    assert!(!rows.is_empty(), "no run indicators in view");
    let state = format!("{}:{rows:?}", runnables.len());
    let hash = state.bytes().fold(0xcbf2_9ce4_8422_2325_u64, |hash, byte| {
        (hash ^ u64::from(byte)).wrapping_mul(0x0100_0000_01b3)
    });
    println!(
        "BENCH runnables={} visible_indicators={} notify_us={:.1} refresh_us={:.1} hash={hash:016x}",
        runnables.len(),
        rows.len(),
        median_us(notify_times),
        median_us(refresh_times),
    );
}
