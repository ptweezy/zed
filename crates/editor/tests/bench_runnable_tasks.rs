//! Temporary benchmark; not part of the pull request.
//!
//! Opens a copy of `editor_tests.rs` (684 `#[gpui::test]` functions) from a real `Project` with the
//! built-in Rust language and its task provider, then times runnable refreshes as the editor runs
//! them after a reparse. `BENCH_BASE=1` lists tasks once per runnable, as `main` does.
use std::{
    sync::atomic::Ordering,
    time::{Duration, Instant},
};

use editor::{BENCH_RANGES_NANOS, BENCH_ROWS_NANOS, BENCH_RUNNABLES, Editor, EditorMode};
use gpui::{AppContext as _, TestAppContext, UpdateGlobal as _, VisualTestContext};
use managed_resources::ManagedResourceStore;
use multi_buffer::MultiBuffer;
use project::{FakeFs, Project};
use serde_json::json;
use settings::SettingsStore;
use util::path;

fn env(name: &str, default: usize) -> usize {
    std::env::var(name)
        .ok()
        .and_then(|value| value.parse().ok())
        .unwrap_or(default)
}

fn median_us(mut samples: Vec<Duration>) -> f64 {
    samples.sort();
    samples[samples.len() / 2].as_secs_f64() * 1e6
}

#[gpui::test]
async fn bench_runnable_tasks(cx: &mut TestAppContext) {
    let max_tests = env("BENCH_TESTS", usize::MAX);
    let iterations = env("BENCH_ITERS", 30);
    let warmup = env("BENCH_WARMUP", 5);
    // BENCH_LANG=ts: a Vitest file a few directories below the package.json that declares Vitest.
    let typescript = std::env::var("BENCH_LANG").as_deref() == Ok("ts");
    let mut text = if typescript {
        let mut text = String::from("import { expect, it } from 'vitest';\n\n");
        for index in 0..max_tests.min(100_000) {
            text.push_str(&format!(
                "it('case {index}', () => {{\n  expect({index}).toBe({index});\n}});\n\n"
            ));
        }
        text
    } else {
        // A Windows checkout may convert line endings.
        std::fs::read_to_string(concat!(env!("CARGO_MANIFEST_DIR"), "/tests/editor_tests_rs.txt"))
            .expect("read editor_tests_rs.txt")
            .replace("\r\n", "\n")
    };
    if let Some((offset, _)) = text.match_indices("\n#[gpui::test").nth(max_tests) {
        text.truncate(offset + 1);
    }

    cx.update(|cx| {
        assets::Assets.load_test_fonts(cx);
        let store = SettingsStore::test(cx);
        cx.set_global(store);
        theme_settings::init(theme::LoadThemes::JustBase, cx);
        release_channel::init(semver::Version::new(0, 0, 0), cx);
        editor::init(cx);
        SettingsStore::update_global(cx, |store, cx| {
            store.update_user_settings(cx, |settings| {
                settings
                    .project
                    .all_languages
                    .defaults
                    .enable_language_server = Some(false);
            });
        });
    });

    let fs = FakeFs::new(cx.executor());
    fs.insert_tree(
        path!("/project"),
        json!({
            "Cargo.toml": "[package]\nname = \"bench\"\nversion = \"0.1.0\"\n",
            "package.json": r#"{ "name": "bench", "devDependencies": { "vitest": "^3.0.0" } }"#,
            "src": { "editor_tests.rs": text.clone() },
            "packages": { "app": { "src": { "components": { "list.test.ts": text } } } },
        }),
    )
    .await;
    let tagged = std::env::var_os("BENCH_TAGGED").is_some();
    if tagged {
        // Worktree tasks outrank global ones, which outrank the language's.
        fs.insert_tree(
            path!("/project/.zed"),
            json!({
                "tasks.json": r#"[
                    { "label": "worktree test", "command": "echo", "tags": ["rust-test"] },
                    { "label": "worktree untagged", "command": "echo" }
                ]"#,
            }),
        )
        .await;
    }
    let project = Project::test(fs.clone(), [path!("/project").as_ref()], cx).await;
    if tagged {
        cx.run_until_parked();
        project.update(cx, |project, cx| {
            let inventory = project
                .task_store()
                .read(cx)
                .task_inventory()
                .cloned()
                .expect("task inventory");
            inventory.update(cx, |inventory, _| {
                inventory
                    .update_file_based_tasks(
                        project::task_store::TaskSettingsLocation::Global(std::path::Path::new(path!(
                            "/zed-config/tasks.json"
                        ))),
                        Some(
                            r#"[
                                { "label": "global mod and test", "command": "echo", "tags": ["rust-mod-test", "rust-test"] },
                                { "label": "global mod", "command": "echo", "tags": ["rust-mod-test"] },
                                { "label": "global untagged", "command": "echo" }
                            ]"#,
                        ),
                    )
                    .expect("global tasks");
            });
        });
    }
    cx.update(|cx| {
        let languages = project.read(cx).languages().clone();
        languages::init(
            languages,
            fs.clone(),
            cx.new(|_| ManagedResourceStore::default()),
            cx,
        );
    });
    let (file, language_name) = if typescript {
        (path!("/project/packages/app/src/components/list.test.ts"), "TypeScript")
    } else {
        (path!("/project/src/editor_tests.rs"), "Rust")
    };
    let buffer = project
        .update(cx, |project, cx| project.open_local_buffer(file, cx))
        .await
        .expect("open buffer");
    cx.run_until_parked();
    let (buffer_id, language) = buffer.read_with(cx, |buffer, _| {
        (
            buffer.remote_id(),
            buffer.language().map(|language| language.name()),
        )
    });
    assert_eq!(language.map(|name| name.to_string()).as_deref(), Some(language_name));

    let multibuffer = cx.new(|cx| MultiBuffer::singleton(buffer.clone(), cx));
    let window = cx.add_window(|window, cx| {
        Editor::new(EditorMode::full(), multibuffer, Some(project.clone()), window, cx)
    });
    let editor = window.root(cx).expect("window root");
    let cx = &mut VisualTestContext::from_window(*window, cx);
    cx.executor().advance_clock(Duration::from_secs(2));
    cx.run_until_parked();

    let mut refresh_times = Vec::with_capacity(iterations);
    let mut rows_times = Vec::with_capacity(iterations);
    let mut ranges_times = Vec::with_capacity(iterations);
    let mut metadata_calls = 0;
    for iteration in 0..warmup + iterations {
        BENCH_ROWS_NANOS.store(0, Ordering::Relaxed);
        let metadata_calls_before = fs.metadata_call_count();
        editor.update_in(cx, |editor, window, cx| {
            editor.refresh_runnables(Some(buffer_id), window, cx);
        });
        let start = Instant::now();
        cx.executor().advance_clock(Duration::from_millis(50));
        cx.run_until_parked();
        let elapsed = start.elapsed();
        metadata_calls = fs.metadata_call_count() - metadata_calls_before;
        let rows_nanos = BENCH_ROWS_NANOS.load(Ordering::Relaxed);
        assert!(rows_nanos > 0, "the refresh did not run");
        if iteration >= warmup {
            refresh_times.push(elapsed);
            rows_times.push(Duration::from_nanos(rows_nanos));
            ranges_times.push(Duration::from_nanos(
                BENCH_RANGES_NANOS.load(Ordering::Relaxed),
            ));
        }
    }

    let (rows, state) = editor.update(cx, |editor, _| editor.bench_runnables_state());
    assert!(rows > 0, "no runnables");
    let hash = state.bytes().fold(0xcbf2_9ce4_8422_2325_u64, |hash, byte| {
        (hash ^ u64::from(byte)).wrapping_mul(0x0100_0000_01b3)
    });
    if std::env::var_os("BENCH_DUMP").is_some() {
        println!("{state}");
    }
    println!(
        "BENCH variant={} runnables={} rows={rows} refresh_us={:.1} rows_us={:.1} ranges_us={:.1} hash={hash:016x} metadata_calls={metadata_calls}",
        if std::env::var_os("BENCH_BASE").is_some() { "base" } else { "head" },
        BENCH_RUNNABLES.load(Ordering::Relaxed),
        median_us(refresh_times),
        median_us(rows_times),
        median_us(ranges_times),
    );
}
