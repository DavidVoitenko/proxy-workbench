# Exercise the read API across publication changes

For 24 hours with every part of the app, see [A day without slowing down](day-check.md).

From a checkout with the test dependencies installed, run the following command.

```sh
python packaging/benchmark_api_soak.py --seconds 300 --rows 20000 --rps 12 --switch-s 10 --budget-mib 512
```

The script generates two local snapshots of synthetic records, starts the service on loopback and alternates the active publication. Four clients share one request-rate ceiling. They check status, page size, freshness, country filters and generation consistency. Snapshot loads and HTTP timings are reported separately. A reader pinned to an explicit generation ignores unrelated changes to the current pointer. It still verifies changes to its own files and reevaluates deadlines.

The exit code is nonzero for invalid responses, unexpected loads, attempted external connections, a server that did not stop, or a sampled memory peak above the configured budget. Sampling can miss transient peaks. A five-minute run does not establish a long-term memory bound. These measurements cover local reads. They do not predict the response time of a remote provider or a check over the internet.

## Concurrent read and job workload after 3.2.0

Revision `813dffb2` ran the same two [ten-minute commands](#publication-changes-alongside-a-growing-queue)
together on macOS ARM64. Four loopback clients read synthetic rankings
of 30,000 rows as the current pointer changed every ten seconds.
The other workload [ran 768 combined jobs](../automation/run-load.md#after-the-private-queue-updates).
Both offline guards reported zero external connection attempts.

| Read window | Requests | Median, ms | p95, ms | Maximum, ms |
| --- | ---: | ---: | ---: | ---: |
| Entire run | 9,337 | 1.49 | 3.88 | 955.94 |
| During a new load | 124 | 134.66 | 215.60 | 444.18 |
| Other reads | 9,213 | 1.48 | 3.26 | 955.94 |

All responses were HTTP 200 and passed the content checks. The reader
performed 60 verified loads across 59 switches. There were no old views
left at shutdown. Peak sampled RSS was 135.45 MiB. The second and final
fifths had median RSS of 97.45 and 97.31 MiB. Other development work ran
on this computer. Use the paired [first-page comparison](api-results-performance.md#different-measurements-on-each-row)
to compare revisions under similar load. These ten-minute observations
do not establish a long-term memory bound.

## Publication changes alongside a growing queue

On Apple silicon, `d9548623` ran both commands at once with synthetic data,
separate temporary folders and the offline guard. Other workloads on the
computer varied. The first command measures the HTTP server. The second
measures [job submissions and progress in process](../automation/run-load.md#two-inputs-under-load).

```sh
python -B packaging/benchmark_api_soak.py --seconds 600 --rows 30000 --rps 16 --switch-s 10
python -B packaging/benchmark_run_load.py --seconds 600
```

All 9,130 HTTP reads returned 200. The median was 3.21 ms and p95 was
21.86 ms. During a load, the 238 overlapping requests took 465.73 ms
at the median, 955.53 ms at p95 and 1,404.37 ms at most. The reader
performed one verified load for each of the 60 publications and retained
no previous view at shutdown. Peak sampled RSS was 143.38 MiB. Median
RSS went from 94.01 MiB in the second fifth to 91.27 MiB in the final fifth.

After [optimizing repeated fields](api-results-performance.md#when-every-address-changes),
a separate 120-second run on `2546b617` used the same 30,000 rows and
request rate, switching every five seconds. The 1,818 replies included
83 during a load. Those 83 took 380.48 ms at the median and 552.93 ms at
p95, with an 802.90 ms maximum. Overall p95 was 160.73 ms. All 24 loads
matched their publications. Peak sampled RSS was 129.47 MiB. The two
runs differ in duration, frequency of changes and machine load. Use the
paired results in the linked guide to estimate the effect of the change.
Both runs recorded zero errors and zero external connection attempts.

## Two simultaneous ten-minute workloads

Revision `c47cdeb9` ran two processes on the same Apple Silicon Mac with
CPython 3.14.10. Each used a temporary data directory and an offline guard.
For a repeat, run the following commands at the same time in separate
terminals. The queue benchmark uses simulated service responses.

```sh
python -B packaging/benchmark_api_soak.py --seconds 600 --rows 30000 --rps 16 --switch-s 10
python -B -m tests.support.soak_api --seconds 600
```

| Observation | Publication changes | Queue and reads |
| --- | ---: | ---: |
| Successful HTTP requests | 9,366 | 7,010 |
| Errors and external attempts | 0 | 0 |
| Overall HTTP p50 / p95, ms | 2.14 / 10.55 | 2 / 7 |
| Peak sampled process RSS, MiB | 146.22 | 78.12 |
| Median RSS in the second fifth, MiB | 121.45 | 64.16 |
| Median RSS in the last fifth, MiB | 116.34 | 50.00 |

The reader loaded exactly 60 generations including the initial load, one
load per publication. It retained no old views at shutdown. The 227 HTTP
requests overlapping a load had p50 of 290.85 ms and p95 of 398.97 ms.
The other 9,139 requests had p50 of 2.10 ms and p95 of 7.54 ms.
The second process completed 150 jobs with 3,600 simulated checks.
It returned 6,860 HTTP 200 responses and 150 HTTP 202 responses. Its
p99 was 12 ms. SQLite foreign keys, quick check and observation counts
passed. The two processes handled 16,376 requests in total.

Other work on the Mac varied. Use the [paired comparisons](api-results-performance.md#reissuing-the-same-measurements)
to distinguish the effect of a specific change from machine load. The
results here describe a local application and do not predict the response
time of an external service.

## Two ten-minute runs and a thirty-minute queue

A pair of longer runs on macOS ARM64 used the following command at
`e597f5e7` and `a09079e3`. Each had four loopback clients, one initial
load and 59 switches. The results describe local synthetic snapshots.
Other workloads were running. Both processes released all previous views.

```sh
python packaging/benchmark_api_soak.py --seconds 600 --rows 30000 --rps 16 --switch-s 10
```

| Observation | First run | Second run |
| --- | ---: | ---: |
| Successful HTTP requests | 9,161 | 9,270 |
| Errors and external attempts | 0 | 0 |
| p50 / p95 during a load, ms | 410.48 / 1,003.70 | 371.32 / 820.20 |
| p50 / p95 outside loads, ms | 2.08 / 9.98 | 2.30 / 13.33 |
| Overall p50 / p95, ms | 2.11 / 16.74 | 2.35 / 19.50 |
| Longest response, ms | 2,671.01 | 1,627.28 |
| Peak sampled RSS, MiB | 328.39 | 235.30 |

Loading a new publication still costs more than reading one again.
The second run used less memory and had shorter reload delays. Ordinary
reads were slightly slower. See the [separate paired experiment](api-results-performance.md#reading-a-new-publication)
for the shorter alternating runs.

In parallel, `python -m tests.support.soak_api --seconds 1800` on `e597f5e7`
with the offline guard completed 450 recheck jobs and 10,800 mock checks.
The API returned 20,611 HTTP 200 and 450 HTTP 202 responses. The p50,
p95 and p99 were 2, 10 and 24 ms. Sampled process RSS peaked at 94.58 MiB.
Median RSS in the second and last fifths was 51.12 and 50.22 MiB.
SQLite observation counts, foreign keys and quick integrity checks passed.
These measurements include the local readers and worker. Longer runs or
other data sets may behave differently.

## Example run on macOS arm64

| Measurement | Result |
| --- | ---: |
| Successful replies / total | 3,559 / 3,559 |
| Publication changes / total loads | 29 / 30 |
| Median / p95 response | 1.74 ms / 4.30 ms |
| Requests overlapping a snapshot load | 64 |
| p95 during a snapshot load | 334.27 ms |
| Longest response | 359 ms |
| Peak sampled resident memory | 303.72 MiB |
| Previous views still retained at the end | 0 |

For a different workload, use [the 200,000-row country filter benchmark](../../packaging/benchmark_country.py). For recovery after a failed write see [API checkpoints](../automation/api-checkpoints.md) and [CLI recovery](../automation/resume-collection.md).
