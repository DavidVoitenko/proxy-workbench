# Sustained load on combined API jobs

Run from a checkout with the test dependencies installed. The RSS sampler uses `ps` for the current Python process on macOS and Linux.

```sh
python packaging/benchmark_run_load.py --seconds 180 --budget-mib 512 --growth-mib 32
```

For a quick functional check use `--seconds 1`. The duration accepts 1–600 seconds. The harness stops admitting new pairs at the deadline and lets the current pair finish. The JSON report goes to standard output. Exit code 0 means the checks passed, 1 indicates a failed run and 2 indicates invalid arguments.

## Workload

The harness calls the versioned API in process, using one fixture identity, one temporary database and one worker for the whole run. It has no destination, data directory, credentials or proxy inputs. The offline network guard covers worker threads. List responses and checks use in-memory fixtures. Nothing listens on a port. The worker performs the normal queue, collection, check, checkpoint and export work.

Each pair of `POST /v1/checks/run` requests sets `check_as_collected` to true and `reuse_fresh` to false. Each job gets a fresh synthetic collection, so the queue can grow from four to eight unique members every time. The lists contain duplicates. The second list waits for the first check to start before releasing its response. A worker regression to sequential operation therefore fails the test.

The two jobs have different check request limits. One should finish all eight checks. The other should stop after six with `E_LIMIT_BUDGET` and two pending items. This expected `partial` result is a terminal job. The next pair starts only after the active queue drains. The harness compares actual requests and bytes to the reported costs and remaining budgets for both stages.

While jobs run, the reader polls `GET /v1/jobs/{id}?progress=true`. Reads start at least 300 ms apart under the normal API limits. Queue size, completed count and event sequence must never decrease for a job. The final job and observation counts, observation references, SQLite foreign keys and quick integrity check must agree. On exit the harness joins its executor thread and removes the temporary workspace.

## Interpret the report

- `peak_queue_depth` and `final_queue_depth` refer to active jobs. `queues_seen_growing` counts jobs where polling observed the smaller queue before its final size. A short-lived intermediate state can fall between polls.
- `worker` measures a worker call. `submit_to_terminal_poll` includes queueing and the delay to the final read. `progress` and `submit` measure API handler latency. Times are in milliseconds. Use `jobs_per_s` and `checks_per_s` for observed throughput under this pacing.
- `samples` contains elapsed seconds, completed jobs and resident MiB at startup and after each pair. The process includes the API, worker and harness. Samples can miss short peaks. `--budget-mib` (1–1024) stops admission after a sample exceeds the ceiling.
- `growth_mib` compares the median RSS of the final fifth of samples with the second fifth, skipping warmup. Growth above `--growth-mib` (1–256) fails the report. Compare `worker_second_fifth` and `worker_final_fifth` and the corresponding `progress` summaries for latency changes. A short smoke test has too few samples to establish a trend.

These figures describe local processing of synthetic jobs. They cannot establish a long-term memory bound or predict network performance. For HTTP reader load across changing publications see [API soak](../development/api-soak.md). For a comparison of sequential and overlapping checks use [the overlap benchmark](../../packaging/benchmark_run_overlap.py).

## Concurrent API audit and measurement writes

A separate ten-minute run on macOS ARM64 used `b4ac073e`, including the
[writer change](../proxies/outage-retry.md#confirm-once-and-follow-the-result).
This run used the actual HTTP listener, key manager, audit log and
background worker on one temporary database. The test service and the
two private addresses used [synthetic replies](../../tests/proxies/jobs/test_api_outage_retry.py).
The offline guard recorded no external attempts. Other work was running
on the same computer.

One HTTP client submitted a check or recheck at intervals of at least
330 ms, waiting for the current job to stop before the next submission.
A second reader polled the latest job's progress at intervals of at least
300 ms. The caller set the request limit to two except on every fourth
job, where it allowed only one. Every third job included one HTTP 503
in the two configured service responses. The observation counts and
pass counts were compared to the requests actually made by each job.

| Local operation | Count | Median, ms | p95, ms | Maximum, ms |
| --- | ---: | ---: | ---: | ---: |
| Submit over HTTP | 1,788 | 22.44 | 34.74 | 155.65 |
| Read progress over HTTP | 1,958 | 19.17 | 27.50 | 154.82 |
| Submit to observed terminal state | 1,788 | 57.12 | 94.91 | 250.44 |

The worker completed 1,341 queues. Exactly 447 jobs returned partial
results at the one-request limit. No job paused unexpectedly. All 894
checks and 894 rechecks had an audit entry. All 3,129 measurements
matched the expected job and endpoint, and 2,682 passed. No endpoint
was contacted twice within a job. SQLite foreign key and quick checks
passed. Sampled resident memory peaked at 68.66 MiB. The medians for the
second and final fifths were 51.03 and 50.61 MiB.

The terminal-state measurement includes polling by the driver. This
workload measures local queue persistence and status reads using
synthetic responses. It provides no latency estimate for a provider.

## After the private queue updates

At `813dffb2`, `python -B packaging/benchmark_run_load.py --seconds 600`
ran alongside [the read API workload](../development/api-soak.md#concurrent-read-and-job-workload-after-320)
on macOS ARM64. The worker saved 5,376 synthetic observations from
768 submissions in 600.28 seconds. In every job, a check started before
the slow input replied and the reader observed the growing queue.

All 384 full runs succeeded. All 384 runs with intentionally insufficient
budgets stopped as partial. Queue depth peaked at two and returned to zero.
Of 1,930 progress reads, 1,162 occurred during execution. Median, p95 and
maximum progress times were 1.17, 2.07 and 88.49 ms. Submission times were
2.39, 4.72 and 51.82 ms respectively. Peak sampled RSS was 82.66 MiB.
Median RSS increased from 46.27 MiB in the second fifth to 47.08 MiB
in the final fifth. There were no recorded errors or attempted external
connections. The worker stopped and the temporary workspace was removed.

## Two inputs under load

While the [read API was switching publications](../development/api-soak.md#publication-changes-alongside-a-growing-queue),
revision `d9548623` completed 730 jobs in 601.57 seconds. The worker stored
5,110 synthetic observations. In every job, a check began before the slow
source replied and the reader saw the queue grow. The active queue reached
two jobs and drained to zero. All 365 full runs succeeded and all 365
limited runs stopped at the intended budget.

The harness made 730 submissions and 1,894 progress reads, including 1,160
during execution. Median, p95 and maximum progress read times were
1.84, 5.01 and 96.80 ms. Peak sampled RSS was 81.50 MiB. Median RSS moved
from 48.81 MiB in the second fifth to 48.67 MiB in the last fifth.
There were no recorded errors or external connection attempts. The worker
stopped and its temporary workspace was removed.

## Example result

One 180.37-second run completed 232 jobs and 1,624 synthetic checks. All 116 full runs succeeded. All 116 limited runs stopped at six requests as expected. The reader observed queue growth and the transport saw a check start before the second reply in all 232 jobs. The active queue peaked at two and drained to zero. The fixture recorded no errors or external connection attempts.

| Measurement | Result |
| --- | ---: |
| Accepted submissions / progress reads | 232 / 583 |
| Progress reads while running | 351 |
| Observed jobs / checks per second | 1.286 / 9.004 |
| Progress read p50 / p95 / max | 1.45 / 3.18 / 48.57 ms |
| Progress read p95, second / final fifth | 3.61 / 2.31 ms |
| Worker p95, second / final fifth | 420.44 / 409.51 ms |
| RSS samples / peak | 117 / 91.45 MiB |
| Median RSS, second / final fifth | 87.94 / 89.84 MiB |

Median RSS rose by 1.90 MiB. Neither p95 latency rose in the last window. These are observations from one run. The acceptance criteria use the configured memory limits and correctness checks.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
