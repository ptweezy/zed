//! Temporary benchmark; not part of the pull request.
use std::{
    sync::Arc,
    time::{Duration, Instant},
};

use gpui::{AppContext as _, TestAppContext};
use language::{Buffer, Language, LanguageRegistry, ToPoint as _};
use streaming_iterator::StreamingIterator as _;
use tree_sitter::{Query, QueryCursor};

fn runnables_source() -> &'static str {
    match std::env::var("BENCH_QUERY") {
        Ok(path) => std::fs::read_to_string(path).expect("read BENCH_QUERY").leak(),
        Err(_) => include_str!(concat!(
            env!("CARGO_MANIFEST_DIR"),
            "/../grammars/src/rust/runnables.scm"
        )),
    }
}

fn rust_lang(runnables: &'static str) -> Arc<Language> {
    let mut queries = grammars::load_queries("rust");
    queries.runnables = Some(runnables.into());
    Arc::new(
        Language::new(
            grammars::load_config("rust"),
            Some(tree_sitter_rust::LANGUAGE.into()),
        )
        .with_queries(queries)
        .expect("queries"),
    )
}

fn env_usize(name: &str, default: usize) -> usize {
    std::env::var(name)
        .ok()
        .and_then(|value| value.parse().ok())
        .unwrap_or(default)
}

fn median_us(mut samples: Vec<Duration>) -> f64 {
    samples.sort();
    samples[samples.len() / 2].as_secs_f64() * 1e6
}

fn time_us<R>(iterations: usize, mut run: impl FnMut() -> R) -> (f64, R) {
    let mut samples = Vec::with_capacity(iterations);
    let mut result = run();
    for _ in 0..iterations {
        let start = Instant::now();
        result = run();
        samples.push(start.elapsed());
    }
    (median_us(samples), result)
}

/// Whether the item named by a doc test runnable directly follows its comment block, with only
/// line comments and attributes in between. `None` when the comment is not in the root layer.
fn doc_test_is_adjacent(
    root: tree_sitter::Node,
    text: &str,
    run_start: usize,
    name: &str,
) -> Option<bool> {
    let mut node = root.descendant_for_byte_range(run_start, run_start + 1)?;
    while node.kind() != "line_comment" || node.start_byte() != run_start {
        node = node.parent()?;
    }
    let mut next = node.next_sibling();
    while let Some(sibling) = next {
        match sibling.kind() {
            "line_comment" | "attribute_item" => next = sibling.next_sibling(),
            "function_item" | "function_signature_item" | "struct_item" | "enum_item"
            | "macro_definition" | "mod_item" => {
                let item_name = sibling.child_by_field_name("name")?;
                return Some(&text[item_name.byte_range()] == name);
            }
            _ => return Some(false),
        }
    }
    Some(false)
}

#[gpui::test]
async fn bench_runnable_corpus(cx: &mut TestAppContext) {
    use std::io::Write as _;

    let Ok(list) = std::env::var("BENCH_CORPUS") else {
        return;
    };
    let out = std::env::var("BENCH_OUT").expect("BENCH_OUT");
    let mut out = std::io::BufWriter::new(std::fs::File::create(out).expect("create BENCH_OUT"));
    let runnables = runnables_source();
    let language = rust_lang(runnables);
    let registry = Arc::new(LanguageRegistry::test(cx.executor()));
    registry.add(language.clone());
    let mut total = Duration::ZERO;
    let mut total_bytes = 0;
    let mut files = 0;
    let mut total_runnables = 0;
    for path in std::fs::read_to_string(list).expect("read BENCH_CORPUS").lines() {
        let Ok(text) = std::fs::read_to_string(path) else {
            continue;
        };
        let buffer = cx.new(|cx| {
            let buffer = Buffer::local(text.clone(), cx);
            buffer.set_language_registry(registry.clone());
            buffer.with_language(language.clone(), cx)
        });
        cx.executor().run_until_parked();
        let snapshot = buffer.read_with(cx, |buffer, _| {
            assert!(!buffer.is_parsing());
            buffer.snapshot()
        });
        let start = Instant::now();
        let ranges = snapshot.runnable_ranges(0..text.len()).collect::<Vec<_>>();
        let elapsed = start.elapsed();
        total += elapsed;
        total_bytes += text.len();
        files += 1;
        total_runnables += ranges.len();
        let root = snapshot.syntax_layers().next().map(|layer| layer.node());
        writeln!(out, "FILE {path} bytes={} us={}", text.len(), elapsed.as_micros()).expect("write");
        for range in ranges {
            let tags = range
                .runnable
                .tags
                .iter()
                .map(|tag| tag.0.to_string())
                .collect::<Vec<_>>();
            let adjacent = if tags.iter().any(|tag| tag == "rust-doc-test") {
                let name = range
                    .extra_captures
                    .get("_doc_test_name")
                    .map(String::as_str)
                    .unwrap_or_default();
                match root.and_then(|root| doc_test_is_adjacent(root, &text, range.run_range.start, name)) {
                    Some(true) => "adjacent",
                    Some(false) => "detached",
                    None => "unknown",
                }
            } else {
                "-"
            };
            let mut extras = range.extra_captures.iter().collect::<Vec<_>>();
            extras.sort();
            let extras = format!("{extras:?}");
            let hash = extras.bytes().fold(0xcbf2_9ce4_8422_2325_u64, |hash, byte| {
                (hash ^ u64::from(byte)).wrapping_mul(0x0100_0000_01b3)
            });
            let name = range
                .extra_captures
                .get("_doc_test_name")
                .or_else(|| range.extra_captures.get("_test_name"))
                .map(String::as_str)
                .unwrap_or_default();
            writeln!(
                out,
                "R {path} {tags:?} run={:?} full={:?} name={name} {adjacent} extras={hash:016x}",
                range.run_range, range.full_range,
            )
            .expect("write");
        }
    }
    println!(
        "BENCH corpus files={files} bytes={total_bytes} runnables={total_runnables} total_us={}",
        total.as_micros()
    );
}

#[gpui::test]
async fn bench_runnable_ranges(cx: &mut TestAppContext) {
    let path = std::env::var("BENCH_FILE").expect("BENCH_FILE");
    let mut text = std::fs::read_to_string(path).expect("read BENCH_FILE");
    let max_bytes = env_usize("BENCH_BYTES", usize::MAX);
    if max_bytes < text.len() {
        let cut = text[..max_bytes].rfind('\n').map_or(0, |offset| offset + 1);
        text.truncate(cut);
    }
    let iterations = env_usize("BENCH_ITERS", 5);
    let injections = std::env::var_os("BENCH_NO_INJECTIONS").is_none();
    let modes = std::env::var("BENCH_MODES").unwrap_or_else(|_| "full,matches,raw".into());
    let has_mode = |mode: &str| modes.split(',').any(|candidate| candidate == mode);

    let registry = Arc::new(LanguageRegistry::test(cx.executor()));
    let runnables = runnables_source();
    let language = rust_lang(runnables);
    registry.add(language.clone());
    let buffer = cx.new(|cx| {
        let buffer = Buffer::local(text.clone(), cx);
        if injections {
            buffer.set_language_registry(registry.clone());
        }
        buffer.with_language(language.clone(), cx)
    });
    cx.executor().run_until_parked();
    let snapshot = buffer.read_with(cx, |buffer, _| {
        assert!(!buffer.is_parsing());
        buffer.snapshot()
    });
    let len = text.len();
    let layers = snapshot.syntax_layers().count();
    println!("BENCH bytes={len} layers={layers} injections={injections}");

    if has_mode("dump") {
        let mut hash = 0xcbf2_9ce4_8422_2325_u64;
        let mut count = 0;
        for range in snapshot.runnable_ranges(0..len) {
            let mut extras = range.extra_captures.iter().collect::<Vec<_>>();
            extras.sort();
            let line = format!(
                "{:?} run={:?} full={:?} extras={:?}",
                range
                    .runnable
                    .tags
                    .iter()
                    .map(|tag| tag.0.to_string())
                    .collect::<Vec<_>>(),
                range.run_range.start.to_point(&snapshot)..range.run_range.end.to_point(&snapshot),
                range.full_range.start.to_point(&snapshot)..range.full_range.end.to_point(&snapshot),
                extras,
            );
            hash = line.bytes().fold(hash, |hash, byte| {
                (hash ^ u64::from(byte)).wrapping_mul(0x0100_0000_01b3)
            });
            count += 1;
            if std::env::var_os("BENCH_DUMP_LINES").is_some() {
                let mut short = line.clone();
                if short.len() > 400 {
                    let cut = (0..=400).rev().find(|ix| short.is_char_boundary(*ix)).unwrap_or(0);
                    short.truncate(cut);
                }
                println!("RUNNABLE {short}");
            }
        }
        println!("BENCH dump runnables={count} hash={hash:016x}");
    }

    if has_mode("full") {
        let (micros, (count, extra_bytes)) = time_us(iterations, || {
            let ranges = snapshot.runnable_ranges(0..len).collect::<Vec<_>>();
            let extra_bytes = ranges
                .iter()
                .flat_map(|range| range.extra_captures.values())
                .map(|value| value.len())
                .sum::<usize>();
            (ranges.len(), extra_bytes)
        });
        println!(
            "BENCH full_us={micros:.1} runnables={count} extra_bytes={extra_bytes} ns_per_byte={:.1}",
            micros * 1e3 / len as f64
        );
    }

    if has_mode("matches") {
        let (micros, count) = time_us(iterations, || {
            let mut matches = snapshot.matches(0..len, |grammar| {
                grammar.runnable_config.as_ref().map(|config| &config.query)
            });
            let mut count = 0;
            while matches.peek().is_some() {
                count += 1;
                matches.advance();
            }
            count
        });
        println!("BENCH matches_us={micros:.1} matches={count}");
    }

    let root = snapshot.syntax_layers().next().expect("root layer");
    let root_node = root.node();
    let grammar_language: tree_sitter::Language = tree_sitter_rust::LANGUAGE.into();
    let pattern_count = Query::new(&grammar_language, runnables)
        .expect("query")
        .pattern_count();

    let run_raw = |query: &Query, range: std::ops::Range<usize>, limit: Option<u32>| {
        let mut cursor = QueryCursor::new();
        if let Some(limit) = limit {
            cursor.set_match_limit(limit);
        }
        cursor.set_byte_range(range);
        let mut matches = cursor.matches(query, root_node, text.as_bytes());
        let mut count = 0;
        while matches.next().is_some() {
            count += 1;
        }
        drop(matches);
        (count, cursor.did_exceed_match_limit())
    };

    if has_mode("raw") {
        let query = Query::new(&grammar_language, runnables).expect("query");
        for limit in [Some(64), None] {
            let (micros, (count, exceeded)) = time_us(iterations, || run_raw(&query, 0..len, limit));
            println!(
                "BENCH raw_root_us={micros:.1} limit={limit:?} matches={count} exceeded={exceeded}"
            );
        }
        for pattern in 0..pattern_count {
            let mut query = Query::new(&grammar_language, runnables).expect("query");
            for other in 0..pattern_count {
                if other != pattern {
                    query.disable_pattern(other);
                }
            }
            let (micros, (count, exceeded)) =
                time_us(iterations, || run_raw(&query, 0..len, Some(64)));
            println!(
                "BENCH raw_root_pattern={pattern} us={micros:.1} matches={count} exceeded={exceeded}"
            );
        }
    }

    if has_mode("windows") {
        let window = env_usize("BENCH_WINDOW", 50_000);
        let query = Query::new(&grammar_language, runnables).expect("query");
        let mut start = 0;
        while start < len {
            let end = (start + window).min(len);
            let (raw_micros, (raw_count, _)) =
                time_us(iterations, || run_raw(&query, start..end, Some(64)));
            let (full_micros, count) =
                time_us(iterations, || snapshot.runnable_ranges(start..end).count());
            let window_layers = snapshot
                .syntax_layers_for_range(start..end, true)
                .count();
            println!(
                "BENCH window={start}..{end} raw_root_us={raw_micros:.1} raw_matches={raw_count} full_us={full_micros:.1} runnables={count} layers={window_layers}"
            );
            start = end;
        }
    }
}
