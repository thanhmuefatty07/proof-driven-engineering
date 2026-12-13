use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::Arc;
use std::thread;

use rust_systems::parser::{
    encode_frames, generate_workload, parse_and_aggregate, parse_and_aggregate_oracle,
    AggregatedSymbol, ParseError, TelemetryFrame, FLAG_CANCELLED,
};
use rust_systems::ring::{bounded_spsc, MutexRing, DOCUMENTED_UNSOUND_PATTERNS};

struct DropTracker {
    id: usize,
    drops: Arc<AtomicUsize>,
}

impl Drop for DropTracker {
    fn drop(&mut self) {
        self.drops.fetch_add(1, Ordering::Relaxed);
    }
}

#[test]
fn parser_matches_oracle_on_i128_extremes_and_filters() {
    let frames = vec![
        TelemetryFrame {
            symbol_id: 7,
            side: b'B',
            flags: 0,
            price_ticks: i64::MAX,
            qty: u32::MAX,
            seq: 1,
        },
        TelemetryFrame {
            symbol_id: 7,
            side: b'B',
            flags: 0,
            price_ticks: i64::MAX,
            qty: 10,
            seq: 2,
        },
        TelemetryFrame {
            symbol_id: 7,
            side: b'S',
            flags: 0,
            price_ticks: i64::MAX,
            qty: u32::MAX,
            seq: 3,
        },
        TelemetryFrame {
            symbol_id: 7,
            side: b'B',
            flags: FLAG_CANCELLED,
            price_ticks: 999_999,
            qty: 100,
            seq: 4,
        },
        TelemetryFrame {
            symbol_id: 7,
            side: b'X',
            flags: 0,
            price_ticks: 500,
            qty: 50,
            seq: 5,
        },
        TelemetryFrame {
            symbol_id: 7,
            side: b'B',
            flags: 0,
            price_ticks: 500,
            qty: 0,
            seq: 6,
        },
        TelemetryFrame {
            symbol_id: 99,
            side: b'B',
            flags: 0,
            price_ticks: 1234,
            qty: 5,
            seq: 7,
        },
    ];
    let raw = encode_frames(&frames);
    let active = [7u16, 7u16, 12u16];

    let expected = parse_and_aggregate_oracle(&raw, &active).expect("oracle succeeds");
    let actual = parse_and_aggregate(&raw, &active).expect("parser succeeds");
    assert_eq!(actual, expected);
    assert_eq!(
        actual,
        vec![AggregatedSymbol {
            symbol_id: 7,
            signed_notional: i128::from(i64::MAX) * 10,
            total_volume: u128::from(u32::MAX) * 2 + 10,
            frame_count: 3,
        }]
    );
}

#[test]
fn parser_rejects_truncation_and_bad_magic() {
    let mut raw = encode_frames(&[TelemetryFrame {
        symbol_id: 1,
        side: b'B',
        flags: 0,
        price_ticks: 100,
        qty: 2,
        seq: 0,
    }]);
    let mut truncated = raw.clone();
    truncated.push(0xAA);
    assert_eq!(
        parse_and_aggregate(&truncated, &[1]),
        Err(ParseError::TruncatedFrame { remaining_bytes: 1 })
    );
    assert_eq!(
        parse_and_aggregate_oracle(&truncated, &[1]),
        Err(ParseError::TruncatedFrame { remaining_bytes: 1 })
    );

    raw[0] = b'X';
    assert_eq!(
        parse_and_aggregate(&raw, &[1]),
        Err(ParseError::InvalidMagic {
            offset: 0,
            found: *b"XPKT",
        })
    );
    assert_eq!(
        parse_and_aggregate_oracle(&raw, &[1]),
        Err(ParseError::InvalidMagic {
            offset: 0,
            found: *b"XPKT",
        })
    );
}

#[test]
fn parser_matches_oracle_on_seeded_workload() {
    let (raw, active) = generate_workload(4_000, 256, 32, 0x1234_5678_9ABC_DEF0);
    let oracle = parse_and_aggregate_oracle(&raw, &active).expect("oracle succeeds");
    let baseline = parse_and_aggregate(&raw, &active).expect("baseline succeeds");
    assert_eq!(baseline, oracle);
    assert!(!baseline.is_empty());
}

#[test]
fn spsc_ring_multithreaded_fifo_stress_and_drop_accounting() {
    const TOTAL: usize = 200_000;
    let (mut prod, mut cons) = bounded_spsc::<u64, 256>();

    let producer = thread::spawn(move || {
        for seq in 0..(TOTAL as u64) {
            let mut value = seq;
            loop {
                match prod.try_push(value) {
                    Ok(()) => break,
                    Err(returned) => {
                        value = returned;
                        std::hint::spin_loop();
                    }
                }
            }
        }
    });

    for expected in 0..(TOTAL as u64) {
        let got = loop {
            if let Some(val) = cons.try_pop() {
                break val;
            }
            std::hint::spin_loop();
        };
        assert_eq!(got, expected);
    }
    producer.join().expect("producer finished cleanly");
    assert_eq!(cons.try_pop(), None);

    let drops = Arc::new(AtomicUsize::new(0));
    {
        let (mut p, mut c) = bounded_spsc::<DropTracker, 8>();
        for id in 0..8 {
            assert!(p
                .try_push(DropTracker {
                    id,
                    drops: Arc::clone(&drops),
                })
                .is_ok());
        }
        assert!(p
            .try_push(DropTracker {
                id: 99,
                drops: Arc::clone(&drops),
            })
            .is_err());
        assert_eq!(drops.load(Ordering::Relaxed), 1);

        let first = c.try_pop().expect("first item present");
        assert_eq!(first.id, 0);
        drop(first);
        assert_eq!(drops.load(Ordering::Relaxed), 2);
    }
    assert_eq!(drops.load(Ordering::Relaxed), 9);
}

#[test]
fn mutex_ring_and_documented_hazards_contract() {
    let ring = MutexRing::new(2);
    assert_eq!(ring.try_push(10), Ok(()));
    assert_eq!(ring.try_push(20), Ok(()));
    assert_eq!(ring.try_push(30), Err(30));
    assert_eq!(ring.try_pop(), Some(10));
    assert_eq!(ring.try_pop(), Some(20));
    assert_eq!(ring.try_pop(), None);
    assert_eq!(DOCUMENTED_UNSOUND_PATTERNS.len(), 4);
}
