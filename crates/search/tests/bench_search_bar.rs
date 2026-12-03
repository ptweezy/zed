//! Temporary benchmark for the runner workflow; not part of the pull request.
//!
//! Shows `element.rs` with the Rust grammar in a workspace pane whose toolbar holds an open buffer
//! search bar (searching for BENCH_QUERY, or empty), and times drawing the window (1) after the
//! editor notifies, as on a keystroke or cursor blink, and (2) after a full refresh.
use std::time::Instant;

use editor::{Editor, EditorMode, SelectionEffects};
use gpui::{
    AppContext as _, Focusable as _, TestAppContext, VisualContext as _, VisualTestContext, point,
    px, size,
};
use language::{Buffer, Point};
use multi_buffer::MultiBuffer;
use project::{FakeFs, Project};
use search::BufferSearchBar;
use settings::SettingsStore;
use workspace::MultiWorkspace;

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
async fn bench_search_bar(cx: &mut TestAppContext) {
    let top = env("BENCH_TOP", 3000);
    let frames = env("BENCH_FRAMES", 300) as usize;
    let query = std::env::var("BENCH_QUERY").unwrap_or_default();

    cx.update(|cx| {
        assets::Assets.load_test_fonts(cx);
        let store = SettingsStore::test(cx);
        cx.set_global(store);
        theme_settings::init(theme::LoadThemes::JustBase, cx);
        release_channel::init(semver::Version::new(0, 0, 0), cx);
        editor::init(cx);
        search::init(cx);
    });
    let text =
        std::fs::read_to_string(concat!(env!("CARGO_MANIFEST_DIR"), "/tests/element_rs.txt"))
            .expect("read element_rs.txt");

    let fs = FakeFs::new(cx.executor());
    let project = Project::test(fs, [], cx).await;
    let window = cx.add_window(|window, cx| MultiWorkspace::test_new(project.clone(), window, cx));
    let workspace = window
        .read_with(cx, |multi_workspace, _| multi_workspace.workspace().clone())
        .unwrap();
    let cx = &mut VisualTestContext::from_window(*window, cx);

    let rust = languages::language("rust", tree_sitter_rust::LANGUAGE.into());
    let buffer = cx.new(|cx| Buffer::local(text, cx).with_language(rust, cx));
    let multibuffer = cx.new(|cx| MultiBuffer::singleton(buffer, cx));
    let editor = cx.new_window_entity(|window, cx| {
        Editor::new(
            EditorMode::full(),
            multibuffer,
            Some(project.clone()),
            window,
            cx,
        )
    });
    let search_bar = cx.new_window_entity(|window, cx| BufferSearchBar::new(None, window, cx));
    workspace.update_in(cx, |workspace, window, cx| {
        workspace.active_pane().update(cx, |pane, cx| {
            pane.toolbar().update(cx, |toolbar, cx| {
                toolbar.add_item(search_bar.clone(), window, cx);
            });
        });
        workspace.add_item_to_active_pane(Box::new(editor.clone()), None, true, window, cx);
    });
    cx.run_until_parked();

    search_bar.update_in(cx, |search_bar, window, cx| search_bar.show(window, cx));
    if !query.is_empty() {
        let searched = search_bar.update_in(cx, |search_bar, window, cx| {
            search_bar.search(&query, None, true, window, cx)
        });
        cx.run_until_parked();
        searched.await.ok();
    }
    editor.update_in(cx, |editor, window, cx| {
        editor.set_scroll_position(point(0., top as f64), window, cx);
        editor.change_selections(SelectionEffects::no_scroll(), window, cx, |selections| {
            selections.select_ranges([Point::new(top + 10, 4)..Point::new(top + 10, 4)])
        });
    });
    cx.update(|window, cx| window.focus(&editor.focus_handle(cx), cx));
    cx.simulate_resize(size(px(1400.), px(1200.)));
    cx.run_until_parked();

    let (dismissed, searched_query) = search_bar.read_with(cx, |search_bar, cx| {
        (search_bar.is_dismissed(), search_bar.query(cx))
    });
    assert!(!dismissed, "the search bar should be open");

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

    let hash = format!("{dismissed}:{searched_query}")
        .bytes()
        .fold(0xcbf2_9ce4_8422_2325_u64, |hash, byte| {
            (hash ^ u64::from(byte)).wrapping_mul(0x0100_0000_01b3)
        });
    println!(
        "BENCH query={searched_query:?} notify_us={:.1} refresh_us={:.1} hash={hash:016x}",
        median_us(notify_times),
        median_us(refresh_times),
    );
}
