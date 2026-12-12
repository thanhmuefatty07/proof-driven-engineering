# Diagnose a failure

1. Capture expected and observed behavior, first failing build or event, environment, scope of
   impact and last known good state. Distinguish a product failure from installation, test harness,
   permissions, bad data and unsupported configuration. Preserve useful state before retrying.
2. Start at the consumer that sees the failure. Reproduce through the real entry point when safe,
   using the same runtime, arguments and relevant preconditions. For an intermittent fault record
   the sequence, clocks, concurrency and input distribution. Avoid repeated live side effects.
3. Walk backwards through state transitions until the earliest broken invariant. Find who owns
   the invalid value, the guard that should have prevented it, and sibling consumers. Contrast a
   successful run at the first divergence. Shrink the input while preserving that failure.
4. Give the leading explanation and one credible rival different predictions. Change one condition
   or inspect the value at the separating boundary. A failing import and a changed return value
   require different probes. For races, use lifecycle barriers or controlled interleavings where
   possible. A sleep that changes timing alone gives weak evidence.
5. If asked only for diagnosis, report the trigger, causal path, evidence, alternative still
   possible and next discriminating check. Keep the workspace intact. For an authorized fix,
   retain the failing oracle, change the owner, rerun through the original consumer, and check
   the nearest unaffected case. Preserve error semantics and recovery. Do not mask failures with
   retries, blanket exceptions, disabled validation or unrequested fallback data.
6. If the symptom cannot be reproduced, bound the claim. Record what was actually ruled out
   and what remains unknown. A successful rerun alone cannot establish the cause or a fix.
