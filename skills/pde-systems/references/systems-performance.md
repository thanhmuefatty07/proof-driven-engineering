# Extreme Systems Performance Engineering

## 1. Top-Down Hardware & Roofline Triage
Signals: TMAM, hardware counters, perf stat, frontend bound, bad speculation, memory bound, core bound, roofline
Path signals: *.rs, *.c, *.cpp, *.h, *.zig, Cargo.toml

| TMAM Slot | Probes | Root Causes | First-Line Fixes | Traps |
| --- | --- | --- | --- | --- |
| **Frontend** | `perf stat --topdown`, L1i/iTLB misses | Bloated hot loops, inline cold paths, virtual calls | `#[cold]`/`noinline`, PGO/BOLT, static dispatch | Blanket `inline(always)` |
| **Bad Spec** | `branch-misses`, `machine_clears.*` | Unpredictable 20–80% branches, ordering clears | `cmov`/masks/LUTs, partition by predicate | Predicating >95% branches |
| **Memory** | L1d/LLC/dTLB misses, `perf c2c` HITM | AoS waste, pointer chasing, false sharing, 4K alias | SoA/AoSoA, arenas, 128B pad, huge pages, prefetch/NT | Core tuning while BW-bound |
| **Core** | Low IPC + low misses, `llvm-mca`, asm | Loop-carried chains, `div`, hidden libcalls | ILP accumulators, SIMD/SWAR, fast div, cut libcalls | Assuming auto-vec w/o asm |

Distinguish latency-bound, bandwidth-bound, and compute-bound; recheck after material changes.

## 2. Data-Oriented Layout, Cache Hierarchy & NUMA Physics
Signals: cache layout, SoA, AoSoA, false sharing, 128B align, huge pages, prefetch, NUMA, pointer chasing
Path signals: *.rs, *.c, *.cpp, src/*

- **SoA/AoSoA & hot/cold split:** Move cold metadata (`String`/errors) to side tables; test columnar layouts on selective scans.
- **No pointer chasing:** Prefer flat arrays, 32-bit arena handles, SwissTable/open addressing, or CSR/CSC over linked lists/trees/boxed traits.
- **128B false-sharing pad:** Align contended independent writers (`head`/`tail`) to **128B** (`#[repr(align(128))]`/`alignas(128)`) for ARM64 128B lines + x86 spatial prefetchers. Padding never establishes synchronization.
- **Aliasing, TLB, prefetch, NUMA:** Avoid power-of-2 set-thrash strides; benchmark 2MB/1GB huge pages (check THP compaction p99); software prefetch irregular gathers only; NT stores + `sfence` for write-only > L3; allocate NUMA pages first-touch on owning workers.

## 3. Zero Hot-Path Allocation, Refcount-Churn Ban & Bounded Memory
Signals: zero allocation, Arc clone, shared_ptr, arena, bump allocator, slab, SBO, zero-copy, SWAR
Path signals: *.rs, *.c, *.cpp, *.py

Cut per-item heap allocs, formatting, growth, and atomic refcount churn (`Arc::clone`/`shared_ptr`) via preallocation/borrowing. Match allocator to lifetime: Arena/Bump (`O(1)` reset), Slab/Freelist (scrubbed, bounded), SBO/SSO, or benchmarked thread-local `jemalloc`/`mimalloc`. Use zero-copy slices (`&[u8]`, `std::span`, `memoryview`), in-place parsing, vectored I/O, interning, and SWAR; batch FFI only when compute beats marshaling.

## 4. Concurrency, Formal Memory Models & TigerBeetle Bounded Invariants
Signals: weak memory, ARM64, RISC-V, Release Acquire, SeqLock, SPSC ring, ABA, EBR, TigerBeetle, backpressure
Path signals: *ring*, *queue*, *lock*, *atomic*, *.rs, *.cpp

1. **Simple sync first:** Benchmark mutex rings, sharded locks, snapshots, and lock-free designs equally.
2. **Single-writer SPSC:** Connect core-partitioned single writers via 128B-padded SPSC rings with local `cached_head`/`cached_tail` shadows, bounded `BATCH_LIMIT`, and off-hot-path `shutdown` checks.
3. **Formal happens-before (Boehm & Adve):** Prove **Release -> Acquire** for payload publish AND slot reuse (`write -> Release tail -> Acquire tail -> read -> Release head -> Acquire head -> overwrite`). `Relaxed` is valid only with no non-atomic payload dependency. Prevent SeqLock torn-read data-race UB. Enforce exclusivity in types (`&mut self`, `!Sync`, `!Clone`, `UnsafeCell<MaybeUninit<T>>`, panic-safe `Drop`). Never equate x86 TSO passes with ARM64/RISC-V soundness; pair proofs with `Loom`/`GenMC`/`Miri`/`TSan`.
4. **Bounded invariants & reclamation:** Guard ABA/UAF (tagged ptrs, EBR, hazard ptrs, QSBR); cap every loop/queue/retry (`MAX_SEQLOCK_RETRIES -> Err(Contended)`); use `spin_loop()`/`_mm_pause()`; enforce Little's Law (`L = lambda * W`) backpressure.

## 5. Vectorization, SIMD/SWAR, Branching & Instruction-Level Parallelism
Signals: SIMD, AVX2, AVX-512, NEON, SVE, auto-vectorize, ILP, accumulators, target-cpu, CPUID
Path signals: *simd*, *vec*, *kernel*, *.rs, *.c, *.cpp

Batch 256–4096 contiguous items (MonetDB/X100). Check `-Rpass=loop-vectorize`/`-Rpass-missed=loop-vectorize` and remove aliasing/mixed-width/panic killers. Use 2–4 independent accumulators for ILP only when reassociation preserves contracts (floats are non-associative). Gate explicit SIMD via runtime feature detection (`is_x86_feature_detected!`/CPUID/HWCAP) + scalar fallback; **ban `-C target-cpu=native`/`-march=native`** on heterogeneous fleets; check AVX-512 downclock; keep tails inside allocated object bounds.

## 6. High-Performance I/O, Syscalls & Honest Durability
Signals: io_uring, epoll, kqueue, O_DIRECT, mmap, fsync, CRC32C, WAL, DPDK, EINTR
Path signals: *io*, *storage*, *wal*, *net*, *.rs, *.c

Batch syscalls via `io_uring` (registered buffers/fixed files; `SQPOLL` only with dedicated core budget), `epoll`/`kqueue`/`IOCP`, `recvmmsg`/`sendmmsg`, vectored I/O; handle short reads/`EINTR`. Use `O_DIRECT` + aligned buffers when page-cache stalls hurt p99; account for major faults, `munmap` TLB shootdowns, and `SIGBUS` with `mmap`. Speed durability via group commit, append WAL, and CRC32C—**never** drop `fsync`/checksums. Use kernel bypass (`DPDK`/`AF_XDP`/`RDMA`) only when authorized and kernel overhead dominates.

## 7. Compiler, Codegen & Zero-UB Mastery (Bakhvalov & Agner Fog)
Signals: assembly, objdump, cargo-asm, muloti4, bounds check, cold path, LTO, PGO, undefined behavior
Path signals: Cargo.toml, *.rs, *.c, *.cpp

Use static dispatch and `#[cold]`/`noinline` on slow paths. Audit disassembly/IR on hot loops for: hidden libcalls (`__muloti4` when widened bounds fit), unhoisted loads/`Arc::clone`, surviving bounds checks (hoist via `chunks_exact`/pre-checked slices), and register spills. Benchmark ThinLTO/LTO/PGO/BOLT reporting build/size/startup costs. Zero UB: explicit endian (`from_le_bytes`/`from_be_bytes`) or proven `read_unaligned`, Stacked/Tree Borrows (`UnsafeCell`), explicit overflow rules (no silent wrap).

## 8. Anti-Illusion Measurement, Coordinated Omission & USL Scaling
Signals: black_box, open-loop, t_sched, coordinated omission, USL, compare_bench, clock overhead
Path signals: benches/*, *bench*, Cargo.toml

Record commit, compiler/flags, CPU/ISA, thermal/scheduling, workload, seed. Assert bit-exact output before timing; defeat DCE via `black_box`. Measure clock-read cost. Use identical workloads, cold/warm separation, and open-loop `t_sched` arrivals (distinguish from closed-loop saturation). Interleave A/B pairs and gate via `python <pde-root>/skills/proof-driven-engineering/scripts/compare_bench.py <bench.json> --fail-on-regression` (or `--suite`). Sweep cores (`1,2,4,...`) for USL scaling: `C(N) = N / (1 + alpha*(N-1) + beta*N*(N-1))`.

## 9. Differential Oracles, Sanitizers & Deterministic Verification
Signals: scalar oracle, Miri, Loom, TSan, ASan, UBSan, fuzz, DST, deterministic simulation
Path signals: tests/*, fuzz/*, *.rs, *.c, *.cpp

Check SIMD/bit-twiddling/numeric code against an immutable scalar oracle across widths, alignments, tails (`0..2*width`), `MIN`/`MAX`, skew. Run available tools (`Miri`, `ASan`, `UBSan`, `MSan`, `Loom`/`GenMC`/`TSan`, oversubscribed ARM64 stress, `cargo-fuzz`/DST) and mark unavailable ones `NOT VERIFIED - <tool>`.

## 10. Challenge the Result
Signals: sanity check, omitted setup, unconsumed output, shifted cost, simplicity
Path signals: benches/*, src/*

Verify identical work, safety, ordering, and durability. Audit for omitted setup, DCE, non-portable instructions, hidden allocs, or shifted downstream cost. Keep simpler code on noise; disclose untested architectures.

## Primary References
Signals: references, Yasin TMAM, Drepper, Boehm Adve, Gunther USL, McKenney, Lemire, Axboe, TigerBeetle

- [Yasin: TMAM](https://doi.org/10.1109/ISPASS.2014.6844459) | [Drepper: Memory](https://www.akkadia.org/drepper/cpumemory.pdf) | [Boehm & Adve](https://doi.org/10.1145/1375581.1375591)
- [Mytkowicz et al.](https://doi.org/10.1145/1508244.1508275) | [Gil Tene: HdrHistogram](https://github.com/HdrHistogram/HdrHistogram) | [Gunther: USL](https://arxiv.org/abs/0808.1431)
- [McKenney: perfbook](https://www.kernel.org/pub/linux/kernel/people/paulmck/perfbook/perfbook.html) | [Langdale & Lemire: simdjson](https://doi.org/10.1007/s00778-019-00578-5) | [MonetDB/X100](http://cidrdb.org/cidr2005/papers/P19.pdf)
- [Axboe: io_uring](https://kernel.dk/io_uring.pdf) | [Bakhvalov](https://book.easyperf.net/perf_book) | [Agner Fog](https://www.agner.org/optimize/) | [TigerBeetle Style](https://github.com/tigerbeetle/tigerbeetle/blob/main/docs/TIGER_STYLE.md)
