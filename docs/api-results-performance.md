# Paging through published API results

For a long [results list](api.md), keep the filters and sort order fixed and pass
each `next_cursor` back as `cursor`. With `stable_only=true`, the server still
checks the caller's permissions, history version and time window on each request.
A change in the selected addresses can invalidate a cursor even when the first
page looks identical. On HTTP 409, restart from the first page.

Repeated pages can reuse two kinds of work.

- For an unordered latency column with 4,096 to 131,072 rows, the server
  keeps up to eight sets of matching positions for the latest column.
  Limits between the same two measured values share a set. Missing values
  never pass a finite limit. Sorting by speed already uses a prefix search.
- For `stable_only`, the server can reuse one ordered selection and its
  stream digest for the current history snapshot and scope. This requires
  the same immutable order of at most 131,072 rows and exactly the same
  positions. Scans over temporary lists and masks containing access checks
  are evaluated again.

## Simultaneous private batches

The [batch endpoint](api.md#compare-saved-matches-from-one-collection) can share
one scan across concurrent identical requests. In a local HTTP comparison on
macOS ARM64, a private collection had 5,000 synthetic readings from two
countries. Each batch requested eight overlapping groups of 20 results,
sorted by latency with ceilings from 50 to 57 ms. A barrier started the
clients together. The table shows median wall time in milliseconds for all
responses, using five paired runs after warm-up. All selected groups and
their order matched the original implementation.

| Concurrent batches | Earlier implementation | Shared scan |
| ---: | ---: | ---: |
| 1 | 68.53 | 68.71 |
| 4 | 465.37 | 74.05 |

This comparison covers simultaneous reads of one unchanged snapshot.
Different grants, changed data or expiration can prevent reuse. The
[concurrency tests](../tests/test_parallel_batch155.py) cover those cases.

## Reproduce the local timing

The table shows median CPU milliseconds per call to the list handler on
CPython 3.14.10. Each of five runs started with a new view of 100,000 rows,
then requested 31 different deep pages of 25 rows. The comparison uses
`v3.2.0` as the baseline. The first call pays for building the indexes.

| Query | Matches | First, before | First, after | Deep, before | Deep, after |
| --- | ---: | ---: | ---: | ---: | ---: |
| `max_latency_ms=75` | 76,000 | 5.568 | 6.083 | 3.205 | 0.058 |
| `stable_only=true` | 50,000 | 7.926 | 8.319 | 8.234 | 0.013 |
| Both | 38,000 | 15.698 | 13.765 | 11.730 | 0.015 |

Run this snippet with `python -B` from each checkout. It supplies the
publication and the history membership in memory. HTTP, authentication,
SQLite reads, publication parsing and JSON encoding are outside this timing.
For the loopback tests with actual saved observations, run
`python -B -m unittest tests.test_resultpages321 tests.test_stable245 tests.test_pools246`.

```python
from statistics import median
from time import process_time_ns
from types import SimpleNamespace
from unittest.mock import patch
from proxy_workbench import api, api_stability

now = 1800000000
rows = tuple(dict(proxy=f'http://item{i}.invalid:8080', latency_ms=i % 100,
                  checked_at=now - 10) for i in range(100000))
members = set(map(id, rows[::2]))
for options in (dict(max_latency_ms=75), dict(stable_only=True),
                dict(stable_only=True, max_latency_ms=75)):
    first_times = []
    repeats = []
    for _ in range(5):
        view = api._ExportView(rows, rows, dict(reader_state='ok', generation='test'), now, now+60)
        view.stability_candidates = b'\1' * len(rows)
        service = api.WorkbenchService('.', exports=SimpleNamespace(_timed_view=lambda: (view, now)))
        service._progress_version = SimpleNamespace(sample=lambda path: 1)
        call = SimpleNamespace(query=dict(limit=25, include_age=False, **options),
                               path='/v1/results', principal=None)
        with patch.object(api_stability, '_read', return_value=(members, now+60)):
            start = process_time_ns()
            first = service._op_results_list(call)
            cold = (process_time_ns()-start)/1e6
            times = []
            for i in range(31):
                call.query['cursor_seq'] = first['total'] - 24 - i * 25
                start = process_time_ns()
                page = service._op_results_list(call)
                times.append((process_time_ns()-start)/1e6)
                assert page['total'] == first['total'] and len(page['items']) == 25
            first_times.append(cold)
            repeats.extend(times)

    print(options, first['total'], page['items'][0]['proxy'], page['stream_id'], median(first_times), median(repeats))
```
