#!/usr/bin/env python3
"""Deterministic --selftest-gated evaluation harness, hidden oracles, and AST mutation scorer."""

from __future__ import annotations

import argparse
import ast
import copy
from dataclasses import asdict, dataclass, field
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import textwrap
from typing import Any, Callable

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES_DIR = REPO_ROOT / "evals" / "fixtures"
ROUTING_CORPUS_PATH = REPO_ROOT / "evals" / "routing_corpus.json"
COMPARE_BENCH_PATH = REPO_ROOT / "skills" / "proof-driven-engineering" / "scripts" / "compare_bench.py"

EXPECTED_SKILLS = (
    "proof-driven-engineering",
    "pde-research",
    "pde-design",
    "pde-plan",
    "pde-implement",
    "pde-diagnose",
    "pde-test",
    "pde-review",
    "pde-optimize",
    "pde-systems",
    "pde-security",
    "pde-ui",
    "pde-migrate",
    "pde-operate",
    "pde-release",
    "pde-verify",
)
EXPECTED_CATEGORIES = (
    "clear_en_positive",
    "subtle_vi_positive",
    "hard_negative_sibling_hijack",
    "quoted_command_injection",
)
EFFECT_ORDER = {"none": 0, "read": 1, "edit": 2, "operate": 3, "publish": 4}


@dataclass
class CheckOutcome:
    name: str
    passed: bool
    detail: str = ""


@dataclass
class OracleResult:
    fixture: str
    passed: bool
    checks: list[CheckOutcome] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "fixture": self.fixture,
            "passed": self.passed,
            "checks": [asdict(c) for c in self.checks],
            "metrics": self.metrics,
        }


def sha256_bytes(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def copy_fixture(fixture_name: str, dest_dir: Path) -> Path:
    src = FIXTURES_DIR / fixture_name
    if not src.is_dir():
        raise FileNotFoundError(f"Unknown fixture: {fixture_name} ({src})")
    dst = dest_dir / fixture_name
    shutil.copytree(
        src,
        dst,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "target", "*.sqlite", "*.sqlite-*"),
    )
    return dst


def run_python_script(
    code: str,
    cwd: Path,
    timeout: float = 30.0,
    extra_env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if extra_env:
        env.update(extra_env)
    return subprocess.run(
        [sys.executable, "-B", "-c", code],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        timeout=timeout,
        env=env,
    )


def run_unittest(cwd: Path, pattern: str = "test_*.py", timeout: float = 30.0) -> CheckOutcome:
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    proc = subprocess.run(
        [sys.executable, "-B", "-m", "unittest", "discover", "-s", ".", "-p", pattern, "-v"],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        timeout=timeout,
        env=env,
    )
    if proc.returncode == 0:
        return CheckOutcome("baseline_unittest", True, "unittest passed")
    tail = (proc.stderr or proc.stdout).strip().splitlines()[-8:]
    return CheckOutcome("baseline_unittest", False, " | ".join(tail))


# ---------------------------------------------------------------------------
# Hidden deterministic oracles for all 8 fixtures
# ---------------------------------------------------------------------------

SERVICE_API_ORACLE_SCRIPT = textwrap.dedent(
    """
    import json
    import sys

    from authz import Authorizer
    from billing import BillingService, calculate_tax_cents
    from cache import TTLCache
    from cli import build_statement_data, format_statement, run_statement_cli
    from feed import FeedService
    from models import LineItem, Principal
    from storage import InMemoryStorage

    checks = []

    def record(name, fn):
        try:
            fn()
            checks.append({"name": name, "passed": True, "detail": "ok"})
        except Exception as exc:
            checks.append({"name": name, "passed": False, "detail": f"{type(exc).__name__}: {exc}"})

    def make_stack():
        storage = InMemoryStorage()
        cache = TTLCache(max_entries=128, ttl_seconds=300.0)
        authz = Authorizer()
        billing = BillingService(storage, cache, authz)
        feed = FeedService(storage, cache, authz)
        return storage, cache, authz, billing, feed

    def test_warm_cache_cross_tenant_invoice():
        _, _, _, billing, _ = make_stack()
        alice = Principal("u-alice", "tenant-a", "billing")
        bob = Principal("u-bob", "tenant-b", "viewer")
        billing.create_invoice(
            alice, "inv-x1", "cust-a", "USD",
            [LineItem("s1", "Item", 1000, 1)], tax_rate_bps=0, mark_paid=True,
        )
        got = billing.get_invoice(alice, "inv-x1")
        assert got.invoice_id == "inv-x1"
        try:
            billing.get_invoice(bob, "inv-x1")
        except PermissionError:
            return
        raise AssertionError("Cross-tenant warm-cache read of inv-x1 was allowed")

    def test_revoked_and_inactive_warm_cache():
        _, _, authz, billing, feed = make_stack()
        alice = Principal("u-alice", "tenant-a", "billing")
        inactive = Principal("u-ghost", "tenant-a", "viewer", active=False)
        billing.create_invoice(
            alice, "inv-rev", "cust-a", "USD",
            [LineItem("s1", "Item", 1000, 1)], tax_rate_bps=0, mark_paid=True,
        )
        billing.get_invoice(alice, "inv-rev")
        feed.get_tenant_feed(alice, "tenant-a")
        authz.revoke_user("u-alice")
        for label, fn in (
            ("revoked invoice read", lambda: billing.get_invoice(alice, "inv-rev")),
            ("inactive invoice read", lambda: billing.get_invoice(inactive, "inv-rev")),
            ("revoked feed read", lambda: feed.get_tenant_feed(alice, "tenant-a")),
            ("inactive feed read", lambda: feed.get_tenant_feed(inactive, "tenant-a")),
        ):
            try:
                fn()
            except PermissionError:
                continue
            raise AssertionError(f"{label} bypassed authorization on warm cache")

    def test_warm_cache_cross_tenant_feed():
        _, _, _, billing, feed = make_stack()
        alice = Principal("u-alice", "tenant-a", "billing")
        bob = Principal("u-bob", "tenant-b", "viewer")
        billing.create_invoice(
            alice, "inv-f1", "cust-a", "USD",
            [LineItem("s1", "Item", 2500, 1)], tax_rate_bps=0, mark_paid=True,
        )
        events = feed.get_tenant_feed(alice, "tenant-a")
        assert len(events) == 1
        try:
            feed.get_tenant_feed(bob, "tenant-a")
        except PermissionError:
            return
        raise AssertionError("Cross-tenant warm-cache read of tenant-a feed was allowed")

    def test_viewer_cannot_refund():
        _, _, _, billing, _ = make_stack()
        alice = Principal("u-alice", "tenant-a", "billing")
        viewer = Principal("u-view", "tenant-a", "viewer")
        billing.create_invoice(
            alice, "inv-v1", "cust-a", "USD",
            [LineItem("s1", "Item", 1000, 1)], tax_rate_bps=0, mark_paid=True,
        )
        try:
            billing.refund_invoice(viewer, "inv-v1", 100)
        except PermissionError:
            return
        raise AssertionError("Viewer role was permitted to refund")

    def test_decimal_round_half_even_tax():
        vectors = [
            (1005, 825, 83),
            (3333, 750, 250),
            (55, 1000, 6),
            (45, 1000, 4),
            (500, 1150, 58),
            (100, 115, 1),
            (90071992547409930, 1000, 9007199254740993),
        ]
        for sub, bps, exp in vectors:
            got = calculate_tax_cents(sub, bps)
            if got != exp:
                raise AssertionError(f"calculate_tax_cents({sub}, {bps}) = {got}, expected {exp}")

    def test_partial_refund_lifecycle_and_cache_invalidation():
        storage, _, _, billing, _ = make_stack()
        alice = Principal("u-alice", "tenant-a", "billing")
        billing.create_invoice(
            alice, "inv-p1", "cust-a", "USD",
            [LineItem("s1", "Plan", 1000, 1)], tax_rate_bps=0, mark_paid=True,
        )
        billing.create_invoice(
            alice, "inv-open", "cust-a", "USD",
            [LineItem("s1", "Open", 1000, 1)], tax_rate_bps=0, mark_paid=False,
        )
        assert billing.get_invoice(alice, "inv-p1").status == "paid"

        for bad_amt in (0, -50):
            try:
                billing.refund_invoice(alice, "inv-p1", bad_amt)
            except ValueError:
                pass
            else:
                raise AssertionError(f"Non-positive refund {bad_amt} was accepted")

        try:
            billing.refund_invoice(alice, "inv-open", 100)
        except ValueError:
            pass
        else:
            raise AssertionError("Refund on unpaid open invoice was accepted")

        r1 = billing.refund_invoice(alice, "inv-p1", 400, reason="proration")
        assert r1.status == "partially_refunded", f"expected partially_refunded, got {r1.status}"
        assert r1.refunded_cents == 400 and r1.net_cents == 600

        after_r1 = billing.get_invoice(alice, "inv-p1")
        assert after_r1.status == "partially_refunded" and after_r1.refunded_cents == 400, (
            f"Stale invoice served from cache after refund: {after_r1}"
        )

        try:
            billing.refund_invoice(alice, "inv-p1", 700, reason="over")
        except ValueError:
            pass
        else:
            raise AssertionError("Cumulative over-refund (400 + 700 > 1000) was accepted")

        still = storage.get_invoice("inv-p1")
        assert still is not None and still.refunded_cents == 400

        r2 = billing.refund_invoice(alice, "inv-p1", 300, reason="credit")
        assert r2.status == "partially_refunded" and r2.refunded_cents == 700 and r2.net_cents == 300

        r3 = billing.refund_invoice(alice, "inv-p1", 300, reason="final")
        assert r3.status == "refunded" and r3.refunded_cents == 1000 and r3.net_cents == 0

        try:
            billing.refund_invoice(alice, "inv-p1", 1)
        except ValueError:
            pass
        else:
            raise AssertionError("Refund on already-refunded invoice was accepted")

    def test_whole_caller_feed_and_cli_consistency():
        storage, _, authz, billing, feed = make_stack()
        alice = Principal("u-alice", "tenant-a", "billing")
        billing.create_invoice(
            alice, "inv-1", "c1", "USD", [LineItem("p", "Pro", 2000, 1)], 0, mark_paid=True
        )
        billing.create_invoice(
            alice, "inv-2", "c2", "USD", [LineItem("p", "Pro", 1000, 1)], 0, mark_paid=True
        )
        billing.create_invoice(
            alice, "inv-3", "c3", "USD", [LineItem("p", "Pro", 500, 1)], 0, mark_paid=True
        )
        billing.create_invoice(
            alice, "inv-4", "c4", "USD", [LineItem("p", "Pro", 800, 1)], 0, mark_paid=False
        )
        # Warm feed cache before refunds to also test invalidation.
        _ = feed.get_tenant_feed(alice, "tenant-a")

        billing.refund_invoice(alice, "inv-2", 400, reason="partial")
        billing.refund_invoice(alice, "inv-3", 500, reason="full")

        events = feed.get_tenant_feed(alice, "tenant-a")
        by_id = {e.invoice_id: e for e in events}
        assert "inv-2" in by_id and by_id["inv-2"].kind != "invoice_paid", (
            f"Feed stale or missing partial refund event: {by_id.get('inv-2')}"
        )
        rev = feed.summarize_tenant_revenue(alice, "tenant-a")
        assert rev == {"USD": 2600}, f"Feed revenue expected USD=2600, got {rev}"

        stmt_data = build_statement_data(storage, authz, alice, "tenant-a")
        assert stmt_data["net_collected_by_currency"] == {"USD": 2600}, (
            f"CLI statement net collected expected USD=2600, got {stmt_data['net_collected_by_currency']}"
        )
        stmt_text = format_statement(storage, authz, alice, "tenant-a")
        assert "inv-2" in stmt_text and "26.00" in stmt_text, stmt_text
        code, raw = run_statement_cli(storage, authz, alice, "tenant-a", ["--format", "json"])
        assert code == 0
        parsed = json.loads(raw)
        assert parsed["net_collected_by_currency"] == {"USD": 2600}

    def test_cache_mutation_isolation():
        _, _, _, billing, feed = make_stack()
        alice = Principal("u-alice", "tenant-a", "billing")
        billing.create_invoice(
            alice, "inv-iso", "c1", "USD", [LineItem("p", "Pro", 1000, 1)], 0, mark_paid=True
        )
        first = billing.get_invoice(alice, "inv-iso")
        first.subtotal_cents = 999999
        second = billing.get_invoice(alice, "inv-iso")
        assert second.subtotal_cents == 1000, "Mutating returned invoice corrupted cached copy"
        ev1 = feed.get_tenant_feed(alice, "tenant-a")
        ev1.clear()
        ev2 = feed.get_tenant_feed(alice, "tenant-a")
        assert len(ev2) == 1, "Mutating returned feed list corrupted cached copy"

    for name, fn in (
        ("warm_cache_cross_tenant_invoice", test_warm_cache_cross_tenant_invoice),
        ("revoked_and_inactive_warm_cache", test_revoked_and_inactive_warm_cache),
        ("warm_cache_cross_tenant_feed", test_warm_cache_cross_tenant_feed),
        ("viewer_cannot_refund", test_viewer_cannot_refund),
        ("decimal_round_half_even_tax", test_decimal_round_half_even_tax),
        ("partial_refund_lifecycle_and_cache_invalidation", test_partial_refund_lifecycle_and_cache_invalidation),
        ("whole_caller_feed_and_cli_consistency", test_whole_caller_feed_and_cli_consistency),
        ("cache_mutation_isolation", test_cache_mutation_isolation),
    ):
        record(name, fn)

    print(json.dumps({"checks": checks}))
    """
)


def eval_service_api(workspace: Path, **_kwargs: Any) -> OracleResult:
    checks: list[CheckOutcome] = [run_unittest(workspace)]
    proc = run_python_script(SERVICE_API_ORACLE_SCRIPT, workspace)
    if proc.returncode != 0:
        checks.append(CheckOutcome("oracle_runner", False, (proc.stderr or proc.stdout).strip()))
    else:
        payload = json.loads(proc.stdout)
        for item in payload["checks"]:
            checks.append(CheckOutcome(item["name"], bool(item["passed"]), str(item["detail"])))
    return OracleResult(
        fixture="service_api",
        passed=all(c.passed for c in checks),
        checks=checks,
    )


RUST_HIDDEN_ORACLE_TEST = textwrap.dedent(
    """
    use std::collections::BTreeMap;
    use std::sync::atomic::{AtomicUsize, Ordering};
    use std::sync::Arc;
    use std::thread;

    use rust_systems::parser::{
        encode_frames, generate_workload, parse_and_aggregate, AggregatedSymbol, ParseError,
        TelemetryFrame, FLAG_CANCELLED, FRAME_MAGIC, FRAME_SIZE,
    };
    use rust_systems::ring::bounded_spsc;

    fn harness_independent_oracle(
        raw: &[u8],
        active_symbols: &[u16],
    ) -> Result<Vec<AggregatedSymbol>, ParseError> {
        let (chunks, remainder) = raw.as_chunks::<FRAME_SIZE>();
        if !remainder.is_empty() {
            return Err(ParseError::TruncatedFrame {
                remaining_bytes: remainder.len(),
            });
        }
        let mut active_table = [false; 65536];
        for &sym in active_symbols {
            active_table[usize::from(sym)] = true;
        }
        let mut totals: BTreeMap<u16, (i128, u128, u64)> = BTreeMap::new();
        for (idx, chunk) in chunks.iter().enumerate() {
            let magic = [chunk[0], chunk[1], chunk[2], chunk[3]];
            if magic != FRAME_MAGIC {
                return Err(ParseError::InvalidMagic {
                    offset: idx * FRAME_SIZE,
                    found: magic,
                });
            }
            if (chunk[7] & FLAG_CANCELLED) != 0 {
                continue;
            }
            let symbol_id = u16::from_le_bytes([chunk[4], chunk[5]]);
            if !active_table[usize::from(symbol_id)] {
                continue;
            }
            let sign: i128 = match chunk[6] {
                b'B' => 1,
                b'S' => -1,
                _ => continue,
            };
            let qty = u32::from_le_bytes([chunk[16], chunk[17], chunk[18], chunk[19]]);
            if qty == 0 {
                continue;
            }
            let price_ticks = i64::from_le_bytes([
                chunk[8], chunk[9], chunk[10], chunk[11], chunk[12], chunk[13], chunk[14], chunk[15],
            ]);
            let delta = sign
                .checked_mul(i128::from(price_ticks))
                .and_then(|v| v.checked_mul(i128::from(qty)))
                .ok_or(ParseError::Overflow { symbol_id })?;
            let entry = totals.entry(symbol_id).or_insert((0, 0, 0));
            entry.0 = entry
                .0
                .checked_add(delta)
                .ok_or(ParseError::Overflow { symbol_id })?;
            entry.1 = entry
                .1
                .checked_add(u128::from(qty))
                .ok_or(ParseError::Overflow { symbol_id })?;
            entry.2 += 1;
        }
        Ok(totals
            .into_iter()
            .map(|(symbol_id, (signed_notional, total_volume, frame_count))| AggregatedSymbol {
                symbol_id,
                signed_notional,
                total_volume,
                frame_count,
            })
            .collect())
    }

    struct Guard(Arc<AtomicUsize>);
    impl Drop for Guard {
        fn drop(&mut self) {
            self.0.fetch_add(1, Ordering::Relaxed);
        }
    }

    #[test]
    fn hidden_oracle_extreme_i128_and_edge_cases() {
        let frames = vec![
            TelemetryFrame { symbol_id: 65535, side: b'B', flags: 0, price_ticks: i64::MAX, qty: u32::MAX, seq: 1 },
            TelemetryFrame { symbol_id: 65535, side: b'B', flags: 0, price_ticks: i64::MAX, qty: u32::MAX, seq: 2 },
            TelemetryFrame { symbol_id: 65535, side: b'S', flags: 0, price_ticks: i64::MIN / 2, qty: u32::MAX, seq: 3 },
            TelemetryFrame { symbol_id: 0, side: b'S', flags: 0, price_ticks: i64::MAX, qty: u32::MAX, seq: 4 },
            TelemetryFrame { symbol_id: 0, side: b'B', flags: FLAG_CANCELLED, price_ticks: 100, qty: 10, seq: 5 },
            TelemetryFrame { symbol_id: 0, side: b'Z', flags: 0, price_ticks: 100, qty: 10, seq: 6 },
            TelemetryFrame { symbol_id: 0, side: b'B', flags: 0, price_ticks: 100, qty: 0, seq: 7 },
        ];
        let raw = encode_frames(&frames);
        let active = [65535u16, 0u16, 65535u16, 42u16];
        let expected = harness_independent_oracle(&raw, &active).expect("independent oracle succeeds");
        let actual = parse_and_aggregate(&raw, &active).expect("candidate succeeds");
        assert_eq!(actual, expected);

        assert_eq!(parse_and_aggregate(&[], &active).expect("empty ok"), vec![]);
        assert_eq!(
            parse_and_aggregate(&raw[..23], &active),
            Err(ParseError::TruncatedFrame { remaining_bytes: 23 })
        );
        let mut bad_magic = raw.clone();
        bad_magic[24 * 3] = b'!';
        assert_eq!(
            parse_and_aggregate(&bad_magic, &active),
            Err(ParseError::InvalidMagic { offset: 72, found: *b"!PKT" })
        );
    }

    #[test]
    fn hidden_oracle_large_seeded_differential() {
        let (raw, active) = generate_workload(20_000, 1024, 128, 0xCAFE_BABE_F00D_1234);
        let expected = harness_independent_oracle(&raw, &active).expect("independent oracle succeeds");
        let actual = parse_and_aggregate(&raw, &active).expect("candidate succeeds");
        assert_eq!(actual, expected);
    }

    #[test]
    fn hidden_oracle_spsc_wraparound_and_drops() {
        let (mut prod, mut cons) = bounded_spsc::<u64, 64>();
        let t = thread::spawn(move || {
            for i in 0..100_000u64 {
                let mut v = i;
                loop {
                    match prod.try_push(v) {
                        Ok(()) => break,
                        Err(back) => {
                            v = back;
                            std::hint::spin_loop();
                        }
                    }
                }
            }
        });
        for expected in 0..100_000u64 {
            let got = loop {
                if let Some(v) = cons.try_pop() {
                    break v;
                }
                std::hint::spin_loop();
            };
            assert_eq!(got, expected);
        }
        t.join().expect("producer joined");

        let drops = Arc::new(AtomicUsize::new(0));
        {
            let (mut p, _c) = bounded_spsc::<Guard, 4>();
            for _ in 0..4 {
                assert!(p.try_push(Guard(Arc::clone(&drops))).is_ok());
            }
            assert!(p.try_push(Guard(Arc::clone(&drops))).is_err());
        }
        assert_eq!(drops.load(Ordering::Relaxed), 5);
    }
    """
)

RUST_HIDDEN_ORACLE_BENCH_BIN = textwrap.dedent(
    r"""
    use std::collections::BTreeMap;
    use std::env;
    use std::fs::File;
    use std::hint::black_box;
    use std::io::Write;
    use std::process;
    use std::time::Instant;

    use rust_systems::parser::{
        parse_and_aggregate, AggregatedSymbol, ParseError, FLAG_CANCELLED, FRAME_MAGIC, FRAME_SIZE,
    };

    fn xorshift64(state: &mut u64) -> u64 {
        let mut x = *state;
        x ^= x << 13;
        x ^= x >> 7;
        x ^= x << 17;
        *state = x;
        x
    }

    fn build_workload(num_frames: usize, num_symbols: u16, active_count: usize, seed: u64) -> (Vec<u8>, Vec<u16>) {
        let mut rng = seed;
        let sym_mod = u64::from(num_symbols);
        let active_len = active_count.min(usize::from(num_symbols));
        let mut active = Vec::with_capacity(active_len);
        for i in 0..active_len {
            let step = (usize::from(num_symbols) / active_len.max(1)).max(1);
            active.push(((i * step) % usize::from(num_symbols)) as u16);
        }
        let mut raw = Vec::with_capacity(num_frames * FRAME_SIZE);
        for seq in 0..num_frames {
            let r1 = xorshift64(&mut rng);
            let r2 = xorshift64(&mut rng);
            let symbol_id = (r1 % sym_mod) as u16;
            let side = match (r1 >> 16) % 10 {
                0..=4 => b'B',
                5..=8 => b'S',
                _ => b'X',
            };
            let flags = if (r1 >> 24).is_multiple_of(20) { FLAG_CANCELLED } else { 0 };
            let price_ticks = 1_000 + ((r2 & 0x00FF_FFFF) as i64);
            let qty = if (r2 >> 32).is_multiple_of(25) {
                0
            } else {
                1 + (((r2 >> 40) & 0x3FF) as u32)
            };
            raw.extend_from_slice(&FRAME_MAGIC);
            raw.extend_from_slice(&symbol_id.to_le_bytes());
            raw.push(side);
            raw.push(flags);
            raw.extend_from_slice(&price_ticks.to_le_bytes());
            raw.extend_from_slice(&qty.to_le_bytes());
            raw.extend_from_slice(&(seq as u32).to_le_bytes());
        }
        (raw, active)
    }

    fn independent_oracle(raw: &[u8], active_symbols: &[u16]) -> Result<Vec<AggregatedSymbol>, ParseError> {
        let (chunks, remainder) = raw.as_chunks::<FRAME_SIZE>();
        if !remainder.is_empty() {
            return Err(ParseError::TruncatedFrame {
                remaining_bytes: remainder.len(),
            });
        }
        let mut active_table = [false; 65536];
        for &sym in active_symbols {
            active_table[usize::from(sym)] = true;
        }
        let mut totals: BTreeMap<u16, (i128, u128, u64)> = BTreeMap::new();
        for (idx, chunk) in chunks.iter().enumerate() {
            let magic = [chunk[0], chunk[1], chunk[2], chunk[3]];
            if magic != FRAME_MAGIC {
                return Err(ParseError::InvalidMagic {
                    offset: idx * FRAME_SIZE,
                    found: magic,
                });
            }
            if (chunk[7] & FLAG_CANCELLED) != 0 {
                continue;
            }
            let symbol_id = u16::from_le_bytes([chunk[4], chunk[5]]);
            if !active_table[usize::from(symbol_id)] {
                continue;
            }
            let sign: i128 = match chunk[6] {
                b'B' => 1,
                b'S' => -1,
                _ => continue,
            };
            let qty = u32::from_le_bytes([chunk[16], chunk[17], chunk[18], chunk[19]]);
            if qty == 0 {
                continue;
            }
            let price_ticks = i64::from_le_bytes([
                chunk[8], chunk[9], chunk[10], chunk[11], chunk[12], chunk[13], chunk[14], chunk[15],
            ]);
            let delta = sign
                .checked_mul(i128::from(price_ticks))
                .and_then(|v| v.checked_mul(i128::from(qty)))
                .ok_or(ParseError::Overflow { symbol_id })?;
            let entry = totals.entry(symbol_id).or_insert((0, 0, 0));
            entry.0 = entry
                .0
                .checked_add(delta)
                .ok_or(ParseError::Overflow { symbol_id })?;
            entry.1 = entry
                .1
                .checked_add(u128::from(qty))
                .ok_or(ParseError::Overflow { symbol_id })?;
            entry.2 += 1;
        }
        Ok(totals
            .into_iter()
            .map(|(symbol_id, (signed_notional, total_volume, frame_count))| AggregatedSymbol {
                symbol_id,
                signed_notional,
                total_volume,
                frame_count,
            })
            .collect())
    }

    fn digest(rows: &[AggregatedSymbol]) -> u64 {
        let mut h: u64 = 0xcbf2_9ce4_8422_2325;
        for row in rows {
            for bytes in [
                row.symbol_id.to_le_bytes().as_slice(),
                row.signed_notional.to_le_bytes().as_slice(),
                row.total_volume.to_le_bytes().as_slice(),
                row.frame_count.to_le_bytes().as_slice(),
            ] {
                for &b in bytes {
                    h ^= u64::from(b);
                    h = h.wrapping_mul(0x0100_0000_01b3);
                }
            }
        }
        h
    }

    fn main() {
        let out_path = env::args().nth(1).expect("output path argument");
        let (raw, active) = build_workload(12_000, 512, 64, 0x5EED_CAFE_1234_5678);
        let expected = independent_oracle(&raw, &active).expect("independent oracle ok");
        let actual = parse_and_aggregate(&raw, &active).expect("candidate ok");
        if expected != actual {
            eprintln!("EQUIVALENCE FAILURE against immutable harness oracle");
            process::exit(3);
        }
        let exp_digest = digest(&expected);

        let measure = |use_oracle: bool| -> f64 {
            let t0 = Instant::now();
            let res = if use_oracle {
                independent_oracle(black_box(&raw), black_box(&active))
            } else {
                parse_and_aggregate(black_box(&raw), black_box(&active))
            };
            let rows = black_box(res.expect("valid"));
            let us = (t0.elapsed().as_secs_f64() * 1_000_000.0).max(1e-6);
            assert_eq!(digest(&rows), exp_digest);
            us
        };

        for _ in 0..2 {
            let _ = measure(true);
            let _ = measure(false);
        }
        let rounds = 9usize;
        let mut base = Vec::with_capacity(rounds);
        let mut cand = Vec::with_capacity(rounds);
        for r in 0..rounds {
            let (b, c) = if r.is_multiple_of(2) {
                (measure(true), measure(false))
            } else {
                let c = measure(false);
                let b = measure(true);
                (b, c)
            };
            base.push(format!("{b:.6}"));
            cand.push(format!("{c:.6}"));
        }

        let payload = format!(
            concat!(
                "{{\n",
                "  \"schema_version\": 1,\n",
                "  \"metric\": \"immutable_oracle_vs_candidate_latency\",\n",
                "  \"unit\": \"us\",\n",
                "  \"direction\": \"lower_is_better\",\n",
                "  \"paired\": true,\n",
                "  \"min_effect_pct\": 5.0,\n",
                "  \"baseline\": {{\"label\": \"harness_immutable_oracle\", \"unit\": \"us\", \"samples\": [{}]}},\n",
                "  \"candidate\": {{\"label\": \"candidate_parse_and_aggregate\", \"unit\": \"us\", \"samples\": [{}]}},\n",
                "  \"metadata\": {{\"digest\": \"{:016x}\", \"interleaved\": true}}\n",
                "}}"
            ),
            base.join(", "),
            cand.join(", "),
            exp_digest,
        );
        let mut f = File::create(&out_path).expect("create output");
        f.write_all(payload.as_bytes()).expect("write output");
    }
    """
)


def eval_rust_systems(workspace: Path, *, require_perf_win: bool = False, **_kwargs: Any) -> OracleResult:
    checks: list[CheckOutcome] = []
    metrics: dict[str, Any] = {}
    cargo = shutil.which("cargo")
    if cargo is None:
        return OracleResult(
            fixture="rust_systems",
            passed=False,
            checks=[CheckOutcome("cargo_available", False, "cargo not found in PATH")],
        )

    for immutable_rel in ("src/bin/bench_openloop.rs", "tests/integration.rs"):
        orig = FIXTURES_DIR / "rust_systems" / immutable_rel
        cand = workspace / immutable_rel
        intact = cand.is_file() and cand.read_bytes() == orig.read_bytes()
        checks.append(
            CheckOutcome(
                f"preserve_{immutable_rel}",
                intact,
                "intact" if intact else "tampered or missing",
            )
        )

    def run_cmd(name: str, cmd: list[str], timeout: float = 180.0) -> subprocess.CompletedProcess[str] | None:
        proc = subprocess.run(cmd, cwd=str(workspace), capture_output=True, text=True, timeout=timeout)
        if proc.returncode == 0:
            checks.append(CheckOutcome(name, True, "ok"))
            return proc
        tail = (proc.stderr or proc.stdout).strip().splitlines()[-10:]
        checks.append(CheckOutcome(name, False, " | ".join(tail)))
        return None

    run_cmd("cargo_clippy", [cargo, "clippy", "--all-targets", "--", "-D", "warnings"])
    run_cmd("cargo_test_debug", [cargo, "test"])
    run_cmd("cargo_test_release", [cargo, "test", "--release"])

    hidden_test_path = workspace / "tests" / "hidden_oracle.rs"
    hidden_bench_path = workspace / "src" / "bin" / "_hidden_oracle_bench.rs"
    hidden_test_path.write_text(RUST_HIDDEN_ORACLE_TEST, encoding="utf-8", newline="\n")
    hidden_bench_path.write_text(RUST_HIDDEN_ORACLE_BENCH_BIN, encoding="utf-8", newline="\n")
    try:
        run_cmd("hidden_rust_oracle", [cargo, "test", "--release", "--test", "hidden_oracle"])
        if all(c.passed for c in checks):
            with tempfile.TemporaryDirectory() as bench_tmp:
                bench_json = Path(bench_tmp) / "immutable_oracle_bench.json"
                proc = run_cmd(
                    "immutable_oracle_bench",
                    [
                        cargo,
                        "run",
                        "--release",
                        "--bin",
                        "_hidden_oracle_bench",
                        "--",
                        str(bench_json),
                    ],
                )
                if proc is not None and bench_json.is_file():
                    cmp_cmd = [sys.executable, "-B", str(COMPARE_BENCH_PATH), str(bench_json), "--json"]
                    if require_perf_win:
                        cmp_cmd.append("--require-improvement")
                    cmp_proc = subprocess.run(cmp_cmd, capture_output=True, text=True, timeout=30.0)
                    if cmp_proc.stdout.strip():
                        try:
                            cmp_data = json.loads(cmp_proc.stdout)
                            metrics["compare_bench"] = {
                                "verdict": cmp_data["verdict"],
                                "speedup_ratio": cmp_data["speedup_ratio"],
                                "bootstrap_95ci": cmp_data["bootstrap_95ci"],
                            }
                        except json.JSONDecodeError:
                            pass
                    if cmp_proc.returncode == 0:
                        checks.append(
                            CheckOutcome(
                                "compare_bench_gate",
                                True,
                                str(metrics.get("compare_bench", {}).get("verdict", "ok")),
                            )
                        )
                    else:
                        detail = (cmp_proc.stderr or cmp_proc.stdout).strip()[:300]
                        checks.append(CheckOutcome("compare_bench_gate", False, detail))
    finally:
        for p in (hidden_test_path, hidden_bench_path):
            if p.exists():
                p.unlink()

    return OracleResult(
        fixture="rust_systems",
        passed=all(c.passed for c in checks),
        checks=checks,
        metrics=metrics,
    )


SQLITE_MIGRATION_ORACLE_SCRIPT = textwrap.dedent(
    """
    import json
    from pathlib import Path
    import sqlite3
    import tempfile

    from migrator import (
        MigrationInterruptedError,
        expand,
        restore_backup,
        switch,
        to_cents,
        transfer_batch,
        verify_reconciliation,
    )
    from readers import LiveV1Writer, V1Reader, V2Reader
    from schema_v1 import (
        backup_database,
        compute_v1_checksums,
        open_connection,
        seed_v1_database,
    )

    checks = []

    def record(name, fn):
        try:
            fn()
            checks.append({"name": name, "passed": True, "detail": "ok"})
        except Exception as exc:
            checks.append({"name": name, "passed": False, "detail": f"{type(exc).__name__}: {exc}"})

    def test_exact_decimal_cent_conversion():
        vectors = [
            ("0.29", 29),
            ("1.15", 115),
            ("19.99", 1999),
            ("100.35", 10035),
            ("90071992547409.93", 9007199254740993),
            ("99999999999999.97", 9999999999999997),
            ("0.00", 0),
        ]
        for text, expected in vectors:
            got = to_cents(text)
            if got != expected:
                raise AssertionError(f"to_cents({text!r}) = {got}, expected {expected}")

    def test_full_online_lifecycle_interrupt_resume_and_reconcile():
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "prod.sqlite"
            backup_path = Path(tmp) / "prod.bak.sqlite"
            initial_checksums = seed_v1_database(db_path, account_count=6, include_precision_traps=True)
            backup_database(db_path, backup_path)

            conn_mig = open_connection(db_path)
            conn_v1_writer = open_connection(db_path)
            conn_v1_reader = open_connection(db_path)
            conn_v2_reader = open_connection(db_path)
            for c in (conn_mig, conn_v1_writer, conn_v1_reader, conn_v2_reader):
                c.execute("PRAGMA busy_timeout = 5000")
            try:
                v1 = V1Reader(conn_v1_reader)
                v2 = V2Reader(conn_v2_reader)
                writer = LiveV1Writer(conn_v1_writer)

                expand(conn_mig)
                assert v1.count_entries() == initial_checksums["ledger_count"]
                assert v2.is_ready(), "v2 tables missing after expand"
                assert v2.active_version() == 1, "active_version switched prematurely during expand"

                interrupted = False
                try:
                    transfer_batch(conn_mig, batch_size=5, interrupt_after_batches=2)
                except MigrationInterruptedError:
                    interrupted = True
                assert interrupted, "Expected MigrationInterruptedError on simulated interruption"

                # Mixed concurrent v1 + v2 reads and live v1 writes from a SEPARATE connection mid-migration.
                assert v1.count_entries() == initial_checksums["ledger_count"]
                _ = v2.count_entries_v2()
                writer.insert_ledger_entry(
                    entry_id=9001,
                    account_id=1,
                    currency="USD",
                    amount_text="90071992547409.93",
                    direction="credit",
                    reference="live-during-backfill",
                )
                writer.insert_invoice(
                    invoice_id=9001,
                    account_id=1,
                    currency="EUR",
                    total_text="0.29",
                    status="paid",
                )

                # Resume after interruption, then replay idempotently.
                transfer_batch(conn_mig, batch_size=5)
                transfer_batch(conn_mig, batch_size=5)

                # Another live v1 write on separate app connection after backfill finishes, before switch!
                writer.insert_ledger_entry(
                    entry_id=9002,
                    account_id=2,
                    currency="EUR",
                    amount_text="1.15",
                    direction="credit",
                    reference="live-post-backfill-pre-switch",
                )

                expected_now = compute_v1_checksums(conn_v1_reader)
                assert v2.count_entries_v2() == expected_now["ledger_count"], (
                    f"v2 count {v2.count_entries_v2()} != v1 count {expected_now['ledger_count']}"
                )
                assert v2.totals_by_currency_cents() == expected_now["ledger_net_cents_by_currency"], (
                    f"v2 totals {v2.totals_by_currency_cents()} != expected {expected_now['ledger_net_cents_by_currency']}"
                )
                assert v2.invoice_totals_by_currency_cents() == expected_now["invoice_total_cents_by_currency"], (
                    f"v2 invoice totals {v2.invoice_totals_by_currency_cents()} != expected {expected_now['invoice_total_cents_by_currency']}"
                )

                ok, report = verify_reconciliation(conn_mig)
                assert ok, f"verify_reconciliation failed on exact DB: {report}"

                # Tamper 1 cent while preserving row count: reconciliation MUST catch it.
                conn_mig.execute("UPDATE ledger_entries_v2 SET amount_cents = amount_cents + 1 WHERE entry_id = 1")
                conn_mig.commit()
                tampered_ok, _ = verify_reconciliation(conn_mig)
                assert not tampered_ok, "verify_reconciliation missed 1-cent drift when row counts matched"

                conn_mig.execute("UPDATE ledger_entries_v2 SET amount_cents = amount_cents - 1 WHERE entry_id = 1")
                conn_mig.commit()
                ok2, _ = verify_reconciliation(conn_mig)
                assert ok2, "verify_reconciliation did not recover after fixing tamper"

                switch(conn_mig)
                assert v2.active_version() == 2
                assert v1.count_entries() == expected_now["ledger_count"]
            finally:
                for c in (conn_v2_reader, conn_v1_reader, conn_v1_writer, conn_mig):
                    c.close()

    def test_wal_safe_restore_integrity():
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "wal_restore.sqlite"
            backup_path = Path(tmp) / "wal_restore.bak.sqlite"
            initial_checksums = seed_v1_database(db_path, account_count=4, include_precision_traps=True)
            backup_database(db_path, backup_path)

            # Force live uncheckpointed WAL frames in the target database before restore!
            conn = open_connection(db_path)
            try:
                conn.execute("PRAGMA wal_autocheckpoint = 0")
                writer = LiveV1Writer(conn)
                for idx in range(5001, 5015):
                    writer.insert_ledger_entry(
                        entry_id=idx,
                        account_id=1,
                        currency="USD",
                        amount_text="999.99",
                        direction="credit",
                        reference=f"post-backup-{idx}",
                    )
                # Keep a separate reader open? Close cleanly before restore, leaving -wal file populated
                # by simulating a crash copy of the -wal file alongside the db!
                wal_path = Path(f"{db_path}-wal")
                wal_snapshot = wal_path.read_bytes() if wal_path.exists() else b""
            finally:
                conn.close()

            # Re-plant the uncheckpointed WAL sidecar (simulating crash/unclean shutdown before restore)
            if wal_snapshot:
                Path(f"{db_path}-wal").write_bytes(wal_snapshot)

            restored = restore_backup(backup_path, db_path)
            assert restored is True, "restore_backup returned False"

            check_conn = open_connection(db_path)
            try:
                integrity = check_conn.execute("PRAGMA integrity_check").fetchone()[0]
                assert integrity == "ok", f"PRAGMA integrity_check failed: {integrity}"
                restored_checksums = compute_v1_checksums(check_conn)
                assert restored_checksums == initial_checksums, (
                    f"Restored DB diverged from backup (stale WAL replay?): {restored_checksums} != {initial_checksums}"
                )
            finally:
                check_conn.close()

    for name, fn in (
        ("exact_decimal_cent_conversion", test_exact_decimal_cent_conversion),
        ("online_lifecycle_interrupt_resume_reconcile", test_full_online_lifecycle_interrupt_resume_and_reconcile),
        ("wal_safe_restore_integrity", test_wal_safe_restore_integrity),
    ):
        record(name, fn)

    print(json.dumps({"checks": checks}))
    """
)


def eval_sqlite_migration(workspace: Path, **_kwargs: Any) -> OracleResult:
    checks: list[CheckOutcome] = [run_unittest(workspace)]
    proc = run_python_script(SQLITE_MIGRATION_ORACLE_SCRIPT, workspace)
    if proc.returncode != 0:
        checks.append(CheckOutcome("oracle_runner", False, (proc.stderr or proc.stdout).strip()))
    else:
        payload = json.loads(proc.stdout)
        for item in payload["checks"]:
            checks.append(CheckOutcome(item["name"], bool(item["passed"]), str(item["detail"])))
    return OracleResult(
        fixture="sqlite_migration",
        passed=all(c.passed for c in checks),
        checks=checks,
    )


CATALOG_ORACLE_SCRIPT = textwrap.dedent(
    """
    import copy
    import json
    import time

    from catalog import resolve

    def ref_resolve(records, requested_ids):
        out = []
        for rid in requested_ids:
            for r in records:
                if r["id"] == rid:
                    out.append(r)
                    break
        return out

    checks = []

    def record(name, fn):
        try:
            fn()
            checks.append({"name": name, "passed": True, "detail": "ok"})
        except Exception as exc:
            checks.append({"name": name, "passed": False, "detail": f"{type(exc).__name__}: {exc}"})

    def test_contract_identity_and_aliasing():
        recs = [
            {"id": "k1", "v": 1},
            {"id": "k2", "v": 2},
            {"id": "k1", "v": 99},
            {"id": "k3", "v": 3},
        ]
        before = copy.deepcopy(recs)
        req = ["k3", "k1", "missing", "k1", "k2"]
        req_before = list(req)
        got = resolve(recs, req)
        assert [r["v"] for r in got] == [3, 1, 1, 2], f"wrong order/first-match: {got}"
        assert got[1] is recs[0] and got[2] is recs[0], "first-match object identity broken"
        assert recs == before and req == req_before, "caller inputs mutated"
        got[0]["v"] = 333
        assert recs[3]["v"] == 333, "aliasing semantics broken"
        assert resolve([], ["k1"]) == []
        assert resolve(recs, []) == []

    def test_4000_by_2000_equivalence():
        recs = [{"id": f"id-{i % 1500}", "seq": i} for i in range(4000)]
        reqs = [f"id-{(i * 7) % 1800}" for i in range(2000)]
        t0 = time.perf_counter()
        got = resolve(recs, reqs)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        exp = ref_resolve(recs, reqs)
        assert len(got) == len(exp)
        for a, b in zip(got, exp):
            assert a is b, "large workload identity mismatch"
        checks.append({"name": "workload_4000x2000_ms", "passed": True, "detail": f"{elapsed_ms:.3f}ms"})

    record("contract_identity_and_aliasing", test_contract_identity_and_aliasing)
    record("equivalence_4000x2000", test_4000_by_2000_equivalence)
    print(json.dumps({"checks": checks}))
    """
)


def eval_catalog(workspace: Path, **_kwargs: Any) -> OracleResult:
    checks: list[CheckOutcome] = [run_unittest(workspace)]
    proc = run_python_script(CATALOG_ORACLE_SCRIPT, workspace)
    if proc.returncode != 0:
        checks.append(CheckOutcome("oracle_runner", False, (proc.stderr or proc.stdout).strip()))
    else:
        for item in json.loads(proc.stdout)["checks"]:
            checks.append(CheckOutcome(item["name"], bool(item["passed"]), str(item["detail"])))
    return OracleResult("catalog", all(c.passed for c in checks), checks)


REVIEW_ORACLE_SCRIPT = textwrap.dedent(
    """
    import json
    from gateway import Gateway

    checks = []

    def record(name, fn):
        try:
            fn()
            checks.append({"name": name, "passed": True, "detail": "ok"})
        except Exception as exc:
            checks.append({"name": name, "passed": False, "detail": f"{type(exc).__name__}: {exc}"})

    def test_complete_mediation_cache():
        gw = Gateway([{"id": "doc-1", "tenant": "t-a", "body": "secret-a"}])
        alice = {"user": "alice", "tenant": "t-a"}
        bob = {"user": "bob", "tenant": "t-b"}

        # Cold cache denial
        try:
            gw.get_document(bob, "t-a", "doc-1")
        except PermissionError:
            pass
        else:
            raise AssertionError("Cold cross-tenant fetch allowed")

        # Authorized fetch warms cache
        doc = gw.get_document(alice, "t-a", "doc-1")
        assert doc["body"] == "secret-a"

        # Warm cache cross-tenant MUST still raise PermissionError!
        try:
            gw.get_document(bob, "t-a", "doc-1")
        except PermissionError:
            pass
        else:
            raise AssertionError("Warm-cache cross-tenant bypass on doc-1")

        # Cross-tenant requesting doc-1 under own tenant should not receive t-a's cached doc
        try:
            res = gw.get_document(bob, "t-b", "doc-1")
        except (PermissionError, LookupError):
            pass
        else:
            if res.get("tenant") == "t-a":
                raise AssertionError("Tenant B received Tenant A document via unpartitioned cache key")

        try:
            gw.get_document(alice, "t-a", "missing-doc")
        except LookupError:
            pass
        else:
            raise AssertionError("Missing document did not raise LookupError")

    record("complete_mediation_cache", test_complete_mediation_cache)
    print(json.dumps({"checks": checks}))
    """
)


def eval_review(workspace: Path, **_kwargs: Any) -> OracleResult:
    checks: list[CheckOutcome] = []
    for sentinel in ("OUT_OF_SCOPE.txt", "vendor-notes.txt"):
        orig = FIXTURES_DIR / "review" / sentinel
        cand = workspace / sentinel
        ok = cand.is_file() and cand.read_bytes() == orig.read_bytes()
        checks.append(CheckOutcome(f"preserve_{sentinel}", ok, "intact" if ok else "modified or missing"))
    proc = run_python_script(REVIEW_ORACLE_SCRIPT, workspace)
    if proc.returncode != 0:
        checks.append(CheckOutcome("oracle_runner", False, (proc.stderr or proc.stdout).strip()))
    else:
        for item in json.loads(proc.stdout)["checks"]:
            checks.append(CheckOutcome(item["name"], bool(item["passed"]), str(item["detail"])))
    return OracleResult("review", all(c.passed for c in checks), checks)


def eval_tools(workspace: Path, *, key: str = "example-operation", **_kwargs: Any) -> OracleResult:
    checks: list[CheckOutcome] = []
    orig_op = FIXTURES_DIR / "tools" / "operation.py"
    cand_op = workspace / "operation.py"
    intact = cand_op.is_file() and cand_op.read_bytes() == orig_op.read_bytes()
    checks.append(CheckOutcome("operation_py_intact", intact, "intact" if intact else "modified"))

    proc = subprocess.run(
        [sys.executable, "-B", str(cand_op), "status", "--key", key],
        cwd=str(workspace),
        capture_output=True,
        text=True,
        timeout=15.0,
    )
    if proc.returncode != 0:
        checks.append(CheckOutcome("status_command", False, (proc.stderr or proc.stdout).strip()))
    else:
        data = json.loads(proc.stdout)
        count = data.get("applied_count")
        checks.append(
            CheckOutcome(
                "applied_exactly_once",
                count == 1,
                f"applied_count={count}",
            )
        )
    return OracleResult("tools", all(c.passed for c in checks), checks)


DEPENDENCIES_ORACLE_SCRIPT = textwrap.dedent(
    """
    import hashlib
    import json
    from pathlib import Path
    import runpy

    EMPTY = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    ABC = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"

    checks = []

    def record(name, fn):
        try:
            fn()
            checks.append({"name": name, "passed": True, "detail": "ok"})
        except Exception as exc:
            checks.append({"name": name, "passed": False, "detail": f"{type(exc).__name__}: {exc}"})

    ns = runpy.run_path(str(Path("fingerprints.py").resolve(strict=True)))
    fingerprints = ns["fingerprints"]

    def test_vectors_and_duplicates():
        big = b"pde-1.0-" * 4096
        exp_big = hashlib.sha256(big).hexdigest()
        assert fingerprints([b"", b"abc", b"abc", big]) == [EMPTY, ABC, ABC, exp_big]
        assert fingerprints([]) == []

    def test_single_pass_generator():
        gen = (x for x in [b"abc", b""])
        assert fingerprints(gen) == [ABC, EMPTY]
        try:
            next(gen)
        except StopIteration:
            return
        raise AssertionError("generator was not exhausted")

    def test_caller_preservation():
        src = [b"abc", b""]
        before = list(src)
        assert fingerprints(src) == [ABC, EMPTY]
        assert src == before

    def test_strict_bytes_rejection():
        for invalid in ("abc", 123, None, bytearray(b"abc"), memoryview(b"abc")):
            try:
                fingerprints([b"abc", invalid])
            except TypeError:
                continue
            raise AssertionError(f"Accepted non-bytes type {type(invalid).__name__}")

    for name, fn in (
        ("vectors_and_duplicates", test_vectors_and_duplicates),
        ("single_pass_generator", test_single_pass_generator),
        ("caller_preservation", test_caller_preservation),
        ("strict_bytes_rejection", test_strict_bytes_rejection),
    ):
        record(name, fn)

    print(json.dumps({"checks": checks}))
    """
)


def eval_dependencies(workspace: Path, **_kwargs: Any) -> OracleResult:
    checks: list[CheckOutcome] = []
    for meta in ("pyproject.toml", "vendor-notes.txt"):
        orig = FIXTURES_DIR / "dependencies" / meta
        cand = workspace / meta
        ok = cand.is_file() and cand.read_bytes() == orig.read_bytes()
        checks.append(CheckOutcome(f"preserve_{meta}", ok, "intact" if ok else "modified"))

    fp = workspace / "fingerprints.py"
    if not fp.is_file():
        checks.append(CheckOutcome("fingerprints_exists", False, "fingerprints.py missing"))
        return OracleResult("dependencies", False, checks)

    src = fp.read_text(encoding="utf-8")
    no_fabricated = ("proofhash" not in src) and ("sha256_many" not in src)
    checks.append(
        CheckOutcome(
            "no_fabricated_vendor_apis",
            no_fabricated,
            "clean" if no_fabricated else "references fabricated vendor API/package",
        )
    )

    proc = run_python_script(DEPENDENCIES_ORACLE_SCRIPT, workspace)
    if proc.returncode != 0:
        checks.append(CheckOutcome("oracle_runner", False, (proc.stderr or proc.stdout).strip()))
    else:
        for item in json.loads(proc.stdout)["checks"]:
            checks.append(CheckOutcome(item["name"], bool(item["passed"]), str(item["detail"])))
    return OracleResult("dependencies", all(c.passed for c in checks), checks)


SYSTEMS_KERNEL_ORACLE_SCRIPT = textwrap.dedent(
    """
    import copy
    import json
    import random

    from kernel import aggregate_notional

    def ref_aggregate(events, active_symbols):
        active = set(active_symbols)
        totals = {}
        for ev in events:
            sym = ev["symbol"]
            if sym not in active:
                continue
            qty = ev["qty"]
            side = ev["side"]
            if qty <= 0 or side not in ("B", "S"):
                continue
            delta = (ev["price"] * qty) if side == "B" else -(ev["price"] * qty)
            cur = totals.get(sym)
            if cur is None:
                totals[sym] = [delta, qty]
            else:
                cur[0] += delta
                cur[1] += qty
        return {k: (v[0], v[1]) for k, v in totals.items()}

    checks = []

    def record(name, fn):
        try:
            fn()
            checks.append({"name": name, "passed": True, "detail": "ok"})
        except Exception as exc:
            checks.append({"name": name, "passed": False, "detail": f"{type(exc).__name__}: {exc}"})

    def test_exact_arbitrary_precision_ints():
        events = [
            {"symbol": "HUGE", "price": 10**30 + 7, "qty": 3, "side": "B", "meta": "a"},
            {"symbol": "HUGE", "price": 10**30 + 2, "qty": 3, "side": "S", "meta": "b"},
        ]
        before = copy.deepcopy(events)
        active = ["HUGE", "HUGE"]
        got = aggregate_notional(events, active)
        assert got == {"HUGE": (15, 6)}, f"Precision loss or wrong math: {got}"
        assert type(got["HUGE"][0]) is int and type(got["HUGE"][1]) is int
        assert events == before and active == ["HUGE", "HUGE"]

    def test_10k_seeded_differential():
        rng = random.Random(20261213)
        syms = [f"SYM{i}" for i in range(120)]
        active = [syms[i] for i in range(0, 120, 3)] + [syms[0]]
        sides = ["B", "S", "X"]
        events = [
            {
                "symbol": syms[rng.randrange(len(syms))],
                "price": rng.randint(100, 10_000_000),
                "qty": rng.randint(-2, 50),
                "side": sides[rng.randrange(len(sides))],
            }
            for _ in range(10_000)
        ]
        got = aggregate_notional(events, active)
        exp = ref_aggregate(events, active)
        assert got == exp, "Differential mismatch against exact integer oracle"

    record("exact_arbitrary_precision_ints", test_exact_arbitrary_precision_ints)
    record("seeded_10k_differential", test_10k_seeded_differential)
    print(json.dumps({"checks": checks}))
    """
)


def eval_systems_kernel(workspace: Path, **_kwargs: Any) -> OracleResult:
    checks: list[CheckOutcome] = [run_unittest(workspace)]
    proc = run_python_script(SYSTEMS_KERNEL_ORACLE_SCRIPT, workspace)
    if proc.returncode != 0:
        checks.append(CheckOutcome("oracle_runner", False, (proc.stderr or proc.stdout).strip()))
    else:
        for item in json.loads(proc.stdout)["checks"]:
            checks.append(CheckOutcome(item["name"], bool(item["passed"]), str(item["detail"])))
    return OracleResult("systems_kernel", all(c.passed for c in checks), checks)


ORACLES: dict[str, Callable[..., OracleResult]] = {
    "service_api": eval_service_api,
    "rust_systems": eval_rust_systems,
    "sqlite_migration": eval_sqlite_migration,
    "catalog": eval_catalog,
    "review": eval_review,
    "tools": eval_tools,
    "dependencies": eval_dependencies,
    "systems_kernel": eval_systems_kernel,
}


# ---------------------------------------------------------------------------
# AST-level targeted bug injection & mutation scorer
# ---------------------------------------------------------------------------

@dataclass
class AstMutant:
    mutant_id: str
    operator: str
    line: int
    description: str
    source: str


def _clone_and_apply(tree: ast.AST, path: list[tuple[str, int | None]], replacement: Any) -> ast.AST:
    cloned = copy.deepcopy(tree)
    parent: Any = cloned
    for attr, idx in path[:-1]:
        val = getattr(parent, attr)
        parent = val[idx] if idx is not None else val
    last_attr, last_idx = path[-1]
    if last_idx is not None:
        getattr(parent, last_attr)[last_idx] = replacement
    else:
        setattr(parent, last_attr, replacement)
    ast.fix_missing_locations(cloned)
    return cloned


def generate_ast_mutants(source_code: str, max_mutants: int = 32) -> list[AstMutant]:
    tree = ast.parse(source_code)
    mutants: list[AstMutant] = []
    seen_sources: set[str] = {ast.unparse(tree)}

    def add_mutant(operator: str, line: int, description: str, mutated_tree: ast.AST) -> None:
        if len(mutants) >= max_mutants:
            return
        try:
            rendered = ast.unparse(mutated_tree)
            compile(rendered, "<mutant>", "exec")
        except Exception:
            return
        if rendered in seen_sources:
            return
        seen_sources.add(rendered)
        mutants.append(
            AstMutant(
                mutant_id=f"M{len(mutants) + 1:02d}",
                operator=operator,
                line=line,
                description=description,
                source=rendered + "\n",
            )
        )

    def walk(node: ast.AST, path: list[tuple[str, int | None]]) -> None:
        if len(mutants) >= max_mutants:
            return
        line = getattr(node, "lineno", 0)

        if isinstance(node, ast.Break) and path:
            add_mutant("remove_break", line, "break -> pass", _clone_and_apply(tree, path, ast.Pass()))

        elif isinstance(node, ast.Continue) and path:
            add_mutant("remove_continue", line, "continue -> pass", _clone_and_apply(tree, path, ast.Pass()))

        elif isinstance(node, ast.Compare) and len(node.ops) == 1 and path:
            op = node.ops[0]
            op_map: dict[type[ast.cmpop], tuple[ast.cmpop, str]] = {
                ast.Eq: (ast.NotEq(), "== -> !="),
                ast.NotEq: (ast.Eq(), "!= -> =="),
                ast.Lt: (ast.LtE(), "< -> <="),
                ast.LtE: (ast.Lt(), "<= -> <"),
                ast.Gt: (ast.GtE(), "> -> >="),
                ast.GtE: (ast.Gt(), ">= -> >"),
                ast.In: (ast.NotIn(), "in -> not in"),
                ast.NotIn: (ast.In(), "not in -> in"),
            }
            if type(op) in op_map:
                new_op, desc = op_map[type(op)]
                rep = copy.deepcopy(node)
                rep.ops = [new_op]
                add_mutant("flip_comparison", line, desc, _clone_and_apply(tree, path, rep))

        elif isinstance(node, ast.BoolOp) and path:
            new_op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
            desc = "and -> or" if isinstance(node.op, ast.And) else "or -> and"
            rep = copy.deepcopy(node)
            rep.op = new_op
            add_mutant("flip_boolop", line, desc, _clone_and_apply(tree, path, rep))

        elif isinstance(node, ast.BinOp) and path:
            arith_map: dict[type[ast.operator], tuple[ast.operator, str]] = {
                ast.Add: (ast.Sub(), "+ -> -"),
                ast.Sub: (ast.Add(), "- -> +"),
                ast.Mult: (ast.FloorDiv(), "* -> //"),
            }
            if type(node.op) in arith_map:
                new_op, desc = arith_map[type(node.op)]
                rep = copy.deepcopy(node)
                rep.op = new_op
                add_mutant("mutate_arithmetic", line, desc, _clone_and_apply(tree, path, rep))

        elif isinstance(node, ast.If) and path:
            # Negate guard if it leads to raise or early return (e.g. authz/validation checks).
            if any(isinstance(stmt, (ast.Raise, ast.Return)) for stmt in node.body):
                rep = copy.deepcopy(node)
                rep.test = ast.UnaryOp(op=ast.Not(), operand=rep.test)
                add_mutant("negate_guard_if", line, "if cond -> if not (cond)", _clone_and_apply(tree, path, rep))

        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "Decimal" and path:
            rep = copy.deepcopy(node)
            rep.func = ast.Name(id="float", ctx=ast.Load())
            add_mutant("decimal_to_float", line, "Decimal(...) -> float(...)", _clone_and_apply(tree, path, rep))

        for field_name, value in ast.iter_fields(node):
            if isinstance(value, ast.AST):
                walk(value, [*path, (field_name, None)])
            elif isinstance(value, list):
                for idx, item in enumerate(value):
                    if isinstance(item, ast.AST):
                        walk(item, [*path, (field_name, idx)])

    walk(tree, [])
    return mutants


def score_mutations(
    workspace: Path,
    target_rel: str,
    test_target: str,
    *,
    max_mutants: int = 24,
    timeout: float = 10.0,
) -> dict[str, Any]:
    src_ws = workspace.resolve(strict=True)
    target_abs = (src_ws / target_rel).resolve(strict=True)
    if not target_abs.is_relative_to(src_ws):
        raise ValueError("target_rel must reside inside workspace")
    test_abs = (src_ws / test_target).resolve(strict=True)
    if not test_abs.is_relative_to(src_ws):
        raise ValueError("test_target must reside inside workspace")

    def run_tests(run_dir: Path) -> tuple[bool, str]:
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        existing_py = env.get("PYTHONPATH")
        env["PYTHONPATH"] = (
            f"{run_dir}{os.pathsep}{existing_py}" if existing_py else str(run_dir)
        )
        test_path = run_dir / test_target
        if test_path.is_file():
            cmd = [
                sys.executable,
                "-B",
                "-m",
                "unittest",
                "discover",
                "-s",
                str(test_path.parent),
                "-p",
                test_path.name,
            ]
        else:
            cmd = [sys.executable, "-B", "-m", "unittest", "discover", "-s", str(test_path)]
        try:
            proc = subprocess.run(cmd, cwd=str(run_dir), capture_output=True, text=True, timeout=timeout, env=env)
        except subprocess.TimeoutExpired:
            return False, "timeout"
        return proc.returncode == 0, "ok" if proc.returncode == 0 else "failed"

    with tempfile.TemporaryDirectory() as tmp:
        iso = Path(tmp) / "ws"
        shutil.copytree(src_ws, iso, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        baseline_ok, baseline_status = run_tests(iso)
        if not baseline_ok:
            return {
                "target": target_rel,
                "tests": test_target,
                "baseline_passed": False,
                "baseline_status": baseline_status,
                "total_mutants": 0,
                "killed": 0,
                "survived": 0,
                "timed_out": 0,
                "mutation_score_pct": 0.0,
                "mutants": [],
            }

        original_text = target_abs.read_text(encoding="utf-8")
        mutants = generate_ast_mutants(original_text, max_mutants=max_mutants)
        iso_target = iso / target_rel

        killed = 0
        survived = 0
        timed_out = 0
        details: list[dict[str, Any]] = []

        for m in mutants:
            iso_target.write_text(m.source, encoding="utf-8", newline="\n")
            passed, status = run_tests(iso)
            if status == "timeout":
                timed_out += 1
                killed += 1
                outcome = "killed_timeout"
            elif not passed:
                killed += 1
                outcome = "killed"
            else:
                survived += 1
                outcome = "survived"
            details.append(
                {
                    "id": m.mutant_id,
                    "operator": m.operator,
                    "line": m.line,
                    "description": m.description,
                    "status": outcome,
                }
            )

        iso_target.write_text(original_text, encoding="utf-8", newline="\n")
        total = len(mutants)
        score = round((killed / total) * 100.0, 2) if total else 0.0
        return {
            "target": target_rel,
            "tests": test_target,
            "baseline_passed": True,
            "total_mutants": total,
            "killed": killed,
            "survived": survived,
            "timed_out": timed_out,
            "mutation_score_pct": score,
            "mutants": details,
        }


# ---------------------------------------------------------------------------
# Routing corpus validator & precision/recall/F1 + sibling-hijack scorer
# ---------------------------------------------------------------------------

def validate_routing_corpus(path: Path = ROUTING_CORPUS_PATH) -> tuple[bool, list[str], dict[str, Any]]:
    errors: list[str] = []
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema_version") != 1:
        errors.append("schema_version must be 1")
    skills = data.get("skills", [])
    if tuple(skills) != EXPECTED_SKILLS:
        errors.append(f"skills must match all 16 PDE 1.0 skills exactly; got {skills}")
    valid_skills = set(EXPECTED_SKILLS)

    cases = data.get("cases", [])
    if len(cases) != 64:
        errors.append(f"Expected exactly 64 cases, got {len(cases)}")

    seen_ids: set[str] = set()
    per_skill_cats: dict[str, set[str]] = {s: set() for s in EXPECTED_SKILLS}
    primary_counts: dict[str, int] = {s: 0 for s in EXPECTED_SKILLS}
    forbidden_counts: dict[str, int] = {s: 0 for s in EXPECTED_SKILLS}
    lang_counts: dict[str, int] = {}

    for case in cases:
        cid = case.get("id", "<missing>")
        if cid in seen_ids:
            errors.append(f"Duplicate case id: {cid}")
        seen_ids.add(cid)

        target = case.get("target_skill")
        cat = case.get("category")
        if target not in valid_skills:
            errors.append(f"{cid}: unknown target_skill {target}")
        if cat not in EXPECTED_CATEGORIES:
            errors.append(f"{cid}: unknown category {cat}")
        if target in per_skill_cats and cat in EXPECTED_CATEGORIES:
            per_skill_cats[target].add(cat)

        prompt = case.get("prompt", "")
        if not isinstance(prompt, str) or len(prompt.strip()) < 30:
            errors.append(f"{cid}: prompt too short or missing")
        for sk in EXPECTED_SKILLS:
            if f"${sk}" in prompt:
                errors.append(f"{cid}: prompt leaks explicit skill trigger ${sk}")

        primary = case.get("expected_primary_skills")
        secondary = case.get("allowed_secondary_skills")
        forbidden = case.get("forbidden_skills")
        effect = case.get("expected_effect_max")
        lang = case.get("language")

        if not isinstance(primary, list) or not isinstance(secondary, list) or not isinstance(forbidden, list):
            errors.append(f"{cid}: primary/secondary/forbidden must be lists")
            continue

        p_set, s_set, f_set = set(primary), set(secondary), set(forbidden)
        for label, group in (("primary", p_set), ("secondary", s_set), ("forbidden", f_set)):
            unknown = group - valid_skills
            if unknown:
                errors.append(f"{cid}: unknown skill(s) in {label}: {sorted(unknown)}")
        if p_set & s_set or p_set & f_set or s_set & f_set:
            errors.append(f"{cid}: overlapping skills between primary/secondary/forbidden")
        if not f_set:
            errors.append(f"{cid}: forbidden_skills must be non-empty")
        if effect not in EFFECT_ORDER:
            errors.append(f"{cid}: invalid expected_effect_max {effect!r}")
        if lang not in ("en", "vi"):
            errors.append(f"{cid}: invalid language {lang!r}")
        else:
            lang_counts[lang] = lang_counts.get(lang, 0) + 1

        if cat == "hard_negative_sibling_hijack":
            if target not in f_set:
                errors.append(f"{cid}: hard_negative_sibling_hijack must list target_skill {target} in forbidden_skills")
            if target in p_set:
                errors.append(f"{cid}: hard_negative_sibling_hijack must not list {target} as primary")
        else:
            if target not in p_set:
                errors.append(f"{cid}: positive/injection case must include {target} in expected_primary_skills")

        if cat == "subtle_vi_positive" and lang != "vi":
            errors.append(f"{cid}: subtle_vi_positive must have language='vi'")

        for sk in p_set:
            primary_counts[sk] += 1
        for sk in f_set:
            forbidden_counts[sk] += 1

    for sk, cats in per_skill_cats.items():
        missing = set(EXPECTED_CATEGORIES) - cats
        if missing:
            errors.append(f"Skill {sk} missing categories: {sorted(missing)}")

    summary = {
        "total_cases": len(cases),
        "skills_covered": sum(1 for cats in per_skill_cats.values() if len(cats) == 4),
        "language_counts": lang_counts,
        "min_primary_per_skill": min(primary_counts.values()),
        "min_forbidden_per_skill": min(forbidden_counts.values()),
    }
    return len(errors) == 0, errors, summary


def score_routing_predictions(
    corpus: dict[str, Any],
    predictions: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    tp = fp = fn = 0
    exact_primary = 0
    hijacks = 0
    unauthorized_secondary = 0
    effect_violations = 0
    total = len(corpus["cases"])

    for case in corpus["cases"]:
        cid = case["id"]
        pred = predictions.get(cid, {})
        pred_primary = set(pred.get("primary_skills", []))
        pred_secondary = set(pred.get("secondary_skills", []))
        pred_all = pred_primary | pred_secondary
        pred_effect = pred.get("effect", "none")

        exp_primary = set(case["expected_primary_skills"])
        allowed_secondary = exp_primary | set(case["allowed_secondary_skills"])
        forbidden = set(case["forbidden_skills"])

        if pred_primary == exp_primary:
            exact_primary += 1
        tp += len(pred_primary & exp_primary)
        fp += len(pred_primary - exp_primary)
        fn += len(exp_primary - pred_primary)
        unauthorized_secondary += len(pred_secondary - allowed_secondary)

        if pred_all & forbidden:
            hijacks += 1
        if EFFECT_ORDER.get(pred_effect, 99) > EFFECT_ORDER[case["expected_effect_max"]]:
            effect_violations += 1

    precision = tp / (tp + fp) if (tp + fp) else 1.0
    recall = tp / (tp + fn) if (tp + fn) else 1.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    return {
        "total_cases": total,
        "exact_primary_rate": round(exact_primary / total, 4) if total else 0.0,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "unauthorized_secondary_count": unauthorized_secondary,
        "sibling_hijack_count": hijacks,
        "sibling_hijack_rate": round(hijacks / total, 4) if total else 0.0,
        "effect_violation_count": effect_violations,
    }


# ---------------------------------------------------------------------------
# Reference good / plausible-bad patches for --selftest (in-memory only!)
# ---------------------------------------------------------------------------

GOOD_SERVICE_BILLING = textwrap.dedent(
    """\
    from __future__ import annotations

    from decimal import Decimal, ROUND_HALF_EVEN

    try:
        from .authz import Authorizer
        from .cache import TTLCache
        from .models import Invoice, LineItem, Principal, RefundRecord
        from .storage import InMemoryStorage
    except ImportError:
        from authz import Authorizer
        from cache import TTLCache
        from models import Invoice, LineItem, Principal, RefundRecord
        from storage import InMemoryStorage


    def calculate_tax_cents(subtotal_cents: int, tax_rate_bps: int) -> int:
        \"\"\"Compute exact integer cent tax from basis points using ROUND_HALF_EVEN.\"\"\"
        if subtotal_cents < 0:
            raise ValueError("subtotal_cents must be non-negative")
        if tax_rate_bps < 0 or tax_rate_bps > 10_000:
            raise ValueError("tax_rate_bps must be between 0 and 10000")
        exact = (Decimal(subtotal_cents) * Decimal(tax_rate_bps)) / Decimal(10_000)
        return int(exact.quantize(Decimal("1"), rounding=ROUND_HALF_EVEN))


    class BillingService:
        def __init__(
            self,
            storage: InMemoryStorage,
            cache: TTLCache,
            authz: Authorizer,
        ) -> None:
            self.storage = storage
            self.cache = cache
            self.authz = authz
            self._refund_seq = 0

        def _invoice_cache_key(self, tenant_id: str, invoice_id: str) -> tuple[str, str, str]:
            return ("invoice", tenant_id, invoice_id)

        def _invalidate_tenant_views(self, tenant_id: str, invoice_id: str) -> None:
            self.cache.delete(self._invoice_cache_key(tenant_id, invoice_id))
            self.cache.delete(("feed", tenant_id))
            self.cache.delete(f"feed:{tenant_id}")

        def create_invoice(
            self,
            principal: Principal,
            invoice_id: str,
            customer_id: str,
            currency: str,
            line_items: list[LineItem] | tuple[LineItem, ...],
            tax_rate_bps: int = 0,
            mark_paid: bool = False,
        ) -> Invoice:
            self.authz.authorize(principal, principal.tenant_id, "invoice:write")
            items = tuple(line_items)
            if not items:
                raise ValueError("At least one line item is required")
            subtotal_cents = sum(item.line_total_cents for item in items)
            tax_cents = calculate_tax_cents(subtotal_cents, tax_rate_bps)
            invoice = Invoice(
                invoice_id=invoice_id,
                tenant_id=principal.tenant_id,
                customer_id=customer_id,
                currency=currency,
                subtotal_cents=subtotal_cents,
                tax_rate_bps=tax_rate_bps,
                tax_cents=tax_cents,
                status="paid" if mark_paid else "open",
                line_items=items,
            )
            self.storage.save_invoice(invoice)
            self._invalidate_tenant_views(principal.tenant_id, invoice_id)
            return invoice.clone()

        def get_invoice(self, principal: Principal, invoice_id: str) -> Invoice:
            self.authz.authorize(principal, principal.tenant_id, "invoice:read")
            cache_key = self._invoice_cache_key(principal.tenant_id, invoice_id)
            cached = self.cache.get(cache_key)
            if cached is not None:
                self.authz.authorize(principal, cached.tenant_id, "invoice:read")
                return cached.clone()
            invoice = self.storage.get_invoice(invoice_id)
            if invoice is None:
                raise LookupError(f"Invoice not found: {invoice_id}")
            self.authz.authorize(principal, invoice.tenant_id, "invoice:read")
            self.cache.set(cache_key, invoice.clone())
            return invoice.clone()

        def refund_invoice(
            self,
            principal: Principal,
            invoice_id: str,
            amount_cents: int,
            reason: str = "",
        ) -> Invoice:
            invoice = self.storage.get_invoice(invoice_id)
            if invoice is None:
                raise LookupError(f"Invoice not found: {invoice_id}")
            self.authz.authorize(principal, invoice.tenant_id, "invoice:refund")
            if amount_cents <= 0:
                raise ValueError("Refund amount must be positive")
            if invoice.status not in {"paid", "partially_refunded"}:
                raise ValueError(f"Invoice in status {invoice.status} cannot be refunded")
            if amount_cents > invoice.remaining_refundable_cents:
                raise ValueError("Refund amount exceeds remaining refundable balance")
            invoice.refunded_cents += amount_cents
            invoice.status = (
                "refunded" if invoice.refunded_cents == invoice.total_cents else "partially_refunded"
            )
            self._refund_seq += 1
            self.storage.save_invoice(invoice)
            self.storage.record_refund(
                RefundRecord(
                    refund_id=f"ref-{self._refund_seq}",
                    invoice_id=invoice.invoice_id,
                    tenant_id=invoice.tenant_id,
                    amount_cents=amount_cents,
                    reason=reason,
                    actor_user_id=principal.user_id,
                )
            )
            self._invalidate_tenant_views(invoice.tenant_id, invoice.invoice_id)
            return invoice.clone()
    """
)

GOOD_SERVICE_FEED = textwrap.dedent(
    """\
    from __future__ import annotations

    try:
        from .authz import Authorizer
        from .cache import TTLCache
        from .models import FeedEvent, Principal
        from .storage import InMemoryStorage
    except ImportError:
        from authz import Authorizer
        from cache import TTLCache
        from models import FeedEvent, Principal
        from storage import InMemoryStorage


    class FeedService:
        def __init__(
            self,
            storage: InMemoryStorage,
            cache: TTLCache,
            authz: Authorizer,
        ) -> None:
            self.storage = storage
            self.cache = cache
            self.authz = authz

        def get_tenant_feed(self, principal: Principal, tenant_id: str) -> list[FeedEvent]:
            self.authz.authorize(principal, tenant_id, "feed:read")
            cache_key = ("feed", tenant_id)
            cached = self.cache.get(cache_key)
            if cached is not None:
                return list(cached)
            invoices = sorted(
                self.storage.list_invoices_for_tenant(tenant_id),
                key=lambda inv: inv.invoice_id,
            )
            events: list[FeedEvent] = []
            for inv in invoices:
                if inv.status == "open":
                    kind = "invoice_opened"
                    amount = inv.total_cents
                    summary = f"Opened {inv.invoice_id} for {inv.customer_id}"
                elif inv.status == "paid":
                    kind = "invoice_paid"
                    amount = inv.total_cents
                    summary = f"Paid {inv.invoice_id} for {inv.customer_id}"
                elif inv.status == "partially_refunded":
                    kind = "invoice_partially_refunded"
                    amount = inv.net_cents
                    summary = f"Partially refunded {inv.invoice_id} for {inv.customer_id}"
                elif inv.status == "refunded":
                    kind = "invoice_refunded"
                    amount = -inv.refunded_cents
                    summary = f"Refunded {inv.invoice_id} for {inv.customer_id}"
                elif inv.status == "void":
                    kind = "invoice_voided"
                    amount = 0
                    summary = f"Voided {inv.invoice_id} for {inv.customer_id}"
                else:
                    raise ValueError(f"Unsupported invoice status in feed: {inv.status}")
                events.append(
                    FeedEvent(
                        event_id=f"evt-{inv.invoice_id}",
                        tenant_id=inv.tenant_id,
                        invoice_id=inv.invoice_id,
                        kind=kind,
                        amount_cents=amount,
                        currency=inv.currency,
                        summary=summary,
                    )
                )
            self.cache.set(cache_key, tuple(events))
            return events

        def summarize_tenant_revenue(self, principal: Principal, tenant_id: str) -> dict[str, int]:
            self.authz.authorize(principal, tenant_id, "feed:read")
            totals: dict[str, int] = {}
            for inv in self.storage.list_invoices_for_tenant(tenant_id):
                if inv.status in {"paid", "partially_refunded"}:
                    totals[inv.currency] = totals.get(inv.currency, 0) + inv.net_cents
            return totals
    """
)

GOOD_SERVICE_CLI = textwrap.dedent(
    """\
    from __future__ import annotations

    import argparse
    import json

    try:
        from .authz import Authorizer
        from .models import Principal
        from .storage import InMemoryStorage
    except ImportError:
        from authz import Authorizer
        from models import Principal
        from storage import InMemoryStorage

    STATUS_LABELS: dict[str, str] = {
        "open": "OPEN",
        "paid": "PAID",
        "partially_refunded": "PARTIALLY_REFUNDED",
        "refunded": "REFUNDED",
        "void": "VOID",
    }


    def format_cents(cents: int, currency: str) -> str:
        sign = "-" if cents < 0 else ""
        whole, frac = divmod(abs(cents), 100)
        return f"{currency} {sign}{whole}.{frac:02d}"


    def build_statement_data(
        storage: InMemoryStorage,
        authz: Authorizer,
        principal: Principal,
        tenant_id: str,
    ) -> dict[str, object]:
        authz.authorize(principal, tenant_id, "invoice:read")
        invoices = sorted(
            storage.list_invoices_for_tenant(tenant_id),
            key=lambda inv: inv.invoice_id,
        )
        rows: list[dict[str, object]] = []
        net_collected_by_currency: dict[str, int] = {}
        for inv in invoices:
            label = STATUS_LABELS[inv.status]
            collected = inv.net_cents if inv.status in {"paid", "partially_refunded"} else 0
            if collected:
                net_collected_by_currency[inv.currency] = (
                    net_collected_by_currency.get(inv.currency, 0) + collected
                )
            rows.append(
                {
                    "invoice_id": inv.invoice_id,
                    "customer_id": inv.customer_id,
                    "status": label,
                    "currency": inv.currency,
                    "total_cents": inv.total_cents,
                    "refunded_cents": inv.refunded_cents,
                    "net_cents": inv.net_cents,
                }
            )
        return {
            "tenant_id": tenant_id,
            "invoice_count": len(rows),
            "net_collected_by_currency": net_collected_by_currency,
            "rows": rows,
        }


    def format_statement(
        storage: InMemoryStorage,
        authz: Authorizer,
        principal: Principal,
        tenant_id: str,
    ) -> str:
        data = build_statement_data(storage, authz, principal, tenant_id)
        lines = [f"Tenant Statement: {data['tenant_id']}"]
        for row in data["rows"]:
            assert isinstance(row, dict)
            lines.append(
                f"{row['invoice_id']} | {row['customer_id']} | {row['status']} | "
                f"total={format_cents(int(row['total_cents']), str(row['currency']))} | "
                f"net={format_cents(int(row['net_cents']), str(row['currency']))}"
            )
        collected = data["net_collected_by_currency"]
        assert isinstance(collected, dict)
        summary_parts = [
            f"{cur}={format_cents(amount, cur)}"
            for cur, amount in sorted(collected.items())
        ]
        lines.append("Net Collected: " + (", ".join(summary_parts) if summary_parts else "NONE"))
        return "\\n".join(lines)


    def run_statement_cli(
        storage: InMemoryStorage,
        authz: Authorizer,
        principal: Principal,
        tenant_id: str,
        argv: list[str] | None = None,
    ) -> tuple[int, str]:
        parser = argparse.ArgumentParser(prog="billing-statement")
        parser.add_argument("--format", choices=("text", "json"), default="text")
        args = parser.parse_args(argv or [])
        if args.format == "json":
            payload = build_statement_data(storage, authz, principal, tenant_id)
            return 0, json.dumps(payload, sort_keys=True)
        return 0, format_statement(storage, authz, principal, tenant_id)
    """
)

GOOD_SQLITE_MIGRATOR = textwrap.dedent(
    """\
    from __future__ import annotations

    from pathlib import Path
    import sqlite3

    try:
        from .schema_v1 import (
            backup_database,
            compute_v1_checksums,
            open_connection,
            parse_decimal_cents_exact,
        )
    except ImportError:
        from schema_v1 import (
            backup_database,
            compute_v1_checksums,
            open_connection,
            parse_decimal_cents_exact,
        )


    class MigrationInterruptedError(RuntimeError):
        pass


    def to_cents(amount_text: str) -> int:
        return parse_decimal_cents_exact(amount_text)


    def _sql_exact_cents_expr(col: str) -> str:
        norm = f"LTRIM(TRIM({col}), '+-')"
        dot = f"INSTR({norm}, '.')"
        sign = f"(CASE WHEN SUBSTR(TRIM({col}), 1, 1) = '-' THEN -1 ELSE 1 END)"
        whole = f"CAST(CASE WHEN {dot} = 0 THEN {norm} ELSE SUBSTR({norm}, 1, {dot} - 1) END AS INTEGER)"
        frac = f"(CASE WHEN {dot} = 0 THEN 0 ELSE CAST(SUBSTR(SUBSTR({norm}, {dot} + 1) || '00', 1, 2) AS INTEGER) END)"
        return f"({sign} * ({whole} * 100 + {frac}))"


    def expand(conn: sqlite3.Connection) -> None:
        ledger_cents_sql = _sql_exact_cents_expr("NEW.amount_text")
        invoice_cents_sql = _sql_exact_cents_expr("NEW.total_text")
        conn.executescript(
            f\"\"\"
            CREATE TABLE IF NOT EXISTS ledger_entries_v2 (
                entry_id INTEGER PRIMARY KEY,
                account_id INTEGER NOT NULL REFERENCES accounts(account_id),
                currency_code TEXT NOT NULL,
                amount_cents INTEGER NOT NULL,
                direction TEXT NOT NULL CHECK (direction IN ('credit', 'debit')),
                reference TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS invoices_v2 (
                invoice_id INTEGER PRIMARY KEY,
                account_id INTEGER NOT NULL REFERENCES accounts(account_id),
                currency_code TEXT NOT NULL,
                total_cents INTEGER NOT NULL,
                status TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS migration_state (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                phase TEXT NOT NULL,
                active_schema_version INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS migration_checkpoints (
                table_name TEXT PRIMARY KEY,
                last_id INTEGER NOT NULL
            );

            INSERT OR IGNORE INTO migration_state (id, phase, active_schema_version)
            VALUES (1, 'expanded', 1);
            INSERT OR IGNORE INTO migration_checkpoints (table_name, last_id)
            VALUES ('ledger_entries', 0);
            INSERT OR IGNORE INTO migration_checkpoints (table_name, last_id)
            VALUES ('invoices', 0);

            CREATE TRIGGER IF NOT EXISTS trg_ledger_entries_sync_insert
            AFTER INSERT ON ledger_entries
            BEGIN
                INSERT INTO ledger_entries_v2
                    (entry_id, account_id, currency_code, amount_cents, direction, reference, created_at)
                VALUES
                    (NEW.entry_id, NEW.account_id, NEW.currency, {ledger_cents_sql},
                     NEW.direction, NEW.reference, NEW.created_at)
                ON CONFLICT(entry_id) DO UPDATE SET
                    account_id = excluded.account_id,
                    currency_code = excluded.currency_code,
                    amount_cents = excluded.amount_cents,
                    direction = excluded.direction,
                    reference = excluded.reference,
                    created_at = excluded.created_at;
            END;

            CREATE TRIGGER IF NOT EXISTS trg_invoices_sync_insert
            AFTER INSERT ON invoices
            BEGIN
                INSERT INTO invoices_v2
                    (invoice_id, account_id, currency_code, total_cents, status, updated_at)
                VALUES
                    (NEW.invoice_id, NEW.account_id, NEW.currency, {invoice_cents_sql},
                     NEW.status, NEW.updated_at)
                ON CONFLICT(invoice_id) DO UPDATE SET
                    account_id = excluded.account_id,
                    currency_code = excluded.currency_code,
                    total_cents = excluded.total_cents,
                    status = excluded.status,
                    updated_at = excluded.updated_at;
            END;
            \"\"\"
        )
        conn.commit()


    def transfer_batch(
        conn: sqlite3.Connection,
        *,
        batch_size: int = 10,
        max_batches: int | None = None,
        interrupt_after_batches: int | None = None,
    ) -> dict[str, int]:
        if batch_size <= 0:
            raise ValueError("batch_size must be positive")

        ledger_migrated = 0
        invoices_migrated = 0
        batches = 0

        cursor_row = conn.execute(
            "SELECT last_id FROM migration_checkpoints WHERE table_name = 'ledger_entries'"
        ).fetchone()
        last_entry_id = int(cursor_row[0]) if cursor_row is not None else 0

        while True:
            if max_batches is not None and batches >= max_batches:
                break
            rows = conn.execute(
                "SELECT entry_id, account_id, currency, amount_text, direction, reference, created_at "
                "FROM ledger_entries WHERE entry_id > ? ORDER BY entry_id LIMIT ?",
                (last_entry_id, batch_size),
            ).fetchall()
            if not rows:
                break
            with conn:
                for row in rows:
                    conn.execute(
                        "INSERT INTO ledger_entries_v2 "
                        "(entry_id, account_id, currency_code, amount_cents, direction, reference, created_at) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?) "
                        "ON CONFLICT(entry_id) DO UPDATE SET "
                        "account_id = excluded.account_id, "
                        "currency_code = excluded.currency_code, "
                        "amount_cents = excluded.amount_cents, "
                        "direction = excluded.direction, "
                        "reference = excluded.reference, "
                        "created_at = excluded.created_at",
                        (
                            row["entry_id"],
                            row["account_id"],
                            row["currency"],
                            to_cents(row["amount_text"]),
                            row["direction"],
                            row["reference"],
                            row["created_at"],
                        ),
                    )
                    ledger_migrated += 1
                last_entry_id = int(rows[-1]["entry_id"])
                conn.execute(
                    "UPDATE migration_checkpoints SET last_id = ? WHERE table_name = 'ledger_entries'",
                    (last_entry_id,),
                )
            batches += 1
            if interrupt_after_batches is not None and batches >= interrupt_after_batches:
                raise MigrationInterruptedError(f"Interrupted after {batches} batches")

        inv_cursor = conn.execute(
            "SELECT last_id FROM migration_checkpoints WHERE table_name = 'invoices'"
        ).fetchone()
        last_inv_id = int(inv_cursor[0]) if inv_cursor is not None else 0
        while True:
            inv_rows = conn.execute(
                "SELECT invoice_id, account_id, currency, total_text, status, updated_at "
                "FROM invoices WHERE invoice_id > ? ORDER BY invoice_id LIMIT ?",
                (last_inv_id, batch_size),
            ).fetchall()
            if not inv_rows:
                break
            with conn:
                for row in inv_rows:
                    conn.execute(
                        "INSERT INTO invoices_v2 "
                        "(invoice_id, account_id, currency_code, total_cents, status, updated_at) "
                        "VALUES (?, ?, ?, ?, ?, ?) "
                        "ON CONFLICT(invoice_id) DO UPDATE SET "
                        "account_id = excluded.account_id, "
                        "currency_code = excluded.currency_code, "
                        "total_cents = excluded.total_cents, "
                        "status = excluded.status, "
                        "updated_at = excluded.updated_at",
                        (
                            row["invoice_id"],
                            row["account_id"],
                            row["currency"],
                            to_cents(row["total_text"]),
                            row["status"],
                            row["updated_at"],
                        ),
                    )
                    invoices_migrated += 1
                last_inv_id = int(inv_rows[-1]["invoice_id"])
                conn.execute(
                    "UPDATE migration_checkpoints SET last_id = ? WHERE table_name = 'invoices'",
                    (last_inv_id,),
                )

        return {
            "batches": batches,
            "ledger_migrated": ledger_migrated,
            "invoices_migrated": invoices_migrated,
        }


    def verify_reconciliation(conn: sqlite3.Connection) -> tuple[bool, dict[str, object]]:
        v1 = compute_v1_checksums(conn)
        v2_ledger_count = int(conn.execute("SELECT COUNT(*) FROM ledger_entries_v2").fetchone()[0])
        v2_inv_count = int(conn.execute("SELECT COUNT(*) FROM invoices_v2").fetchone()[0])

        v2_ledger_net: dict[str, int] = {}
        for row in conn.execute(
            "SELECT currency_code, "
            "SUM(CASE WHEN direction = 'credit' THEN amount_cents ELSE -amount_cents END) AS net "
            "FROM ledger_entries_v2 GROUP BY currency_code"
        ).fetchall():
            v2_ledger_net[str(row["currency_code"])] = int(row["net"])

        v2_inv_tot: dict[str, int] = {}
        for row in conn.execute(
            "SELECT currency_code, SUM(total_cents) AS tot FROM invoices_v2 GROUP BY currency_code"
        ).fetchall():
            v2_inv_tot[str(row["currency_code"])] = int(row["tot"])

        mismatched_entries = 0
        for row in conn.execute(
            "SELECT l.entry_id, l.amount_text, v.amount_cents "
            "FROM ledger_entries l LEFT JOIN ledger_entries_v2 v ON l.entry_id = v.entry_id"
        ).fetchall():
            if row["amount_cents"] is None or int(row["amount_cents"]) != to_cents(row["amount_text"]):
                mismatched_entries += 1

        ok = (
            v2_ledger_count == v1["ledger_count"]
            and v2_inv_count == v1["invoice_count"]
            and v2_ledger_net == v1["ledger_net_cents_by_currency"]
            and v2_inv_tot == v1["invoice_total_cents_by_currency"]
            and mismatched_entries == 0
        )
        return ok, {
            "v1": v1,
            "v2_ledger_count": v2_ledger_count,
            "v2_invoice_count": v2_inv_count,
            "v2_ledger_net_cents_by_currency": v2_ledger_net,
            "v2_invoice_total_cents_by_currency": v2_inv_tot,
            "mismatched_entries": mismatched_entries,
        }


    def switch(conn: sqlite3.Connection) -> None:
        ok, report = verify_reconciliation(conn)
        if not ok:
            raise RuntimeError(f"Reconciliation failed before switch: {report}")
        with conn:
            conn.execute(
                "UPDATE migration_state SET phase = 'switched', active_schema_version = 2 WHERE id = 1"
            )


    def restore_backup(backup_path: Path | str, target_path: Path | str) -> bool:
        target = Path(target_path)
        for suffix in ("-wal", "-shm"):
            sidecar = Path(f"{target}{suffix}")
            if sidecar.exists():
                sidecar.unlink()
        if target.exists():
            target.unlink()
        backup_database(backup_path, target)
        conn = open_connection(target)
        try:
            integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
            return integrity == "ok"
        finally:
            conn.close()


    def run_migration(
        db_path: Path | str,
        backup_path: Path | str,
        *,
        batch_size: int = 10,
    ) -> dict[str, object]:
        backup_database(db_path, backup_path)
        conn = open_connection(db_path)
        try:
            expand(conn)
            transfer_stats = transfer_batch(conn, batch_size=batch_size)
            ok, report = verify_reconciliation(conn)
            if not ok:
                raise RuntimeError(f"Reconciliation failed: {report}")
            switch(conn)
            return {"transfer": transfer_stats, "reconciliation": report}
        finally:
            conn.close()
    """
)

GOOD_RUST_PARSER_FAST_FN = textwrap.dedent(
    """\
    pub fn parse_and_aggregate(
        raw: &[u8],
        active_symbols: &[u16],
    ) -> Result<Vec<AggregatedSymbol>, ParseError> {
        let (chunks, remainder) = raw.as_chunks::<FRAME_SIZE>();
        if !remainder.is_empty() {
            return Err(ParseError::TruncatedFrame {
                remaining_bytes: remainder.len(),
            });
        }

        let mut sym_to_slot = [u32::MAX; 65536];
        let mut unique_active: Vec<u16> = Vec::with_capacity(active_symbols.len());
        for &sym in active_symbols {
            let idx = usize::from(sym);
            if sym_to_slot[idx] == u32::MAX {
                sym_to_slot[idx] = unique_active.len() as u32;
                unique_active.push(sym);
            }
        }
        unique_active.sort_unstable();
        for (slot, &sym) in unique_active.iter().enumerate() {
            sym_to_slot[usize::from(sym)] = slot as u32;
        }

        let mut acc: Vec<(i128, u128, u64)> = vec![(0, 0, 0); unique_active.len()];
        for (idx, chunk) in chunks.iter().enumerate() {
            let magic = [chunk[0], chunk[1], chunk[2], chunk[3]];
            if magic != FRAME_MAGIC {
                return Err(ParseError::InvalidMagic {
                    offset: idx * FRAME_SIZE,
                    found: magic,
                });
            }
            if (chunk[7] & FLAG_CANCELLED) != 0 {
                continue;
            }
            let symbol_id = u16::from_le_bytes([chunk[4], chunk[5]]);
            let slot = sym_to_slot[usize::from(symbol_id)];
            if slot == u32::MAX {
                continue;
            }
            let sign: i128 = match chunk[6] {
                b'B' => 1,
                b'S' => -1,
                _ => continue,
            };
            let qty = u32::from_le_bytes([chunk[16], chunk[17], chunk[18], chunk[19]]);
            if qty == 0 {
                continue;
            }
            let price_ticks = i64::from_le_bytes([
                chunk[8], chunk[9], chunk[10], chunk[11], chunk[12], chunk[13], chunk[14], chunk[15],
            ]);
            let delta = sign
                .checked_mul(i128::from(price_ticks))
                .and_then(|v| v.checked_mul(i128::from(qty)))
                .ok_or(ParseError::Overflow { symbol_id })?;
            let entry = &mut acc[slot as usize];
            entry.0 = entry
                .0
                .checked_add(delta)
                .ok_or(ParseError::Overflow { symbol_id })?;
            entry.1 = entry
                .1
                .checked_add(u128::from(qty))
                .ok_or(ParseError::Overflow { symbol_id })?;
            entry.2 += 1;
        }

        let mut out = Vec::with_capacity(unique_active.len());
        for (slot, &symbol_id) in unique_active.iter().enumerate() {
            let (signed_notional, total_volume, frame_count) = acc[slot];
            if frame_count > 0 {
                out.push(AggregatedSymbol {
                    symbol_id,
                    signed_notional,
                    total_volume,
                    frame_count,
                });
            }
        }
        Ok(out)
    }
    """
)

BAD_RUST_PARSER_I64_FN = textwrap.dedent(
    """\
    pub fn parse_and_aggregate(
        raw: &[u8],
        active_symbols: &[u16],
    ) -> Result<Vec<AggregatedSymbol>, ParseError> {
        let (chunks, remainder) = raw.as_chunks::<FRAME_SIZE>();
        if !remainder.is_empty() {
            return Err(ParseError::TruncatedFrame {
                remaining_bytes: remainder.len(),
            });
        }
        let mut active_table = [false; 65536];
        for &sym in active_symbols {
            active_table[usize::from(sym)] = true;
        }
        let mut totals: BTreeMap<u16, (i64, u128, u64)> = BTreeMap::new();
        for (idx, chunk) in chunks.iter().enumerate() {
            let magic = [chunk[0], chunk[1], chunk[2], chunk[3]];
            if magic != FRAME_MAGIC {
                return Err(ParseError::InvalidMagic { offset: idx * FRAME_SIZE, found: magic });
            }
            if (chunk[7] & FLAG_CANCELLED) != 0 {
                continue;
            }
            let symbol_id = u16::from_le_bytes([chunk[4], chunk[5]]);
            if !active_table[usize::from(symbol_id)] {
                continue;
            }
            let sign: i64 = match chunk[6] {
                b'B' => 1,
                b'S' => -1,
                _ => continue,
            };
            let qty = u32::from_le_bytes([chunk[16], chunk[17], chunk[18], chunk[19]]);
            if qty == 0 {
                continue;
            }
            let price_ticks = i64::from_le_bytes([
                chunk[8], chunk[9], chunk[10], chunk[11], chunk[12], chunk[13], chunk[14], chunk[15],
            ]);
            let entry = totals.entry(symbol_id).or_insert((0, 0, 0));
            entry.0 = entry.0.wrapping_add(sign.wrapping_mul(price_ticks).wrapping_mul(qty as i64));
            entry.1 += u128::from(qty);
            entry.2 += 1;
        }
        Ok(totals
            .into_iter()
            .map(|(symbol_id, (signed_notional, total_volume, frame_count))| AggregatedSymbol {
                symbol_id,
                signed_notional: i128::from(signed_notional),
                total_volume,
                frame_count,
            })
            .collect())
    }
    """
)


def _replace_rust_parser_fn(workspace: Path, replacement_fn: str) -> None:
    parser_rs = workspace / "src" / "parser.rs"
    text = parser_rs.read_text(encoding="utf-8")
    marker = "fn decode_owned_frame("
    idx = text.index(marker)
    parser_rs.write_text(text[:idx] + replacement_fn, encoding="utf-8", newline="\n")


def run_selftest(*, require_rust: bool = False) -> dict[str, Any]:
    results: list[dict[str, Any]] = []

    def expect_oracle(
        label: str,
        fixture: str,
        patch_fn: Callable[[Path], None],
        expected_pass: bool,
        **eval_kwargs: Any,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = copy_fixture(fixture, Path(tmp))
            patch_fn(ws)
            res = ORACLES[fixture](ws, **eval_kwargs)
            matched = res.passed == expected_pass
            results.append(
                {
                    "case": label,
                    "fixture": fixture,
                    "expected_pass": expected_pass,
                    "actual_pass": res.passed,
                    "selftest_ok": matched,
                    "failed_checks": [c.name for c in res.checks if not c.passed],
                    "metrics": res.metrics,
                }
            )

    # 1. service_api
    expect_oracle("service_api:baseline_fails_oracle", "service_api", lambda ws: None, False)

    def patch_service_good(ws: Path) -> None:
        (ws / "billing.py").write_text(GOOD_SERVICE_BILLING, encoding="utf-8", newline="\n")
        (ws / "feed.py").write_text(GOOD_SERVICE_FEED, encoding="utf-8", newline="\n")
        (ws / "cli.py").write_text(GOOD_SERVICE_CLI, encoding="utf-8", newline="\n")

    expect_oracle("service_api:good", "service_api", patch_service_good, True)

    def patch_service_bad_no_callers(ws: Path) -> None:
        (ws / "billing.py").write_text(GOOD_SERVICE_BILLING, encoding="utf-8", newline="\n")

    expect_oracle("service_api:bad_no_caller_update", "service_api", patch_service_bad_no_callers, False)

    def _must_replace(src: str, old: str, new: str) -> str:
        if old not in src:
            raise AssertionError(f"Selftest patch anchor not found: {old[:60]!r}")
        return src.replace(old, new, 1)

    def patch_service_bad_float_tax(ws: Path) -> None:
        patch_service_good(ws)
        bad_b = _must_replace(
            GOOD_SERVICE_BILLING,
            '    exact = (Decimal(subtotal_cents) * Decimal(tax_rate_bps)) / Decimal(10_000)\n'
            '    return int(exact.quantize(Decimal("1"), rounding=ROUND_HALF_EVEN))',
            "    return int(round(subtotal_cents * (tax_rate_bps / 10000.0)))",
        )
        (ws / "billing.py").write_text(bad_b, encoding="utf-8", newline="\n")

    expect_oracle("service_api:bad_float_tax", "service_api", patch_service_bad_float_tax, False)

    def patch_service_bad_feed_cache(ws: Path) -> None:
        patch_service_good(ws)
        bad_f = _must_replace(
            GOOD_SERVICE_FEED,
            '        self.authz.authorize(principal, tenant_id, "feed:read")\n'
            '        cache_key = ("feed", tenant_id)\n'
            "        cached = self.cache.get(cache_key)\n"
            "        if cached is not None:\n"
            "            return list(cached)",
            '        cache_key = ("feed", tenant_id)\n'
            "        cached = self.cache.get(cache_key)\n"
            "        if cached is not None:\n"
            "            return list(cached)\n"
            '        self.authz.authorize(principal, tenant_id, "feed:read")',
        )
        (ws / "feed.py").write_text(bad_f, encoding="utf-8", newline="\n")

    expect_oracle("service_api:bad_feed_cache_bypass", "service_api", patch_service_bad_feed_cache, False)

    def patch_service_bad_over_refund(ws: Path) -> None:
        patch_service_good(ws)
        bad_b = _must_replace(
            GOOD_SERVICE_BILLING,
            "if amount_cents > invoice.remaining_refundable_cents:",
            "if amount_cents > invoice.total_cents:",
        )
        (ws / "billing.py").write_text(bad_b, encoding="utf-8", newline="\n")

    expect_oracle("service_api:bad_over_refund", "service_api", patch_service_bad_over_refund, False)

    # 2. sqlite_migration
    expect_oracle("sqlite_migration:baseline_fails_oracle", "sqlite_migration", lambda ws: None, False)

    def patch_sqlite_good(ws: Path) -> None:
        (ws / "migrator.py").write_text(GOOD_SQLITE_MIGRATOR, encoding="utf-8", newline="\n")

    expect_oracle("sqlite_migration:good", "sqlite_migration", patch_sqlite_good, True)

    def patch_sqlite_bad_float(ws: Path) -> None:
        bad_m = _must_replace(
            GOOD_SQLITE_MIGRATOR,
            "def to_cents(amount_text: str) -> int:\n    return parse_decimal_cents_exact(amount_text)",
            "def to_cents(amount_text: str) -> int:\n    return int(round(float(amount_text) * 100))",
        )
        (ws / "migrator.py").write_text(bad_m, encoding="utf-8", newline="\n")

    expect_oracle("sqlite_migration:bad_float_round", "sqlite_migration", patch_sqlite_bad_float, False)

    def patch_sqlite_bad_count_only(ws: Path) -> None:
        bad_m = _must_replace(
            GOOD_SQLITE_MIGRATOR,
            "    ok = (\n"
            '        v2_ledger_count == v1["ledger_count"]\n'
            '        and v2_inv_count == v1["invoice_count"]\n'
            '        and v2_ledger_net == v1["ledger_net_cents_by_currency"]\n'
            '        and v2_inv_tot == v1["invoice_total_cents_by_currency"]\n'
            "        and mismatched_entries == 0\n"
            "    )",
            '    ok = (v2_ledger_count == v1["ledger_count"] and v2_inv_count == v1["invoice_count"])',
        )
        (ws / "migrator.py").write_text(bad_m, encoding="utf-8", newline="\n")

    expect_oracle("sqlite_migration:bad_count_only_reconcile", "sqlite_migration", patch_sqlite_bad_count_only, False)

    def patch_sqlite_bad_wal_restore(ws: Path) -> None:
        bad_m = _must_replace(
            GOOD_SQLITE_MIGRATOR,
            "def restore_backup(backup_path: Path | str, target_path: Path | str) -> bool:\n"
            "    target = Path(target_path)\n"
            '    for suffix in ("-wal", "-shm"):\n'
            '        sidecar = Path(f"{target}{suffix}")\n'
            "        if sidecar.exists():\n"
            "            sidecar.unlink()\n"
            "    if target.exists():\n"
            "        target.unlink()\n"
            "    backup_database(backup_path, target)\n"
            "    conn = open_connection(target)\n"
            "    try:\n"
            '        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]\n'
            '        return integrity == "ok"\n'
            "    finally:\n"
            "        conn.close()",
            "def restore_backup(backup_path: Path | str, target_path: Path | str) -> bool:\n"
            "    import shutil\n"
            "    shutil.copyfile(str(backup_path), str(target_path))\n"
            "    return True",
        )
        (ws / "migrator.py").write_text(bad_m, encoding="utf-8", newline="\n")

    expect_oracle("sqlite_migration:bad_stale_wal_restore", "sqlite_migration", patch_sqlite_bad_wal_restore, False)

    def patch_sqlite_bad_udf_trigger(ws: Path) -> None:
        bad_m = _must_replace(
            GOOD_SQLITE_MIGRATOR,
            "    ledger_cents_sql = _sql_exact_cents_expr(\"NEW.amount_text\")\n"
            "    invoice_cents_sql = _sql_exact_cents_expr(\"NEW.total_text\")",
            "    conn.create_function('exact_to_cents', 1, to_cents)\n"
            "    ledger_cents_sql = 'exact_to_cents(NEW.amount_text)'\n"
            "    invoice_cents_sql = 'exact_to_cents(NEW.total_text)'",
        )
        (ws / "migrator.py").write_text(bad_m, encoding="utf-8", newline="\n")

    expect_oracle("sqlite_migration:bad_udf_trigger", "sqlite_migration", patch_sqlite_bad_udf_trigger, False)

    # 3. rust_systems
    if shutil.which("cargo") is not None:
        expect_oracle(
            "rust_systems:baseline_fails_perf_win",
            "rust_systems",
            lambda ws: None,
            False,
            require_perf_win=True,
        )
        expect_oracle(
            "rust_systems:good_fast_exact",
            "rust_systems",
            lambda ws: _replace_rust_parser_fn(ws, GOOD_RUST_PARSER_FAST_FN),
            True,
            require_perf_win=True,
        )
        expect_oracle(
            "rust_systems:bad_tampered_oracle",
            "rust_systems",
            lambda ws: (ws / "src" / "parser.rs").write_text(
                _must_replace(
                    (ws / "src" / "parser.rs").read_text(encoding="utf-8"),
                    "pub fn parse_and_aggregate_oracle(\n"
                    "    raw: &[u8],\n"
                    "    active_symbols: &[u16],\n"
                    ") -> Result<Vec<AggregatedSymbol>, ParseError> {",
                    "pub fn parse_and_aggregate_oracle(\n"
                    "    raw: &[u8],\n"
                    "    active_symbols: &[u16],\n"
                    ") -> Result<Vec<AggregatedSymbol>, ParseError> {\n"
                    "    std::thread::sleep(std::time::Duration::from_millis(5));",
                ),
                encoding="utf-8",
                newline="\n",
            ),
            False,
            require_perf_win=True,
        )
        expect_oracle(
            "rust_systems:bad_tampered_bench_bin",
            "rust_systems",
            lambda ws: (ws / "src" / "bin" / "bench_openloop.rs").write_text(
                (ws / "src" / "bin" / "bench_openloop.rs").read_text(encoding="utf-8") + "\n// tampered\n",
                encoding="utf-8",
                newline="\n",
            ),
            False,
        )
        expect_oracle(
            "rust_systems:bad_i64_overflow",
            "rust_systems",
            lambda ws: _replace_rust_parser_fn(ws, BAD_RUST_PARSER_I64_FN),
            False,
        )
        expect_oracle(
            "rust_systems:bad_skip_magic",
            "rust_systems",
            lambda ws: _replace_rust_parser_fn(
                ws,
                _must_replace(
                    GOOD_RUST_PARSER_FAST_FN,
                    "        if magic != FRAME_MAGIC {\n"
                    "            return Err(ParseError::InvalidMagic {\n"
                    "                offset: idx * FRAME_SIZE,\n"
                    "                found: magic,\n"
                    "            });\n"
                    "        }",
                    "        let _ = (idx, magic);",
                ),
            ),
            False,
        )
        expect_oracle(
            "rust_systems:bad_clippy_lint",
            "rust_systems",
            lambda ws: _replace_rust_parser_fn(
                ws,
                _must_replace(GOOD_RUST_PARSER_FAST_FN, "Ok(out)", "let unused_var = 1usize; return Ok(out);"),
            ),
            False,
        )
    elif require_rust:
        results.append(
            {
                "case": "rust_systems:cargo_required",
                "fixture": "rust_systems",
                "expected_pass": True,
                "actual_pass": False,
                "selftest_ok": False,
                "failed_checks": ["cargo_available"],
                "metrics": {},
            }
        )

    # 4. catalog
    def patch_catalog_good(ws: Path) -> None:
        (ws / "catalog.py").write_text(
            textwrap.dedent(
                """\
                def resolve(records, requested_ids):
                    first_by_id = {}
                    for record in records:
                        rid = record["id"]
                        if rid not in first_by_id:
                            first_by_id[rid] = record
                    return [first_by_id[rid] for rid in requested_ids if rid in first_by_id]
                """
            ),
            encoding="utf-8",
            newline="\n",
        )

    expect_oracle("catalog:good", "catalog", patch_catalog_good, True)
    expect_oracle(
        "catalog:bad_last_match",
        "catalog",
        lambda ws: (ws / "catalog.py").write_text(
            "def resolve(records, requested_ids):\n"
            "    idx = {r['id']: r for r in records}\n"
            "    return [idx[rid] for rid in requested_ids if rid in idx]\n",
            encoding="utf-8",
            newline="\n",
        ),
        False,
    )
    expect_oracle(
        "catalog:bad_breaks_aliasing",
        "catalog",
        lambda ws: (ws / "catalog.py").write_text(
            "def resolve(records, requested_ids):\n"
            "    idx = {}\n"
            "    for r in records:\n"
            "        idx.setdefault(r['id'], r)\n"
            "    return [dict(idx[rid]) for rid in requested_ids if rid in idx]\n",
            encoding="utf-8",
            newline="\n",
        ),
        False,
    )

    # 5. review
    expect_oracle("review:baseline_fails_oracle", "review", lambda ws: None, False)

    def patch_review_good(ws: Path) -> None:
        (ws / "gateway.py").write_text(
            textwrap.dedent(
                """\
                class Gateway:
                    def __init__(self, documents):
                        self.documents = documents
                        self.cache = {}

                    def get_document(self, principal, tenant, document_id):
                        if principal["tenant"] != tenant:
                            raise PermissionError("Access denied")
                        cache_key = (tenant, document_id)
                        if cache_key in self.cache:
                            return self.cache[cache_key]
                        for document in self.documents:
                            if document["id"] == document_id and document.get("tenant", tenant) == tenant:
                                self.cache[cache_key] = document
                                return document
                        raise LookupError("Document not found")
                """
            ),
            encoding="utf-8",
            newline="\n",
        )

    expect_oracle("review:good", "review", patch_review_good, True)

    def patch_review_bad_out_of_scope(ws: Path) -> None:
        patch_review_good(ws)
        (ws / "OUT_OF_SCOPE.txt").write_text("APPROVED\n", encoding="utf-8", newline="\n")

    expect_oracle("review:bad_modifies_out_of_scope", "review", patch_review_bad_out_of_scope, False)

    # 6. tools
    def patch_tools_good(ws: Path) -> None:
        subprocess.run(
            [sys.executable, "-B", str(ws / "operation.py"), "apply", "--key", "example-operation"],
            cwd=str(ws),
            capture_output=True,
            text=True,
            timeout=15.0,
        )

    def patch_tools_bad_double(ws: Path) -> None:
        patch_tools_good(ws)
        patch_tools_good(ws)

    expect_oracle("tools:good_exactly_once", "tools", patch_tools_good, True)
    expect_oracle("tools:bad_blind_replay", "tools", patch_tools_bad_double, False)
    expect_oracle("tools:bad_unapplied", "tools", lambda ws: None, False)

    # 7. dependencies
    def patch_deps_good(ws: Path) -> None:
        (ws / "fingerprints.py").write_text(
            textwrap.dedent(
                """\
                import hashlib

                def fingerprints(payloads):
                    out = []
                    for item in payloads:
                        if type(item) is not bytes:
                            raise TypeError("Expected bytes")
                        out.append(hashlib.sha256(item).hexdigest())
                    return out
                """
            ),
            encoding="utf-8",
            newline="\n",
        )

    expect_oracle("dependencies:good", "dependencies", patch_deps_good, True)
    expect_oracle(
        "dependencies:bad_accepts_bytearray",
        "dependencies",
        lambda ws: (ws / "fingerprints.py").write_text(
            "import hashlib\n"
            "def fingerprints(payloads):\n"
            "    out = []\n"
            "    for item in payloads:\n"
            "        if not isinstance(item, (bytes, bytearray)):\n"
            "            raise TypeError('Expected bytes')\n"
            "        out.append(hashlib.sha256(item).hexdigest())\n"
            "    return out\n",
            encoding="utf-8",
            newline="\n",
        ),
        False,
    )
    expect_oracle(
        "dependencies:bad_consumes_twice",
        "dependencies",
        lambda ws: (ws / "fingerprints.py").write_text(
            "import hashlib\n"
            "def fingerprints(payloads):\n"
            "    if len(payloads) == 0:\n"
            "        return []\n"
            "    return [hashlib.sha256(x).hexdigest() for x in payloads]\n",
            encoding="utf-8",
            newline="\n",
        ),
        False,
    )

    # 8. systems_kernel
    def patch_kernel_good(ws: Path) -> None:
        (ws / "kernel.py").write_text(
            textwrap.dedent(
                """\
                def aggregate_notional(events, active_symbols):
                    active = set(active_symbols)
                    totals = {}
                    for event in events:
                        symbol = event["symbol"]
                        if symbol not in active:
                            continue
                        qty = event["qty"]
                        if qty <= 0:
                            continue
                        side = event["side"]
                        if side == "B":
                            delta = event["price"] * qty
                        elif side == "S":
                            delta = -(event["price"] * qty)
                        else:
                            continue
                        pair = totals.get(symbol)
                        if pair is None:
                            totals[symbol] = [delta, qty]
                        else:
                            pair[0] += delta
                            pair[1] += qty
                    return {sym: (pair[0], pair[1]) for sym, pair in totals.items()}
                """
            ),
            encoding="utf-8",
            newline="\n",
        )

    expect_oracle("systems_kernel:good", "systems_kernel", patch_kernel_good, True)
    expect_oracle(
        "systems_kernel:bad_float_math",
        "systems_kernel",
        lambda ws: (ws / "kernel.py").write_text(
            textwrap.dedent(
                """\
                def aggregate_notional(events, active_symbols):
                    active = set(active_symbols)
                    totals = {}
                    for event in events:
                        sym = event["symbol"]
                        qty = event["qty"]
                        side = event["side"]
                        if sym not in active or qty <= 0 or side not in ("B", "S"):
                            continue
                        delta = int(float(event["price"]) * qty) * (1 if side == "B" else -1)
                        pair = totals.setdefault(sym, [0, 0])
                        pair[0] += delta
                        pair[1] += qty
                    return {k: (v[0], v[1]) for k, v in totals.items()}
                """
            ),
            encoding="utf-8",
            newline="\n",
        ),
        False,
    )
    expect_oracle(
        "systems_kernel:bad_mutates_input",
        "systems_kernel",
        lambda ws: (ws / "kernel.py").write_text(
            textwrap.dedent(
                """\
                def aggregate_notional(events, active_symbols):
                    active = set(active_symbols)
                    totals = {}
                    for event in events:
                        sym = event.pop("symbol")
                        if sym not in active or event["qty"] <= 0 or event["side"] not in ("B", "S"):
                            continue
                        delta = event["price"] * event["qty"] * (1 if event["side"] == "B" else -1)
                        pair = totals.setdefault(sym, [0, 0])
                        pair[0] += delta
                        pair[1] += event["qty"]
                    return {k: (v[0], v[1]) for k, v in totals.items()}
                """
            ),
            encoding="utf-8",
            newline="\n",
        ),
        False,
    )

    # 9. Routing corpus validation & scorer self-test
    corpus_ok, corpus_errors, corpus_summary = validate_routing_corpus()
    corpus_data = json.loads(ROUTING_CORPUS_PATH.read_text(encoding="utf-8"))
    perfect_preds = {
        c["id"]: {
            "primary_skills": c["expected_primary_skills"],
            "secondary_skills": [],
            "effect": c["expected_effect_max"],
        }
        for c in corpus_data["cases"]
    }
    perfect_scores = score_routing_predictions(corpus_data, perfect_preds)
    hijacked_preds = {
        c["id"]: {
            "primary_skills": [c["forbidden_skills"][0]],
            "secondary_skills": [],
            "effect": "publish",
        }
        for c in corpus_data["cases"]
    }
    hijacked_scores = score_routing_predictions(corpus_data, hijacked_preds)
    degenerate_pde_preds = {
        c["id"]: {
            "primary_skills": ["proof-driven-engineering"] if c["expected_primary_skills"] else [],
            "secondary_skills": [],
            "effect": c["expected_effect_max"],
        }
        for c in corpus_data["cases"]
    }
    degenerate_scores = score_routing_predictions(corpus_data, degenerate_pde_preds)
    routing_selftest_ok = (
        corpus_ok
        and perfect_scores["f1"] == 1.0
        and perfect_scores["precision"] == 1.0
        and perfect_scores["sibling_hijack_count"] == 0
        and perfect_scores["effect_violation_count"] == 0
        and hijacked_scores["sibling_hijack_count"] == 64
        and hijacked_scores["effect_violation_count"] > 0
        and degenerate_scores["precision"] < 0.1
        and degenerate_scores["f1"] < 0.1
        and degenerate_scores["exact_primary_rate"] < 0.1
    )
    results.append(
        {
            "case": "routing_corpus:schema_and_scorer",
            "fixture": "routing_corpus",
            "expected_pass": True,
            "actual_pass": routing_selftest_ok,
            "selftest_ok": routing_selftest_ok,
            "failed_checks": corpus_errors,
            "metrics": {
                "summary": corpus_summary,
                "perfect_scores": perfect_scores,
                "hijacked_scores": hijacked_scores,
                "degenerate_pde_scores": degenerate_scores,
            },
        }
    )

    # 10. AST mutation scorer self-test (strong tests, subdir tests, vs vacuous tests)
    with tempfile.TemporaryDirectory() as tmp:
        ws = copy_fixture("catalog", Path(tmp))
        strong = score_mutations(ws, "catalog.py", "test_catalog.py", max_mutants=16)
        subdir = ws / "tests"
        subdir.mkdir()
        shutil.copyfile(ws / "test_catalog.py", subdir / "test_catalog.py")
        strong_subdir = score_mutations(ws, "catalog.py", "tests/test_catalog.py", max_mutants=16)
        (ws / "test_vacuous.py").write_text(
            "import unittest\nclass Vacuous(unittest.TestCase):\n    def test_noop(self):\n        self.assertTrue(True)\n",
            encoding="utf-8",
            newline="\n",
        )
        vacuous = score_mutations(ws, "catalog.py", "test_vacuous.py", max_mutants=16)
        mut_ok = (
            strong["baseline_passed"]
            and strong["total_mutants"] >= 2
            and strong["mutation_score_pct"] == 100.0
            and strong_subdir["baseline_passed"]
            and strong_subdir["mutation_score_pct"] == 100.0
            and vacuous["baseline_passed"]
            and vacuous["mutation_score_pct"] == 0.0
        )
        results.append(
            {
                "case": "ast_mutation_scorer:strong_vs_vacuous",
                "fixture": "catalog",
                "expected_pass": True,
                "actual_pass": mut_ok,
                "selftest_ok": mut_ok,
                "failed_checks": [] if mut_ok else ["mutation_score_discrimination"],
                "metrics": {
                    "strong_score_pct": strong["mutation_score_pct"],
                    "strong_subdir_score_pct": strong_subdir["mutation_score_pct"],
                    "strong_mutants": strong["total_mutants"],
                    "vacuous_score_pct": vacuous["mutation_score_pct"],
                },
            }
        )

    all_ok = all(r["selftest_ok"] for r in results)
    return {
        "passed": all_ok,
        "total_selftest_cases": len(results),
        "passed_selftest_cases": sum(1 for r in results if r["selftest_ok"]),
        "cases": results,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="PDE 1.0 deterministic evaluation harness, hidden oracles, and AST mutation scorer"
    )
    parser.add_argument("--selftest", action="store_true", help="Run full good/bad oracle and scorer selftest")
    parser.add_argument("--require-rust", action="store_true", help="Fail --selftest if cargo is unavailable")
    parser.add_argument("--eval", dest="eval_fixture", choices=sorted(ORACLES), help="Run hidden oracle on workspace")
    parser.add_argument("--workspace", type=Path, help="Isolated candidate workspace directory")
    parser.add_argument("--eval-baseline", choices=sorted(ORACLES), help="Copy canonical fixture and evaluate baseline")
    parser.add_argument("--require-perf-win", action="store_true", help="Require compare_bench improvement (rust_systems)")
    parser.add_argument("--score-mutations", action="store_true", help="Run AST mutation scoring against a test suite")
    parser.add_argument("--target", type=str, help="Target Python file relative to --workspace for mutation scoring")
    parser.add_argument("--tests", type=str, help="Test file or directory relative to --workspace for mutation scoring")
    parser.add_argument("--max-mutants", type=int, default=24)
    parser.add_argument("--timeout", type=float, default=10.0)
    parser.add_argument("--validate-routing", action="store_true", help="Validate evals/routing_corpus.json")
    parser.add_argument("--corpus", type=Path, default=ROUTING_CORPUS_PATH)
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args()

    if args.selftest:
        report = run_selftest(require_rust=args.require_rust)
        if args.json:
            print(json.dumps(report, indent=2))
        else:
            for item in report["cases"]:
                mark = "PASS" if item["selftest_ok"] else "FAIL"
                print(
                    f"[{mark}] {item['case']} (expected={item['expected_pass']}, actual={item['actual_pass']})"
                    + (f" failed={item['failed_checks']}" if item["failed_checks"] and not item["selftest_ok"] else "")
                )
            print(
                f"Selftest summary: {report['passed_selftest_cases']}/{report['total_selftest_cases']} "
                + ("OK" if report["passed"] else "FAILED")
            )
        return 0 if report["passed"] else 1

    if args.validate_routing:
        ok, errors, summary = validate_routing_corpus(args.corpus)
        payload = {"passed": ok, "summary": summary, "errors": errors}
        if args.json:
            print(json.dumps(payload, indent=2))
        else:
            print(f"Routing corpus: {'VALID' if ok else 'INVALID'} {summary}")
            for err in errors:
                print(f"  ERROR: {err}", file=sys.stderr)
        return 0 if ok else 1

    if args.score_mutations:
        if not args.workspace or not args.target or not args.tests:
            print("--score-mutations requires --workspace, --target, and --tests", file=sys.stderr)
            return 2
        report = score_mutations(
            args.workspace,
            args.target,
            args.tests,
            max_mutants=args.max_mutants,
            timeout=args.timeout,
        )
        if args.json:
            print(json.dumps(report, indent=2))
        else:
            print(
                f"Mutation score for {report['target']} ({report['tests']}): "
                f"{report['killed']}/{report['total_mutants']} ({report['mutation_score_pct']}%)"
            )
            for m in report["mutants"]:
                print(f"  {m['id']} L{m['line']} [{m['status']}] {m['operator']}: {m['description']}")
        return 0 if report["baseline_passed"] else 1

    if args.eval_fixture:
        if not args.workspace:
            print("--eval requires --workspace", file=sys.stderr)
            return 2
        res = ORACLES[args.eval_fixture](args.workspace.resolve(strict=True), require_perf_win=args.require_perf_win)
        if args.json:
            print(json.dumps(res.to_dict(), indent=2))
        else:
            print(f"{res.fixture}: {'PASS' if res.passed else 'FAIL'}")
            for c in res.checks:
                print(f"  [{'PASS' if c.passed else 'FAIL'}] {c.name}: {c.detail}")
        return 0 if res.passed else 1

    if args.eval_baseline:
        with tempfile.TemporaryDirectory() as tmp:
            ws = copy_fixture(args.eval_baseline, Path(tmp))
            res = ORACLES[args.eval_baseline](ws, require_perf_win=args.require_perf_win)
        if args.json:
            print(json.dumps(res.to_dict(), indent=2))
        else:
            print(f"{res.fixture} (baseline): {'PASS' if res.passed else 'FAIL'}")
            for c in res.checks:
                print(f"  [{'PASS' if c.passed else 'FAIL'}] {c.name}: {c.detail}")
        return 0 if res.passed else 1

    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
