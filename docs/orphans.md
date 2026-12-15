# Review unlisted addresses on an offline copy

Use a complete, independent copy of a stopped Workbench data directory.
Stop Workbench, workers, schedulers and containers sharing that copy. Keep
the database, annotations and source settings together. Do not remove
files to make a review pass.

## Preview

```sh
python -m proxy_workbench.orphans --data /path/to/offline-copy --dry-run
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

## Archive or undo

The `--offline-copy` flag confirms that **you selected a stopped copy**.
Workbench cannot tell a copied folder from an original one. Keep the
original untouched. Use the actual token from the preview of that copy.

```sh
python -m proxy_workbench.orphans --data /path/to/offline-copy --offline-copy --archive --confirm ARCHIVE_PREVIEW
python -m proxy_workbench.orphans --data /path/to/offline-copy --dry-run
python -m proxy_workbench.orphans --data /path/to/offline-copy --offline-copy --restore --confirm RESTORE_PREVIEW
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
