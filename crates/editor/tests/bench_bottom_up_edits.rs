//! Times one editor action on a generated buffer and counts the heap it leaves allocated.
//!
//! BENCH_ACTION: join (Join Lines over every line, the default), backspace (Backspace from the end
//! of the buffer), move_line_up (Move Line Up from the last line) or type_excerpts (type 200
//! characters into the first excerpt of a multibuffer with BENCH_LINES one-line excerpts of one
//! buffer). BENCH_LINES: the line count for join, otherwise the number of key presses. BENCH_WRAP: a soft wrap width in pixels.
use std::{
    alloc::{GlobalAlloc, Layout, System},
    sync::atomic::{AtomicUsize, Ordering},
    time::Instant,
};

use editor::{
    Editor, EditorMode,
    actions::{Backspace, JoinLines, MoveLineUp, MoveToEnd, SelectAll},
};
use gpui::TestAppContext;
use multi_buffer::MultiBuffer;
use settings::SettingsStore;

struct CountingAllocator;

static LIVE_BYTES: AtomicUsize = AtomicUsize::new(0);

unsafe impl GlobalAlloc for CountingAllocator {
    unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
        LIVE_BYTES.fetch_add(layout.size(), Ordering::Relaxed);
        unsafe { System.alloc(layout) }
    }

    unsafe fn dealloc(&self, pointer: *mut u8, layout: Layout) {
        LIVE_BYTES.fetch_sub(layout.size(), Ordering::Relaxed);
        unsafe { System.dealloc(pointer, layout) }
    }

    unsafe fn realloc(&self, pointer: *mut u8, layout: Layout, new_size: usize) -> *mut u8 {
        LIVE_BYTES.fetch_add(new_size, Ordering::Relaxed);
        LIVE_BYTES.fetch_sub(layout.size(), Ordering::Relaxed);
        unsafe { System.realloc(pointer, layout, new_size) }
    }
}

#[global_allocator]
static ALLOCATOR: CountingAllocator = CountingAllocator;

fn fnv1a(bytes: &[u8]) -> u64 {
    bytes.iter().fold(0xcbf2_9ce4_8422_2325, |hash, byte| {
        (hash ^ u64::from(*byte)).wrapping_mul(0x0100_0000_01b3)
    })
}

#[gpui::test]
fn bench_bottom_up_edits(cx: &mut TestAppContext) {
    let line_count = std::env::var("BENCH_LINES")
        .map(|value| value.parse::<usize>().expect("BENCH_LINES"))
        .unwrap_or(1_000);

    let action = std::env::var("BENCH_ACTION").unwrap_or_else(|_| "join".into());
    let lines = match action.as_str() {
        "join" => line_count,
        "backspace" => line_count / 8 + 8,
        "move_line_up" => line_count + 2,
        "type_excerpts" => line_count * 10,
        other => panic!("unknown BENCH_ACTION {other}"),
    };
    let mut text = String::new();
    for index in 0..lines {
        text.push_str(&format!("    item {:06}\n", index % 1_000_000));
    }
    if action == "move_line_up" {
        // Leave the cursor on the last line after MoveToEnd.
        text.pop();
    }

    cx.update(|cx| {
        assets::Assets.load_test_fonts(cx);
        let store = SettingsStore::test(cx);
        cx.set_global(store);
        theme_settings::init(theme::LoadThemes::JustBase, cx);
        release_channel::init(semver::Version::new(0, 0, 0), cx);
        editor::init(cx);
    });
    let buffer = cx.update(|cx| {
        if action == "type_excerpts" {
            let ranges = (0..line_count as u32)
                .map(|index| text::Point::new(index * 10, 0)..text::Point::new(index * 10, 15))
                .collect();
            MultiBuffer::build_multi([(text.as_str(), ranges)], cx)
        } else {
            MultiBuffer::build_simple(&text, cx)
        }
    });
    let window =
        cx.add_window(|window, cx| Editor::new(EditorMode::full(), buffer, None, window, cx));
    cx.run_until_parked();
    if let Ok(width) = std::env::var("BENCH_WRAP") {
        // 0 leaves lines unwrapped, as they are in Zed while a rewrap of a long line is pending.
        let width: f32 = width.parse().expect("BENCH_WRAP");
        window
            .update(cx, |editor, _, cx| {
                editor.set_wrap_width((width > 0.0).then(|| gpui::px(width)), cx);
            })
            .unwrap();
    }
    let live_before = LIVE_BYTES.load(Ordering::Relaxed);

    if action == "backspace" || action == "move_line_up" {
        window
            .update(cx, |editor, window, cx| {
                editor.move_to_end(&MoveToEnd, window, cx);
            })
            .unwrap();
    }
    let start = Instant::now();
    match action.as_str() {
        "join" => window
            .update(cx, |editor, window, cx| {
                editor.select_all(&SelectAll, window, cx);
                editor.join_lines(&JoinLines, window, cx);
            })
            .unwrap(),
        "type_excerpts" => {
            for _ in 0..200 {
                window
                    .update(cx, |editor, window, cx| editor.insert("a", window, cx))
                    .unwrap();
            }
        }
        _ => {
            for _ in 0..line_count {
                window
                    .update(cx, |editor, window, cx| {
                        if action == "backspace" {
                            editor.backspace(&Backspace, window, cx);
                        } else {
                            editor.move_line_up(&MoveLineUp, window, cx);
                        }
                    })
                    .unwrap();
            }
        }
    }
    let elapsed = start.elapsed();
    cx.run_until_parked();
    let live_after = LIVE_BYTES.load(Ordering::Relaxed);

    let result = window.update(cx, |editor, _, cx| editor.text(cx)).unwrap();
    match action.as_str() {
        "join" => assert_eq!(result.lines().count(), 1, "the lines were not joined"),
        "backspace" => assert!(!result.is_empty() && result.len() <= text.len() - line_count),
        "type_excerpts" => assert!(result.starts_with(&"a".repeat(200))),
        _ => assert!(
            result.starts_with(&text[..16]) && result[16..].starts_with(&text[text.len() - 15..])
        ),
    }
    println!(
        "BENCH action={action} lines={line_count} ms={:.3} heap_mb={:.2} hash={:016x}",
        elapsed.as_secs_f64() * 1e3,
        live_after.saturating_sub(live_before) as f64 / (1024.0 * 1024.0),
        fnv1a(result.as_bytes()),
    );
}
