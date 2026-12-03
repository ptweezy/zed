//! Temporary benchmark for the runner workflow; not part of the pull request.
//!
//! Opens BENCH_TABS files as editors in one pane (all edited when BENCH_DIRTY=1) and times drawing
//! the window (1) after the active editor notifies, as on a cursor blink or keystroke, and (2) after
//! a full refresh. Prints a hash of the tab titles so variants can be compared.
use std::{path::PathBuf, time::Instant};

use editor::{Editor, EditorMode};
use gpui::{AppContext as _, TestAppContext, VisualContext as _, VisualTestContext, px, size};
use language::Buffer;
use multi_buffer::MultiBuffer;
use project::{FakeFs, Fs as _, Project};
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
async fn bench_tab_bar(cx: &mut TestAppContext) {
    let tabs = env("BENCH_TABS", 50) as usize;
    let dirty = env("BENCH_DIRTY", 0) == 1;
    let frames = env("BENCH_FRAMES", 300) as usize;

    cx.update(|cx| {
        assets::Assets.load_test_fonts(cx);
        let store = SettingsStore::test(cx);
        cx.set_global(store);
        theme_settings::init(theme::LoadThemes::JustBase, cx);
        release_channel::init(semver::Version::new(0, 0, 0), cx);
        editor::init(cx);
    });

    let root = PathBuf::from(if cfg!(windows) { "C:\\root" } else { "/root" });
    let text = (0..200)
        .map(|line| format!("fn function_{line}() {{ let value = {line}; }}\n"))
        .collect::<String>();
    let fs = FakeFs::new(cx.executor());
    let paths = (0..tabs)
        .map(|index| {
            root.join(format!("module_{}", index % 10))
                .join(format!("file_{index}.rs"))
        })
        .collect::<Vec<_>>();
    for path in &paths {
        fs.create_dir(path.parent().unwrap()).await.unwrap();
        fs.insert_file(path, text.clone().into_bytes()).await;
    }
    let project = Project::test(fs, [root.as_path()], cx).await;
    let window = cx.add_window(|window, cx| MultiWorkspace::test_new(project.clone(), window, cx));
    let workspace = window
        .read_with(cx, |multi_workspace, _| multi_workspace.workspace().clone())
        .unwrap();
    let cx = &mut VisualTestContext::from_window(*window, cx);

    let mut buffers: Vec<gpui::Entity<Buffer>> = Vec::with_capacity(tabs);
    for path in &paths {
        let buffer = project
            .update(cx, |project, cx| project.open_local_buffer(path, cx))
            .await
            .unwrap();
        buffers.push(buffer);
    }
    let mut active_editor = None;
    for buffer in &buffers {
        if dirty {
            buffer.update(cx, |buffer, cx| {
                buffer.edit([(0..0, "// edited\n")], None, cx)
            });
        }
        let multibuffer = cx.new(|cx| MultiBuffer::singleton(buffer.clone(), cx));
        let editor = cx.new_window_entity(|window, cx| {
            Editor::new(
                EditorMode::full(),
                multibuffer,
                Some(project.clone()),
                window,
                cx,
            )
        });
        workspace.update_in(cx, |workspace, window, cx| {
            workspace.add_item_to_active_pane(Box::new(editor.clone()), None, true, window, cx);
        });
        active_editor = Some(editor);
    }
    let active_editor = active_editor.unwrap();
    cx.simulate_resize(size(px(1400.), px(1200.)));
    cx.run_until_parked();

    let (item_count, dirty_count, titles) = workspace.update(cx, |workspace, cx| {
        let pane = workspace.active_pane().read(cx);
        let titles = pane
            .items()
            .map(|item| item.tab_content_text(0, cx).to_string())
            .collect::<Vec<_>>()
            .join("|");
        let dirty_count = pane.items().filter(|item| item.is_dirty(cx)).count();
        (pane.items_len(), dirty_count, titles)
    });

    let notify_draw = |cx: &mut VisualTestContext| {
        active_editor.update(cx, |_, cx| cx.notify());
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

    let hash = format!("{item_count}:{dirty_count}:{titles}")
        .bytes()
        .fold(0xcbf2_9ce4_8422_2325_u64, |hash, byte| {
            (hash ^ u64::from(byte)).wrapping_mul(0x0100_0000_01b3)
        });
    println!(
        "BENCH tabs={item_count} dirty={dirty_count} notify_us={:.1} refresh_us={:.1} hash={hash:016x}",
        median_us(notify_times),
        median_us(refresh_times),
    );
}
