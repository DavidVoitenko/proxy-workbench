# Inspect unlisted addresses

This command reports counts only. Stop Workbench, its workers and any containers sharing the database before running it. Use a closed data directory containing `proxies.sqlite3`, or a complete offline copy. A matching `gui-annotations.json` is needed to recognise saved marks.

```sh
python -m proxy_workbench.orphans --data /path/to/offline-data --dry-run
```

The `--data` argument is mandatory. The command never selects the default installation. Omitting `--dry-run` gives the same read-only report. Exit code 0 means the report completed. Exit code 2 means the command was refused or failed. If the folder is locked or has a SQLite journal, WAL or shared-memory file, close all services cleanly and retry. Never remove these files to force an inspection.

## Reading the JSON

* `total` counts endpoint rows. `outside_collections` counts those without a current membership, including addresses still needed elsewhere.
* `groups` counts each address once, using the first matching reason. Missing groups contain zero addresses. The order is collection membership (including archived collections), annotation, access record, pool, job, measurement, source reference, import history, scope exclusion and legacy candidate. In particular, addresses removed by a replace import can still be needed to restore a list.
* The remaining rows are grouped by their recorded `last_seen_at`. Only timestamps strictly older than 30 days enter `unlinked_last_seen_over_30d`. Missing, invalid and future timestamps go into `unlinked_age_unknown`. The time a row was last updated does not establish when a source stopped listing it.
* `latest_measurement_at` is the latest recorded result or completed observation, in Unix seconds. A missing or old timestamp adds `no_recorded_check_in_last_30_days` to `blockers`. Recent activity elsewhere cannot prove that an individual address has failed for 14 days.

## Why deletion is unavailable

Schema v20 keeps check history in results and observations. Both are protected. An endpoint without either record could be untested or have lost its earlier history. Its original owner is also unknown once links have been removed. The report does not inspect private vaults, historical exports or every free-form record. The unlinked groups are counts for investigation, never a list of safe deletions.

The command rejects `--apply` before opening the database. It cannot change a pool, archive a row or delete a file. Both `eligible` and `deleted` remain zero. No background cleanup, backup or restore job runs.
