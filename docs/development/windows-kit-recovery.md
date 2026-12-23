# Recover a signed Windows kit with the console EXE

**After 3.2.0, in a newly built Windows x64 CLI.** Keep a separate,
independently trusted `proxy-workbench-cli.exe` in a private local folder.
It includes Python and runs the four maintenance commands before opening
its own profile. The [source commands](../program/portable.md#upgrade-a-signed-windows-kit-and-keep-the-previous-copy)
remain available. This feature does not imply a signed release is available.

## Prepare the tool and the records

- Use an ordinary Windows account, Windows PowerShell and the Windows SDK's
  **x64 SignTool**. Use absolute paths on fixed local NTFS drives and
  private folders owned by your account. Choose a new destination under
  an existing private parent for each copy.
- Independently verify the tool **before running it**. Never launch an
  executable from a damaged installation or an unverified ZIP for recovery.
  The tool and both programs in each kit must have timestamped Authenticode
  signatures from the same publisher. Windows may contact certificate
  services. The commands take local files and do not download releases.
- Quit Desktop and stop all workers and writers. Keep the original marked
  `-portable-kit.zip` with its exact name. For recovery, keep the backup
  folder intact. Obtain each SHA-256 and the publisher's 40-digit certificate
  thumbprint from independent trusted records.

Set the paths and replace the example values in PowerShell. Use
`portable-kit` as the first argument. Help needs no profile or signing tools.

```powershell
$tool = 'C:\Private\Tools\proxy-workbench-cli.exe'
& $tool portable-kit --help
& $tool portable-kit backup --help

$oldZip = 'C:\Private\proxy-workbench-3.1.0-windows-x64-portable-kit.zip'
$oldHash = 'OLD_ZIP_SHA256'
$publisher = 'CERTIFICATE_THUMBPRINT'
$trust = @('--sha256', $oldHash, '--publisher', $publisher)
```

For each action that makes a copy, read the JSON preview before confirming.
Check the paths, version, publisher, database schema and profile size. Use
only that preview's `plan_id` for the same command. Wait for exit 0 and
`status` equal to `ready`. Each copy appears in a new folder, leaving
the source in place.

## Back up before upgrading

A backup needs an initialized, recognized portable profile and a valid
Workbench database. The current programs, README and marker must match
the original ZIP.

```powershell
$backup = @('backup', $oldZip, '--current', 'C:\Private\Current', '--into', 'D:\Safe\Before')
& $tool portable-kit @backup @trust
```

Check `backup_archive` and confirm with the ID from this preview.

```powershell
& $tool portable-kit @backup @trust --confirm BACKUP_PLAN_ID
```

**Save the returned `backup_id`, ZIP SHA-256 and publisher thumbprint
separately.** Keep the original ZIP sealed alongside the copied data,
cache and logs. A backup can include private credentials and has no extra
encryption. Runtime locks are omitted.

## Upgrade and keep the previous copy

Supply the newer kit's trusted digest too. Preview checks both ZIPs and
the current programs. Confirmation checks the staged GUI and CLI before
copying data.

```powershell
$upgrade = @(
  'upgrade', 'C:\Private\proxy-workbench-3.2.0-windows-x64-portable-kit.zip',
  '--sha256', 'NEW_ZIP_SHA256', '--publisher', $publisher,
  '--current', 'C:\Private\Current', '--current-kit', $oldZip,
  '--current-sha256', $oldHash, '--into', 'C:\Private\Next'
)
& $tool portable-kit @upgrade
```

Check both versions, `launch` and `rollback` before confirming.

```powershell
& $tool portable-kit @upgrade --confirm UPGRADE_PLAN_ID
```

After `ready`, check the [new paths and profiles](../program/portable.md#upgrade-a-signed-windows-kit-and-keep-the-previous-copy).
To roll back, quit the new copy and its workers, then open the old GUI
at `rollback`. Changes made in the new folder stay there.

## Restore and check before first launch

Use the trusted tool and the three saved records. Set `$trust` as above
with the saved values. The previous installation can be unavailable.
Specify the ZIP inside the backup and an unused folder.

```powershell
$savedZip = 'D:\Safe\Before\proxy-workbench-3.1.0-windows-x64-portable-kit.zip'
$id = 'SAVED_BACKUP_ID'
$recovered = 'C:\Private\Recovered'
$restore = @('restore', $savedZip, '--backup-id', $id, '--into', $recovered)
& $tool portable-kit @restore @trust
```

Check `destination` and confirm with the restore preview's ID.

```powershell
& $tool portable-kit @restore @trust --confirm RESTORE_PLAN_ID
```

After `ready`, or if the response was lost but the destination appeared,
**keep the recovered copy closed**. Run the read-only check once from the
separate tool. This command has no confirmation step.

```powershell
& $tool portable-kit verify-restored $savedZip --current $recovered --backup-id $id @trust
```

Require exit 0 and `status` equal to `verified`. Check `current`, `data`,
`version` and `schema` before starting the recovered copy. The check
covers the installed files and receipt, signatures, access rights, database
and saved contents. It does not test startup or actual writes.

On exit 2 or interruption, preserve the originals. Never launch a partial
staging folder. Check the trusted records, signing tools, private access,
available space and stopped writers. Preview again after a change. For
`backup_id_mismatch`, locate the matching intact backup and saved ID.
If recovery was incomplete, [restore into a fresh folder](../program/portable.md#recover-a-signed-windows-kit-after-a-failed-upgrade).
