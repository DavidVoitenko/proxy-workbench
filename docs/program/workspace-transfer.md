# Offline encrypted workspace transfer

Move portable Proxy Workbench settings, collections, saved views, and the
sealed `personal.pwv` vault between **stopped** instances using a single
encrypted archive file, without cloud services or background listeners.

## Move a workspace

1. Close Workbench, workers, schedulers and containers sharing the source.
   Keep the source intact. Choose a new archive outside the source directory.
2. Run `pack` and keep its `artifact_sha256` separately. Read the omission
   codes and warnings before moving the encrypted file.
3. On the other machine, compare the digest with the one from the first
   computer. Run `preview`, then confirm that same digest for `restore`.
   Use a new directory name in a private local folder. Even an empty
   existing directory is refused.
4. **Source checkout.** Before first launch, run `verify` with the original
   archive and digest. If you transferred `personal.pwv`, add [`--check-vault`](#check-the-restored-personal-vault).
   Leave the destination closed until the check finishes.

```sh
python -m proxy_workbench.workspace_transfer pack --source ./stopped-data --output ./move.pwbws --confirm
python -m proxy_workbench.workspace_transfer preview --bundle ./move.pwbws --expected-sha256 "$DIGEST"
python -m proxy_workbench.workspace_transfer restore --bundle ./move.pwbws --target ./new-data --confirm-sha256 "$DIGEST"
```

Set `DIGEST` to the 64 hexadecimal characters printed on the source
computer. CLI reports contain counts and known omission codes. Private
names, addresses, arbitrary filenames and notes stay out of these reports.
A warning about a missing or archived collection means the link needs review
before use. After verification, open the workspace, unlock the vault if
present and recheck proxies on the destination network before using them.

Use a separate transfer passphrase of 12 to 1,024 characters. The prompt hides
it. Automation can supply one line through a protected noninteractive pipe
with `--passphrase-stdin`, except when using `--check-vault`. Never pass a
password as a command argument.

## Verify a restored workspace

**Source checkout.** If the terminal closed or `restore` lost its response
after the final rename, the destination may already be complete. Keep the
original and the archive. Stop all instances and run the same check as for
a normal restore, using the transfer passphrase and the digest from `pack`.

```sh
python -m proxy_workbench.workspace_transfer verify --bundle ./move.pwbws --target ./new-data --expected-sha256 "$DIGEST"
```

- Exit 0 with `"match": true` and an empty `differences` list confirms the
  portable contents at the time of the check. It cannot establish when the
  folder was created or whether a disk flush survived a power loss.
- Exit 1 with `workspace_mismatch` lists differences by component. A portable
  file can be `missing`, `extra`, `changed` or `invalid`. For collections, links
  (`memberships`) and saved views, the report counts missing, extra and
  changed records by stable ID. A moved link counts as one missing and one
  extra link. Views also report changes in relative order. No private names,
  IDs, addresses, settings values or vault contents appear.
- Other refusals give no confirmation. Check the original digest and
  passphrase, close active writers and keep both paths stable. The database
  must have the current restored schema, even for an archive made on
  schema 20. A missing target gives `target_missing`. For a fresh restore,
  choose an unused directory and keep the existing one for comparison.

Verification reads the existing directory without writing or starting
services. It checks JSON values independently of whitespace and object key
order, including the reset `watch` value. It checks the denylist file and
sealed vault byte for byte. It compares collection records and links,
including their endpoints, independently of SQLite page layout. It ignores
excluded data such as logs and measurement history. The same lock, sidecar
and unfinished-write checks as for export apply. By default a match confirms
only the sealed bytes of the vault. Neither mode tests network reachability
or the safety of unrelated files.

### Check the restored personal vault

Before starting Desktop or removing any backup, run this in a local
terminal on macOS, Linux or Windows. Keep the source and archive intact.

```sh
python -m proxy_workbench.workspace_transfer verify --bundle ./move.pwbws --target ./new-data --expected-sha256 "$DIGEST" --check-vault
```

Enter the transfer passphrase first. Only after the archive and restored
workspace match will you be asked once for the current personal vault
passphrase. Both prompts hide input. This mode refuses redirected input
and `--passphrase-stdin`.

Look for exit 0, `"match": true` and `"vault_verified": true`. Workbench
opens the restored file in memory, checks its private SQLite database and
the links between personal records, provider accounts and stored secrets,
then closes it. It does not save changes, print private records, access
the OS keychain or test credentials against any service.

If the transfer contains no vault, the check stops with `vault_missing`.
If the passphrase is wrong, the vault is damaged or its records disagree,
the check returns `vault_check_failed`. Keep both copies and the archive
until you can verify the restored vault. A successful ordinary `verify`
alone cannot confirm that it opens.

## Scope

**Source checkout.** Encrypted transfers created on schema 20 can restore
their collections and memberships into a new schema 21 workspace.
The same field allowlist, checksum and secret checks apply. The original
workspace is left unchanged. Measured exits, provider estimates, pool
rules and check history are outside this portable archive. For a full
database copy use [backup and recovery](storage.md#workbench-database-backups).

| Component | Status | Details |
| --- | --- | --- |
| `gui-settings.json` (v3) & `denylist.txt` | Transferred | Validated before export. `watch` is reset to `0` and reported in `omitted_fields` so no polling starts automatically. |
| `gui-views.json` | Transferred | Preserves view IDs, names, columns, timestamps, and portable filters. Rejects `note_q` and unknown filters. |
| `proxies.sqlite3` collections & memberships | Transferred | Preserves stable collection IDs, names, kinds, archived state, revisions, and credential-free endpoints (`host:port` / `scheme://host:port`). |
| `personal.pwv` | Transferred (opaque) | Copied as an opaque encrypted container with size and SHA-256 verification. Use `verify --check-vault` to test opening the restored copy. |
| `personal.sqlite3`, `gateway-password.json`, OS keychain, API tokens | Excluded | Excluded and reported in `excluded_files` / `excluded_database_tables`. |
| Measurements, network admission, GeoIP/ASN | Excluded | `results`, `observations`, unreferenced endpoints, and GeoIP/ASN/provider columns are omitted. Re-check on the destination network. |
| Active services, schedules, pools, listeners | Excluded | `schedules`, `pools`, `gui-schedules.json`, `gui-gateway.json`, and `job*` tables are excluded. Nothing is started. |
| Logs, runtime state, exports, backups, annotations | Excluded | Known skipped files appear in `excluded_files`. Lock files are never copied. |

If `denylist.txt` differs from the list in settings, the export preserves
rules from both lists and reports `denylist_sidecar_differs`. Repeated
identical lines appear only once. Check filters relying on local marks.

**The personal vault stays sealed on disk.** The transfer checks its header,
size and byte identity. Only unlocking it with its original password can
verify the inner encrypted content. Any private account metadata or history already
sealed inside travels with it. The exclusion of measurements applies to the
main database. Keep the original until the restored vault opens successfully.

## Refusals and storage

- Export checks existing GUI, desktop, worker, settings and scheduler locks,
  the desktop socket and unfinished writes. Any WAL, SHM or rollback journal
  beside the main or personal SQLite database blocks export, even when empty.
  A read-only session can leave empty sidecars. Do not remove them to force
  a transfer. Use a clean, closed workspace. The main database is read with
  `mode=ro&immutable=1`.
- Workbench uses the existing scrypt parameters (`n=2**15, r=8, p=3`) and
  AES-256-GCM with a fresh 16-byte salt, 12-byte nonce and authenticated header.
  Credentials are screened by recognizable patterns. Review custom URLs and
  free text yourself before transfer.
- The archive requires hard-link support. Restoration builds a new database
  in memory and writes files exclusively in a private staging directory.
  The final directory appears through one atomic rename without replacement.
  Keep both parent directories idle and private. Use a filesystem that
  supports these operations. POSIX permissions are `0700` for directories
  and `0600` for files. A crash or competing writer can leave staging files.
- Windows can update the modification time as a file closes. In this case
  Workbench rechecks the staged file against the original SHA-256 before
  publishing the archive or restored workspace.
- Size limits are 8 MiB each for settings and views, 2 MiB for the denylist,
  16 MiB for the manifest, 64 MiB for the sealed vault and 256 MiB for the
  source database. The portable subset supports up to 1,000 collections,
  100,000 distinct endpoints, 200,000 memberships and 1,000 views.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
