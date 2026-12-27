# Measure checking during collection

Run the offline comparison from a source checkout with the project dependencies installed.

```sh
python packaging/benchmark_run_overlap.py --delay-ms 250 --check-ms 80 --repeats 3
```

The script prints one JSON document. Each repetition runs four jobs, alternating the order of the two modes. Every job starts with its own empty temporary SQLite database, one worker, one target, a single attempt and no reuse of prior verdicts. The script submits [`POST /v1/checks/run`](api.md), executes the durable queue, and reads the job's result stream and progress through the in-process v1 API. No HTTP server, external list, proxy, real credential or existing database is used. Synthetic source responses and HTTPX MockTransport supply all bytes. A test parser permits documentation addresses and the offline guard records any attempted external access.

| Scenario | Sequential | Overlap |
| --- | --- | --- |
| `all` | Read both lists, then check all distinct members. | Set `check_as_collected` to true and check committed members as they arrive. |
| `want_one` | Read both lists and stop checking at the first pass. | Ask for one pass while the slow list can still be in flight. |

The fast list contains A twice. The slow list contains A and two copies of B. Both requests start before the fast response arrives. The slow source responds on its own timer, independent of check progress. With both responses, five rows become two candidates. In the goal scenario, cancellation before the slow response costs two started list requests but only the fast list's 44 bytes. The sample reports `slow_source` as `cancelled` or `completed`. A sequential job with one untested candidate can finish `partial` with `goal_met` true. An overlapping job that cancels the second list can finish `succeeded` with one collected candidate.

## Reading the comparison

All three primary timings use the same monotonic clock starting just before the POST.

- `first_check` ends at the first mock check request.
- `first_pass` ends at the first visible successful event from `GET /v1/jobs/{id}/results?limit=1`. The reader polls at approximately 5 ms intervals after the first check response, up to 100 polls plus a final read. Batching, SQLite commits and reader scheduling can delay visibility.
- `completion` ends after the final progress read. The separate `worker_end` timestamp excludes the final read.

Each scenario contains raw samples, medians and `saved_ms` (sequential median minus overlap median). The `observed` counters come from the fixtures. The `reported` counters come from the API. Exit status 1 and `ok: false` indicate a failed correctness check or an external access attempt. Checks include job identity, deduplication, stored observations, budgets, candidate counts and goal completion. There is no required timing improvement.

The separate `api_first_pass` value converts the API's `time_to_first_pass_s` to milliseconds. At revision `a4609ba`, the sequential scan starts that clock after collection. Overlap includes the wait for its first batch. Use `first_pass` to compare client-visible latency. To make the difference in clock origins easier to see, delay the fast list too.

```sh
python packaging/benchmark_run_overlap.py --fast-ms 120 --delay-ms 350 --check-ms 40 --repeats 1
```

Use integer delays in milliseconds. The fast delay defaults to zero. The check delay must be positive, and the sum of the fast and check delays must be less than the slow delay. The slow delay is capped at 600 ms. Repetitions range from one to five.

Current builds also report `run_time_to_first_pass_s` and `run_time_to_n_s` for combined API jobs. They include active collection time once in both modes. Samples show these as `run_first_pass` and `run_goal` in milliseconds when available. The benchmark measures client-visible events separately, including the delay until a result can be read.

## Example local measurement

Medians from three repetitions with the first command, rounded to milliseconds.

| Scenario | Mode | First check | First visible pass | Completion |
| --- | --- | ---: | ---: | ---: |
| All | Sequential | 263 | 433 | 441 |
| All | Overlap | 11 | 102 | 359 |
| Want one | Sequential | 264 | 359 | 361 |
| Want one | Overlap | 13 | 104 | 111 |

The full runs charged 110 list bytes and 14 check bytes in both modes. All three overlapping goal runs cancelled the slow list. They charged 44 list bytes and 7 check bytes each. Sequential goal runs charged 110 and 7 bytes. All 12 jobs matched the observed costs. This small fixture measures scheduling and publication on one host. It cannot predict latency, throughput or reliability on a live network.

## Recovery during overlapping work

If a target asks for a delay while a user pauses the job, the worker records that stop together with the request cost. Resuming before the delay expires returns a partial job with the target status and the original retry time. Neither source downloads nor checks restart. A target stop without a retry time also leaves the run partial. Review the service status before explicitly retrying eligible pending items.

The worker uses a saved remaining balance to recover a missing request, byte or collection item counter when the corresponding cap is known. A sudden process stop can still lose costs that never reached SQLite. After a rolled-back source batch, only previously committed list identities count as complete. The [offline resilience tests](../../tests/proxies/checks/test_run_stream_resilience.py) also exercise 105 individual batches with duplicate rows, concurrent pause and recovery, and service outages spanning multiple batches.

The [crash tests](../../tests/web/api/test_api_crash_window.py) terminate a disposable worker before and after the second list commit and the second check commit. Recovery keeps the original observation IDs and adds only new work to the last saved costs. An interrupted request can repeat if its response and cost never committed. This test covers a process exit on a local SQLite database.

If a checkpoint exists but both a cost and its remaining balance are unusable, the corresponding finite allowance stays closed. An intact cost still counts when the balance is missing. A saved HTTP 429, 502, 503 or 504 can identify a service stop even if the reason is lost. A missing or malformed retry time leaves that stop in place without inventing a deadline. If no service stop information ever reached storage, the worker cannot reconstruct it.

A reader reconnecting after a paused service stop sees the saved rate and retry deadline. The event streams omit client-supplied idempotency keys. Replay detection still uses the original stored events.

## Whole-run deadline

For `run`, the shared `--deadline` budget starts before collecting the first
list in sequential and overlapping modes. It includes the wait for the first
candidate, time spent preparing batches and the remaining check pipeline.
A delayed source cannot spend a request after expiration. Started requests
and received bytes still count. A clean interruption saves the elapsed
budget. On resume, finished observations still contribute to the summary
when no time remains. Finishing a database transaction, exporting a report
and closing transports can take additional wall time after the limit.

## Restarting a large collection

A completed list and its request costs are committed with its measurements.
A resumed collector skips those lists. A request still in flight at the time
of interruption can be attempted again, and each attempt counts toward the
budget. Both CLI modes and the queued worker use this rule.

With more than 64 completed lists, standard UTF-8 SQLite databases can
append source fingerprints to the existing checkpoint. The value stays
one complete JSON text, including any reserved trailing spaces. Readers
should treat the list as a set. An older client can still read it.
A changed plan, stale position, modified row or custom schema causes a
full rewrite. This reduces journal writes. The cost of validating a
checkpoint still grows with the number of sources.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
