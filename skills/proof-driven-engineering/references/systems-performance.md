# Extreme Systems Performance Engineering

Use this reference when designing, implementing, optimizing, or reviewing
hot paths, low-latency or high-throughput services, native code (Rust/C/C++/Zig),
lock-free concurrency, memory/cache-sensitive kernels, SIMD/vectorized code,
storage/network I/O engines, or runtime-critical boundaries. Every technique
below is conditional on workload physics and measured proof: never guess a
bottleneck or trade soundness, security, or durability for speed.

## 1. Top-Down Hardware & Roofline Triage

Start with end-to-end evidence. Choose the diagnostic model that can
distinguish the likely causes. Use service metrics for queueing, hardware
counters for a suitable CPU target and Roofline for compute or bandwidth
bounds. Interpret these probes as hypotheses subject to target validation.

| TMAM Slot | Hardware Counters / Probes | Primary Root Causes | First-Line Countermeasures | Traps to Avoid |
| --- | --- | --- | --- | --- |
| **Frontend Bound** | `perf stat --topdown`, `L1-icache-load-misses`, `iTLB-load-misses`, DSB/LSD stalls | Bloated hot loops, cold error/logging code inline, excessive inlining, virtual calls | `#[cold]`/`noinline` cold-path splitting, PGO/BOLT layout, deduplicate hot code, monomorphize hot dispatch | Blindly slapping `inline(always)` everywhere (blows L1 I-cache) |
| **Bad Speculation** | `branch-misses`, `machine_clears.*`, `perf annotate` | Unpredictable data-dependent branches (20%–80% taken), memory-ordering clears | Branchless `cmov`/masks/lookup tables, partition/sort by predicate, separate hot predictable cases | Making predictable branches (>95%/<5%) branchless (lengthens critical dependency chain) |
| **Backend: Memory Bound** | `L1-dcache-load-misses`, `LLC-load-misses`, `dTLB-load-misses`, `perf c2c` (HITM), bandwidth counters | AoS cache-line waste, pointer chasing, false sharing, working set > L2/L3, TLB thrash, 4K aliasing | SoA/AoSoA, hot/cold splitting, flat arena indices, target-specific separation of hot writers, huge pages, prefetch, NT stores | Assuming instruction changes will fix an observed bandwidth limit |
| **Backend: Core Bound** | Low IPC with low cache/branch misses, `llvm-mca`, disassembly | Long loop-carried dependency chains, port saturation, integer division (`div`), hidden libcalls | Multiple independent accumulators for ILP, SIMD/SWAR, power-of-2 mask / Barrett-Lemire fast div, eliminate hidden libcalls | Ignoring generated assembly/IR when assuming LLVM auto-vectorized or inlined |

Verify whether the hot kernel is **latency-bound** (pointer chasing, cross-core
bounces), **memory-bandwidth-bound** (streaming large working sets with low
arithmetic intensity), or **compute-bound** (high arithmetic intensity saturating
execution ports). Recheck the limiting resource after any material change.

## 2. Data-Oriented Layout, Cache Hierarchy & NUMA Physics

Use actual hardware and measured access patterns. Compare scan locality,
update cost, working set, ownership and ABI compatibility.

- **SoA / AoSoA for selective scans:** If a loop reads a small fraction of
  each record, compare separate columns or blocked columns with the current
  layout. Include conversion and mixed-field lookups in the workload.
- **Hot/Cold Struct Splitting & Alignment Packing:** Move cold metadata (`String`,
  audit fields, error details) to cold side-tables or arena handles. Order struct
  fields by alignment only where the language and ABI permit it. Inspect the
  resulting layout and verify any public size or offset requirements.
- **Eliminate Pointer Chasing:** Replace linked lists, red-black trees, boxed
  trait objects, and per-node heap allocations with contiguous flat arrays,
  arena-indexed 32-bit handles (halving pointer footprint vs 64-bit pointers),
  open-addressing / SwissTable / Robin Hood hash tables, B-trees / B+trees sized
  to cache lines, or CSR/CSC compressed sparse layouts.
- **False sharing:** Separate independently written hot fields when contention
  evidence warrants it. Compare the platform's alignment with alternatives,
  including 128 bytes on relevant targets. Check layout, footprint, topology,
  scaling and cache-to-cache traffic. Padding cannot resolve true sharing or
  establish sound synchronization.
- **Conflict Misses, 4K Aliasing & TLB Pressure:** Avoid power-of-2 matrix/ring
  strides that thrash identical cache sets or trigger 4K store-to-load aliasing
  stalls. When working sets exceed L1/L2 dTLB reach, measure 2MB/1GB explicit
  huge pages (`MAP_HUGETLB` / `Large Pages`) — and explicitly measure Transparent
  Huge Pages (THP) compaction/defrag tail-latency spikes before enabling THP on
  latency-critical services.
- **Hardware vs Software Prefetch & Non-Temporal Stores:** Sequential and
  fixed-stride scans engage hardware stream/stride prefetchers automatically.
  Add explicit software prefetch (`_mm_prefetch` / `__builtin_prefetch`) ONLY for
  irregular pointer/hash/index gathers with measured prefetch distance
  `ceil(memory_latency_cycles / iter_cycles)`. Use non-temporal streaming stores
  (`movnt*` / `_mm_stream_*`) ONLY for write-only output buffers exceeding L3
  cache to bypass Read-For-Ownership (RFO) cache pollution; follow with `sfence`
  when required by ordering rules.
- **NUMA and placement:** On supported systems compare local first-touch
  initialization and thread placement against the deployment default. Inspect
  actual placement, migration and loads. Account for memory limits, scheduler
  policy and other workloads. Do not change global scheduling policy to test a hunch.

## 3. Allocation, copying and memory bounds

- **Heap allocation and refcounts:** Profile allocator costs, buffer growth,
  formatting, GC and atomic reference counts. Where material, compare bounded
  preallocation and borrowing against allocation on demand. Validate ownership,
  peak footprint, exhaustion handling and tail effects under the real load.
- **Lifetime-Matched Custom Allocators:**
  - *Arena / Bump / Region:* O(1) pointer bump, O(1) bulk reset per request/batch/frame.
  - *Slab / Pool / Intrusive Freelist:* check allocation cost, internal fragmentation and exhaustion.
  - *Small Buffer Optimization (SBO / SSO):* Inline stack storage for common small payloads.
  - When general heap allocation cannot be eliminated, keep allocations thread-local
    and compare `jemalloc`/`mimalloc`/`tcmalloc` empirically on the real workload.
- **Zero-Copy Pipelines & Compact Representations:** Pass non-owning slices/views
  (`&[u8]`, `std::span`, `memoryview`, `ReadOnlySpan<T>`). Parse directly in-place
  over wire/storage buffers instead of decode -> DOM/AST -> re-encode copies.
  Use scatter-gather vectored I/O (`readv`/`writev`), `splice`/`sendfile`,
  bit-packing, prefix/delta/dictionary/RLE columnar encodings, string/symbol
  interning (dense integer IDs on the hot path, strings strictly on the cold
  control path), and SWAR (SIMD Within A Register) for delimiter/ASCII scans.
- **Managed and interpreted runtimes:** Inspect allocation and escape data,
  GC pauses and event-loop blocking. Consider batching across FFI when saved
  work exceeds transfer and marshaling costs. Respect runtime ownership rules.

## 4. Concurrency, memory models and scaling

1. **Compare designs under the same workload.** Start with a simple synchronized
   reference. Consider lock sharding, snapshots, single-writer partitions,
   bounded channels or lock-free structures based on contention, progress and
   ownership. No universal speed ranking applies. Verify cancellation and cleanup.
2. **Thread-Per-Core & Single-Writer Architecture:** Partition mutable state by
   shard/core so each partition has exactly one writer (zero lock/CAS contention,
   warm L1/L2 cache). Connect cores with bounded cache-padded SPSC rings using
   local shadow indices (`cached_head`/`cached_tail`) so cross-core atomic loads
   happen only when the local shadow indicates full or empty, and batch consumer
   head commits (bounded `BATCH_LIMIT` so bursty producers cannot starve siblings
   or violate tail latency). Keep cross-thread flags (e.g., `shutdown`) off the
   per-item hot path whenever possible (check on full/empty/batch boundaries).
3. **Formal Memory-Model Discipline (Boehm & Adve, PLDI 2008):**
   - Distinguish an atomic operation from synchronization of the payload.
     Establish the required happens-before edges for conflicting non-atomic
     accesses. Relaxed atomic counters can be sound without publishing data.
     For a ring, show which release each acquire observes for both publication
     and slot reuse. Check initialization, wraparound, teardown and reclamation.
     For a sequence lock prove payload accesses are legal even on failed reads.
     Retrying cannot repair a data race. Justify orderings using the language
     model and relevant libraries before tuning fences.
   - Encode single-producer / single-consumer / single-writer exclusivity in the
     type system (`&mut self`, `!Sync`, `!Clone`, `UnsafeCell<MaybeUninit<T>>`,
     panic-safe `Drop` commit guards) so safe callers cannot trigger UB.
   - Passing x86-64 tests cannot establish portability. Combine reasoning,
     model checking and relevant architecture tests. State coverage and limits.
4. **Reclamation, Progress & Bounded Backpressure:**
   - Guard lock-free linked/dynamic structures against ABA and use-after-free
     via version-tagged pointers, Epoch-Based Reclamation (EBR), Hazard Pointers,
     or QSBR.
   - Bound every retry loop (e.g., `MAX_SEQLOCK_RETRIES` returning `Err(Contended)`
     to prevent reader livelock under 100% hot-key write storms).
   - In short spin-waits, emit CPU pause hints (`spin_loop()` / `_mm_pause()` /
     `yield`) to avoid memory-order pipeline nukes and power burn; use bounded
     spin-then-park where cores are shared to prevent priority inversion.
   - Enforce **Little's Law (`L = lambda * W`)** bounded queues with explicit
     backpressure (`Result<(), T>` ownership return, shed with explicit drop
     counter, or bounded wait) — never unbounded queues or silent drops.

## 5. Vectorization, SIMD, Branching & Instruction-Level Parallelism

- **Columnar / Batch Vectorized Execution (MonetDB/X100):** Process contiguous
  batches sized to L1/L2 cache (typically 256–4096 elements) rather than
  item-at-a-time virtual dispatch or per-item atomic publication. Amortize
  control flow, bounds checks, and synchronization over the batch.
- **Auto-Vectorization First, Verified by Compiler Remarks:** Inspect compiler
  vectorization diagnostics (`-Rpass=loop-vectorize`, `-Rpass-missed=loop-vectorize`,
  `-fopt-info-vec-missed`) or disassembly. Eliminate silent vectorization killers:
  pointer aliasing (`restrict` / `&mut` / slicing with identical length proofs),
  loop-carried dependencies, mixed integer widths, hidden panic/bounds branches,
  and dynamic dispatch.
- **Instruction-Level Parallelism (ILP) & Strength Reduction:** Break loop-carried
  dependency chains using 2–4 independent accumulators matched to target ALU/FMA
  latency and throughput only if reassociation preserves the numeric contract.
  Replace unsigned remainder with a mask only for a positive power-of-two
  divisor and equivalent semantics. Inspect compiler output first.
- **Branch prediction:** Compare branches and predication on the measured
  input distribution. Taken frequency alone does not measure predictability.
- **Explicit SIMD & Portability Contract (SSE4.2 / AVX2 / AVX-512 / NEON / SVE):**
  - Gate target-specific SIMD behind runtime feature detection (`is_x86_feature_detected!`,
    CPUID/HWCAP dispatch table, `ifunc`) with a verified scalar fallback.
  - NEVER ship `-C target-cpu=native` / `-march=native` to heterogeneous fleets
    without explicit fleet ISA homogeneity (`SIGILL` crash hazard).
  - Benchmark whole-application throughput when enabling AVX-512/heavy AVX2 to
    detect CPU frequency downclocking penalties.
  - Handle vector tails cleanly (masked ops, scalar epilogue, or proven-in-bounds
    overlapping tail load). Stay in bounds even on the same memory page.

## 6. High-Performance I/O, Syscalls & Honest Durability

- **Amortize Syscalls & Context Switches:** Batch I/O submissions and completions
  via `io_uring` (ring batching, `IORING_REGISTER_BUFFERS`, fixed files, SQPOLL
  only when core budget justifies it), `epoll`/`kqueue`/`IOCP` batching,
  `recvmmsg`/`sendmmsg`, and vectored `readv`/`writev`. Handle partial reads/writes
  and `EINTR` explicitly.
- **Storage, Page Cache & `mmap` Trade-Offs:** Use `O_DIRECT` with sector-aligned
  buffers + explicit user-space page cache when OS page-cache double-buffering or
  dirty-writeback stalls break tail latency. Before choosing `mmap` on latency-critical
  paths, account for blocking major page faults (stalling the entire thread/executor),
  `munmap` cross-core TLB shootdowns, and `SIGBUS` I/O error handling.
- **Honest Durability:** Accelerate durable writes through group commit,
  sequential append-only WAL batching, and hardware-accelerated CRC32C checksums.
  NEVER manufacture a benchmark win by silently removing `fsync`/`fdatasync`,
  disabling checksums, or weakening durability/crash-recovery contracts.
- **Kernel Bypass (DPDK / AF_XDP / RDMA):** Adopt only when measured kernel
  network stack overhead dominates end-to-end latency/throughput and dedicated
  NIC/core ownership plus operational complexity are explicitly authorized.

## 7. Compiler, Codegen & Zero-UB Mastery

- **Zero Abstraction Tax on Hot Loops:** Use static dispatch (generics,
  monomorphization, CRTP, closed enum dispatch) instead of `&dyn Trait` / virtual
  calls per item. Annotate error/overflow/slow paths `#[cold]` /
  `__attribute__((cold, noinline))` to preserve L1 I-cache density and avoid
  register spills on the hot path.
- **Inspect Generated Assembly / IR on Confirmed Hot Paths:** Audit critical loops
  (`objdump`, `cargo-asm`, `-S`, `llvm-mca`, `perf annotate`) specifically for:
  - Hidden compiler-rt/runtime libcalls (e.g., `i128::checked_mul` emitting
    `call __muloti4` when domain bounds like `i64 * u64` mathematically fit in
    `i128` without overflow, soft-float/128-bit division, `memcpy` vs inline).
  - Unhoisted loads/stores caused by pointer aliasing, accidental atomic
    refcount churn (`Arc::clone` / `shared_ptr`), or repeated shared-atomic
    reads inside inner loops.
  - Surviving bounds-check panics inside tight loops (hoist length proofs via
    iterators, `chunks_exact`, or checked slice sub-ranges outside the loop).
  - Unexpected register spills or heap allocations/escapes.
- **Build & Link Pipeline Candidates:** Benchmark ThinLTO/Full LTO, PGO, BOLT,
  `codegen-units=1`, and approved fleet ISA targets against an identical baseline;
  record build-time, binary-size, and startup-time costs alongside runtime gain.
- **Zero-UB Strict Contract:**
  - Verify range, alignment, lifetime and byte order before loading. Use checked
    slices and explicit endian conversion, or a valid unaligned load with all
    remaining preconditions proven. Verify code generation on the actual target.
  - Respect strict aliasing / Stacked & Tree Borrows (`UnsafeCell` for interior
    mutability behind shared references), explicit integer overflow semantics
    (checked/widened/saturating/wrapping per contract — never silent wraparound
    on financial/size/offset math), and strict bounds checks on all external inputs.

## 8. Measurement limits

Follow Mytkowicz et al. (ASPLOS 2009), Gil Tene (Coordinated Omission), and
Neil Gunther's Universal Scalability Law (USL):

- **Control & Record Environment Bias:** Pin benchmark threads to distinct
  isolated physical cores only if that matches the workload and is permitted.
  Record revision, runtime, flags, hardware, scheduling and thermal conditions,
  workload mix and seeds. Check sensitivity to placement and order.
- **Zero Measurement Illusions:**
  - Assert **bit-exact / contract-equivalent output** between baseline and
    candidate before timing; route outputs through `std::hint::black_box` /
    `DoNotOptimize` / checksum sinks to defeat Dead-Code Elimination (DCE) and
    constant folding.
  - Measure and report the **clock read overhead itself**; never hammer `Instant::now()`
    or syscalls in a nanosecond spin loop without verifying vDSO / calibrated
    invariant-TSC cost.
  - Use **identical workload sizes** for baseline and candidate; separate cold-cache
    and warm-cache phases; discard warmup before recording samples.
- **Tail latency:** Match the arrival model. For independent arrivals use
  scheduled times and measure from intended arrival through completion.
  Closed-loop clients answer a different question. Report the model, offered
  and achieved rates, pauses, errors, timeouts, drops and sample support for
  each percentile. An average cannot establish p99.
- **Decision:** Predeclare the primary metric, meaningful change and guardrails.
  Randomize or counterbalance order and preserve genuine pairs. Report run count,
  variability and uncertainty. Avoid treating many requests in one run as
  independent runs. Use [compare_bench.py](../scripts/compare_bench.py) only for
  applicable recorded samples. A passing threshold cannot establish equivalent
  work, independent sampling, absence of drift or an end-to-end improvement.
- **Multi-Core Scalability Check (Amdahl & Gunther USL):** For concurrent systems,
  sweep core counts (`1, 2, 4, ...`) to verify throughput scaling and detect
  retrograde scaling caused by coherency (`beta`) or serialization (`alpha`).

## 9. Differential Oracles, Sanitizers & Deterministic Verification

- **Independent oracle:** Check SIMD and numeric paths against a simple scalar
  reference with defined rounding and overflow. Select cases around actual
  vector widths, alignment, tail lengths, numeric extrema and skew. For
  concurrent or zero-copy changes check histories, ownership, ordering,
  reclamation and progress separately. Value equality cannot establish safety.
- **Systems Verification Toolchain Gate:** Run the applicable tools available in
  the environment and explicitly mark unavailable tools `NOT VERIFIED - reason`:
  - Memory/UB safety: `Miri` (Stacked/Tree Borrows, provenance, leaks), `ASan`,
    `UBSan`, `MSan`.
  - Concurrency & weak memory models: `Loom` / `CDSChecker` / `GenMC`, `TSan`,
    and multi-threaded torn-read stress tests under core oversubscription (and on
    ARM64/weak-memory hardware when targeting cross-arch deployments).
  - Fault & state-machine resilience: fuzzing (`cargo-fuzz`/`libFuzzer`/Hypothesis)
    and Deterministic Simulation Testing (DST) with injected partial I/O, crashes,
    full-ring backpressure, and panics inside callbacks.

## 10. Challenge the result

Before recommending a change, check whether the same work completed with the
same safety, loss, ordering and durability guarantees. Look for omitted setup,
unconsumed results, compiler elimination, target-only instructions, hidden
allocations, remaining contention or shifted cost to another stage. Keep
the simpler design if the observed difference is inconclusive. Recheck the
end-to-end path and report untested architectures explicitly.

## Primary references

- [Yasin: Top-Down Microarchitecture Analysis Method (ISPASS 2014)](https://doi.org/10.1109/ISPASS.2014.6844459)
- [Drepper: What Every Programmer Should Know About Memory (2007)](https://www.akkadia.org/drepper/cpumemory.pdf)
- [Boehm & Adve: Foundations of the C++ Concurrency Memory Model (PLDI 2008)](https://doi.org/10.1145/1375581.1375591)
- [Mytkowicz et al.: Producing Wrong Data Without Doing Anything Obviously Wrong (ASPLOS 2009)](https://doi.org/10.1145/1508244.1508275)
- [Gil Tene: HdrHistogram & Coordinated Omission](https://github.com/HdrHistogram/HdrHistogram)
- [Gunther: Universal Scalability Law (arXiv:0808.1431)](https://arxiv.org/abs/0808.1431)
- [McKenney: Is Parallel Programming Hard, And, If So, What Can You Do About It?](https://www.kernel.org/pub/linux/kernel/people/paulmck/perfbook/perfbook.html)
- [Langdale & Lemire: Parsing Gigabytes of JSON per Second (VLDB Journal 2019)](https://doi.org/10.1007/s00778-019-00578-5)
- [Boncz, Zukowski & Nes: MonetDB/X100 Hyper-Pipelining Query Execution (CIDR 2005)](http://cidrdb.org/cidr2005/papers/P19.pdf)
- [Axboe: Efficient IO with io_uring (2019)](https://kernel.dk/io_uring.pdf)
- [Bakhvalov: Performance Analysis and Tuning on Modern CPUs](https://book.easyperf.net/perf_book)
- [Agner Fog: Software Optimization Resources](https://www.agner.org/optimize/)
- [TigerBeetle: TIGER_STYLE Engineering Discipline](https://github.com/tigerbeetle/tigerbeetle/blob/main/docs/TIGER_STYLE.md)
