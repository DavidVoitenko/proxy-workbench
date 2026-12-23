# Storage after a year of reversible cleanup

The [offline cleanup commands](orphans.md) reduce the number of addresses
in the active public collection. The database continued to grow in two
52-week simulations. The largest contributors were saved observations
and results associated with jobs. Moving a public membership to the
archive keeps those records available for later use.

## Limit the active copy

With [a byte limit on the stopped copy](orphans.md#limit-the-active-database-on-a-stopped-copy), the new working file used 552,960 bytes at weeks 26, 39 and 52 in a separate synthetic run. The limit was 581,632 bytes. Thirteen observations stayed active and 39 went to three archives. All three snapshots restored successfully. This experiment used one 16 KiB observation per week with a fixed set of protected records. The archives still consume disk space. Future measurements can grow the active file until the next partition.

## Year-end CLI acceptance

Run the following test from the repository root. It creates a new temporary
workspace, uses the synthetic workload from the annual benchmark and blocks
external network access in the test and its Python subprocesses.

~~~sh
python -m unittest -v tests.proxies.history.test_retention_acceptance151
~~~

Two feeds continue to update while scans stop in weeks 43–47. In week 47
the test calls the CLI entry point with a simulated clock. Both enabled
policies record a blocked pass and move zero records. Scans resume in
week 48. At week 52 the test invokes `python -m proxy_workbench orphans`
in separate processes. It requests a due weekly pass, checks that an
immediate repeat moves nothing and undoes the five membership changes.
It then tests manual membership archiving on the stopped copy.

Two local runs each produced **1,154 jobs and 3,802 observations** over 52 weeks.
The following measurements cover two separate ways of archiving history.

| Workflow | Observations moved | Working bytes before | Working bytes after | Archive data bytes |
| --- | ---: | ---: | ---: | ---: |
| Stopped copy with an exact measured limit | 2,577 | 8,462,336 | 3,121,152 | 675,119–675,630 gzip |
| Weekly pass and manual pass, 500 each | 1,000 | 8,462,336 | 6,365,184 | 1,794,048 SQLite |

The first workflow tries a one-byte limit, confirms that nothing was
published and then uses the measured compact size for a fresh preview and
confirmation. The full restored database matches the original logical
digest including row IDs. The original, compact database and manifest
take space in addition to the gzip file. The test restores the public
memberships before the second workflow.

The second workflow keeps a 90-day window. An incorrect or reused
confirmation fails. A truncated archive prevents undo without changing
the database. With the intact test file back in place, the test undoes
the two transfers in reverse order. It compares all table rows and row
IDs after each undo, except for the history journal that records the
operations. It also checks protected observations, including favorites,
private access and other collections, original memberships, settings and
annotations. Both workflows check SQLite integrity and foreign keys.

A separate test interrupts the trial restore after file publication.
It verifies rollback, refusal to overwrite a damaged file and successful
retry with the intact file. When the free-space check fails after commit,
the test verifies that undo still works without compaction.
These tests use synthetic data and explicit CLI runs. Sizes depend on
SQLite and generated identifiers. They do not
establish a total disk limit or test a live calendar service.

## Remove archived observations without trimming results or source history

In **Help → Keep only fresh measurements**, select **Only remove
unreferenced measurements from the public archive**. Choose the age
and reserve, then preview. Changing either the policy or the checkbox
invalidates the preview. The final action deletes the eligible rows.

For a command-line preview on a stopped workspace, run

~~~sh
python -m proxy_workbench backup retention --data ./data --protect-history --retention-hours 720 --keep-newest 100 --json
~~~

After checking the preview and your backup, append `--apply` to remove
eligible records. The command recomputes eligibility on the current data.
The reserve protects the newest observations across the table. The
protected policy applies only to standalone observations in the public
archive that pass the existing partition checks. It excludes measurements
linked to jobs, results, checkpoints, audit entries or exports. Missing or
ambiguous protection data can block the operation. Expiry of results and
source-history pruning are disabled for this policy. The ordinary cleanup
policy remains separate.

Deleted observations cannot be restored by this command. For reversible archiving use
the [offline cleanup workflow](orphans.md) and retain recovery copies. A
row reserve does not impose a storage limit on a workspace.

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

Run `python -m unittest -v tests.proxies.history.test_retention_128` to reproduce the
comparison. On a synthetic copy with 20 extra old single-address checks
and one older mixed check, the extended preview selected 21 measurements
on public members. The ordinary v2 working file used 409,600 bytes and
the extended one used 348,160 bytes. A separate restore matched the
original full snapshot including rowids. SQLite file sizes can vary.
This comparison excludes the cold files and rollback copies. It does
not measure annual savings. The 52-week workload above groups protected
addresses with active ones, so those jobs still stay together.

### Annual comparison for addresses still being checked

Run the following command for a paired comparison with the same synthetic
data and a 90-day retention window. Both arms use whole-job partitioning.
Only `active_extended` enables the extra scope.

~~~sh
python packaging/benchmark_retention.py --compare-completed-jobs \
  --include-superseded-checks --weeks 52 --churn-per-week 1 \
  --active-pool 4 --unreferenced-obs-per-endpoint 3 \
  --payload-pad-bytes 512 --partition-every-weeks 13
~~~

Four public addresses appear in the initial feed and leave it in week 1.
Their checks continue to pass, so all four remain public. Three share a
job. The fourth shares a control job with an address still in the latest
feed. That feed reference protects the whole control job. Other protected
entries and retiring cohorts have separate jobs. Weeks 20–24 have no
checks. Each arm produced three partitions, in weeks 26, 39 and 52.

In one local run, the extended mode moved 34 of the 47 jobs for the
three passing addresses. This accounts for 102 additional measurements
in cold storage at week 52. The preview counter
`superseded_public_observations` summed to 108 across the three transfers.
It also counts six measurements that moved before their addresses retired.
Those six eventually qualified for ordinary v2 as well.

| Metric at week 52 | Standard v2 | Extended v2 |
| --- | ---: | ---: |
| Completed jobs moved | 391 | 425 |
| Observations moved | 505 | 607 |
| Working database, bytes | 2,580,480 | 2,248,704 |
| Occupied pages | 630 | 549 |
| Working database plus cold files and manifests, bytes | 3,952,793 | 3,850,394 |
| Working database plus complete partition directories, bytes | 10,530,969 | 9,752,730 |
| All retained files including originals, bytes | 18,557,073 | 17,434,770 |

`total_with_originals_bytes` includes the current database and settings,
every partition directory, and every pre-partition working folder kept
as an original. It excludes temporary restore checks. The values in
`comparison.final_savings_v2_minus_extended` subtract the extended
measurement from the standard v2 measurement. SQLite sizes can vary.

The working database saved 331,776 bytes, or 81 pages. The cold files
grew by 229,376 bytes relative to standard v2. Keeping every original
and partition saved 1,122,303 bytes overall in this comparison.
**Storage continued to grow.** From week 26 to week 52 the extended
working file grew from 1,294,336 to 2,248,704 bytes. The total including
originals grew from 4,475,266 to 17,434,770 bytes.

All six full restores matched their pre-partition snapshots. The 27
measured tables matched across both arms, including all 693 jobs and
1,325 observations. Both working copies retained 47 mixed jobs, all
474 control observations and the original settings and annotations.
Each arm also verified undo of all 46 archived memberships. The test
does not demonstrate savings for addresses that stay in the current
feed or share all their jobs with protected entries.

Run `python -m unittest -v tests.base.storage.test_retention_active_year` for the
shorter grouping, accounting and recovery checks.

### Repeated completed checks over 52 weeks

The ordinary whole-job partition now handles independent `recheck` jobs
as well as `check` jobs. The former selection required `check` both for
the job under review and for a current result replacing an older public
measurement. Repeating a check could therefore prevent the older job
from moving even after its 90-day window ended.

~~~sh
python packaging/benchmark_retention.py --compare-rechecks --weeks 52 \
  --churn-per-week 1 --active-pool 4 --unreferenced-obs-per-endpoint 3 \
  --payload-pad-bytes 512 --partition-every-weeks 13
~~~

Both arms use extended v2 on the same synthetic job stream. A group
starts with `check` and uses `recheck` once every target has been measured.
The worker's completion path records an execution checkpoint for each
job. In the control arm only, the benchmark restricts eligibility to the
former `check` kind. This workload differs from the earlier all-`check`
tests. Compare the two columns below with each other.

| Week 52 metric | Checks only | Checks and rechecks |
| --- | ---: | ---: |
| Completed jobs moved | 36 | 425 |
| Rechecks moved, out of 641 | 0 | 388 |
| Observations moved | 150 | 607 |
| Working database, bytes | 3,878,912 | 2,330,624 |
| Occupied pages | 947 | 569 |
| Cold history files, bytes | 368,640 | 1,712,128 |
| Working database, cold history and manifests, bytes | 4,251,791 | 4,047,005 |
| All files including rollback snapshots and originals, bytes | 21,604,487 | 18,258,069 |

The final working file was 39.92% smaller. Its growth from weeks 26
to 52 fell from 2,273,280 to 995,328 bytes. Both files continued to grow.
The extra cold history explains why the saving for the working file,
cold files and manifests together was only 204,786 bytes. Smaller
rollback snapshots and originals increased the overall saving to
3,346,418 bytes when all copies were retained.

Both arms accounted for 693 jobs and 1,325 observations across working
and cold files. Content matched for all 27 measured tables. At each
of weeks 26, 39 and 52 both arms restored the full pre-transfer snapshot
and verified that the final event and its SQLite rowid were unchanged in
the compact database. All 47 mixed jobs and 474 control observations
remained in each working copy. A protected member still keeps the entire
job. The benchmark does not establish a bound for those histories.

Run `python -m unittest -v tests.proxies.jobs.test_history_rechecks133` for the
shorter two-transfer test and rejection of inconsistent job documents.

### Comparing gzip and plain cold history over 52 weeks

Use the same extended v2 workload with one extra flag.

~~~sh
python packaging/benchmark_retention.py --compare-completed-jobs \
  --include-superseded-checks --compress-cold --weeks 52 \
  --churn-per-week 1 --active-pool 4 --unreferenced-obs-per-endpoint 3 \
  --payload-pad-bytes 512 --partition-every-weeks 13
~~~

This mode runs one timeline. At each transfer the benchmark requests two
independent preview tokens for the same stopped synthetic database. It
creates a plain partition and a [compressed partition](orphans.md#optional-lossless-compression-of-cold-history).
It checks that the two working SQLite files have identical SHA-256 digests
and that the decompressed bytes reproduce the plain cold file. The next
week starts from a copy of the shared working database.

The benchmark restores each gzip partition immediately. At year end it
flips one byte in a disposable copy of each compressed file. Each damaged
copy must fail restoration without publishing a database. It then restores
each untouched partition again, comparing the entire database, including
jobs, observations, rowids and SQLite types, against the snapshot recorded
just before that transfer. Each restore recovers its own date. Combining
historical snapshots with later measurements would require a separate merge.

Read `comparison.checkpoints` for cumulative file sizes after each
transfer. Each total counts the current database, settings, annotations,
all pre-transfer originals, each compact rollback snapshot, every cold
file and each manifest once. It excludes the competing format and temporary
verification files. The plain timeline remains available under
`scenarios.active_extended`. The two alternatives have identical working
file sizes. Their difference comes from the cold files and manifests.

In the local 52-week run the plain timeline reproduced the earlier
extended v2 results, including all 693 jobs and 1,325 observations.
All three compressed partitions restored successfully both at creation
and at year end. The three damaged copies were rejected.

| Retained files at week 52, bytes | Plain | Gzip |
| --- | ---: | ---: |
| Current working database | 2,248,704 | 2,248,704 |
| Current settings and annotations | 510 | 510 |
| Original folders kept before each transfer | 7,681,530 | 7,681,530 |
| Compact rollback snapshots | 5,902,336 | 5,902,336 |
| Cold history files | 1,597,440 | 192,888 |
| Manifests | 4,250 | 4,725 |
| **Total** | **17,434,770** | **16,030,693** |

Gzip saved 87.93% of cold history bytes. Including the larger manifests
and all unchanged files, it saved 1,404,077 bytes (8.05%). The total with
gzip grew from 4,219,753 bytes in week 26 to 16,030,693 in week 52.
Compression alone did not bound storage growth.

Run `python -m unittest -v tests.project.test_retention_gzip131` for a shorter check
of the comparison, repeated restores and rejection of damaged archives.

## Keeping recent originals while preserving every recovery point

### Copy a recovery point to a separate archive

Use `history-archive` once per date. Start with a complete, stopped
[partition](orphans.md#output-structure-and-pre-publication-checks).
The command copies its compact database, plain or gzip cold file and
manifest together. Keep the original settings, annotations and private
stores separately. Choose a private, writable archive location. The
files are not encrypted by this command.

The destination parent must already exist. Give the point a new directory
name outside the source. First preview the copy without writing files.

~~~sh
python -m proxy_workbench.history_archive --partition /partitions/week-26 \
  --archive-into /archive/week-26
~~~

Compare `required_free_bytes` with `available_bytes`. The requirement
includes the three files and working space for one full trial restore,
including gzip expansion. Temporary verification runs beside the archive.
If `same_filesystem` is true the copy still occupies the source filesystem.
For a stronger check, supply `--source-sha256` with the original logical
`source_snapshot_sha256` recorded independently when partitioning. Use the
same option at confirmation. A manifest alone cannot authenticate its source.

Repeat the command with the returned `archive_preview` in place of
`PREVIEW_TOKEN`. Then check the archive independently.

~~~sh
python -m proxy_workbench.history_archive --partition /partitions/week-26 \
  --archive-into /archive/week-26 --confirm PREVIEW_TOKEN
python -m proxy_workbench.history_archive --partition /archive/week-26 --verify
~~~

Confirmation checks the source, destination and available space again.
The command reads back the staged files, restores the full SQLite snapshot
and checks its logical digest, including rowids. It publishes the directory
without overwriting an existing one and rechecks the published bytes.
Use a filesystem supporting hard links for the trial restore and atomic
directory publication without replacement. Extra files, SQLite sidecars,
linked files or changed inputs can block the operation.

Only a completed copy or verification reports `verified: true`. A refusal
returns exit code 2. Keep the source if verification fails, even if a
destination folder exists. No source file is removed, so copying alone
frees **zero bytes**. After verification use the archive path as the
partition folder in `history-snapshots`. The usual restore command works
with this archive even when the previous partition folder is offline.

~~~sh
proxy-workbench orphans --data /archive/week-26 --offline-copy \
  --restore-partition-into /recovery/week-26.sqlite3
~~~

The trial restore checks each staged database against the approved
manifest once. In a local copy with 96 archived synthetic observations
(64 KiB of padding each) and one retained observation, this reduced the
staged database bytes hashed from 13,475,840 to 6,737,920. Median CPU
time for those hashes fell from 6.36 to 3.34 ms over six copies per
version. Reusing a 256 KiB copy buffer reduced peak Python allocations
during confirmation from 2.38 to 0.55 MB in separate traced runs.
All three published files matched the source byte for byte. The full
command showed no measurable speedup in this sample (median elapsed
time 0.63 s before and 0.65 s after). Run
`python -m unittest -v tests.proxies.history.test_retention159` to check the checksum
passes and rejection of changed files.

### Retire only the verified duplicate partition

On Linux and macOS, `--migrate-to` can remove the **source partition**
after a separate copy has been made. The second path must already hold
the identical, complete recovery point. Use a stopped, private local
workspace. Close all readers and writers, including SQLite tools, and
pause any external file synchronization. Keep an independent backup.
The operation reduces redundancy. It never removes the original
pre-partition database, settings or private stores.

~~~sh
proxy-workbench history-archive --partition /work/partitions/week-26 \
  --migrate-to /archive/week-26
~~~

The preview compares all three files and runs a full restore from the
archive. Check the direction carefully. `archive_bytes` is the sum of
source file lengths. `allocated_bytes` counts the disk blocks attributed
to those files. Supply the independently saved `--source-sha256` in
both commands when available. Only the new `migration_preview` can
confirm retirement. A copy preview cannot authorize deletion.

~~~sh
proxy-workbench history-archive --partition /work/partitions/week-26 \
  --migrate-to /archive/week-26 --confirm MIGRATION_PREVIEW
proxy-workbench history-archive --partition /archive/week-26 --verify
~~~

Confirmation repeats the restore and checks both copies again. The
command requires protected directories, native no-replace rename,
directory handles and exclusive SQLite transactions. It rejects paths
under `/Volumes`, links, extra files, SQLite sidecars and changed inputs.
It atomically renames the source into a private sibling, checks the
remaining inventory before each removal and unlinks only the three
reviewed files. The archive keeps its original name and format.

The three file removals are individually irreversible. If interrupted,
preserve any `.pwb-retiring-*` directory beside the original location
and recheck the complete archive before taking further action. Do not
treat a partial directory as a recovery point. Use the archive directory
in subsequent `history-snapshots` reviews. Its `--retired` option applies
only to missing pre-partition originals.

In the synthetic CLI test, regular files in the working folder occupied
372,736 bytes before confirmation and 4,096 bytes afterwards. The settings
file stayed intact and the separate archive restored the full snapshot.
These are allocated file blocks, including the settings file, measured
after the archive copy already existed. Filesystem snapshots, compression
and shared blocks can change the free-space gain. Run
`python -m unittest tests.proxies.history.test_history_migration138` to repeat the checks.

### Review stopped copies without deleting files

Use one `--point` per recovery date. Supply the original folder first,
then its complete [partition folder](orphans.md#output-structure-and-pre-publication-checks).
Include every date you need. The command checks only the folders you name.
Allow temporary disk space for restoring one snapshot at a time.

~~~sh
proxy-workbench history-snapshots \
  --point /backups/january /partitions/january \
  --point /backups/february /partitions/february \
  --point /backups/march /partitions/march \
  --keep-latest 1 --pin 1
~~~

Numbers follow the order of the pairs, starting at 1. In this example,
if March has the newest creation time, March stays and January is pinned.
The February original can show as `redundant` only after all three
recoveries pass. Repeat `--pin NUMBER` for additional exceptions.
The default keeps the newest original, plus all ties at the cutoff.

The JSON report lists point numbers, status, file sizes, risks and
`potential_savings_bytes`. Savings count only reproducible original
SQLite files. No command option removes them. Keep settings, annotations,
private stores and every file of each partition. Restoring one snapshot
verifies its logical database content, including rowids. This does not
test external stores, authenticate a manifest or protect against later
damage to the archive.

For a previously retired original, still pass both directories and add
`--retired NUMBER SOURCE_SHA256` using the independently recorded
`source_snapshot_sha256` from the partition result. The original folder
must still exist and its database must be absent. A retired point cannot
be pinned or among the originals required by `--keep-latest`.
Exit code 0 means the review completed. Exit code 2 reports
`review_refused` without identifying files or returning a partial plan.
Check the folder pairs, original digests, locks and available scratch space.

### Plan against a storage budget

Use `--budget-bytes` with a positive integer to check whether the
supplied recovery folders can fit the target while preserving every
recovery date. This example keeps the first and newest originals and
tests a 16 MiB budget.

~~~sh
proxy-workbench history-snapshots \
  --point /backups/first /partitions/first \
  --point /backups/second /partitions/second \
  --point /backups/latest /partitions/latest \
  --pin 1 --keep-latest 1 --budget-bytes 16777216
~~~

`budget.current_bytes` sums file lengths under all named folders, including
nested settings, manifests and files left in retired folders. This excludes
a separate live database, files outside those folders, temporary restore
space and filesystem allocation overhead. Use separate, non-overlapping
folders. Links, special files and changes during the review block a budget
report.

- `within_budget` describes the current files. `achievable` indicates
  whether the verified redundant original databases alone could cover
  the excess.
- `candidate_points` lists the oldest eligible duplicates first, stopping
  at the budget when possible. `planned_retained_bytes` is the projected
  size after those exclusions. The command makes no changes.
- `minimum_bytes` counts all files that would remain after excluding every
  verified duplicate. `unavoidable_excess_bytes` is the portion over the
  limit even at that minimum. Pinned originals, the newest originals,
  settings and complete restore sets stay protected.

A complete report returns exit code 0 even when the budget is impossible.
Check `budget.achievable` before relying on the projection. A refused
review returns code 2 without a partial plan. Re-supply the correct
`--pin` and `--retired` numbers when adding or reordering points. A
retired folder containing a database, WAL, shared-memory file or journal
cannot be treated as an empty database slot.

A separate small test advances one database through four successive
annual recovery dates, each 52 weeks apart. It adds a fresh check and
continues from the previous compact database. It pins point 1 and keeps
the newest original. Only the disposable test excludes a proven duplicate
at each of dates 3 and 4. After each exclusion the test reopens every
recovery set through the CLI with `--retired`, verifies the projected
size against actual file lengths and compares every remaining file byte
for byte. A digest supplied from the wrong date must fail.

In one run the four pairs occupied 2,162,145 bytes at the end, saving
720,896 bytes across two retired originals. The totals at dates 1, 2
and 3 were 720,674, 1,441,675 and 1,801,911 bytes. This is a rotation
test with four dates, separate from the weekly workload below.
Compression sizes vary with the synthetic identifiers.

### Synthetic annual rotation

Run the following comparison only on the built-in synthetic workload.
The benchmark creates its own temporary directory. It takes no database
or snapshot paths from the command line.

~~~sh
python packaging/benchmark_retention.py --compare-completed-jobs \
  --include-superseded-checks --compress-cold --weeks 52 \
  --churn-per-week 1 --active-pool 4 --unreferenced-obs-per-endpoint 3 \
  --payload-pad-bytes 512 --partition-every-weeks 13 --keep-originals 1
~~~

After each transfer the benchmark keeps the latest pre-transfer SQLite
original and rechecks every recovery point accumulated so far. The
read-only selection function `history_snapshots.review` accepts explicit
`RecoveryPoint(original_dir, partition_dir, pinned=False, retired=False,
source_digest=None)` entries. Supply the original logical snapshot digest
when registering each point. It is required once the original has been
retired. Set `keep_latest` to a positive count. The function returns only
paths to redundant pre-transfer databases, for the unchanged stopped
copies. It never removes files. It keeps pinned originals and ties at the
cutoff, using creation times from the partition manifests.

Every review restores each archived snapshot into a new temporary file.
The full logical digest must match the corresponding original and any
recorded digest. A failed restore or a changed dependency aborts the
review. Only the disposable benchmark removes verified duplicate SQLite
files. It leaves each original folder's settings and annotations in place.
Every recovery point keeps its own compact database, cold history and
manifest. None can be inferred from a later partition. At year end the
benchmark repeats restoration of every point after the exclusions.

Read `scenarios.active_extended.snapshot_rotation.checkpoints` for the
actual retained file sizes. The reference totals in `comparison` keep
every original. Temporary verification files and the competing plain
format are excluded from both gzip totals. Removing a redundant original
reduces the number of independent copies. A later loss of its recovery
set could make that date unrecoverable. The benchmark does not configure
any production cleanup task.

In the local 52-week comparison, all three recovery sets remained
usable after two duplicate SQLite files were removed from the disposable
workspace. At week 52 the test retained 3,323,386 bytes of original
files, 6,099,949 bytes of complete partition directories, the 2,248,704-byte
working database and 510 bytes of current settings.

| Week | Keep every original, bytes | Keep newest original, bytes | Saved bytes |
| --- | ---: | ---: | ---: |
| 26 | 4,219,753 | 4,219,753 | 0 |
| 39 | 10,449,341 | 8,851,901 | 1,597,440 |
| 52 | 16,030,693 | 11,672,549 | 4,358,144 |

The final saving was 27.19%. Retained storage still grew by 7,452,796
bytes between weeks 26 and 52. Run
`python -m unittest -v tests.proxies.history.test_history_snapshots132` to check the
selection, privacy of the report and recovery after exclusions.

### What a verified year-end migration actually frees

If the goal is to shrink the working folder, moving complete recovery
points can help. If the goal is to free space on the same filesystem,
**moving one copy saves no total bytes**. Copying all points before
retiring the local duplicates temporarily increases the space required.
The preceding original-rotation policy reduced the total in this test
by 4,358,144 bytes (27.19%) compared with keeping every original.

On macOS or Linux, repeat the comparison on a private local temporary
filesystem with the following command. It accepts no workspace or archive
path. Only the benchmark's disposable data is eligible for removal.

~~~sh
python packaging/benchmark_retention.py --compare-completed-jobs \
  --include-superseded-checks --compress-cold --weeks 52 \
  --churn-per-week 1 --active-pool 4 --unreferenced-obs-per-endpoint 3 \
  --payload-pad-bytes 512 --partition-every-weeks 13 \
  --keep-originals 1 --migrate-archives
~~~

One synthetic timeline produced recovery sets at weeks 26, 39 and 52.
The experiment kept the newest original database and all original
settings. It measured the same stopped year three times. First it kept
the recovery sets locally. Next it copied all three through
`history-archive --archive-into` and verified each staged restore. Finally
it used the separate `--migrate-to` preview and confirmation for each
duplicate. Both locations were on the same local filesystem.

| Week 52 file lengths, bytes | Local only | Both copies | After migration |
| --- | ---: | ---: | ---: |
| Active profile including settings | 2,249,214 | 2,249,214 | 2,249,214 |
| Original folders retained | 3,323,386 | 3,323,386 | 3,323,386 |
| Recovery sets in the working folder | 6,099,949 | 6,099,949 | 0 |
| **Working folder subtotal** | **11,672,549** | **11,672,549** | **5,572,600** |
| Separate archive | 0 | 6,099,949 | 6,099,949 |
| **Combined** | **11,672,549** | **17,772,498** | **11,672,549** |

The working folder shrank by 52.26%. The combined total still grew by
7,452,796 bytes from week 26 to week 52. Compact rollback databases used
5,902,336 of the 6,099,949 archive bytes. Keeping only the gzip files
would break restoration.

| Allocated regular-file blocks, bytes | Local only | Both copies | After migration |
| --- | ---: | ---: | ---: |
| Working folder | 11,804,672 | 11,804,672 | 5,689,344 |
| Separate archive | 0 | 6,115,328 | 6,115,328 |
| **Combined** | **11,804,672** | **17,920,000** | **11,804,672** |

The JSON under `scenarios.active_extended.archive_migration` records
`local_only`, `both_copies` and `migrated`. The active profile is part of
the working folder. `allocated_bytes` sums file block counts times 512.
Both tables exclude the competing plain partitions and scratch restores.
Filesystem metadata, shared blocks and snapshots affect actual free space.
For this copy-first sequence, `planned_free_bytes_for_transfer` was
13,935,597 bytes (13.29 MiB) on the destination. This estimate adds the
CLI's largest remaining trial-restore allowance to bytes already copied
at each step. Use fresh previews on the actual destination and allow
additional headroom.

After migration all three archived sets restored to their independently
recorded full SQLite snapshot digests. A damaged copy of each was refused.
The ten remaining working files matched their original byte hashes.
All 693 jobs and 1,325 observations were accounted for, including
47 mixed jobs and 474 protected control observations in the active copy.
Settings, annotations, ten protected membership classes and observations
referenced by checkpoints, audit and export data passed their checks.
Run `python -m unittest tests.project.test_cold_year139` for the short two-point
test. These results cover a synthetic year and one local filesystem.
They do not establish an indefinite storage bound or off-device redundancy.

## What grew between weeks 26 and 52

In the gzip comparison the working file added 954,368 bytes. SQLite
table measurements attributed 532,480 bytes to observations and results
(343 extra observations and 26 extra results) and 385,024 bytes to job
history (1,941 additional rows, including 1,294 events). These two groups
accounted for 96.14% of measured table growth. Unchanged protections keep
older checks in the working file whenever a job also contains a protected
entry.

| Component | Week 26, bytes | Week 52, bytes | Growth, bytes |
| --- | ---: | ---: | ---: |
| Working database | 1,294,336 | 2,248,704 | 954,368 |
| Settings and annotations | 510 | 510 | 0 |
| Pre-transfer originals | 1,597,950 | 7,681,530 | 6,083,580 |
| Compact snapshots needed for restore | 1,294,336 | 5,902,336 | 4,608,000 |
| Gzip history and manifests | 32,621 | 197,613 | 164,992 |
| Total | 4,219,753 | 16,030,693 | 11,810,940 |

Originals and compact snapshots accounted for 10,691,580 bytes of the
increase. Deleting a snapshot breaks recovery of its corresponding
partition. The size of the gzip files alone misses most retained bytes.

### Testing a retention limit on disposable clones

The following example tests two explicit experimental limits. These
values are chosen for the test and are not Workbench defaults.

~~~sh
python packaging/benchmark_retention.py --compare-completed-jobs \
  --include-superseded-checks --compress-cold --weeks 52 \
  --churn-per-week 1 --active-pool 4 --unreferenced-obs-per-endpoint 3 \
  --payload-pad-bytes 512 --partition-every-weeks 13 \
  --retention-keep 32 --retention-budget-bytes 16777216
~~~

Each week ends with a fresh disposable clone of the synthetic working
database. Only that clone receives the product's retention preview,
`RetentionPolicy(keep_newest=32, expired_only=False)`, apply and optional
vacuum. The benchmark verifies the control file's SHA-256 before and
after each trial. Later weeks continue from the untouched control.
These independent trials measure what cleanup would leave at each
date. Never sum their deletion counts across weeks.

Read `scenarios.active_extended.retention_probe`. The row test checks
both observations and results separately. `keep_newest` reserves recent
rows. Any older observation still named by a job item must also survive.
SQLite foreign keys alone do not check this link. The probe checks every
job item and counts control observations lost on the clone, including
standalone history. See `weekly[].deleted` for every table affected,
including older source snapshots. A clone can pass SQLite integrity checks
while losing history.

The byte test adds the cleaned working database, settings, all retained
copies and gzip history with manifests. Copies include the unpruned
control database for that week, pre-transfer originals and compact
rollback snapshots. This includes one extra database relative to the
gzip comparison. Temporary verification files are excluded.
`peak_bytes` is the maximum across the weekly samples. It does not cover
temporary peaks during writes. The command prints its JSON and exits 1
if any weekly trial is blocked or exceeds either limit. The `ok` field
describes the reversible control run. Check `within_limits` and
`lossless` separately for the disposable trials.

In the local run the row target failed in week 4. The first budget
overrun came in week 52. The test returned 1 and the unchanged control
run still matched all earlier gzip measurements and recovery checks.

| Week 52 trial component | Bytes |
| --- | ---: |
| Cleaned working clone | 2,121,728 |
| Settings and annotations | 510 |
| Original folders, compact snapshots and unpruned working file | 15,832,570 |
| Gzip history and manifests | 197,613 |
| **Total** | **18,152,421** |

The week 52 clone retained 659 observations, including all 656 referenced
by job items, and 32 current results. Retention removed 30 results,
59 observations, 50 source generations, 103 generation entries and
3 source observations from the clone. Among the 59 observations were
20 standalone measurements on protected addresses and 3 referenced by
a checkpoint, audit record or export manifest. The general retention
policy does not provide the protections of a reversible partition.
Keeping a separate unpruned copy is essential to recover those records.
The next benchmark week always uses the unchanged database.

### Protected retention trial

Repeat the preceding experiment with `--protect-history` to test
`db.RetentionPolicy(protect_history=True)`. The flag belongs to the
benchmark. Existing explicit cleanup calls keep their ordinary policy.

~~~sh
python packaging/benchmark_retention.py --compare-completed-jobs \
  --include-superseded-checks --compress-cold --weeks 52 \
  --churn-per-week 1 --active-pool 4 --unreferenced-obs-per-endpoint 3 \
  --payload-pad-bytes 512 --partition-every-weeks 13 \
  --retention-keep 32 --retention-budget-bytes 16777216 --protect-history
~~~

The protected trial copies annotations and settings with each synthetic
database. It intersects the row policy with the existing whole-job
partition review and permits cleanup only of standalone public archive
observations older than 90 days. Results, source history, job-linked
observations, the latest measurement for each identity, active and
private memberships, marked entries and references stay intact.
Incomplete databases, invalid mark files and unverified personal stores
block the operation. The policy checks eligibility again under the write
lock and aborts if its sidecar inputs change.

A qualifying deletion on a trial clone is still a deletion. Use the
[offline partition and restore commands](orphans.md) to keep recoverable
history. The benchmark reports all removed rows and fails if a protected
control observation disappears.

In the repeated 52-week test, all 52 protected trials ran and lost
zero control observations. The unpruned timeline matched the earlier
experiment. The week 52 clone kept all 718 observations, including
656 referenced by jobs, and all 62 results. In 24 other weekly trials
the policy removed 3–21 eligible standalone observations per clone.
Consequently `lossless` was false even though no control records were lost.

The 32-row target failed in week 2. At week 52 the peak reached
18,279,397 bytes, exceeding the 16 MiB budget. Keeping the protected
records cost 126,976 more bytes than ordinary cleanup at that point.
The command returned 1 for the failed limits. The three gzip archives
still passed both rounds of restoration and the three damaged copies
were rejected.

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

Run `python -m unittest -v tests.base.storage.test_retention_job_year` for a short
comparison of job grouping, recovery and accounting.

Run `python -m unittest -v tests.proxies.history.test_retention_year` for repeated trials,
data protections, a five-week pause, and a separate CLI round trip. The
tests can take several minutes. Cleanup remains explicit. The experiment
does not delete related history or configure a scheduled task.
