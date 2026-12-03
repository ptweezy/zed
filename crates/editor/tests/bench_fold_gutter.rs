//! Temporary benchmark for the runner workflow; not part of the pull request.
//!
//! Opens `crates/editor/src/element.rs` with the Rust grammar, scrolls to BENCH_TOP, puts the cursor
//! in view, folds two rows, and times (1) the gutter's crease toggle and trailer calls for
//! BENCH_ROWS rows and (2) drawing the whole `EditorElement`. Prints a signature of which rows
//! render a toggle or trailer, with the gutter hovered and not, so variants can be compared.
use std::{hint::black_box, time::Instant};

use editor::{Editor, EditorMode, SelectionEffects};
use gpui::{AppContext as _, TestAppContext, VisualTestContext, point, px, size};
use language::{Buffer, Point};
use multi_buffer::{MultiBuffer, MultiBufferRow};
use settings::SettingsStore;

fn env(name: &str, default: u32) -> u32 {
    std::env::var(name)
        .ok()
        .and_then(|value| value.parse().ok())
        .unwrap_or(default)
}

fn indent(line: &str) -> usize {
    line.len() - line.trim_start().len()
}

fn median_us(mut samples: Vec<std::time::Duration>) -> f64 {
    samples.sort();
    samples[samples.len() / 2].as_secs_f64() * 1e6
}

#[gpui::test]
fn bench_fold_gutter(cx: &mut TestAppContext) {
    let top = env("BENCH_TOP", 5000);
    let rows = env("BENCH_ROWS", 60);
    let frames = env("BENCH_FRAMES", 300) as usize;
    let text = std::fs::read_to_string(concat!(env!("CARGO_MANIFEST_DIR"), "/src/element.rs"))
        .expect("read element.rs");
    let lines: Vec<&str> = text.lines().collect();
    let fold_rows: Vec<u32> = (top + 20..top + rows)
        .filter(|&row| {
            let line = lines[row as usize];
            !line.trim().is_empty()
                && lines[row as usize + 1..]
                    .iter()
                    .find(|next| !next.trim().is_empty())
                    .is_some_and(|next| indent(next) > indent(line))
        })
        .step_by(3)
        .take(2)
        .collect();
    let cursor_row = top + 10;

    cx.update(|cx| {
        assets::Assets.load_test_fonts(cx);
        let store = SettingsStore::test(cx);
        cx.set_global(store);
        theme_settings::init(theme::LoadThemes::JustBase, cx);
        release_channel::init(semver::Version::new(0, 0, 0), cx);
        editor::init(cx);
    });
    let rust = languages::language("rust", tree_sitter_rust::LANGUAGE.into());
    let buffer = cx.new(|cx| Buffer::local(text.clone(), cx).with_language(rust, cx));
    let multibuffer = cx.new(|cx| MultiBuffer::singleton(buffer, cx));
    let window = cx.add_window(|window, cx| {
        Editor::new(EditorMode::full(), multibuffer, None, window, cx)
    });
    let editor = window.root(cx).unwrap();
    let cx = &mut VisualTestContext::from_window(*window, cx);
    cx.run_until_parked();
    editor.update_in(cx, |editor, window, cx| {
        editor.set_scroll_position(point(0., top as f64), window, cx);
        editor.change_selections(SelectionEffects::no_scroll(), window, cx, |selections| {
            selections.select_ranges([Point::new(cursor_row, 4)..Point::new(cursor_row, 4)])
        });
        for &row in &fold_rows {
            editor.fold_at(MultiBufferRow(row), window, cx);
        }
    });
    cx.run_until_parked();

    let mut signature = String::new();
    for hovered in [false, true] {
        editor.update_in(cx, |editor, window, cx| {
            editor.set_gutter_hovered(hovered, cx);
            let snapshot = editor.snapshot(window, cx);
            let entity = cx.entity();
            for row in top..top + rows {
                let row = MultiBufferRow(row);
                let toggle = snapshot.render_crease_toggle(
                    row,
                    row.0 == cursor_row,
                    entity.clone(),
                    window,
                    cx,
                );
                let trailer = snapshot.render_crease_trailer(row, window, cx);
                signature.push(if toggle.is_some() { 'T' } else { '.' });
                signature.push(if trailer.is_some() { 'R' } else { '.' });
            }
        });
    }
    let folded = editor.update_in(cx, |editor, window, cx| {
        editor.set_gutter_hovered(false, cx);
        let snapshot = editor.snapshot(window, cx);
        fold_rows
            .iter()
            .filter(|&&row| snapshot.is_line_folded(MultiBufferRow(row)))
            .count()
    });

    let (toggle_us, trailer_us) = editor.update_in(cx, |editor, window, cx| {
        let snapshot = editor.snapshot(window, cx);
        let entity = cx.entity();
        let mut toggle_times = Vec::with_capacity(frames);
        let mut trailer_times = Vec::with_capacity(frames);
        for _ in 0..frames {
            let start = Instant::now();
            for row in top..top + rows {
                black_box(snapshot.render_crease_toggle(
                    MultiBufferRow(row),
                    row == cursor_row,
                    entity.clone(),
                    window,
                    cx,
                ));
            }
            toggle_times.push(start.elapsed());
            let start = Instant::now();
            for row in top..top + rows {
                black_box(snapshot.render_crease_trailer(MultiBufferRow(row), window, cx));
            }
            trailer_times.push(start.elapsed());
        }
        (median_us(toggle_times), median_us(trailer_times))
    });

    cx.simulate_resize(size(px(1400.), px(1200.)));
    cx.run_until_parked();
    let draw = |cx: &mut VisualTestContext| {
        cx.update(|window, cx| {
            window.refresh();
            window.draw(cx).clear(cx);
        })
    };
    for _ in 0..20 {
        draw(cx);
    }
    let mut frame_times = Vec::with_capacity(frames);
    for _ in 0..frames {
        let start = Instant::now();
        draw(cx);
        frame_times.push(start.elapsed());
    }
    let visible_rows = editor.update(cx, |editor, _| editor.visible_line_count().unwrap_or(0.));

    let hash = signature
        .bytes()
        .fold(0xcbf2_9ce4_8422_2325_u64, |hash, byte| {
            (hash ^ u64::from(byte)).wrapping_mul(0x0100_0000_01b3)
        });
    println!(
        "BENCH rows={rows} visible={visible_rows:.0} folded={folded} toggle_us={toggle_us:.2} trailer_us={trailer_us:.2} frame_us={:.1} hash={hash:016x}",
        median_us(frame_times),
    );
    println!("SIGNATURE {signature}");
}
