//! Times Join Lines over every line of a generated buffer and counts the heap it leaves allocated.
//!
//! BENCH_LINES: line count.
use std::{
    alloc::{GlobalAlloc, Layout, System},
    sync::atomic::{AtomicUsize, Ordering},
    time::Instant,
};

use editor::{
    Editor, EditorMode,
    actions::{JoinLines, SelectAll},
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

    let mut text = String::new();
    for index in 0..line_count {
        text.push_str(&format!("    item {:06}\n", index % 1_000_000));
    }

    cx.update(|cx| {
        assets::Assets.load_test_fonts(cx);
        let store = SettingsStore::test(cx);
        cx.set_global(store);
        theme_settings::init(theme::LoadThemes::JustBase, cx);
        release_channel::init(semver::Version::new(0, 0, 0), cx);
        editor::init(cx);
    });
    let buffer = cx.update(|cx| MultiBuffer::build_simple(&text, cx));
    let window =
        cx.add_window(|window, cx| Editor::new(EditorMode::full(), buffer, None, window, cx));
    cx.run_until_parked();
    let live_before = LIVE_BYTES.load(Ordering::Relaxed);

    let start = Instant::now();
    window
        .update(cx, |editor, window, cx| {
            editor.select_all(&SelectAll, window, cx);
            editor.join_lines(&JoinLines, window, cx);
        })
        .unwrap();
    let elapsed = start.elapsed();
    cx.run_until_parked();
    let live_after = LIVE_BYTES.load(Ordering::Relaxed);

    let result = window.update(cx, |editor, _, cx| editor.text(cx)).unwrap();
    assert_eq!(result.lines().count(), 1, "the lines were not joined");
    println!(
        "BENCH action=join lines={line_count} ms={:.3} heap_mb={:.2} hash={:016x}",
        elapsed.as_secs_f64() * 1e3,
        live_after.saturating_sub(live_before) as f64 / (1024.0 * 1024.0),
        fnv1a(result.as_bytes()),
    );
}
