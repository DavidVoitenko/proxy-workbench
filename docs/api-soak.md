# Exercise the read API across publication changes

From a checkout with the test dependencies installed, run the following command.

```sh
python packaging/benchmark_api_soak.py --seconds 300 --rows 20000 --rps 12 --switch-s 10 --budget-mib 512
```

The script generates two local snapshots of synthetic records, starts the service on loopback and alternates the active publication. Four clients share one request-rate ceiling. They check status, page size, freshness, country filters and generation consistency. Snapshot loads and HTTP timings are reported separately. A reader pinned to an explicit generation ignores unrelated changes to the current pointer. It still verifies changes to its own files and reevaluates deadlines.

The exit code is nonzero for invalid responses, unexpected loads, attempted external connections, a server that did not stop, or a sampled memory peak above the configured budget. Sampling can miss transient peaks. A five-minute run does not establish a long-term memory bound. These measurements cover local reads. They do not predict the response time of a remote provider or a check over the internet.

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

For a different workload, use [the 200,000-row country filter benchmark](../packaging/benchmark_country.py). For recovery after a failed write see [API checkpoints](api-checkpoints.md) and [CLI recovery](resume-collection.md).
