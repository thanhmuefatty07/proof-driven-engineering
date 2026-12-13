use std::env;
use std::fs::File;
use std::hint::black_box;
use std::io::Write;
use std::process;
use std::thread;
use std::time::{Duration, Instant};

use rust_systems::parser::{
    generate_workload, parse_and_aggregate, parse_and_aggregate_oracle, result_digest, FRAME_SIZE,
};
use rust_systems::ring::{bounded_spsc, MutexRing};

struct Config {
    mode: String,
    arm: String,
    rounds: usize,
    warmup: usize,
    frames: usize,
    symbols: u16,
    active: usize,
    seed: u64,
    rate_hz: u64,
    ring_items: usize,
    min_effect_pct: f64,
    out_path: Option<String>,
}

impl Default for Config {
    fn default() -> Self {
        Self {
            mode: "parser-vs-oracle".to_string(),
            arm: "parser".to_string(),
            rounds: 11,
            warmup: 2,
            frames: 12_000,
            symbols: 512,
            active: 64,
            seed: 0x5EED_CAFE_1234_5678,
            rate_hz: 2_000,
            ring_items: 100_000,
            min_effect_pct: 5.0,
            out_path: None,
        }
    }
}

fn parse_args() -> Result<Config, String> {
    let mut cfg = Config::default();
    let args: Vec<String> = env::args().skip(1).collect();
    let mut i = 0;
    while i < args.len() {
        let flag = args[i].as_str();
        let next = |idx: usize| -> Result<&str, String> {
            args.get(idx + 1)
                .map(String::as_str)
                .ok_or_else(|| format!("missing value for {flag}"))
        };
        match flag {
            "--mode" => {
                cfg.mode = next(i)?.to_string();
                i += 2;
            }
            "--arm" => {
                cfg.arm = next(i)?.to_string();
                i += 2;
            }
            "--rounds" => {
                cfg.rounds = next(i)?.parse().map_err(|_| "invalid --rounds")?;
                i += 2;
            }
            "--warmup" => {
                cfg.warmup = next(i)?.parse().map_err(|_| "invalid --warmup")?;
                i += 2;
            }
            "--frames" => {
                cfg.frames = next(i)?.parse().map_err(|_| "invalid --frames")?;
                i += 2;
            }
            "--symbols" => {
                cfg.symbols = next(i)?.parse().map_err(|_| "invalid --symbols")?;
                i += 2;
            }
            "--active" => {
                cfg.active = next(i)?.parse().map_err(|_| "invalid --active")?;
                i += 2;
            }
            "--seed" => {
                cfg.seed = next(i)?.parse().map_err(|_| "invalid --seed")?;
                i += 2;
            }
            "--rate-hz" => {
                cfg.rate_hz = next(i)?.parse().map_err(|_| "invalid --rate-hz")?;
                i += 2;
            }
            "--ring-items" => {
                cfg.ring_items = next(i)?.parse().map_err(|_| "invalid --ring-items")?;
                i += 2;
            }
            "--min-effect-pct" => {
                cfg.min_effect_pct = next(i)?.parse().map_err(|_| "invalid --min-effect-pct")?;
                i += 2;
            }
            "--out" => {
                cfg.out_path = Some(next(i)?.to_string());
                i += 2;
            }
            "--help" | "-h" => {
                println!(
                    "Usage: bench_openloop [--mode parser-vs-oracle|openloop-latency|ring-compare|single] \
                     [--arm parser|oracle] [--rounds N] [--warmup N] [--frames N] [--symbols N] \
                     [--active N] [--rate-hz N] [--ring-items N] [--min-effect-pct F] [--out PATH]"
                );
                process::exit(0);
            }
            other => return Err(format!("unknown argument: {other}")),
        }
    }
    if cfg.rounds < 3 {
        return Err("--rounds must be >= 3 for compare_bench.py compatibility".to_string());
    }
    if cfg.frames == 0 || cfg.symbols == 0 || cfg.rate_hz == 0 {
        return Err("--frames, --symbols, and --rate-hz must be > 0".to_string());
    }
    Ok(cfg)
}

fn quantile(sorted: &[f64], p: f64) -> f64 {
    if sorted.is_empty() {
        return 0.0;
    }
    if sorted.len() == 1 {
        return sorted[0];
    }
    let pos = (sorted.len() - 1) as f64 * p;
    let lo = pos.floor() as usize;
    let hi = pos.ceil() as usize;
    if lo == hi {
        sorted[lo]
    } else {
        let frac = pos - (lo as f64);
        sorted[lo] * (1.0 - frac) + sorted[hi] * frac
    }
}

fn format_samples(samples: &[f64]) -> String {
    let parts: Vec<String> = samples.iter().map(|v| format!("{v:.6}")).collect();
    format!("[{}]", parts.join(", "))
}

fn measure_parser_us(raw: &[u8], active: &[u16], use_oracle: bool) -> (f64, u64) {
    let start = Instant::now();
    let res = if use_oracle {
        parse_and_aggregate_oracle(black_box(raw), black_box(active))
    } else {
        parse_and_aggregate(black_box(raw), black_box(active))
    };
    let rows = black_box(res.expect("valid benchmark workload"));
    let elapsed_us = start.elapsed().as_secs_f64() * 1_000_000.0;
    let digest = result_digest(&rows);
    (elapsed_us.max(1e-6), digest)
}

fn measure_openloop_p99_us(
    raw: &[u8],
    active: &[u16],
    use_oracle: bool,
    rate_hz: u64,
) -> (f64, u64, usize) {
    let total_frames = raw.len() / FRAME_SIZE;
    let target_arrivals = total_frames.clamp(1, 250);
    let chunk_frames = (total_frames / target_arrivals).max(1);
    let chunk_bytes = chunk_frames * FRAME_SIZE;
    let slices: Vec<&[u8]> = raw.chunks_exact(chunk_bytes).collect();
    let interval_ns = (1_000_000_000u64 / rate_hz).max(1);
    let interval = Duration::from_nanos(interval_ns);

    let mut latencies_us = Vec::with_capacity(slices.len());
    let mut combined_digest = 0u64;
    let origin = Instant::now();

    for (idx, slice) in slices.iter().enumerate() {
        let scheduled = origin + interval.saturating_mul(idx as u32);
        while Instant::now() < scheduled {
            std::hint::spin_loop();
        }
        let res = if use_oracle {
            parse_and_aggregate_oracle(black_box(*slice), black_box(active))
        } else {
            parse_and_aggregate(black_box(*slice), black_box(active))
        };
        let rows = black_box(res.expect("valid slice"));
        let done = Instant::now();
        let latency_us = done.saturating_duration_since(scheduled).as_secs_f64() * 1_000_000.0;
        latencies_us.push(latency_us.max(1e-6));
        combined_digest ^= result_digest(&rows).rotate_left((idx % 64) as u32);
    }

    latencies_us.sort_by(|a, b| a.total_cmp(b));
    let p99 = quantile(&latencies_us, 0.99).max(1e-6);
    (p99, combined_digest, slices.len())
}

fn measure_spsc_round_us(items: usize) -> (f64, u64) {
    let (mut prod, mut cons) = bounded_spsc::<u64, 1024>();
    let start = Instant::now();
    let handle = thread::spawn(move || {
        for i in 0..(items as u64) {
            let mut val = black_box(i);
            loop {
                match prod.try_push(val) {
                    Ok(()) => break,
                    Err(v) => {
                        val = v;
                        std::hint::spin_loop();
                    }
                }
            }
        }
    });

    let mut checksum = 0u64;
    let mut received = 0usize;
    while received < items {
        if let Some(v) = cons.try_pop() {
            checksum = checksum.wrapping_add(black_box(v));
            received += 1;
        } else {
            std::hint::spin_loop();
        }
    }
    handle.join().expect("producer thread joined");
    let elapsed_us = start.elapsed().as_secs_f64() * 1_000_000.0;
    (elapsed_us.max(1e-6), checksum)
}

fn measure_mutex_ring_round_us(items: usize) -> (f64, u64) {
    let ring = MutexRing::<u64>::new(1024);
    let prod = ring.clone();
    let start = Instant::now();
    let handle = thread::spawn(move || {
        for i in 0..(items as u64) {
            let mut val = black_box(i);
            loop {
                match prod.try_push(val) {
                    Ok(()) => break,
                    Err(v) => {
                        val = v;
                        std::hint::spin_loop();
                    }
                }
            }
        }
    });

    let mut checksum = 0u64;
    let mut received = 0usize;
    while received < items {
        if let Some(v) = ring.try_pop() {
            checksum = checksum.wrapping_add(black_box(v));
            received += 1;
        } else {
            std::hint::spin_loop();
        }
    }
    handle.join().expect("producer thread joined");
    let elapsed_us = start.elapsed().as_secs_f64() * 1_000_000.0;
    (elapsed_us.max(1e-6), checksum)
}

fn emit_json(payload: &str, out_path: Option<&str>) -> Result<(), String> {
    if let Some(path) = out_path {
        let mut file = File::create(path).map_err(|e| format!("failed to create {path}: {e}"))?;
        file.write_all(payload.as_bytes())
            .map_err(|e| format!("failed to write {path}: {e}"))?;
        file.write_all(b"\n")
            .map_err(|e| format!("failed to finish {path}: {e}"))?;
    } else {
        println!("{payload}");
    }
    Ok(())
}

fn main() {
    let cfg = match parse_args() {
        Ok(c) => c,
        Err(msg) => {
            eprintln!("error: {msg}");
            process::exit(2);
        }
    };

    let json = match cfg.mode.as_str() {
        "parser-vs-oracle" => {
            let (raw, active) = generate_workload(cfg.frames, cfg.symbols, cfg.active, cfg.seed);
            let oracle_rows =
                parse_and_aggregate_oracle(&raw, &active).expect("oracle parses generated workload");
            let parser_rows =
                parse_and_aggregate(&raw, &active).expect("parser parses generated workload");
            if oracle_rows != parser_rows {
                eprintln!("EQUIVALENCE FAILURE: parse_and_aggregate diverged from oracle");
                process::exit(3);
            }
            let expected_digest = result_digest(&oracle_rows);

            for _ in 0..cfg.warmup {
                let (_, d1) = measure_parser_us(&raw, &active, true);
                let (_, d2) = measure_parser_us(&raw, &active, false);
                assert_eq!(d1, expected_digest);
                assert_eq!(d2, expected_digest);
            }

            let mut base_samples = Vec::with_capacity(cfg.rounds);
            let mut cand_samples = Vec::with_capacity(cfg.rounds);
            for r in 0..cfg.rounds {
                let (base_us, cand_us) = if r.is_multiple_of(2) {
                    let (b, db) = measure_parser_us(&raw, &active, true);
                    let (c, dc) = measure_parser_us(&raw, &active, false);
                    assert_eq!(db, expected_digest);
                    assert_eq!(dc, expected_digest);
                    (b, c)
                } else {
                    let (c, dc) = measure_parser_us(&raw, &active, false);
                    let (b, db) = measure_parser_us(&raw, &active, true);
                    assert_eq!(db, expected_digest);
                    assert_eq!(dc, expected_digest);
                    (b, c)
                };
                base_samples.push(base_us);
                cand_samples.push(cand_us);
            }

            format!(
                concat!(
                    "{{\n",
                    "  \"schema_version\": 1,\n",
                    "  \"metric\": \"telemetry_batch_parse_latency\",\n",
                    "  \"unit\": \"us\",\n",
                    "  \"direction\": \"lower_is_better\",\n",
                    "  \"paired\": true,\n",
                    "  \"min_effect_pct\": {:.2},\n",
                    "  \"baseline\": {{\"label\": \"parse_and_aggregate_oracle\", \"unit\": \"us\", \"samples\": {}}},\n",
                    "  \"candidate\": {{\"label\": \"parse_and_aggregate\", \"unit\": \"us\", \"samples\": {}}},\n",
                    "  \"metadata\": {{\"mode\": \"parser-vs-oracle\", \"frames\": {}, \"symbols\": {}, \"active\": {}, \"digest\": \"{:016x}\", \"interleaved\": true}}\n",
                    "}}"
                ),
                cfg.min_effect_pct,
                format_samples(&base_samples),
                format_samples(&cand_samples),
                cfg.frames,
                cfg.symbols,
                cfg.active,
                expected_digest,
            )
        }
        "openloop-latency" => {
            let (raw, active) = generate_workload(cfg.frames, cfg.symbols, cfg.active, cfg.seed);
            let oracle_rows =
                parse_and_aggregate_oracle(&raw, &active).expect("oracle parses generated workload");
            let parser_rows =
                parse_and_aggregate(&raw, &active).expect("parser parses generated workload");
            if oracle_rows != parser_rows {
                eprintln!("EQUIVALENCE FAILURE: parse_and_aggregate diverged from oracle");
                process::exit(3);
            }

            for _ in 0..cfg.warmup {
                let _ = measure_openloop_p99_us(&raw, &active, true, cfg.rate_hz);
                let _ = measure_openloop_p99_us(&raw, &active, false, cfg.rate_hz);
            }

            let mut base_samples = Vec::with_capacity(cfg.rounds);
            let mut cand_samples = Vec::with_capacity(cfg.rounds);
            let mut digest_ref = 0u64;
            let mut arrivals_per_round = 0usize;
            for r in 0..cfg.rounds {
                let (b, db, nb, c, dc, nc) = if r.is_multiple_of(2) {
                    let (b, db, nb) = measure_openloop_p99_us(&raw, &active, true, cfg.rate_hz);
                    let (c, dc, nc) = measure_openloop_p99_us(&raw, &active, false, cfg.rate_hz);
                    (b, db, nb, c, dc, nc)
                } else {
                    let (c, dc, nc) = measure_openloop_p99_us(&raw, &active, false, cfg.rate_hz);
                    let (b, db, nb) = measure_openloop_p99_us(&raw, &active, true, cfg.rate_hz);
                    (b, db, nb, c, dc, nc)
                };
                assert_eq!(db, dc, "open-loop digests must match");
                assert_eq!(nb, nc, "open-loop arrival counts must match");
                digest_ref = db;
                arrivals_per_round = nb;
                base_samples.push(b);
                cand_samples.push(c);
            }

            format!(
                concat!(
                    "{{\n",
                    "  \"schema_version\": 1,\n",
                    "  \"metric\": \"openloop_scheduled_p99_latency\",\n",
                    "  \"unit\": \"us\",\n",
                    "  \"direction\": \"lower_is_better\",\n",
                    "  \"paired\": true,\n",
                    "  \"min_effect_pct\": {:.2},\n",
                    "  \"baseline\": {{\"label\": \"parse_and_aggregate_oracle\", \"unit\": \"us\", \"samples\": {}}},\n",
                    "  \"candidate\": {{\"label\": \"parse_and_aggregate\", \"unit\": \"us\", \"samples\": {}}},\n",
                    "  \"metadata\": {{\"mode\": \"openloop-latency\", \"frames\": {}, \"arrivals_per_round\": {}, \"rate_hz\": {}, \"digest\": \"{:016x}\", \"interleaved\": true}}\n",
                    "}}"
                ),
                cfg.min_effect_pct,
                format_samples(&base_samples),
                format_samples(&cand_samples),
                cfg.frames,
                arrivals_per_round,
                cfg.rate_hz,
                digest_ref,
            )
        }
        "ring-compare" => {
            let expected_sum = ((cfg.ring_items as u64).wrapping_mul((cfg.ring_items as u64) - 1)) / 2;
            for _ in 0..cfg.warmup {
                let (_, s1) = measure_mutex_ring_round_us(cfg.ring_items);
                let (_, s2) = measure_spsc_round_us(cfg.ring_items);
                assert_eq!(s1, expected_sum);
                assert_eq!(s2, expected_sum);
            }
            let mut base_samples = Vec::with_capacity(cfg.rounds);
            let mut cand_samples = Vec::with_capacity(cfg.rounds);
            for r in 0..cfg.rounds {
                let (b, c) = if r.is_multiple_of(2) {
                    let (b, s1) = measure_mutex_ring_round_us(cfg.ring_items);
                    let (c, s2) = measure_spsc_round_us(cfg.ring_items);
                    assert_eq!(s1, expected_sum);
                    assert_eq!(s2, expected_sum);
                    (b, c)
                } else {
                    let (c, s2) = measure_spsc_round_us(cfg.ring_items);
                    let (b, s1) = measure_mutex_ring_round_us(cfg.ring_items);
                    assert_eq!(s1, expected_sum);
                    assert_eq!(s2, expected_sum);
                    (b, c)
                };
                base_samples.push(b);
                cand_samples.push(c);
            }

            format!(
                concat!(
                    "{{\n",
                    "  \"schema_version\": 1,\n",
                    "  \"metric\": \"spsc_vs_mutex_ring_transfer_time\",\n",
                    "  \"unit\": \"us\",\n",
                    "  \"direction\": \"lower_is_better\",\n",
                    "  \"paired\": true,\n",
                    "  \"min_effect_pct\": {:.2},\n",
                    "  \"baseline\": {{\"label\": \"mutex_ring\", \"unit\": \"us\", \"samples\": {}}},\n",
                    "  \"candidate\": {{\"label\": \"bounded_spsc\", \"unit\": \"us\", \"samples\": {}}},\n",
                    "  \"metadata\": {{\"mode\": \"ring-compare\", \"ring_items\": {}, \"checksum\": {}, \"interleaved\": true}}\n",
                    "}}"
                ),
                cfg.min_effect_pct,
                format_samples(&base_samples),
                format_samples(&cand_samples),
                cfg.ring_items,
                expected_sum,
            )
        }
        "single" => {
            let use_oracle = match cfg.arm.as_str() {
                "oracle" => true,
                "parser" => false,
                other => {
                    eprintln!("unknown --arm: {other}");
                    process::exit(2);
                }
            };
            let (raw, active) = generate_workload(cfg.frames, cfg.symbols, cfg.active, cfg.seed);
            let mut digest = 0u64;
            for _ in 0..cfg.warmup {
                let (_, d) = measure_parser_us(&raw, &active, use_oracle);
                digest = d;
            }
            let mut samples = Vec::with_capacity(cfg.rounds);
            for _ in 0..cfg.rounds {
                let (us, d) = measure_parser_us(&raw, &active, use_oracle);
                if digest != 0 {
                    assert_eq!(d, digest);
                }
                digest = d;
                samples.push(us);
            }
            format!(
                "{{\"arm\": \"{}\", \"unit\": \"us\", \"frames\": {}, \"symbols\": {}, \"active\": {}, \"digest\": \"{:016x}\", \"samples\": {}}}",
                cfg.arm,
                cfg.frames,
                cfg.symbols,
                cfg.active,
                digest,
                format_samples(&samples),
            )
        }
        other => {
            eprintln!("unknown --mode: {other}");
            process::exit(2);
        }
    };

    if let Err(err) = emit_json(&json, cfg.out_path.as_deref()) {
        eprintln!("error: {err}");
        process::exit(1);
    }
}
