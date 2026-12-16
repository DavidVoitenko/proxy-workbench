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

## Comparing v1 and v2 on the same check jobs

The default experiment creates one check job per week. Each includes
protected addresses, so the whole job stays in the working database.
To measure the effect of moving eligible jobs, run the comparison
below. It groups retiring addresses by the week they joined the feed.

~~~sh
python packaging/benchmark_retention.py --compare-completed-jobs \
  --weeks 52 --churn-per-week 2 --active-pool 4 \
  --unreferenced-obs-per-endpoint 2
~~~

Both runs use the same synthetic addresses, IDs, scan times and missed
weeks. The active and protected addresses share one check job. Each
retiring group gets its own check job. Both runs also include old
independent observations. `cohorts_v1` uses ordinary partitioning.
`cohorts_v2` previews and applies `--include-completed-jobs`. A job
that still supplies the latest measurement stays in the working copy.

For each run, the benchmark restores every partition into a separate
file and compares the full snapshot, including SQLite rowids, with the
database just before that partition. The next week starts on a copy
of the compact database. Each original partition directory restores
its own point in time. Later weeks can reuse SQLite rowids.

At the end, `accounted_tables` counts rows and hashes their contents
across the working database and all cold files. The comparison uses
every stored column in the measured tables and ignores physical row
order and SQLite rowids. Duplicate rows contribute separately. A
difference in any measured table or in weekly membership counts fails
the comparison.

Read `comparison.final_savings_v1_minus_v2` as the final v1 value minus
the final v2 value. Negative values mean v2 used more space.

- `database_bytes` and `occupied_pages` measure the working copy alone.
  Both must fall for `smaller_working_database` to be true.
- `total_footprint_bytes` adds every cold file and manifest to the
  working file. This sum excludes the compact snapshots needed to
  restore earlier weeks.
- `total_restorable_footprint_bytes` includes the working file and
  every complete partition directory, including each compact snapshot.
  Temporary verification copies are excluded.

### Local 52-week comparison

In one run of the comparison above, both versions accounted for all
289 jobs and 1,307 observations. The contents of all 27 measured tables
matched, as did weekly membership counts. Each version restored and
verified all ten partition snapshots.

| Metric at week 52 | v1 | v2 |
| --- | ---: | ---: |
| Completed jobs moved | 0 | 139 |
| Observations moved | 156 | 434 |
| Working database, bytes | 6,713,344 | 5,230,592 |
| Occupied pages | 1,639 | 1,277 |
| All cold files, bytes | 843,776 | 2,371,584 |
| All manifests, bytes | 12,064 | 14,128 |
| Working database plus cold files and manifests, bytes | 7,569,184 | 7,616,304 |
| Working database plus all complete partition directories, bytes | 51,207,968 | 44,209,968 |

The v2 working file used 362 fewer pages. Including cold files and
manifests, v2 used 47,120 more bytes. Including the compact snapshots
needed for recovery, v2 saved 6,998,000 bytes because the snapshots
together held less history. Storage kept growing. From week 26 to 52,
the v2 working file grew by 2,371,584 bytes and the total with complete
partition directories grew by 33,441,448 bytes.

## Optional v2 review of superseded public checks

A check can leave the working database while its address stays in the
public collection. This requires an explicit extension to the whole-job
preview. Always use an independent [stopped copy](orphans.md) and a new
output directory outside it.

~~~sh
proxy-workbench orphans --data /path/to/offline-copy --dry-run \
  --include-completed-jobs --include-superseded-checks
proxy-workbench orphans --data /path/to/offline-copy --offline-copy \
  --include-completed-jobs --include-superseded-checks \
  --partition-into /path/to/NEW_DIR --confirm PARTITION_PREVIEW
proxy-workbench orphans --data /path/to/NEW_DIR --offline-copy \
  --restore-partition-into /path/to/restored.sqlite3
~~~

Read `partition.superseded_public_observations` for the number of old
measurements on addresses still in the public base. The other partition
counts include the ordinary archive selection too. Use the
`partition_preview` produced with both flags. The token for the narrower
selection cannot approve the wider scope, even when the totals match.

Only whole, independent, successful public checks older than 90 days can
move. Each old measurement identity on a public address must have a
matching result from a successful tracked check within the retention
window. The original source, membership and result tables stay intact.
Standalone observations on public members stay in the working copy.
The usual protections for private access, other memberships, annotations,
active feeds, pools, references and the latest event cursor still apply.
One protected address keeps its entire job. Moved jobs and their historical
details disappear from the working API until a full restore. Preserve the
complete v2 output directory for recovery.

### Small offline comparison

Run `python -m unittest -v tests.test_retention_128` to reproduce the
comparison. On a synthetic copy with 20 extra old single-address checks
and one older mixed check, the extended preview selected 21 measurements
on public members. The ordinary v2 working file used 409,600 bytes and
the extended one used 348,160 bytes. A separate restore matched the
original full snapshot including rowids. SQLite file sizes can vary.
This comparison excludes the cold files and rollback copies. It does
not measure annual savings. The 52-week workload above groups protected
addresses with active ones, so those jobs still stay together.

## Local measurements for the default experiment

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

Run `python -m unittest -v tests.test_retention_job_year` for a short
comparison of job grouping, recovery and accounting.

Run `python -m unittest -v tests.test_retention_year` for repeated trials,
data protections, a five-week pause, and a separate CLI round trip. The
tests can take several minutes. Cleanup remains explicit. The experiment
does not delete related history or configure a scheduled task.
