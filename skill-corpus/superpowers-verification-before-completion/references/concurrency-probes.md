# Concurrent-process verification probes

Use this recipe when a completion claim depends on locks, exclusion, stale-holder recovery, or another multi-process schedule. It verifies bounded executions; it does not prove universal concurrency safety.

## Procedure

1. **Define result codes before spawning anything.** Reserve `0` for the intended pass and one exact code (usually `1`) for the intended negative-control falsifier. Give readiness, waiter-start, child-exit, timeout, missing/malformed log, timing, holder-exit, and cleanup failures distinct non-sentinel codes.
2. **Create a fresh retained directory per schedule.** Never reuse a lock path or timing log. Do not unlink evidence during or after the run.
3. **Start the holder and wait on an explicit readiness artifact.** The holder records ownership start only after acquisition. Abort if it exits before readiness or the readiness deadline expires.
4. **Start all waiters and require explicit started artifacts.** A process existing is not evidence that it reached the intended contention point. Abort if any waiter exits early or the barrier deadline expires.
5. **Record every ownership interval.** Include the original holder and every waiter. On normal release, record the holder end after release. On forced termination, validate the platform-specific expected exit and use a recorded termination/reap bound; if needed, hold waiters at a release gate until that bound exists.
6. **Apply one exclusion predicate to all intervals.** Use strict half-open overlap: `a_start < b_end and b_start < a_end`. The locked schedules pass only with no overlap and exact expected child exits.
7. **Run the no-lock control through the same gate.** It succeeds as a falsifier only when the case returns the exact overlap sentinel. Readiness failures, child failures, missing logs, and any other nonzero code must fail aggregation.
8. **Fault-inject the verifier.** At minimum, feed every infrastructure code through the aggregator and force a normal holder to exit nonzero. Confirm both are rejected while the genuine locked schedule passes and the no-lock schedule reaches the exact overlap result.
9. **Always clean up locally.** Keep a list populated only after each successful `Popen`. In `finally`, terminate and bounded-wait only those children; kill and bounded-wait any survivor. Treat an unreaped created child as probe failure. Never sweep unrelated processes.
10. **Retain and report evidence.** Preserve case directories, interval logs, exit statuses, aggregation controls, test output, and the exact command. State the platform, schedules, and timestamp-sampling limits; never generalize a handful of observed schedules into a universal concurrency claim.

## Decision table

| Observation | Classification |
|---|---|
| Locked cases `0`; no-lock case exact overlap sentinel; fault controls rejected | Bounded gate pass |
| No-lock case `0` | Negative control failed to falsify |
| No-lock case any infrastructure code | Probe failure, not a successful negative control |
| Normal holder nonzero | Holder failure |
| Forced holder exit differs from the explicit platform expectation | Holder failure |
| Any created child remains unreaped | Cleanup failure |
| Missing/malformed interval or readiness artifact | Evidence failure |

## Timing limits

Monotonic timestamps establish the sampled ordering at their resolution; they do not prove what happened between samples. Scheduler behavior, timer resolution, filesystem semantics, and OS lock semantics vary by platform. Report exactly the executions observed and preserve a reachable negative control rather than claiming exhaustive safety.