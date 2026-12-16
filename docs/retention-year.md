# Storage after a year of reversible cleanup

The [offline cleanup commands](orphans.md) reduce the number of addresses
in the active public collection. The database continued to grow in two
52-week simulations. The largest contributors were saved observations
and results associated with jobs. Moving a public membership to the
archive keeps those records available for later use.

## Reproduce the measurement

From the repository root with the project's Python dependencies installed, run

~~~sh
python packaging/benchmark_retention.py --weeks 52 --churn-per-week 2 \
  --active-pool 4 --unreferenced-obs-per-endpoint 2
~~~

The benchmark creates temporary databases with synthetic records. It
advances their timestamps and uses the ordinary archive, partition and
restore operations. No production folder or network access is required.
The simulation starts missing scans in week 20 for five weeks. It reviews
the data every four weeks, at quarterly checkpoints, after the gap and at
the end of the run. Blocks after missed scans are expected. A new scan
alone cannot turn old failures into a continuous series after a long gap.

In the second scenario, extra old observations have no dependent jobs or
results. The experiment moves eligible observations to separate archives,
checks recovery against the original snapshot, and counts all observations
across the working copy and its archives.

## Local measurements

Both runs moved 92 public memberships and ended with 25 in the public
collection. The values below are from one run. SQLite page counts and
file sizes can vary across platforms.

| Metric | Tracked history | With extra independent observations |
| --- | ---: | ---: |
| Observations accounted for | 1,079 of 1,079 | 1,307 of 1,307 |
| Observations moved to separate files | 0 | 156 |
| Verified restorations of those partitions | 0 | 10 |
| Working file growth from week 26 to 52, bytes | 3,420,160 | 3,346,432 |
| Added occupied pages over the same period | 834 | 817 |
| Growth of observations and results as a share of measured table growth | 85.25% | 85.68% |

The second run reclaimed 794,624 bytes across the working copies.
Its combined working file, archives and manifests still grew by 3,956,993
bytes over the second half of the year. Retaining full rollback copies
takes additional space. See `total_restorable_footprint_bytes` in the
milestones before planning disk usage.

## Interpreting the output

- `ok` describes successful execution, including verification of data retention.
- `verdict` is `refuted` when the experiment detects continued growth in any
  measured scenario. Otherwise it is `inconclusive`. A fixed period with no
  growth cannot establish an indefinite storage limit.
- `active_public_collection_bounded` compares the final membership with
  the test workload's expected range. It gives no guarantee for larger
  workloads or for the database file.
- `bottlenecks_q2_to_end` uses SQLite table sizes when available. It
  reports a separate row count for each table group.

Run `python -m unittest -v tests.test_retention_year` for repeated trials,
data protections, a five-week pause, and a separate CLI round trip. The
tests can take several minutes. Cleanup remains explicit. The experiment
does not delete related history or configure a scheduled task.
