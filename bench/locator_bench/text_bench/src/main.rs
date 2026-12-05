//! Applies one pattern of edits to a `text::Buffer`, one edit per call, and prints the time and
//! the heap the buffer holds afterwards.
//!
//! usage: text_bench <pattern> <edits>
use std::alloc::{GlobalAlloc, Layout, System};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::time::Instant;
use text::{Buffer, BufferId, ReplicaId};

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

const LINE_LEN: usize = 16;

struct Rng(u64);

impl Rng {
    fn next(&mut self) -> u64 {
        self.0 ^= self.0 << 13;
        self.0 ^= self.0 >> 7;
        self.0 ^= self.0 << 17;
        self.0
    }

    fn below(&mut self, bound: usize) -> usize {
        (self.next() % bound.max(1) as u64) as usize
    }
}

fn lines(count: usize) -> String {
    let mut text = String::with_capacity(count * LINE_LEN);
    for index in 0..count {
        text.push_str(&format!("    item {:06}\n", index % 1_000_000));
    }
    text
}

fn new_buffer(text: String) -> Buffer {
    Buffer::new(ReplicaId::LOCAL, BufferId::new(1).unwrap(), text)
}

fn fnv1a(bytes: &[u8]) -> u64 {
    bytes.iter().fold(0xcbf2_9ce4_8422_2325, |hash, byte| {
        (hash ^ u64::from(*byte)).wrapping_mul(0x0100_0000_01b3)
    })
}

fn run(pattern: &str, edits: usize) -> Buffer {
    match pattern {
        // Backspace from the middle of a file towards its start.
        "backspace" => {
            let mut buffer = new_buffer(lines((edits + 128) / LINE_LEN + 1));
            let mut cursor = edits + 64;
            for _ in 0..edits {
                buffer.edit([(cursor - 1..cursor, "")]);
                cursor -= 1;
            }
            buffer
        }
        // Move the last line up one row at a time.
        "move_line_up" => {
            let mut buffer = new_buffer(lines(edits + 2));
            let line = "    item 999999\n";
            let mut row = edits + 1;
            for _ in 0..edits {
                buffer.edit([
                    ((row - 1) * LINE_LEN..(row - 1) * LINE_LEN, line),
                    (row * LINE_LEN..(row + 1) * LINE_LEN, ""),
                ]);
                row -= 1;
            }
            buffer
        }
        // Insert a character on each line, from the last line to the first.
        "edit_up" => {
            let mut buffer = new_buffer(lines(edits));
            for row in (0..edits).rev() {
                let offset = row * LINE_LEN + 4;
                buffer.edit([(offset..offset, "x")]);
            }
            buffer
        }
        // Insert a character on each line, from the first line to the last.
        "edit_down" => {
            let mut buffer = new_buffer(lines(edits));
            for row in 0..edits {
                let offset = row * LINE_LEN + 4 + row;
                buffer.edit([(offset..offset, "x")]);
            }
            buffer
        }
        // Type in the middle of a file.
        "type" => {
            let mut buffer = new_buffer(lines(8));
            let mut cursor = 64;
            for _ in 0..edits {
                buffer.edit([(cursor..cursor, "a")]);
                cursor += 1;
            }
            buffer
        }
        // Type at the end of a file.
        "append" => {
            let mut buffer = new_buffer(lines(8));
            for _ in 0..edits {
                let len = buffer.len();
                buffer.edit([(len..len, "a")]);
            }
            buffer
        }
        // Delete forwards from one position.
        "delete" => {
            let mut buffer = new_buffer(lines((edits + 128) / LINE_LEN + 1));
            for _ in 0..edits {
                buffer.edit([(64..65, "")]);
            }
            buffer
        }
        // A typing session: jump somewhere, then type forwards with occasional backspaces, hold
        // backspace, or delete a few lines.
        "session" => {
            let mut buffer = new_buffer(lines(2000));
            let mut rng = Rng(0xD1B54A32D192ED03);
            let mut done = 0;
            while done < edits {
                let mut cursor = rng.below(buffer.len());
                match rng.below(10) {
                    0 => {
                        let end = (cursor + LINE_LEN * (1 + rng.below(3))).min(buffer.len());
                        buffer.edit([(cursor..end, "")]);
                        done += 1;
                    }
                    1 | 2 => {
                        for _ in 0..(5 + rng.below(40)).min(cursor) {
                            buffer.edit([(cursor - 1..cursor, "")]);
                            cursor -= 1;
                            done += 1;
                        }
                    }
                    _ => {
                        for _ in 0..20 + rng.below(60) {
                            if cursor > 0 && rng.below(100) < 15 {
                                buffer.edit([(cursor - 1..cursor, "")]);
                                cursor -= 1;
                            } else {
                                buffer.edit([(cursor..cursor, "a")]);
                                cursor += 1;
                            }
                            done += 1;
                        }
                    }
                }
            }
            buffer
        }
        other => panic!("unknown pattern {other}"),
    }
}

fn main() {
    let arguments: Vec<String> = std::env::args().collect();
    let pattern = &arguments[1];
    let edits: usize = arguments[2].parse().unwrap();

    let live_before = LIVE_BYTES.load(Ordering::Relaxed);
    let start = Instant::now();
    let buffer = run(pattern, edits);
    let elapsed = start.elapsed();
    let live_after = LIVE_BYTES.load(Ordering::Relaxed);

    println!(
        "BENCH pattern={pattern} edits={edits} ms={:.3} heap_mb={:.2} hash={:016x}",
        elapsed.as_secs_f64() * 1e3,
        live_after.saturating_sub(live_before) as f64 / (1024.0 * 1024.0),
        fnv1a(buffer.text().as_bytes()),
    );
}
