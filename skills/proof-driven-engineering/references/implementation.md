# Implement or refactor

1. Trace one real request from input to output or side effect. Identify contract owners, callers,
   generated files, defaults, error behavior and the project's supported build path. For a change
   to existing behavior, characterize the observable baseline. Protect unrelated work in the diff.
2. First check whether existing behavior already satisfies the request. Reuse project components,
   then native capabilities or a verified installed dependency. Consider new code or a dependency
   where the alternatives fail a requirement. Do not introduce an extension point for imagined use.
   Prefer a complete vertical slice over many disconnected stubs.
3. Write an independently derived acceptance example. For a defect, show the intended failure
   before the fix when feasible. For a refactor, compare public values, errors, side effects,
   ordering, aliasing and resource ownership as applicable. Choose the smallest decisive set.
4. Change the source of truth. Regenerate derived artifacts via their owner. Update affected
   callers, configuration, migrations and public docs in the same logical change. Model partial
   failure, cancellation, duplicate requests and cleanup when the path can produce effects.
   Keep API and persistence compatibility or route the change through migration.
5. Exercise the installed or built consumer. A library test alone misses CLI flag parsing,
   serialization, packaging and environment selection. Inspect warnings and the actual output.
   Run the affected suite and required checks. Identify one plausible wrong implementation
   the checks reject and state what remains unexercised.
6. Review the diff against each requirement. Remove unrelated abstractions and churn. Preserve
   validation, safeguards and useful diagnostics. Never edit test expectations solely to make
   the new behavior pass. A local fix does not authorize publishing.
