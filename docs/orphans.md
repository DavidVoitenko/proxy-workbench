# Review unlisted addresses on an offline copy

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
index or a database other than Workbench schema v20. Exit code 0 means the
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
  within 30 days. They must match the same profile revision, network,
  collection and anonymous access. A success, conflicting timestamp,
  unverified check, site refusal or device outage interrupts the evidence.
  A timeout alone cannot qualify.
* Saved marks, private credentials, other memberships (including archived
  collections), pool references, existing exclusions and import history
  protect entries. An unfinished job, a personal store that the command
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
The generic `--apply` flag always fails. No weekly or background task runs.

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
checks the required v20 tables, SQLite integrity and foreign keys. Active
locks, SQLite sidecars, a hardlinked database, triggers, virtual tables and
plaintext credentials prevent compaction. The command checks the destination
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
