# Private storage and recovery

**System storage** keeps account metadata in `personal.sqlite3` and resolves opaque references through a supported OS keyring. A database copy alone cannot recover the credentials. **This session only** keeps the list and credentials in memory. Both are separate from the public scan database.

**Encrypted file** stores the complete private index and required credentials in `personal.pwv`. The running application keeps an unlocked copy in memory until lock or exit. The passphrase is never stored by the application. Protect access to the computer while the file is unlocked. Closing a tab leaves the desktop process running. A separate local program can imitate browser requests.

The version-one file uses [AES-GCM](https://cryptography.io/en/latest/hazmat/primitives/aead/) with a 256-bit key, random 96-bit nonce for each save and an authenticated format header. A random 16-byte salt accompanies the file. The key is derived with scrypt using N = 32,768, r = 8, p = 3, one of the [OWASP scrypt configurations](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html#scrypt). The file size limit is 64 MiB. A failed authentication never creates a replacement. A save writes ciphertext to a temporary file in the same directory and checks for changes before and after replacement. Avoid editing or synchronizing this local file while it is unlocked.

Lock the file before copying it to a separate backup location. Restore only with the app closed and preserve the existing copy. Open **Sources → Encrypted file** and unlock the restored file. If the passphrase is lost, obtain the credentials again from the provider. Downloaded exports that contain passwords are plaintext.

## Move to another computer

Quit the app and copy the whole data folder yourself, for a move or as a safety copy before an update. Only this copy has everything: results, settings, your VPN links, own servers and saved proxies.

| System | Data folder |
| --- | --- |
| Windows | `%LOCALAPPDATA%\proxy-workbench` |
| macOS | `~/Library/Application Support/proxy-workbench` |
| Linux | `~/.local/share/proxy-workbench` |

If you chose another folder, `proxy-workbench --print-paths` shows it. With the Windows files the command is `proxy-workbench-cli --print-paths`. On the new computer, put the folder in the place for its system before the first start.

- The built-in copy, **How it works → Move the data folder**, does not include your VPN links, own servers and saved proxies.
- Logins kept in **System storage** stay in the old computer. Enter them again, or keep them in an [encrypted file](../proxies/personal.md#open-an-encrypted-file) before you copy.
- The folder contains links and passwords. Keep the copy private.

## Workbench database backups

**Source checkout.** Schema 21 adds six optional fields for endpoint hosting
evidence, measured exit geography and the pool quota unit. On first opening
an existing schema 20 workspace, Workbench verifies a pre-migration backup.
Keep that backup and the matching older application together. Do not open
the upgraded file in an older build or edit the version number manually.

**After 3.2.0, from source.** An upgrade can safely repeat the last
migration already recorded by an older build. Its existing migration
journal entry retains the original date, application version and backup
path. New migrations record the new backup. A missing entry for the
starting version is filled during the upgrade.

**Concurrent startup from source.** If several Workbench processes start
with the same local data folder, one creates or upgrades the database.
The others wait up to 60 seconds and then check the schema again. A new
installation needs no backup. A successful upgrade takes one verified
snapshot of the original database. If a process times out, let the first
startup finish and retry. There is no startup lock file to remove.

After an interrupted upgrade, keep the original backup. The next startup
checks the last committed version and can take another snapshot before
continuing. Close Workbench before replacing or moving a database.

To [try an upgrade before opening the original](doctor.md#plan-an-upgrade-of-a-stopped-database),
run `doctor --migration-plan --data ./work` from the new version while the
profile is stopped. For a full rehearsal of the database upgrade, add
`--rehearse-in ./private` with an existing private directory outside the
profile. The trial copy and its backup are unencrypted.

For a separate trial of the whole application, copy the source checkout without its data or
environment and [start it](guide.md#start-from-source-after-an-update)
with an explicit new private `--data` directory. Changing only `HOME`
does not redirect a source checkout's usual `data/` directory.

Existing measurements keep their original verdicts. The four new observation
fields remain empty for them. A present-day database cannot establish what an
old measurement showed. Existing valid pool policies supply their count unit.
The [history archive](../development/orphans.md) supports both versions and retains original
fields when restoring a version 20 transfer into an upgraded workspace.
A new scan can record an exit IP already present in the judge response in a
separate database column. Keep the workspace, its backups and archives private.

An ordinary Workbench backup copies the scan database. Keep your encrypted
file separate. A checksum confirms the contents of a copy, but old copies
can still contain sensitive fields.

Before copying or applying a restore, Workbench checks the saved rows for
recognizable credentials. This includes device subscription tokens, personal
Base64 device lists containing logins and passwords, and WireGuard private
and preshared keys. If detected, the operation stops before writing the
destination database. Keep the original private. Remove the sensitive values
from the source using the owning application and create a fresh backup.
Revoke exposed subscription links and replace compromised credentials.

Opaque references, public keys, masked values and device lists without
credentials can still be copied. These files can contain private addresses
and notes. Review them before sharing. The check cannot recognize every
secret in free text or arbitrary binary data.

### Copy a workspace in Desktop

**After 3.2.0, from source.** Open **How it works → Move the data folder** when
no operation is running. Use this for a separate local copy on the same
computer. For a move, [copy the whole folder yourself](#move-to-another-computer).
Keep the destination private. A database can contain addresses,
local paths and account references.

1. Choose a new folder or an existing empty one. Select **Preview**.
   Review the full destination, the source size and the number of
   staged TXT parts. The estimate excludes space for a second copy of
   the database and temporary files. No data has been copied yet.
2. Select **Move**. Changing the destination clears the preview. If a
   writer changes the source, review the data again. Do not edit the
   destination while the copy is running.
3. Check the destination, verified backup path and SHA-256 shown in the
   panel. Keep the backup and its manifest together. For an independent
   audit, run `proxy-workbench backup verify --all --data NEW_FOLDER --json`.
4. Desktop continues to use the original folder. Quit before opening
   the new folder as a separate workspace. Do not run both copies of a
   schedule or resume the same paused job in both places.

The copy includes the rebuilt database, settings, saved views, denylist,
and the saved targets and sources when present. It includes the
credential-free TXT parts recorded by completed [local import jobs](../automation/api.md#check-a-large-local-list).
Each part must still match its recorded size, checksum and access rules.
Missing or altered inputs stop the copy. Unregistered files in `run-inputs`
are excluded. The backup under `backups/` contains just the database
snapshot and its manifest. Keep the copied inputs for recovering jobs.

The system keyring, `personal.sqlite3`, `personal.pwv` and the folder
`unblock` with your VPN links, own servers and saved proxies stay in the
original location. Keep a separate backup of your [encrypted file](../proxies/personal.md#open-an-encrypted-file).
Use [workspace transfer](workspace-transfer.md) to review other transfer
options. An old API import entry recording a refusal to accept passwords
can now be backed up. Actual plaintext credentials still block copying.

The Desktop endpoint `POST /api/maintenance/data-path` returns
`review_sha256` with a usable preview. Submit it with the same `target`
and `apply: true`. The response includes `target_path`, `backup_path`,
`backup_sha256`, `verified` and `staged_inputs`. No change of the active
folder is requested by this operation.

### Verify every local database backup

**Source checkout.** Close Workbench and point `--data` at the workspace
that contains `backups`. You can use a read-only copy of the workspace
even if the live database is missing or damaged.

```sh
python -m proxy_workbench backup verify --all --data ./work --json
```

Omit `--json` for a readable list. The command applies the recovery checks
below to every local pair, including older copies. It checks each
`*.manifest.json` against its adjacent file and reports orphaned `.bak`
files too. It never opens the live database or creates a workspace, lock,
SQLite journal or restore target. Use a direct local path without links.

- `checked` counts all entries, including incomplete pairs.
- `verified` lists usable copies by descending manifest time, with ties
  resolved by filename. Identical copies are verified independently.
  `duplicate_of` names the first verified file with the same SHA-256.
- `skipped` gives a reason for each rejected pair. Unsafe names are hidden.
- `selected` identifies the newest usable copy or is `null` if none passed.

Exit status **0** means at least one copy was found and all passed. Status
**2** means a pair failed, the directory was unavailable or no backups
were found. A failed audit can still identify a usable copy. Review the
reasons before starting a separate recovery preview. For a time limit,
use `--last-good --before` as described below.

### Compare backups after an accidental deletion

A newer backup can pass every check after a list was deleted. Compare the
saved counts before choosing a copy. Keep the workspace and its backup
folder in place.

**Desktop, after 3.2.0 from source.** Open **How it works → Local database
backups**. Opening the panel or choosing **Refresh** reads the local
inventory without scanning database rows.

1. Choose **Verify and compare**. Workbench checks each local backup and
   its adjacent manifest. The table shows verified copies newest first,
   with local creation time, schema version, the four counts below and a
   SHA-256 prefix. Zero means no matching entries. A dash means the table
   is absent. Skipped files appear separately with reasons. A checksum
   mismatch means the file differs from its manifest. Keep damaged pairs
   separate and choose another verified row.
2. Select the row from before the deletion. Check the source filename in
   the selector, especially for identical copies. Enter a folder that
   does not yet exist outside the workspace. Choose **Preview** and
   review the destination and full backup SHA-256. Leave space for a
   temporary copy and a rebuilt database.
3. Choose **Restore** to confirm. Desktop checks the exact file, manifest
   and destination again before publishing the database. If the file
   changed, compare and preview again. Editing the source manually leaves
   the comparison selection. Changing the destination clears approval.
   The original workspace remains active. Quit Desktop before opening
   the recovered folder separately and checking the missing data.

**Command line, from source.** Close Workbench and run the following
command to compare the same counts offline.

```sh
python -m proxy_workbench backup verify --all --counts --data ./work
```

The report shows verified copies newest first, with their UTC creation
times and full file SHA-256 values. Names, addresses and paths are omitted.
Add `--json` to read `verified[].counts`. A dash (`null` in JSON) means
the schema lacks the table. Zero means the table exists and has no
matching rows.

| Field | What the copy contains |
| --- | --- |
| `private_lists` | All private lists, including archived lists |
| `private_entries` | Entries in those lists. An address in two lists counts twice |
| `profiles` | All saved profile rows |
| `schedules` | All schedules, including disabled ones |

These counts cover the Workbench database only. Back up your separate
credential store as described above. Equal counts can hide different
contents. Check the restored data before using it.

If the newest copy has zero entries, find a row with the expected counts.
Replace `FILE_SHA256` with that row's complete `sha256`. Choose a new
folder outside the workspace. Check both folder arguments yourself
because this report also omits paths.

```sh
python -m proxy_workbench backup preview --backup-sha256 FILE_SHA256 --data ./work --to-data ./recovered --json
```

Review `selected.counts` and available space. Keep the same arguments
and replace `PLAN_SHA256` with the preview's separate `restore_sha256`.

```sh
python -m proxy_workbench backup restore --backup-sha256 FILE_SHA256 --data ./work --to-data ./recovered --apply --confirm-restore PLAN_SHA256
```

Do not combine this selector with `--last-good` or `--before`.
Only verified local files matching the chosen digest qualify. For identical
files, the newest usable pair wins, with ties resolved by filename.
Further verified copies have `duplicate: true` in the comparison.
If the chosen pair changes, preview again. If no match passes verification,
the command exits with status 2 and `no_matching_backup`. A different
digest is never substituted. The final check and publication into a new
folder follow the same steps as last-good recovery below.

### Verify an existing restore

**Source checkout, after 3.2.0.** If the final response was lost, leave
the recovered folder in place. Check it before opening it as a workspace.
Keep both databases idle. This check is for a database restored from a
verified local backup with **Verify and compare**, `--backup-sha256` or
`--last-good`.

In **How it works → Local database backups**, choose **Verify and compare**.
Select the exact original row and enter the existing destination in **Target
folder**. Choose **Verify restored database**. The panel displays the backup
and restored SHA-256 separately, just as it does after a successful restore.
Changing the selection or destination clears the result and any approval.

For the CLI, use `selected.sha256` and `selected.pair_id` from the original
preview. If needed, find the row again with
`backup verify --all --data ./work --json`. Copies with identical bytes
have distinct pair IDs. The restore plan digest is a separate value.

```sh
python -m proxy_workbench backup verify-restore --data ./work --to-data ./recovered --backup-sha256 FILE_SHA256 --pair-id PAIR_ID --json
```

| JSON `status` | Exit | Meaning |
| --- | --- | --- |
| `match` | 0 | Both files pass their own manifests. The SQLite schema, rows, row identifiers and sequence counters agree. |
| `different` | 2 | Both files pass their own manifests, but their contents differ. Keep both and review changes separately. |
| `unconfirmed` | 2 | Check the selection, paths, manifests and SQLite journals. Keep both folders intact. |

SQLite may rebuild pages with `VACUUM INTO`, so `backup_sha256` and
`restored_sha256` can differ even on a match. An unavailable hash is
`null`. The check only reads the two local pairs and never opens the
active database. It requires the original paths, independent files and
no WAL, shared memory or rollback journal alongside either file. Do not
remove journals to force a match. A match confirms the current snapshots.
File origin and separate credential stores are outside this check.
No result triggers a retry, repair or switch of workspace.

### Recover the last good database backup

**Source checkout.** If the newest technical backup is damaged, close other
Workbench processes. Run these commands from a terminal even if the GUI
cannot start. Point `--data` at the workspace containing the `backups`
folder. The live database can be missing or damaged. Recovery reads the
local backup pairs without creating the workspace, opening the live database
or writing a lock file. A read-only copy of the workspace also works.
Choose a new folder outside that workspace.

```sh
python -m proxy_workbench backup list --last-good --data ./work
python -m proxy_workbench backup verify --last-good --data ./work
python -m proxy_workbench backup preview --last-good --data ./work --to-data ./recovered --json
```

With `--last-good`, each command checks local backups in descending manifest
time order, breaking ties by filename. It stops at the first usable copy.
The report lists rejected entries in `skipped`. Missing or unreadable pairs
are reported separately because their dates can be unavailable. Linked
files, pending journals, size or SHA-256 mismatches, failed SQLite or foreign
key checks, missing required tables, keys or columns, incompatible versions
and detected plaintext credentials prevent selection. A manifest that
changes during the read appears in `skipped` as `invalid_manifest`. An
empty journal that is a link or a Windows reparse point also blocks the
pair. Keep backup files and their manifests together in an idle folder.
The path recorded inside a manifest cannot redirect recovery outside the
local folder. If no copy qualifies, the command exits with status 2.

Review `selected`, `skipped` and `target_path`. If a recent pair is
unreadable, check its permissions before accepting an older copy. The
preview reports `required_bytes` and `available_bytes` on the destination
volume. On SQLite 3.27 and newer, allow room for a private snapshot and
the rebuilt database, usually a little more than twice the backup size.
Older SQLite may need room for two additional copies. If space is short,
the command exits with status 2 and `insufficient_space`. Free space or
choose another volume and preview again.

Replace `PLAN_SHA256` below with the complete `restore_sha256` from the
preview. The file checksum alone cannot confirm a restore.

```sh
python -m proxy_workbench backup restore --last-good --data ./work --to-data ./recovered --apply --confirm-restore PLAN_SHA256
```

Keep `--last-good` on both commands. Plain `backup restore` copies the live
database. Recovery checks the selection again and requires a fresh preview
if the selected file, its manifest or the destination changes. An existing
destination, even an empty folder, is refused. The verified database and its
manifest appear together in one exclusive rename.

**Recover from an accidental edit.** A backup made after the edit can pass
every integrity check. If you know when the incident happened, use
`--before YYYY-MM-DDTHH:MM:SSZ` with `--last-good` on `list`, `verify`,
`preview` and `restore`. Convert the incident time to UTC and include the
final `Z`. For example, to recover the newest verified backup from before
14:30 UTC on 15 December 2026, preview and then use that preview's digest.

```sh
python -m proxy_workbench backup preview --last-good --before 2026-12-15T14:30:00Z --data ./work --to-data ./recovered --json
python -m proxy_workbench backup restore --last-good --before 2026-12-15T14:30:00Z --data ./work --to-data ./recovered --apply --confirm-restore PLAN_SHA256
```

Check `before_utc` in the report. Only manifest `created_at` times strictly
earlier than the cutoff qualify. Copies at that instant or later appear
in `skipped` with `at_or_after_cutoff`. If no earlier copy passes verification,
the command exits with status 2. Keep the same cutoff when applying the plan.
Changing or removing it requires a new preview even if the same file wins.
Review the recovered data for any later changes you need to reapply.

If recovery stops before reporting success, check whether the destination
exists. If it is absent, repeat the preview and restore. If it exists,
[verify the existing restore](#verify-an-existing-restore) first. Preserve
it and use another new destination for any retry. A leftover
`.pwb-recovery-*` directory can contain private data. Leave it separate
from `backups`. Workbench never resumes an interrupted copy from it.

After verification, open the recovered workspace with
`python -m proxy_workbench --data ./recovered`. Your original workspace
stays in place. Reconnect the separate credential store if needed.

### Deleted rows and recovery space

On SQLite 3.27 and newer, a regular backup rebuilds the live data with
`VACUUM INTO`. A direct restore can also read a legacy file whose free pages
still hold deleted values. Workbench keeps the same read snapshot during
inspection and recovery, including when a WAL writer commits later.

Recovery uses a private temporary directory on the destination volume. Keep
space for a full physical snapshot plus a rebuilt database. Older SQLite
versions may need extra space for a rollback journal and indexes. Workbench
checks the available space first and compares the rebuilt schema, row data,
row identifiers and sequence counters before publishing. A mismatch stops
recovery. The source database and its deletion settings stay unchanged.

Temporary files are removed on normal completion and handled failures.
After a crash, treat any leftover `.pwb-snapshot-*` directory as private.
A raw intermediate copy can still contain deleted values. Rebuilding the
destination does not erase existing backups, source pages or WAL history.

## Dependency review

| Package | Version tested with pip | Relationship and evidence | Verification |
| --- | --- | --- | --- |
| [cryptography](https://pypi.org/project/cryptography/51.0.1/) | 51.0.1 | Direct, pinned in requirements and project metadata | Create, save, reopen, reject a damaged file and recover after an interrupted write |
| cffi | 2.1.1 | Transitive requirement of the tested CPython wheel | Import the packaged cipher and run the installed application |
| pycparser | 3.12 | Transitive requirement of the tested cffi wheel | Install the wheel with dependencies into a clean environment |

The transitive versions reflect the local macOS build. They can differ on other platforms. No advisory report was supplied for this change. Packaging tests check compatibility for this build. Vulnerability assessment remains separate. If an upgrade fails to open existing files, stop rollout, keep a copy of the ciphertext and retry with the previous compatible build.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
