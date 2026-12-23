# Review and reversibly archive unlisted addresses

The [weekly archive policy](#weekly-archive-policy) and
[check history archive](#check-history-archive) run in the active workspace.
They are independent and both start disabled. The other operations in this
guide require an offline copy.

Use a complete, independent copy of a stopped Workbench data directory.
Stop Workbench, workers, schedulers and containers sharing that copy. Keep
the database, annotations and source settings together. Do not remove
files to make a review pass.

## Preview

```sh
proxy-workbench orphans --data /path/to/offline-copy --dry-run
```

Omitting `--dry-run` gives the same read-only report. There is no default
data directory. The command refuses a live lock, SQLite journal, WAL or
shared-memory file, symbolic links to the inputs, an unreadable annotation
index or a database outside Workbench schemas v20 and v21. Exit code 0 means the
report completed, even when no address qualifies. Exit code 2 means the
request was refused or failed.

**Review `eligible` and `blockers` before moving anything.** A null
`archive_preview` means there is no approved set to move. The report
contains aggregate counts, times and confirmation tokens. It omits
addresses, source URLs and user notes.

### What qualifies

Only automatically collected public memberships can qualify. All the
following evidence must be present in the copy.

* The saved source selection is active. Each selected catalog feed has a
  complete, nonempty snapshot older than 30 days and a current verified
  answer within 30 days. A valid 304 can reaffirm a retained snapshot.
  Missing, paused, quarantined, incomplete, unverified or stale sources
  prevent archiving. Custom sources, independent feed records and manual
  inputs also prevent it when coverage cannot be established.
* The public membership and every recorded source sighting are older than
  30 days. Each sighting predates the corresponding baseline. The address
  is absent from every active generation and all retained generations
  since the earliest baseline. An empty response alone proves nothing.
* A completed public check job has usable evidence in the last 30 days.
  The address itself has a sequence of confirmed proxy failures whose first
  and last observations are **more than 14 days apart**, with the latest
  within 30 days. **A gap longer than 30 days between consecutive checks
  breaks the sequence.** Exactly 30 days is allowed. After a longer pause,
  only checks since the pause count toward the 14-day threshold. A failure
  last year and another yesterday cannot qualify on their own.
  The checks must match the same profile revision, network,
  collection and anonymous access. A success, conflicting timestamp,
  unverified check, site refusal or device outage interrupts the evidence.
  A timeout alone cannot qualify. Duplicate JSON fields in a verdict or
  its profile make that evidence unusable, even inside a nested object.
* Saved marks, private credentials, other memberships (including archived
  collections), pool references, existing exclusions and import history
  protect entries. Duplicate top-level fields in an import report or
  ambiguous `added` or `removed` lists block new archive moves
  (`import_history_unverified`). These evidence checks still allow undo
  for otherwise restorable memberships.
  An unfinished job, a personal store that the command
  cannot inspect, or an unverified scope sidecar prevents a move.

This establishes what the saved snapshots and checks showed. The program
cannot prove continuous downtime or continuous absence between observations.
A database that has already discarded its older source snapshots may have
no eligible addresses.

### Read the counters

* `public_groups` explains the public-base review. Each position contributes
  to one reason. `verified_sources` counts the selected feeds whose coverage
  was verified together. `latest_verified_scan_at` refers to tracked check
  evidence. `latest_measurement_at` can include earlier, untracked records.
* `total`, `outside_collections` and `groups` retain the broader inventory.
  A public-base address counts under `collection` there. An unlinked address
  with an old `last_seen_at` is never sufficient evidence for an archive.
* `storage` reports measured file and page counters (`database_bytes`,
  `page_size`, `page_count`, `allocated_bytes`, `freelist_pages`,
  `freelist_bytes`, `live_bytes`, `unused_page_bytes`), per-table and grouped
  history sizes under `history` (when SQLite `dbstat` is available), and
  retained archive membership/payload estimates under `archive`.
  `reclaims_occupied_history` is always `false`. `compact_blockers` lists
  any reason free-page compaction cannot run, and `compact_preview` carries
  the confirmation token when `compact_blockers` is empty.
* `partition` reports the quantitative offline history-partition plan
  (`retention_days` >= 90, `cutoff_at`, `total_observations`,
  `eligible_observations`, `eligible_endpoints`, `retained_observations`,
  `eligible_payload_bytes`, `eligible_rowid_min`, `eligible_rowid_max`,
  `retained_reasons`, and `reclaims_occupied_history: true`).
  `partition_blockers` lists any reason partitioning cannot run, and
  `partition_preview` carries the confirmation token when `partition_blockers`
  is empty.

## Weekly archive policy

Choose the Workbench data directory whose public collection you manage.
The existing calendar worker can move eligible public memberships once
every seven days. Enabling this policy authorizes future batches under
the same rules, including entries that become eligible later. No new
service or operating system task is installed.

### Archive one batch without enabling a schedule

Open **Weekly archive**, choose the limit and press **Calculate first**.
When the current scan supports a move, **Run now** shows the exact number
of entries. Confirm to move just that batch. The operation reruns the same
source, membership, mark and history checks inside the write transaction.
A changed batch or a stale confirmation needs a new calculation.

**Undo last batch** returns the entire batch and disables the schedule.
A manual pass never enables periodic moves. If there is already a schedule,
the next automatic pass waits at least a week after this move and requires
a new verified scan. A manual move preserves the saved weekly limit.
Archive moves keep the records and measurements. Disk space for occupied
history is not reclaimed by a move.

The owner endpoint accepts `action=once` with the preview's `limit`,
its separate `once_token` as `token` and `confirm=true`. The schedule's
`enable_token` cannot authorize a manual move, or vice versa.

### Manage the schedule in Desktop

Open **Weekly archive** below the database statistics. The panel reads
only the current workspace. It shows the saved limit and next review
when enabled, and the 12 most recent journal entries. **Refresh status**
reads the journal again without asking the calendar to run.

1. Choose a weekly limit from 1 to 10,000 and click **Calculate first**.
   The estimate shows the public and archived counts, verified sources,
   last verified scan, eligible entries and the number that would move
   under the proposed limit. No entries move during the calculation.
2. Read any blockers. A blocked review projects zero moves. Enabling the
   schedule still authorizes **future batches** when evidence becomes
   sufficient. Click **Enable weekly archive** or **Apply new limit** and
   explicitly confirm. The existing calendar handles the next due pass.
3. Use **Disable schedule** to stop future passes without changing existing
   memberships. **Undo last batch** restores the latest weekly move as a
   whole and disables the schedule. Both actions require confirmation.
   The application refuses a partial restoration.

Editing the limit discards the displayed calculation. Confirmations expire
after ten minutes and are specific to the operation, workspace and current
policy revision. Enabling repeats the evidence calculation inside the write
transaction. Undo checks the original membership identities and addition times
again. After an expired confirmation, a change to the underlying conditions or
an interrupted request, refresh the journal before deciding whether to retry.

The local `POST /api/archive-panel` accepts `{"action":"status"}` or
`{"action":"preview","limit":100}`. For `enable`, send that same limit,
`confirm: true` and the preview's `enable_token` as `token`. For `disable`
or `undo`, send `confirm: true` and the corresponding `disable_token` or
`undo_token` from the last status response as `token`. Only the application
can select the data directory. Desktop confirmations are separate from
the CLI digests below.

### Preview and enable

```sh
proxy-workbench orphans --data ./data --weekly-archive preview --limit 100
proxy-workbench orphans --data ./data --weekly-archive enable --limit 100 --confirm "$ENABLE_PREVIEW"
proxy-workbench orphans --data ./data --weekly-archive status
```

Read the preview's `blockers`, `eligible` and `latest_verified_scan_at`.
Use the returned `enable_preview` as `ENABLE_PREVIEW`. The limit must be
between 1 and 10,000. The preview and enable commands require matching
settings, eligibility, scan evidence and limit. A policy may be enabled
before evidence is sufficient, but a blocked pass moves nothing.
Repeat preview and enable to change the limit.

The first pass is due immediately after initial enablement. The calendar
gives scheduled jobs priority and waits for unfinished jobs, including
paused checks, to finish. In eco mode it also waits while the power reader
reports battery use. The policy runs only for the workspace's standard
database. If the application was stopped for several weeks, only one pass
is due. To request a due pass manually, use

```sh
proxy-workbench orphans --data ./data --weekly-archive run
```

This command respects the saved limit and next due time. It does not force
an early pass. Use `status` for `enabled`, `next_run_at` (Unix seconds),
`history` (the latest 12 journal events), and the last batch available for
undo. A completed, empty or evidence-blocked pass schedules the next review
seven days later. Disabling and enabling again preserves that interval.

Every pass applies the eligibility and protection rules above. After a
successful move, another move requires a **newer verified public scan**.
The shared archive's 10,000-entry safety check still applies to the whole
selection before the per-pass limit. A changed source selection, catalog
or database identity suspends the policy. Review it again before enabling.
Changes to annotations and other protected files during a move roll back
the transaction. Leave the workspace idle while configuring the policy.

### Disable or undo

```sh
proxy-workbench orphans --data ./data --weekly-archive disable
proxy-workbench orphans --data ./data --weekly-archive status
proxy-workbench orphans --data ./data --weekly-archive undo --confirm "$UNDO_PREVIEW"
```

Use the latest `undo_preview` from status after any policy changes. Undo
restores only the last successful weekly batch and disables future passes.
If any member was already re-added, protected or changed, undo refuses the
entire batch. It never overwrites newer public memberships. Manual archive
batches are outside this operation.

The local SQLite table `orphan_weekly_journal` is created at first enablement.
It stores the policy and each completed decision. Member IDs and original
addition times stay in the local journal for undo. Changes to membership
and their journal entry commit together. Output contains aggregate counts
and tokens only. Endpoints, observations, source history, existing exports
and the original membership timestamps are preserved. No data is deleted.

## Check history archive

Open **Check history archive** below the database statistics. Choose how
many days of measurements to keep (90–3,650) and a maximum number of
measurements to transfer in one pass (1–10,000). Choose **Calculate first**.
The preview shows the size of the active database, the latest verified
public scan, the number of eligible measurements and how many of them fit
in complete checks. A check larger than the limit stays in place. Increase
the limit and recalculate to consider it again.

* **Run now** confirms just the previewed batch. It leaves a disabled
  schedule off and preserves any existing weekly settings.
* **Archive history weekly** approves future batches after a fresh review
  each time. A blocked or empty estimate can still authorize future runs.
  The calendar waits for idle workers and respects eco mode on battery.
  A first pass is due immediately. Further reviews wait seven days,
  including after a manual move or a blocked review. Missed weeks do
  not accumulate. A changed location, database identity or source
  configuration suspends the schedule until you review and enable it again.
* **Disable schedule** stops automatic history transfers. **Undo last
  batch** returns the complete last batch with its original checks and
  stops automatic history transfers. Repeat with a fresh confirmation
  to restore older batches in reverse order. Membership moves and their
  undo have separate controls.

Editing either number invalidates a calculation. Desktop confirmations
expire after ten minutes. Refresh the operation history after a timeout
before deciding whether to repeat an action.

### What moves

Every pass requires the same source and workspace evidence as membership
archiving, including a verified public scan within 30 days. It applies the
[extended v2 rules](retention-year.md#optional-v2-review-of-superseded-public-checks)
to successful public checks and rechecks. Every measurement must be older
than the window. An address still in the public base must have a newer
tracked result within that window. One protected item keeps its entire
check. Marks, private access, other collections, pool and import references,
manual inputs, current feed references, current results and latest
measurements remain protected. Interactive checks, schedule-linked and
keyed jobs, standalone measurements without a check, and jobs that hold
the last row ID of a transferred table also stay. The latter preserves
IDs for recovery as new rows arrive.

The oldest complete checks that fit move first, together with their queue
items, events and checkpoints. They disappear from active history and the
jobs API until restored. Memberships, sources and results stay unchanged.
This limits eligible history per pass. Protected records, large checks
and incoming data can still grow the database. This schedule has no hard
size cap. For a measured ceiling on an individual working copy, use the
[offline byte limit](#limit-the-active-database-on-a-stopped-copy).

### Storage and recovery

**Back up the complete workspace including `history-archive/`.** Keep that
private directory with the corresponding database. A database-only backup
does not contain these files. Each transfer creates an independent cold
SQLite file named by its SHA-256 digest. The active database keeps the
digest and policy in `orphan_history_journal`. This format uses the live
journal for recovery. Use the history undo command below for these files.
The offline `--restore-partition-into` command requires its own separate
three-file set.

After a workspace upgrade from v20 to v21, you can still undo a transfer
made under v20. The restored observations keep their original values and
row IDs. Their four new exit fields are NULL because v20 did not store
those columns. New transfers preserve all four fields.

The worker publishes and verifies the cold file first. Inside one write
transaction it removes the selected rows from active tables, restores
them in a trial and compares the entire logical database with the original,
including row IDs. Only a successful match allows the transfer and journal
entry to commit. A failed transfer can leave an unused file. Check
`--history-retention status` before retrying. If the journal shows no
transfer, repeat the preview and confirmation for a manual batch. A due
weekly pass can run again. When a retry produces the same digest, Workbench
verifies and reuses the existing file. A damaged file blocks the move and
stays untouched. Recovery verifies the file again and refuses missing
files, changed contents, key conflicts and broken links. It never replaces
newer rows. Undo keeps the cold file. Neither operation automatically
discards archives.

After a committed transfer SQLite can reuse freed pages. The worker also
attempts to compact the active database and checkpoint its write-ahead
log. Leave temporary free space for the batch, journal and up to twice
the active database size for compaction. A busy reader, insufficient
space or a failed rebuild may defer physical savings. The command reports
`compacted` and `reclaimed_bytes` for the working database's allocated
pages. Archive files and the write-ahead log take additional space.
Total disk usage can increase. See the [year-end CLI test](retention-year.md#year-end-cli-acceptance)
for measured sizes and checks after a failed transfer.

### Command line

Use the same settings for the preview and the chosen action. Substitute
the corresponding `once_preview` or `enable_preview`. A changed selection
needs a new preview. Choose one action per preview.

```sh
proxy-workbench orphans --data ./data --history-retention preview --retention-days 90 --limit 1000
proxy-workbench orphans --data ./data --history-retention once --retention-days 90 --limit 1000 --confirm "$ONCE_PREVIEW"
```

```sh
proxy-workbench orphans --data ./data --history-retention preview --retention-days 90 --limit 1000
proxy-workbench orphans --data ./data --history-retention enable --retention-days 90 --limit 1000 --confirm "$ENABLE_PREVIEW"
proxy-workbench orphans --data ./data --history-retention run
proxy-workbench orphans --data ./data --history-retention status
```

`run` respects the saved due time. For either action below, use the matching
`disable_preview` or `undo_preview` from the latest status.

```sh
proxy-workbench orphans --data ./data --history-retention disable --confirm "$DISABLE_PREVIEW"
proxy-workbench orphans --data ./data --history-retention status
proxy-workbench orphans --data ./data --history-retention undo --confirm "$UNDO_PREVIEW"
```

The local owner endpoint `POST /api/archive-panel` uses the weekly archive
request shapes with a `history-` action prefix. Include `retention_days`
whenever sending `limit`. For example, submit
`{"action":"history-preview","retention_days":90,"limit":1000}`.
Use only the corresponding history action's desktop confirmation token.

## Weekly review on a stopped copy

Create a private state directory **outside** the copy and use it for one
copy only. Run the following command manually or from a scheduler. This
example cron entry runs at 09:00 on Mondays. Replace the three paths with
your own. Workbench must already be stopped on the selected copy.

```cron
0 9 * * 1 /opt/workbench/bin/proxy-workbench orphans --data /srv/offline-copy --offline-copy --weekly-review /srv/review-state
```

The first invocation prints a JSON report with a plain-language `summary`,
counts and `archive_preview`. After seven full days it issues a new report.
A changed database, annotation, source setting or eligibility decision
triggers an earlier review. An unchanged copy returns `due: false` and
`next_review_at` (Unix seconds) without a token until the interval expires.
A daily invocation also works if a weekly scheduler may run slightly early.

Each invocation checks the copy again, including when a review is not yet due.
A lock, journal, missing verified public scan within 30 days or any other
archive blocker returns exit code 2 without advancing the review time.
A successful review or early check returns 0. No eligible entries means
a null token. To recover a missed report, use `--dry-run`.

The state directory holds a lock and an atomically replaced
`orphan-weekly-v1.json` with the last review time, a snapshot digest and
two counts. Neither the file nor the output contains paths or addresses.
The token appears only in the output. Review it privately and use the
manual archive command below if you approve the selection. This mode
never archives, deletes, installs a schedule or starts a service.

## Archive or undo

The `--offline-copy` flag confirms that **you selected a stopped copy**.
Workbench cannot tell a copied folder from an original one. Keep the
original untouched. Use the actual token from the preview of that copy.

```sh
proxy-workbench orphans --data /path/to/offline-copy --offline-copy --archive --confirm ARCHIVE_PREVIEW
proxy-workbench orphans --data /path/to/offline-copy --dry-run
proxy-workbench orphans --data /path/to/offline-copy --offline-copy --restore --confirm RESTORE_PREVIEW
```

Archive moves the eligible membership rows into a dedicated archived
collection. The original origin and addition time are retained. The next
preview gives `archived`, `restorable`, `already_restored` and
`restore_preview`. Restore moves back only the rows still missing from
the public base. If a later import already re-added a row, both its new
public membership and the archived record remain untouched.

Each operation requires its own current token. The command checks the
selection again in a SQLite write transaction. A changed input or mismatched
token requires a fresh review. The archive is limited to 10,000 rows and
the command refuses a larger change instead of partially applying it.
The generic `--apply` flag always fails. Workbench installs no background task.

The operation never republishes results or removes endpoints, measurements,
source evidence or historical exports. Existing published files can still
mention archived addresses. A later collection can add the same addresses
again. **This operation does not reclaim database space or bound the size
of the history.** The `deleted` counter is always zero.

## Compact free pages into a new file

Compaction writes a verified copy into a **new standalone SQLite file** outside
`--data` using `VACUUM INTO` on a stopped, read-only immutable snapshot. It
reclaims only already-free SQLite pages (`freelist_pages > 0`) and never frees
occupied history, deletes rows, alters the source copy, runs `VACUUM` in place,
or overwrites an existing file.

```sh
proxy-workbench orphans --data /path/to/offline-copy --dry-run
proxy-workbench orphans --data /path/to/offline-copy --offline-copy --compact-into /path/to/new-copy/proxies.sqlite3 --confirm COMPACT_PREVIEW
```

The command requires `--offline-copy`, a matching `compact_preview` token from
the same unmodified copy, SQLite 3.27+ and enough free space. Choose a new
filename in an existing, private directory outside `--data`. Keep that
directory idle during compaction. The parent must support hard links and
must not be a symbolic link. If the filesystem cannot publish a complete file
without overwriting an existing one, the operation stops. Names ending in
`-wal`, `-shm` or `-journal` are reserved, including variants in uppercase.

Before issuing a preview token and again before compaction, the command
checks the required tables and geography columns for the source schema,
SQLite integrity and foreign keys. Active locks, SQLite sidecars, a
hardlinked database, triggers, virtual tables and plaintext credentials
prevent compaction. The command checks the destination
directory identity and looks for newly created files and sidecars before
staging and publication. It verifies the rebuilt database against the source,
including schema, rows, rowids and sequence counters. It also checks the
copy's integrity, foreign keys and absence of free pages. A refused operation
leaves the source and any competing destination files in place.

### Use the compacted copy

Keep the original offline directory untouched. Prepare a **new, complete
copy of that stopped directory** with only `proxies.sqlite3` replaced by
the verified compacted file. One way is to copy everything except that
single database into an empty folder before using the command above to
create the missing database there. Include hidden files, settings,
annotations, saved views, exclusions, source data, exports, access controls,
protected stores and other databases. Preserve their permissions. A database
file alone cannot restore these settings or protections. OS keychain entries
remain separate. Never transfer only the main file from a live SQLite database
or remove journal files to force the operation.

While the new directory is still offline, run `--dry-run` against it and
check the counts. Keep the untouched copy for recovery.

## Limit the active database on a stopped copy

Use `--max-active-bytes` to set the largest acceptable **working
`proxies.sqlite3` file** for this recovery point. The limit covers
all tables and indexes. The original, cold history, manifest, other
workspace files and future writes are outside the limit. Total disk
usage can increase. Repeat on a fresh stopped copy as history grows.

Choose a positive number of bytes and a new directory in a private,
idle local folder outside the copy. This example sets a 256 MiB budget
and explicitly includes [complete jobs](#include-complete-public-checks)
and superseded checks. Omit both inclusion flags to consider only
unlinked old observations of archived public addresses. Keep the same
options for both commands, including optional `--compress-cold`.

```sh
proxy-workbench orphans --data /path/to/offline-copy --offline-copy \
  --partition-into /path/to/NEW_DIR --max-active-bytes 268435456 \
  --include-completed-jobs --include-superseded-checks --compress-cold
```

With a byte limit and no confirmation this is a preview. It can build
a full partition and run a test restore in private temporary storage
beside the destination. Allow space for both operations, including
decompression. The preview leaves the source untouched and publishes
nothing. It covers **all** eligible history under the chosen flags and
90-day protection rules. It does not choose a smaller subset just
large enough to reach the limit.

| Preview `status` | What to do |
| --- | --- |
| `already_within_limit` | The current file fits. Nothing needs to move. |
| `partition_blocked` | Check `partition_blockers` and `retained_reasons`. The selection cannot move. If only free pages need reclaiming, see [compaction](#compact-free-pages-into-a-new-file). |
| `limit_unreachable` | Even after all eligible moves, the working file exceeds the budget by `over_limit_bytes`. Review protected rows and the measured `compact_database_bytes` before choosing a larger budget. |
| `ready` | Compare `database_bytes_before`, `compact_database_bytes`, `cold_database_bytes`, `eligible_jobs` and `eligible_observations`. Recovery passed. Only this status gives a `limit_preview` token. |

A successful preview exits 0 even if the limit cannot be met. To approve
a ready plan, set `LIMIT_PREVIEW` to its token and repeat the command.

```sh
proxy-workbench orphans --data /path/to/offline-copy --offline-copy \
  --partition-into /path/to/NEW_DIR --max-active-bytes 268435456 \
  --include-completed-jobs --include-superseded-checks --compress-cold \
  --confirm "$LIMIT_PREVIEW"
```

The command rebuilds and checks the exact selection, byte counts,
checksums, budget and destination before publishing. A changed plan,
oversized result or failed restore stops publication and exits 2.
On `status=applied`, keep the entire three-file set untouched and
record `source_snapshot_sha256` separately. Use the
[complete copy procedure](#use-the-compacted-copy) to put the smaller
working file into a separate workspace with its settings and sidecars.

To check the archive later, use the recorded digest. To undo, restore
the original snapshot to a new file. This recovers the history as of
that run. It cannot merge later changes. Keep earlier recovery points
for history moved in earlier runs.

```sh
proxy-workbench history-archive --partition /path/to/NEW_DIR --verify --source-sha256 "$SOURCE_SHA256"
proxy-workbench orphans --data /path/to/NEW_DIR --offline-copy --restore-partition-into /path/to/restored.sqlite3
```

### Repeating the same limit over 52 weeks

In a synthetic test, one archived address received one standalone
observation with 16 KiB of padding each week. We set a budget of
581,632 bytes after 13 weeks and continued on a separate copy of
each new working file. At weeks 26, 39 and 52 the working file
measured 552,960 bytes each time. All three restores reproduced the
logical snapshot before the corresponding move. At week 52 the three
archives held 39 observations and the working database held 13.

Run `python -m unittest -v tests.proxies.history.test_retention_limit147` to repeat
the experiment. The test allows two extra payloads beyond the initial
quarter's file size. SQLite page sizes and exact counts of bytes can
vary. This workload has a fixed input rate and no growing set of
protected entries. Other workloads can reach `limit_unreachable`.

## Partition aged archive history into cold storage

Run `orphans --partition-into` on a stopped copy to separate old observations
of archived public endpoints (`orphan-archive-v1`) from the working database.
The new directory contains a working database, cold history and a manifest.
The command leaves the original stopped copy untouched. This one-time operation
does not limit future growth. The working file may stay the same size, and
keeping all three files can use more disk space than the original.

```sh
proxy-workbench orphans --data /path/to/offline-copy --dry-run
proxy-workbench orphans --data /path/to/offline-copy --offline-copy --partition-into /path/to/NEW_DIR --confirm PARTITION_PREVIEW
```

### What can be partitioned and what stays protected

* **Fixed retention window of 90 days** — both `started_at` and
  `finished_at` must be finite timestamps older than `now - 90 * 86400`
  seconds. Records with missing, zero, future, or inverted timestamps fail
  closed for their entire key.
* **Latest record per key** — for each `(endpoint_id, access_id,
  access_revision, profile_id, profile_revision)`, the newest observation (and
  any exact timestamp ties) always remains in the main database.
* **User data and links stay intact.** Endpoints in `public-base`, user
  private collections, other archived collections, `gui-annotations.json`,
  private accesses (`mode <> 'none'` or `secret_ref IS NOT NULL`), pools,
  scope exclusions, import history, active source feeds/generations, or
  unverified provenance are never partitioned.
* **Reference checks.** Rows linked from `results`
  (`observation_id` or payload), `job_item.observation_id`, `job_event`,
  `job.scope_json`, `checkpoint`, `audit_log`, or `export_artifact` stay in place.
  JSON references are identified by fields containing `observation` in their
  name. In both supported schemas, observations referenced by
  `job_item.observation_id` or `job_event` stay protected in the main
  database and appear under `partition.retained_reasons`.
* **Public verdicts.** Each moved observation must carry a valid,
  credential-free public JSON verdict matching the endpoint's canonical address
  and anonymous `accesses` row.

### Include complete public checks

To include earlier checks on still-active public members with a newer
verified result, see the [extended v2 preview and restore procedure](retention-year.md#optional-v2-review-of-superseded-public-checks).
This wider selection requires `--include-superseded-checks` in addition
to `--include-completed-jobs`, and its own confirmation token.

By default, the command keeps observations referenced by jobs. To move
a complete old check and its dependent records together, add
`--include-completed-jobs` to **both** the preview and the operation.

~~~sh
proxy-workbench orphans --data /path/to/offline-copy --dry-run --include-completed-jobs
proxy-workbench orphans --data /path/to/offline-copy --offline-copy \
  --include-completed-jobs --partition-into /path/to/NEW_DIR --confirm PARTITION_PREVIEW
~~~

Use the new `partition_preview` value for this mode. Check
`partition.eligible_jobs` and `partition.eligible_observations`.
The two modes have different confirmation tokens even when the jobs
count is zero. The result reports `moved_jobs` and the total number of
moved observations in `moved`.

This mode accepts successful, self-contained `check` and `recheck`
jobs older than 90 days on previously archived public addresses.
`partition.eligible_rechecks` counts the rechecks included in
`partition.eligible_jobs`. The output gives their count in
`moved_rechecks`. The original job kind must agree with the first event
and the recomputed digest of the submitted queue and scope.

If one item is still protected or in use, the whole job stays.
Interactive rechecks and jobs linked to retries, schedules, idempotency
keys, active results or the latest event cursor are retained. The newest start and end times for
each observation identity are protected, including ties.

The additional records in a v2 cold file are the job, its queue items,
events and checkpoints. Moved jobs disappear from the working API's
job history. Restore into a new database to inspect the full original
history. The usual restore command detects both formats. Keep each
original three-file set together. Do not combine cold files from
different runs, even if the same working directory was used.

### Optional lossless compression of cold history

Add `--compress-cold` to **both** the preview and the partition command.
Use the resulting `partition_preview` for the same copy and flags. The
example includes whole completed jobs. Omit `--include-completed-jobs`
from both commands for observation-only history.

~~~sh
proxy-workbench orphans --data /path/to/offline-copy --dry-run \
  --include-completed-jobs --compress-cold
proxy-workbench orphans --data /path/to/offline-copy --offline-copy \
  --include-completed-jobs --compress-cold \
  --partition-into /path/to/NEW_DIR --confirm PARTITION_PREVIEW
proxy-workbench orphans --data /path/to/NEW_DIR --offline-copy \
  --restore-partition-into /path/to/restored.sqlite3
~~~

This creates a **new** three-file set. The working database stays in
plain SQLite format. The cold file is `history-cold.sqlite3.gz`, a single
gzip stream. The manifest records the byte lengths and SHA-256 digests
of both the stored stream and the original cold SQLite file. The command
checks a full decompression before publication. Compression is optional
for both v1 and v2. Keep the default uncompressed format when restoring
with an older Workbench version.

The restore command detects compression automatically. It checks free
space and expands the archive into a private temporary directory beside
the new output file. Allow extra space for the uncompressed cold database.
The decoder rejects trailing data, extra gzip streams and output beyond
the declared size. Compressed partitions support up to **1 GiB of
uncompressed cold data**. If the file exceeds this limit or compression
saves no space, create a fresh preview without `--compress-cold`.

`cold_database_bytes` gives the stored size. For compressed output,
`uncompressed_cold_bytes` and `cold_bytes_saved` describe the cold file
alone. In one small synthetic test with 23 completed jobs the cold file
fell from 155,648 to 17,170 bytes. Both copies restored the same snapshot.
Savings depend on the data. Compression does not encrypt the archive,
change the working database or reduce the size of earlier partitions.

### Output structure and pre-publication checks

`NEW_DIR` must not exist beforehand (an existing file, empty directory,
non-empty directory, or symbolic link is refused). Before publishing `NEW_DIR`,
the command verifies the following files.

1. `proxies.sqlite3` — a compacted working database in the original schema
   (v20 or v21) with zero free pages, intact foreign keys, identical tables
   outside the selected history (including rowids and sequence counters)
   and preserved rowids for the retained observations.
2. `history-cold.sqlite3` (or its verified gzip copy) — an autonomous SQLite archive (`application_id`
   `0x50574248`, `user_version` `1` or `2`) storing `cold_observations` with exact
   `source_rowid` values and `cold_meta` integrity digests.
3. `partition-manifest.json` — sizes, SHA-256 checksums, observation counts,
   row-level digests, and the original `source_snapshot_sha256` (with zero
   proxy addresses, endpoint IDs, notes, URLs, secret references, or paths).

Both partition formats record the source schema in the manifest and in
the `main_schema_version` entry of `cold_meta`. For v21, each measurement retains
`exit_ip`, `exit_country`, `exit_country_source` and `exit_country_at`.
The working database keeps `endpoints.hosting_basis` and `pools.quota_basis`.
Verifying or restoring a v20 partition keeps the original schema. Upgrade a
separate working copy if you need to use the new columns.

A streaming disjoint-merge check confirms that `proxies.sqlite3` and
the uncompressed cold database reconstruct the exact original `observations` table
(including every `rowid` and SQLite value type) and that exactly the confirmed
IDs move. For v2 the command also compares every selected job row and
performs a trial restoration in private temporary storage. The full
logical snapshot must match before publication. Use a private, idle parent directory. Publication requires an atomic
directory rename that refuses existing destinations. Unsupported systems
fail without publishing a partial set. Keep both databases private. They
contain addresses and measurement records. The checksums detect damage but
cannot authenticate a partition supplied by someone else.

On Windows, choose an ordinary writable directory for the partition and
the restored database. Workbench rejects directory junctions. It flushes
each new file to disk before publication. If a flush fails, the operation
stops and leaves the original database in place.

### Use the working copy and restore full history

Keep `NEW_DIR` untouched if you want to verify or restore the partition later.
Follow [the complete copy procedure](#use-the-compacted-copy) with
`NEW_DIR/proxies.sqlite3` to prepare a separate working directory. Opening
the partition itself in Workbench may change its files and invalidate the
checksums. Restoring the partition recovers the original snapshot only.
It cannot merge changes made later in another working copy.

Run the following command to reconstruct the original schema, rows, rowids
and sequence counters in a new standalone file. SQLite page layout and file
bytes may differ. The command leaves `NEW_DIR` untouched.

```sh
proxy-workbench orphans --data /path/to/NEW_DIR --offline-copy --restore-partition-into /path/to/restored.sqlite3
```

The restore checks `partition-manifest.json`, both SQLite files, checksums,
`cold_meta`, zero overlapping rowids/IDs, integrity, foreign keys, zero free
pages, and the full `source_snapshot_sha256` before publishing the new file.

## Disk usage over time

Archiving a public membership leaves related measurements in the database.
See the [52-week storage experiment](retention-year.md) for measured file
growth, protected entries and recovery checks on synthetic workspaces.
