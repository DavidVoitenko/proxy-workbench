# Portable mode

## Run from a removable drive

Use the **Windows x64 portable kit ZIP** or the **Linux AppImage** for your
architecture. Compare the download's SHA-256 with the value from a trusted
release channel. Use your normal account and a private writable directory.
Neither package installs a service. Both bring the network component Mihomo along. Features requiring
a privileged system helper still require their own setup.

| Platform | Start | Carry together |
| --- | --- | --- |
| Windows | Extract the whole kit to a fresh folder and open `proxy-workbench-gui.exe` | Both EXEs, the `mihomo-` files, the marker, `data`, `cache` and `logs` |
| Linux | Make the image executable and open it | The image and `<exact image filename>.profile` beside it |

For a signed Windows kit, use the [Windows upgrade](#upgrade-a-signed-windows-kit-and-keep-the-previous-copy)
to keep the previous folder available for rollback.
On Linux, use the [side-by-side upgrade](#upgrade-a-linux-appimage-and-keep-the-previous-copy) to retain the old image and its own profile.
With the names of our releases you can also just [open the new version beside the old one](old-versions.md#linux-and-the-portable-kit): at its first start it copies the data, and the old copy stays whole.
Newer builds also support [backup and recovery directly from the AppImage](#manage-a-linux-appimage-without-a-python-installation).
For [a private WireGuard port](../gateway/wireguard-port.md), run the image once with
`--print-paths` and install the pinned core in its own data directory. Pass
that same directory to `wireguard-port --data`. The child supervisor uses
the current image without opening another portable profile.

```sh
chmod u+x "Proxy Workbench.AppImage"
"./Proxy Workbench.AppImage" --print-paths
"./Proxy Workbench.AppImage"
```

`--print-paths` shows where the files belong. On first use, start Desktop
or run `"./Proxy Workbench.AppImage" profile list --json` to initialize
the database before installing an example with `profile-gallery`.

The AppImage opens the local interface in your desktop browser. Browser
history, settings and lock files belong to that desktop account. They do
not travel with the Workbench profile. If the browser does not open,
start the image in a terminal and open the printed `http://127.0.0.1:…/`
address in a browser on the same machine.

On Windows run `proxy-workbench-cli.exe --print-paths`. For both distributions
`layout.mode` should be `portable`. Run the same command with `--quit` in
place of `--print-paths` before moving, updating or ejecting the drive. Closing
the browser tab leaves the desktop host running. Back up the entire working
copy privately. Share only the untouched original download.

After moving, run `--print-paths` again from the new copy. Check that the
data, cache and log paths point to the new location. Run `profile list`
with the same executable to check your saved profiles before retiring the
old copy. If the list is unexpectedly empty, stop and check the Windows
marker or the exact spelling of the AppImage's sibling profile folder.

If you install profiles from the gallery, update saved commands after a
drive letter or mount point changes. For `profile-gallery install`,
`profile-gallery sync`, `gallery-bundle plan` and `gallery-bundle install`,
use `--db` once with the current `layout.data` from `--print-paths` or
the `proxies.sqlite3` file in that folder. The portable kit and AppImage
reject another copy's database even if the old location is still writable.
The bundle's `--temp` option and read-only exports still work as before.

When moving an ext4 USB drive between Linux computers, compare `id -u` on
both computers. The numeric owner of the private folders must match the
account running the image. Matching login names alone do not ensure this.
If the IDs differ, use a private copy owned by the receiving account or
arrange an authorized transfer. Keep the profile folders at mode 0700.

For credentials you need on the other computer, save the entry in the
[encrypted file](../proxies/personal.md) and lock it before quitting. Keep the
passphrase separate from the drive. After reconnecting, unlock the file,
check the saved entry and lock it again. Session-only credentials expire
on exit. Use `--quit` and wait for the desktop host to stop before using
the desktop's safe eject action.

### FAT32 USB drives on Linux

Use a trusted drive mounted privately for your account. Check the mount
before opening the image. For example, from the kit folder run

```sh
id -u
findmnt -no FSTYPE,OPTIONS -T .
stat -c '%u %a %n' . "Proxy Workbench.AppImage"
```

The tested Linux `vfat` mount was writable and executable, with `nodev`,
`nosuid`, your UID and GID, and both `dmask=0077` and `fmask=0077`.
The folder and image showed the account UID and mode 700. FAT32 derives
these modes from the mount. A `chmod` on an individual file may fail or
have no effect. If execution is disabled or other users have access, move
the pair to private storage. Keep the operating system's protections in
place. The launcher checks both folder permissions and newly created files.

Use the encrypted vault for passwords. On Linux volumes without hard links,
a new portable vault needs exclusive atomic rename support. Creation fails
if the name is already in use or the operation is unsupported. Desktop
keeps its control socket in a private temporary directory on the computer
and removes it on shutdown. Always run `--quit` before ejecting the drive.

**FAT32 stores no Linux owner or access controls.** A different mount or
computer can expose or alter the whole profile. The vault protects its
contents, while the database, settings and logs can still disclose private
information. Recheck permissions and the image digest after a move. Keep
the drive under your control. After a loss of custody, use a trusted fresh
copy and an independent backup.

### If startup is refused

* **Installation or update is incomplete on Windows.** Wait for the updater
  to finish. If it stopped, leave the folder and any temporary files intact.
  Follow [recovery after interruption](#after-an-interrupted-windows-install).
* **Read-only, full drive, locking or permissions error.** Copy the program
  and profile together to a private, writable filesystem with free space.
  Check that your account can write to `data/proxies.sqlite3` and any
  matching SQLite files ending in `-wal`, `-shm` or `-journal`. Copying can
  preserve a read-only attribute even if the folder allows new files.
  Keep these files together. The launcher checks write access without
  changing them. The packaged launcher also tests SQLite in a temporary directory.
  Windows users can use NTFS. Linux users can use an ext4 folder they own
  with mode 0700. Some FAT and exFAT mounts cannot enforce the Linux
  permissions. On a `noexec` drive, move the program to an executable volume.
  Administrator privileges and `sudo` are unnecessary.
* **AppImage cannot mount.** For a type-2 runtime with extraction support,
  run `"./Proxy Workbench.AppImage" --appimage-extract-and-run` from a
  terminal. With manual extraction, `./squashfs-root/AppRun` uses the
  sibling `squashfs-root.profile` when no outer image is provided. Keep
  the old profile by moving its folder to that sibling name while stopped.
  The application never stores the profile under the mounted or extracted
  image. An executable temporary filesystem is needed by the frozen binary.
* **Existing data found.** A new packaged copy recognizes its profile by
  `data/.proxy-workbench-profile-v1`. To reuse a trusted older copy that
  predates the marker, back it up and run the CLI executable or AppImage
  with `--adopt-portable-profile` once. It records the choice after the
  storage checks succeed and exits. If a check fails, correct the storage
  issue before retrying adoption.
  Otherwise start from a fresh directory. Broken markers, links, junctions
  and special files are refused even with this option. Do not edit the
  profile concurrently or run a copy from an untrusted shared directory.

The portable profile discards inherited Workbench settings except the
language, including another installation's paths, secrets and migration
source. A command requiring `--data` can name the displayed data path once.
The portable host disables login registration and uses the session vault
instead of the host keyring. Explicit exports, the system browser and
operating-system temporary files have their own storage. A profile can still
contain sensitive data. Its marker prevents accidental adoption and provides
no proof of authorship or encryption.

## Windows recovery without installing Python

**Since 3.3.0, in the Windows x64 builds.** A separate, trusted
[console EXE can manage a signed portable kit](../development/windows-kit-recovery.md).
Check `proxy-workbench-cli.exe portable-kit --help`. For the four
kit maintenance commands below, you can replace
`python -B packaging/build_portable.py` with `& $tool portable-kit`
in PowerShell. Keep all other arguments, including publisher thumbprint,
hashes and the confirmation from the matching preview. The tool must
be time-stamped and signed by the same publisher. This option still needs
the Windows SDK x64 SignTool and Windows PowerShell.

## Upgrade a signed Windows kit and keep the previous copy

Use the `upgrade` command from a trusted source checkout on Windows with
64-bit Python 3.13 or later, the project dependencies, Windows PowerShell
and the Windows SDK's x64 SignTool. Run as your ordinary desktop account.
Use absolute paths on fixed local NTFS drives with private folders owned
by your account. Copy a removable installation to private local storage
first. Make a [separate backup](#recover-a-signed-windows-kit-after-a-failed-upgrade)
before updating.

1. Quit Desktop with the old CLI's `--quit` and stop all workers and writers.
   Keep the original kit ZIP for the installed version and obtain the newer
   x64 kit ZIP. Both must be marked `-portable-kit.zip` builds. Get the two
   SHA-256 values and the shared signing certificate's 40-digit thumbprint
   independently from trusted release records. The installed program files,
   README and marker must still match the old archive.
2. In PowerShell, replace the example paths and all three trust values.
   The destination's parent must already exist. Choose an unused folder name.

   ```powershell
   $options = @(
     'upgrade', 'C:\Private\proxy-workbench-3.2.0-windows-x64-portable-kit.zip',
     '--current', 'C:\Private\Current',
     '--current-kit', 'C:\Private\proxy-workbench-3.1.0-windows-x64-portable-kit.zip',
     '--current-sha256', 'OLD_SHA256', '--sha256', 'NEW_SHA256',
     '--publisher', 'CERTIFICATE_THUMBPRINT', '--into', 'C:\Private\Next'
   )
   python -B packaging/build_portable.py @options
   ```

3. Review both versions, archive hashes, `publisher`, `profile_bytes`,
   `launch` and `rollback`. The preview verifies the old executables and
   both ZIPs without extracting the new programs. Repeat with the returned
   `plan_id` to verify the new signatures and prepare the copy.

   ```powershell
   python -B packaging/build_portable.py @options --confirm PLAN_ID
   ```

   Both GUI and CLI in each version must pass Authenticode verification
   with the selected publisher and a timestamp. The tool never launches
   either build. Windows trust checks may contact certificate services.
   Data is copied only after the new programs pass. The tool verifies the
   copy and publishes the folder by a single rename without replacement.
4. After `ready`, run `C:\Private\Next\proxy-workbench-cli.exe --print-paths`
   and `C:\Private\Next\proxy-workbench-cli.exe profile list --json`. Check
   that the data path ends in `Next\data` and that the expected profiles
   appear before opening `launch`. To **roll back**, quit the new copy,
   stop its workers and open the old GUI at `rollback`. Changes made in the
   new folder stay there. Never open its migrated database with the old build.

The copy includes the recognized `data` profile, cache and logs, including
any private files and credentials. The new instance recreates its own
runtime locks. Each tree allows at most 512 MiB, 2,048 entries and eight
nested directory levels. Shared permissions, links, pending writes, active
locks, an invalid database or changes since preview can block the upgrade.
On exit 2, keep the old copy, resolve the reported problem and preview
again. Never start a partial staging folder. This procedure requires
signed kits and does not imply that a signed release is available.

## Recover a signed Windows kit after a failed upgrade

If the previous folder is intact, use the rollback instructions above.
For recovery even if that folder or drive is lost, run `backup` **before
updating**. Use the same Windows account, private fixed local storage,
trusted checkout, Python and signing tools as for the
[signed upgrade](#upgrade-a-signed-windows-kit-and-keep-the-previous-copy).
The commands use local files and never launch the kit. Windows certificate
verification may require access to certificate services.

1. Quit Desktop and stop every writer. Use the original marked ZIP that
   matches your working folder. A recognized profile and a verified
   Workbench database are required. Choose an unused destination in a
   private folder, preferably on a separate fixed NTFS disk. Substitute
   the original archive SHA-256 and publisher thumbprint from independent
   trusted release records. Preview in PowerShell from the checkout root.

   ```powershell
   $backup = @(
     'backup', 'C:\Private\proxy-workbench-3.1.0-windows-x64-portable-kit.zip',
     '--current', 'C:\Private\Current', '--into', 'D:\Safe\Before',
     '--sha256', 'OLD_SHA256', '--publisher', 'CERTIFICATE_THUMBPRINT'
   )
   python -B packaging/build_portable.py @backup
   ```

2. Review `version`, `publisher`, `schema`, `profile_bytes` and `backup_archive`.
   Both installed programs must match the archive and pass timestamped
   Authenticode checks. Repeat with the preview's `plan_id`.

   ```powershell
   python -B packaging/build_portable.py @backup --confirm BACKUP_PLAN_ID
   ```

   Wait for `ready`. **Save the returned `backup_id`, original SHA-256 and
   publisher thumbprint separately** in a trusted location. The backup
   holds the original ZIP alongside the stopped profile, cache and logs.
   Runtime locks stay behind. Credentials and logs retain their original
   protection with no added encryption. Keep this directory private.
   You can move it as a unit. Leave the ZIP sealed and its name unchanged.

3. To recover, stop the failed copy and leave its data separate. Specify
   the ZIP inside the backup, the three saved values and a fresh destination.
   You can recover without the original installation or download.

   ```powershell
   $restore = @(
     'restore', 'D:\Safe\Before\proxy-workbench-3.1.0-windows-x64-portable-kit.zip',
     '--backup-id', 'BACKUP_ID', '--into', 'C:\Private\Recovered',
     '--sha256', 'OLD_SHA256', '--publisher', 'CERTIFICATE_THUMBPRINT'
   )
   python -B packaging/build_portable.py @restore
   ```

   Check `action` is `restore` and review `destination` and `launch`.
   Use this **restore** preview's `plan_id` to confirm.

   ```powershell
   python -B packaging/build_portable.py @restore --confirm RESTORE_PLAN_ID
   ```

   Confirmation verifies both staged programs with SignTool and the
   timestamped publisher check before copying data. After `ready`, check
   the recovered paths and profile list as in the upgrade instructions.
   Changes made after backup stay in the other folders.

Both commands check the copied files and publish the whole folder in one
rename without replacement. On exit 2 or interruption, keep the originals,
check permissions, free space and stopped writers, then preview again.
Never launch from `.pwb-upgrade-*`. For `backup_id_mismatch`, locate the
matching intact backup and trusted ID. The ID covers the archive name and
digest, publisher, profile file paths and contents, including empty folders.
Do not substitute a new ID derived from a suspect copy.

### Check a restored Windows folder before first launch

If the restore response was lost but the destination appeared, keep the
programs closed. From the trusted checkout use the saved backup ID,
original ZIP digest and publisher thumbprint. Supply the original kit ZIP
with its original name, for example the one in the backup.

```powershell
$check = @(
  'verify-restored', 'D:\Safe\Before\proxy-workbench-3.1.0-windows-x64-portable-kit.zip',
  '--current', 'C:\Private\Recovered', '--backup-id', 'BACKUP_ID',
  '--sha256', 'OLD_SHA256', '--publisher', 'CERTIFICATE_THUMBPRINT'
)
python -B packaging/build_portable.py @check
```

The check needs only the ZIP from the backup. Its trusted digest binds
the unpacked files and the expected install receipt to that release.
A local receipt alone cannot establish which bytes were in the ZIP.
Both installed EXEs must also pass the timestamped Authenticode and
publisher checks. The command checks private ACLs and required access,
the portable markers, the database and the saved contents of every
profile folder. Even an empty runtime lock is unexpected in this copy.

Require exit 0, `action` equal to `verify-restored` and `status` equal to
`verified`. Check `current`, `data`, `version` and `schema` before following
the first-launch instructions. This command has no confirmation step.
It never installs, launches or writes to the copy. It cannot test actual
writes or application startup. On exit 2, leave the folder untouched and
check your trusted records, ZIP, signing tools and access rights.
If incomplete, restore from the intact backup to another unused folder.

## Manage a Linux AppImage without a Python installation

**Since 3.3.0.** Run
`"$TOOL" appimage --help` with the absolute path of a trusted working
Workbench AppImage in `TOOL`. The image includes the maintenance commands
and their Python runtime. If you have the wheel installed, replace
`"$TOOL" appimage` with `proxy-workbench appimage`. The existing
`packaging/verify_portable_linux.py` commands below still work from a
checkout. All three entry points use the same file and approval checks.

Keep a separate trusted executable for recovery. Never launch the backup
or an unverified download to get the tool. Close Desktop and stop all
workers for the selected profile. Use your regular account on a private
local filesystem with POSIX permissions. Preserve the exact image name
and its companion `.profile` directory. Confirm where each path points
before continuing. The backup keeps any private data, logs and credentials
in their current form, with no added encryption.

For example, set `TOOL` to a trusted copy on another drive. Set `OLD_HASH`
to the independently verified SHA-256 of your working image. Use the
original filename where the example uses `Workbench.AppImage`. Choose
an unused backup directory under a private parent.

```sh
CURRENT="$HOME/Current/Workbench.AppImage"
"$TOOL" appimage backup "$CURRENT" --current-sha256 "$OLD_HASH" --into "$HOME/Safe/Before"
```

1. Check `status: preview`, the paths, schema and profile size. Repeat
   the exact command with `--confirm PLAN_ID` from this preview. A
   changed source requires a new review. After `status: ready`, save
   `backup_id` separately along with `OLD_HASH`.
2. To [upgrade beside the current copy](#upgrade-a-linux-appimage-and-keep-the-previous-copy),
   use the first command below. Verify `NEW_HASH` independently first.
   To [recover a backup](#recover-a-linux-appimage-after-a-failed-upgrade),
   use the second with the previously saved `BACKUP_ID`. Each command
   needs its **own** preview and confirmation. Leave any later changes
   in the other folder.
3. Before opening the recovered copy, run the last command once. Look for
   `status: verified`. The check needs no confirmation. If the result
   differs, keep the backup intact and review the [recovery checks](#check-a-restored-appimage-before-first-launch).
   A recorded hash alone cannot identify the publisher.

```sh
"$TOOL" appimage upgrade "$CURRENT" --current-sha256 "$OLD_HASH" \
  --image "$HOME/Downloads/New.AppImage" --sha256 "$NEW_HASH" --into "$HOME/Next"

"$TOOL" appimage restore "$HOME/Safe/Before/Workbench.AppImage" \
  --current-sha256 "$OLD_HASH" --backup-id "$BACKUP_ID" --into "$HOME/Recovered"

"$TOOL" appimage verify-restored "$HOME/Recovered/Workbench.AppImage" \
  --current-sha256 "$OLD_HASH" --backup-id "$BACKUP_ID"
```

These commands read only the named pair and operation inputs. They skip
normal profile initialization in the tool. No `--data` argument is needed.
They never start Desktop, run a selected image or replace a directory.
If the terminal closes after confirmation, use a fresh destination for
another copy or verify the restored pair before first use.

## Upgrade a Linux AppImage and keep the previous copy

Use a trusted source checkout with Python 3.11+ and the project dependencies
available. Neither AppImage needs installation. This offline utility prepares
a new directory and leaves the original image and profile together for rollback.

1. Choose a newer Workbench type-2 AppImage for the same architecture and
   flavor. Obtain both whole-file SHA-256 values independently from trusted
   release records. Verify any required signatures separately before proceeding.
   The utility checks bytes and container headers. It cannot authenticate the
   publisher, compare versions or predict the next build's schema support.
2. Run `"$HOME/Current/Workbench.AppImage" --quit` if Desktop is open.
   Stop all workers and close every writer. Make a
   [separate backup](#recover-a-linux-appimage-after-a-failed-upgrade). Use
   private local directories owned by your normal account and an unused
   destination name. Allow space for both the new image and a full copy of
   the profile, including caches, logs, vaults and credentials.
3. From the checkout root, substitute both digests and preview the copy.

   ```sh
   python3 -B packaging/verify_portable_linux.py \
     --upgrade-appimage "$HOME/Current/Workbench.AppImage" --current-sha256 OLD_HASH \
     --image "$HOME/Downloads/New.AppImage" --sha256 NEW_HASH --into "$HOME/Next"
   ```

   Review `current`, `image`, both hashes, `arch`, `profile_bytes` and `launch`.
   Repeat the command with `--confirm PLAN_ID` using the returned `plan_id`.
   The utility checks the source again, copies the new image under the old
   filename and verifies the copied files. It publishes the entire directory
   with a single rename that refuses any existing destination. It never
   runs either image.
4. After `ready`, check the new data path and saved profiles before normal use.

   ```sh
   "$HOME/Next/Workbench.AppImage" --print-paths
   "$HOME/Next/Workbench.AppImage" profile list --json
   ```

   The data path should end in `Next/Workbench.AppImage.profile/data`.
   To **roll back**, quit the new copy, stop all its workers and reopen
   `"$HOME/Current/Workbench.AppImage"`. Keep the newer profile separate.
   Changes after the upgrade stay in that copy. Never open its migrated
   database with the older program.

The source must have a recognized profile marker and only `data/` under
`.profile/`. The stopped-workspace checks allow 512 MiB, 2,048 entries
and eight nested directory levels. Links, special files, pending journals,
unfinished temporary files and active instance locks block the copy.
On exit 2, leave both profiles intact. Close writers cleanly and preview
again after resolving the refusal. If free space runs out during extraction
on first launch, check the temporary filesystem as well. Never run from a
partial staging directory.

## Recover a Linux AppImage after a failed upgrade

If the original still works, reopen it as described above. For recovery
when the original drive is also unavailable, **back up the working pair
before updating**. Use the same checkout, stopped-profile checks and
independently verified original image digest as for an upgrade. The
database must exist, pass verification and have owner write permission.
Choose a private location on a separate disk. The backup includes
credentials and logs in their existing form, with no added encryption.

1. With the working copy closed, preview a backup into an unused directory.

   ```sh
   python3 -B packaging/verify_portable_linux.py \
     --backup-appimage "$HOME/Current/Workbench.AppImage" \
     --current-sha256 OLD_HASH --into "$HOME/Safe/Before"
   ```

   Review `action`, `image`, `destination`, `schema` and `profile_bytes`.
   Repeat with `--confirm PLAN_ID` using this preview's `plan_id`. Wait for
   `status` to be `ready`. **Save the returned `backup_id` and OLD_HASH
   separately** in a trusted place. The ID covers the image name and digest,
   profile paths, file contents and owner permissions on files. It survives
   moving the pair together. Leave the backup image non-executable and
   the profile untouched. Safely eject removable media before disconnecting.

2. If the upgrade fails, stop its workers. Leave that profile separate.
   Point the recovery command at the backed-up image and choose a new,
   unused directory on working storage. Only the backup pair is needed.

   ```sh
   python3 -B packaging/verify_portable_linux.py \
     --restore-appimage "$HOME/Safe/Before/Workbench.AppImage" \
     --current-sha256 OLD_HASH --backup-id BACKUP_ID --into "$HOME/Recovered"
   ```

   Check that `action` is `restore` and review the destination. Repeat with
   `--confirm PLAN_ID` from **this** preview. After `ready`, check the
   recovered data path and saved profiles before normal use.

   ```sh
   "$HOME/Recovered/Workbench.AppImage" --print-paths
   "$HOME/Recovered/Workbench.AppImage" profile list --json
   ```

Both operations verify a staged copy and publish the pair together without
overwriting a directory. Only the restored image gets execute permission.
Later edits in other profiles stay there. On `backup_id_mismatch`, check
the recorded ID and locate the intact matching backup. A new backup of
suspect files cannot verify their history. After a storage error or
interruption, keep the backup, check available space and preview again
with an unused destination. Never launch from `.pwb-recovery-*`.

### Check a restored AppImage before first launch

If the destination appeared but you missed the final restore response,
keep the pair closed. Use the original SHA-256 and backup ID recorded
separately when the backup completed. The old disk can be offline.

```sh
python3 -B packaging/verify_portable_linux.py \
  --verify-restored-appimage "$HOME/Recovered/Workbench.AppImage" \
  --current-sha256 OLD_HASH --backup-id BACKUP_ID
```

The directory must contain exactly the restored executable and its
matching `.profile` folder. The check compares the type-2 image, marker,
profile contents and permissions against the backup and restore rules.
It checks the stopped database and schema without writing or starting
the image. Neither digest proves the publisher's identity.

Require exit 0, `action` equal to `verify-restored` and `status` equal to
`verified`. Check `image`, `data`, `schema` and the reported `arch` against
the intended machine before the first launch above. No `--confirm` is
needed. The check cannot test startup or actual storage writes. After
first use the profile may have changed, so the backup ID can differ.
On exit 2, leave the pair alone. Check the trusted values, path and
permissions. For an incomplete copy, restore again into a fresh folder.

## Transfer settings between Windows and Linux

**Source checkout, packaged launchers.** Use this procedure when switching
between the marked Windows kit and a Linux AppImage. The receiving copy
must be unused. Run the import **before** opening it or using `--print-paths`.
Use a fresh kit folder or a new image name if a profile already exists.
A second import never merges with or replaces a workspace.

The transfer file is a standard [workspace plan](../automation/workspace-plan.md) in
plain UTF-8 JSON, up to 256 KiB. It carries catalog source selections,
named service check profiles, pool definitions, disabled schedules and
stopped groups. Review the counts and warnings. New profile IDs are
assigned and pools start empty. Collection members, measurements, keys,
personal vaults, login credentials, VPN binaries, logs and active listeners
stay behind. Previously saved account templates can remain in the plan.
For collections and a sealed vault, see the separate
[encrypted transfer](workspace-transfer.md). Keep the JSON private.
SHA-256 detects changes when checked against a separately trusted digest.
It provides no encryption or publisher authentication.

1. Stop the source desktop with `--quit` and close all workers using its data.
   Choose a new JSON filename in a private folder outside either copy.
   Preview the export, then substitute its `export_id` for `EXPORT_ID`.
   In PowerShell, from the Windows kit folder, run

   ```powershell
   .\proxy-workbench-cli.exe --portable-export "$HOME\move.json"
   .\proxy-workbench-cli.exe --portable-export "$HOME\move.json" --confirm EXPORT_ID
   ```

2. Copy only `move.json` to the destination account's home. Keep the
   confirmed export's `sha256` separately. Use it for `HASH` in both commands.
   Preview the receiving copy's data path and planned settings. Substitute
   the preview's `plan_id` for `PLAN_ID`.

   ```sh
   "./Proxy Workbench.AppImage" --portable-import "$HOME/move.json" --sha256 HASH
   "./Proxy Workbench.AppImage" --portable-import "$HOME/move.json" --sha256 HASH --confirm PLAN_ID
   ```

   If the preview includes `policy_id`, inspect the destination rules in the
   JSON and append `--approve-policy POLICY_ID` to the confirmation using
   that value. Both calls verify the digest and validate against the local
   catalogs. The launcher builds and checks the new workspace privately,
   then publishes it with its portable marker in one rename.

3. After `imported`, check `--print-paths` and `profile list --json`.
   Compare names and profile digests before retiring the old copy.
   Review the stopped groups and schedules before enabling them.
   To go back, use the same export switches on the AppImage and the import
   switches on a fresh Windows kit's `proxy-workbench-cli.exe`.

A refusal exits with code 2. For `instance_running` or `pending_wal_changes`,
close all users of the source cleanly. Keep SQLite journals and lock files
intact. For `target_conflict`, choose a fresh destination. If the file,
catalogs or target change, verify the source and preview again. Do not
take a new hash from an unverified copy.

## Build a private Linux copy with two publisher keys

**Since 3.3.0.** Use a trusted Git checkout with the project
dependencies installed. Obtain separate Ed25519 public keys for the asset
catalog and Desktop updates. Each local `.pub` file holds 64 hexadecimal
digits. Use regular files with no links or `..` path components. Never
supply private signing keys. Set `ASSET_SHA256` and `DESKTOP_SHA256` to
independently verified lowercase SHA-256 fingerprints of the respective
32 raw public bytes.

From the checkout root, choose a new output in a private directory. For
example, to build and check a source AppDir, run

```sh
python3 -B packaging/build_linux_appimage.py --appdir "Private.AppDir" \
  --public-key-file ./assets.pub --publisher-sha256 "${ASSET_SHA256:?}" \
  --desktop-key-file ./desktop.pub --desktop-key-sha256 "${DESKTOP_SHA256:?}"
./Private.AppDir/AppRun asset-catalog publishers \
  --expect-assets "${ASSET_SHA256:?}" --expect-desktop "${DESKTOP_SHA256:?}"
```

Use the same four options with `packaging/build_linux_portable.py` for
[`--into`](#transfer-a-linux-source-folder) or
[`--zip`](#transfer-a-reproducible-linux-source-zip), and with
`packaging/build_linux_appimage.py` for
[`--appimage`](#stage-an-appdir-or-build-a-linux-appimage-offline),
including `--gnome`. Keep the separate runtime and digest options for
AppImage. Omit all four publisher options for a standard build. A partial
set, repeated option, wrong fingerprint or reused key stops the build.
The builder embeds both keys in the Git `HEAD` snapshot before computing
the manifest or freezing the application. It leaves the checkout unchanged.

Verify the delivered copy independently before launching it. Run the
same `asset-catalog publishers` command with the actual image or with
`python3 -B packaging/linux_portable.py` from the unpacked source folder.
Both expectations must pass. This starts the portable launcher and can
create a profile. Keep the original distribution separate for transfers.
For [catalog verification](../development/asset-catalog.md#pin-and-preview-a-release),
you can now omit `--public-key-file`. A conflicting key is refused.
Rebuild in a new location to change either publisher.

On Ubuntu Base 24.04.5 ARM64 without Python or a network adapter, the
AppImage launched with `--appimage-extract-and-run` and verified a local
catalog with temporary publisher keys. It rejected an altered expectation,
a conflicting key file and a catalog from another signer. After a move,
the program retained both fingerprints and the same portable profile.
This run did not use FUSE or launch the desktop window.

## Transfer a reproducible Linux source ZIP

Use a trusted checkout on a POSIX filesystem with hard links. From the
checkout root, choose a new output file in a private directory.

```sh
python3 -B packaging/build_linux_portable.py --zip "Proxy Workbench.zip"
python3 -B packaging/build_linux_portable.py --verify-zip "Proxy Workbench.zip" --sha256 ZIP_HASH
```

Keep the build receipt separately. Replace `ZIP_HASH` with its `zip_sha256`.
The receipt also lists the archive size in `bytes`, the number of application
`files` excluding the manifest and the `manifest_sha256` for the unpacked
folder. On another machine, take a separately trusted copy of
[`portable_verify.py`](../../proxy_workbench/delivery/portable_verify.py) and the independently
obtained ZIP digest. This one-file verifier requires only Python 3.11+.

```sh
python3 -I -B portable_verify.py --verify-zip "Proxy Workbench.zip" --sha256 ZIP_HASH
```

The standalone verifier requires the digest and reads no Git checkout. It
extracts and executes no archive code. Keep the verifier outside the delivery
folder. Using a script from the ZIP under review would require trusting it
before verification. Take the verifier of the same release or a later one.
Verifiers up to 3.3.3 do not know the files added since then and refuse a
newer ZIP. For a transfer with pinned core archives see
[offline delivery with a portable ZIP](../proxies/offline-kit.md#verify-a-portable-source-zip).

The builder reads the same committed files as `--into`, including the
launcher, and uses the fixed prefix `Proxy Workbench/`. It stores entries in
sorted order without compression, with Unix file mode 0600 and the ZIP date
1980-01-01. It verifies a private temporary file before publishing it without
replacing any destination. An error exits with code 2.

The verifier accepts only this canonical ZIP format. Limits are 32 MiB for
the archive, 1024 files including the manifest, 4 MiB per file and 128 KiB for
the central directory. The verifier checks paths, types, duplicates, CRCs,
metadata and the SHA-256 manifest reconstructed from the entries. Supplying
the independently trusted `--sha256` also detects a replacement archive
with a rewritten manifest. These checks do not authenticate the publisher.

After verification unpack into an empty private folder. Use the
`--verify-bundle` procedure below with the **manifest** digest before launch.
To share the program later, use the original ZIP and keep the working profile
private.

## Transfer a Linux source folder

From a trusted Git checkout, create a **new** folder under an existing,
private parent. Only the build machine needs Git.

```sh
python3 -B packaging/build_linux_portable.py --into "Proxy Workbench"
```

The builder uses the application modules, UI and listed runtime resources
from Git `HEAD`, including the shipped gallery examples and demo. It adds
its companion launcher, a bilingual `START.md`, a license, pinned requirements and
`portable-sha256.json`. Uncommitted application changes, checkout profiles,
databases and local settings are excluded. The builder refuses an existing
destination. After a failed build, retry with a new folder name.

Keep the printed `manifest_sha256` separately. Transfer the fresh folder
before its first launch. On the destination machine use a trusted copy of
the launcher and replace `HASH` with that digest.

```sh
cd "Proxy Workbench"
python3 packaging/linux_portable.py --verify-bundle HASH
python3 packaging/linux_portable.py --print-paths
python3 packaging/linux_portable.py profile list
```

Verification works offline and creates no profile. It checks the SHA-256
of the manifest, compares relative file names and contents, and reports
missing or mismatched package metadata for the pinned dependencies. It
also checks for `socksio` for the HTTPX SOCKS extra. A successful metadata
check does not guarantee every native library or optional feature works.
The project itself requires no installation. Supply Python and dependencies
as described below.

A bundled launch repeats the file and dependency checks before starting.
Without a separate digest, it uses the local manifest. The checks detect
copy errors and cannot authenticate the launcher itself. Only use a trusted
source and transfer channel. Keep extra files outside the program tree.
The runtime profile under `portable/` is excluded from integrity checks.
After first use it can contain private data. Build a fresh folder to share.

## Stage an AppDir or build a Linux AppImage offline

If you use UDP, see [Pass an echo key to one AppImage session](#pass-an-echo-key-to-one-appimage-session).

The AppDir is a directory containing an executable `AppRun`, desktop metadata
and the portable source tree from Git `HEAD`. It can be staged without
SquashFS tools. Use a private, writable directory for this test.

```sh
python3 -B packaging/build_linux_appimage.py --appdir "Proxy Workbench.AppDir"
python3 -B packaging/verify_portable_linux.py --appdir "Proxy Workbench.AppDir"
"./Proxy Workbench.AppDir/AppRun" --print-paths
```

Run the optional transfer check as an ordinary user before the first launch,
using only a trusted, unused AppDir. The check runs `AppRun` in temporary
copies, saves a local gallery profile, moves the copy and compares the paths
and saved profile. It verifies exit code 2 and unchanged profile contents
when the database file and then the data directory are made read-only. It
restores permissions and opens the profile again. The original AppDir stays
unused. This checks the source AppDir CLI only. Test the frozen AppImage
separately on the target system.

For a type-2 AppImage, build on matching Linux with Python 3.11+, PyInstaller
and the pinned project dependencies already present in the build interpreter.
Put trusted local copies of Git, `ldd`, `objdump` and `objcopy` (binutils),
`mksquashfs` and `unsquashfs` (squashfs-tools) on PATH. The `--check`
report lists missing Git and PyInstaller helper programs under
`missing_build_tools` and shows the SquashFS paths under `tools`.
Supply a standalone x86_64 or aarch64 type-2 runtime with
its independently trusted SHA-256. Select a runtime matching the destination
machine. The commands below use the same local inputs. A bare `--check`
reports tool discovery and exits 1 when a runtime is absent.

```sh
python3 -B packaging/build_linux_appimage.py --check \
    --runtime "$RUNTIME" --runtime-sha256 "$RUNTIME_SHA256"
python3 -B packaging/build_linux_appimage.py --appimage "Proxy Workbench.AppImage" \
    --runtime "$RUNTIME" --runtime-sha256 "$RUNTIME_SHA256"
```

The builder checks the runtime digest and ELF layout. It freezes the
committed launcher and application from the source allowlist, including the
UI and translations. It checks that the frozen Linux executable matches
the runtime architecture. It creates a SquashFS
payload and uses `unsquashfs` to read back the assembled image in a private
temporary directory. It compares paths, modes and contents before publishing
a new file via a hard link. It never mounts or executes the image. No build
step downloads tools, runtimes or Python packages. A successful build still
needs a launch test on the target Linux host.

For a runtime supporting extraction, copy the image alone into an empty
private directory on the target. Verify its SHA-256 against the trusted
build receipt, then run these checks as a regular user without FUSE.

```sh
chmod u+x "Proxy Workbench.AppImage"
"./Proxy Workbench.AppImage" --appimage-extract-and-run --print-paths
"./Proxy Workbench.AppImage" --appimage-extract-and-run doctor --json
```

Check that `frozen` is true, `layout.mode` is `portable` and `layout.root`
names the sibling `.profile` directory. The offline `doctor` command should
report a successful `resources` check with the detail `frozen`. This includes
the interface files and translations. If the default local ports are in
use, add `--api-port 0 --gateway-port 0` to test with available ports.

For the desktop check, use a graphical session on an isolated test
machine. Start the image with no application arguments. On systems without
FUSE, run `APPIMAGE_EXTRACT_AND_RUN=1 "./Proxy Workbench.AppImage"`
if the runtime supports it. Check that the browser opens the local page,
then launch again and check that the address stays the same. Install a
shipped example from the profile gallery. Leave the browser running and
use `--quit` from the same copy, keeping the extraction setting if needed.
After the host exits, move the image and sibling profile together to a
new private directory. Launch there and confirm the saved example is
still available.

The source-only `--appdir` developer staging mode relies on Python 3.11+
and the project dependencies on the destination. The release `--appimage`
path bundles Python and dependencies. Its receipt includes `python_bundled`
and the assembled image's `sha256`. When launched by the AppImage runtime, the program
uses `<image-filename>.profile/data/` beside the image, so keep that parent
directory writable and private. Move the matching profile folder together
with the image. Running `AppRun` from the developer `--appdir` stage keeps the
profile under `usr/share/proxy-workbench/portable/data/` inside the directory.

### Optional GNOME AppImage

Use `--gnome` for a separate Linux build with the bindings for
[desktop events](../vpn/vpn-wake.md#events-and-limits) and the
[GNOME system proxy](../gateway/system-proxy-gnome.md#linux-desktop). The standard
AppImage build has no GNOME prerequisite. Source `--appdir` staging cannot
request this flavor.

Build as a regular user on a prepared Linux machine. In addition to the
usual build tools, the isolated build interpreter (`python3 -I`) needs
PyGObject and PyInstaller with its GI hooks and `GiModuleInfo`. Install
the matching native GLib, GObject and Gio libraries and 2.0 typelibs,
the GIRepository typelib used by PyInstaller, the dconf GSettings module
(`libdconfsettings.so`), GNOME desktop schemas and `glib-compile-schemas`
before building. Use a committed launcher with GNOME support in Git `HEAD`.

```sh
python3 -B packaging/build_linux_appimage.py --gnome --check \
    --runtime "$RUNTIME" --runtime-sha256 "$RUNTIME_SHA256"
python3 -B packaging/build_linux_appimage.py --gnome --appimage "Workbench GNOME.AppImage" \
    --runtime "$RUNTIME" --runtime-sha256 "$RUNTIME_SHA256"
```

The preflight checks the build interpreter. A native dependency failure
sets `ready` to false and reports `gnome_error`. Before creating the image,
the builder runs the newly frozen AppDir in a temporary home. If the
desktop adapters fail to import, the GI typelibs resolve outside the bundle,
or the required native libraries, proxy schemas or keys are missing, the
build stops. The receipt includes `flavor` set to `gnome` and the frozen
`gnome_probe` report. The supplied AppImage runtime remains unexecuted.

Check the trusted image on the target machine as a regular user. For a
trusted, already extracted image, the verifier can also run the same probe
with an isolated environment.

```sh
"./Workbench GNOME.AppImage" --check-gnome
python3 -B packaging/verify_portable_linux.py --gnome-appdir squashfs-root
```

The probe lists the bindings and resources it checked. It exits nonzero
on a missing dependency. It opens no portable profile, reads no proxy
values and makes no bus connection. `system_bus_socket` only records
whether the standard socket path is a socket on the machine running the
probe. A false value leaves the bindings usable but prevents live event
delivery through that socket. The target still needs a working system
bus and the corresponding logind or NetworkManager service. The check
does not exercise sleep, service permissions, proxy changes or recovery.
It does not certify tray support or libnm registration of WireGuard profiles.

For proxy switching, use the normal GNOME login, account home, default
configuration directory, `/run/user/<uid>` runtime directory and standard
session bus. The launcher checks the login configuration directory for
GLib before redirecting the application's home into the portable profile.
It disables switching if it cannot establish that directory for the session.
The recovery process derives the same directory from the login account.
Keep the image and its profile in place until the proxy is restored. Test
switching and recovery separately in a disposable GNOME session before
relying on them.

## Linux source launcher

Use a trusted copy of the source tree on a private, writable POSIX filesystem.
Choose Python 3.11 or newer with the project dependencies already available in
a virtual environment or system installation. The launcher disables user site
packages. No Python runtime is bundled.

```sh
python3 "/path/to/Proxy Workbench/packaging/linux_portable.py" --print-paths
python3 "/path/to/Proxy Workbench/packaging/linux_portable.py" profile list
python3 "/path/to/Proxy Workbench/packaging/linux_portable.py"
```

The first command prepares the profile and prints the application's resolved
paths. The second runs the regular CLI. With no arguments the desktop host
starts. All three use `portable/data/` in the source tree, independent of the
current directory. This keeps the profile separate from a checkout's ordinary
`data/`. Stop the application before moving the tree and keep the entire
`portable/` folder private. Use a compatible Python environment at the new
location.

The launcher sets `PROXY_WORKBENCH_DATA`, `PROXY_WORKBENCH_CACHE` and
`PROXY_WORKBENCH_LOGS` for the application and workers. Consequently
`--print-paths` reports `layout.mode` as `environment`. Check the actual
`layout.data`, `layout.cache` and `layout.logs` paths. Cache, logs, temporary
files and the process home live under `portable/data/`. The launcher redirects
the XDG user folders and disables the OS keyring. Session secrets do not
persist. Explicit file arguments and external applications such as a browser
remain outside this isolation.

Exit code 2 with a diagnostic indicates a refused launch. The managed folders
must belong to the current user, support mode 0700 and pass a write probe.
The existing database and its SQLite journal, WAL and shared memory files
must be writable, even for `--print-paths` and `profile list`.
Links in the profile, including hard-linked files, are refused. There is no
fallback to the user's home. Use a trusted parent directory and avoid changing
the profile during startup. The launcher rejects `--portable` and `--autostart`.

Some reporting commands require an explicit `--data`. Supply the current
copy’s `portable/data` directory, once, as an absolute path or a path relative
to the calling directory. Other directories, aliases through symlinks,
abbreviated options and repeated `--data` are refused. For example, from
the folder containing the unpacked program run

```sh
python3 "Proxy Workbench/packaging/linux_portable.py" home-metrics --data "Proxy Workbench/portable/data"
```

## Windows portable kit

In 3.3.2, updating an existing folder on Windows compares each file’s identity at review time and again before replacement. If a file changed or became a link, the update stops. Review the folder before trying again.


The portable kit is a ZIP for Windows that needs no installer and no administrator rights. Unpack it to a USB stick or any writable folder. The program keeps its data, cache and logs in that folder.

### Windows architecture and core selection

The kit, the Scoop ZIP and the `windows-x64` installer deliver the same x64 GUI and CLI.
That installer uses [Inno Setup’s `x64compatible` check](https://jrsoftware.org/ishelp/topic_archidentifiers.htm).
Since 4.8.0 a release also has a `windows-arm64` installer and ZIP with programs built for ARM. There is no portable kit for ARM: extract the ZIP and run `.\proxy-workbench-cli.exe --portable` there.
Windows 10 on Arm lacks [x64 emulation](https://learn.microsoft.com/en-us/windows/arm/apps-on-arm-x86-emulation).

| Host | Desktop | Optional core target |
| --- | --- | --- |
| Windows x64 | Native x64 | `windows-amd64` |
| Windows 11 Arm64, `windows-arm64` files | Native Arm64 | `windows-arm64` |
| Windows 11 Arm64, `windows-x64` files | Emulated x64 | `windows-arm64` |

The [automatic update](auto-update.md) goes by the processor of the computer: an x64 copy on Windows 11 Arm64 gets the Arm64 files with the first update after 4.8.0 and keeps its data. A copy with the portable marker, such as the kit on a USB drive, keeps its x64 programs, because the next computer may have an x64 processor. The separate core follows the
native host reported by [IsWow64Process2](https://learn.microsoft.com/en-us/windows/win32/api/wow64apiset/nf-wow64apiset-iswow64process2).
The core manager reports `unsupported_platform` if this call is unavailable,
fails or reports an unsupported machine. Selecting an archive does not enable
drivers or establish VPN connectivity. Before offering a Windows x64
update on Arm64, the updater checks that Windows can run x64 applications.
Windows 11 reports [user-mode support for x64](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getmachinetypeattributes).
On older versions without that API, the updater uses the
[WOW64 guest check](https://learn.microsoft.com/en-us/windows/win32/api/wow64apiset/nf-wow64apiset-iswow64guestmachinesupported).
A failed or inconclusive check stops the update.

From the extracted **kit** directory in PowerShell, check both paths and
the `platform` field offline. The CLI writes redirected reports in UTF-8.

```powershell
.\proxy-workbench-cli.exe --print-paths
.\proxy-workbench-cli.exe vpn --data ".\data" --status
```

For the installed application or unmarked ZIP, replace `.\data` with the
quoted `layout.data` value from the first command. A fresh copy reports
`not_installed` and exits with code 1 on the second command. If the profile
came from a different architecture, run the same command with `--inventory`.
A `platform_mismatch` means the previous selection cannot be used here.
Keep the original copy intact and use a separate kit and a
[matching core archive](../development/vpn-distribution.md) for the new host.

### Contents

```text
proxy-workbench-<version>-windows-x64-portable-kit.zip
└── proxy-workbench-<version>-windows-x64-portable/
    ├── proxy-workbench-gui.exe
    ├── proxy-workbench-cli.exe
    ├── portable-README.txt
    ├── proxy-workbench-portable.json
    ├── mihomo-windows-amd64-<version>.zip
    ├── mihomo-LICENSE.txt
    └── mihomo-SOURCE.txt
```

The archive can contain only these seven files. The last three are the [network component](../development/vpn-distribution.md#inside-the-desktop-downloads): the unmodified archive of its authors, its licence and the address of its source. With it the first connection needs no download. Kits up to 3.3.3 did not have it. User data (`data/`, `*.sqlite3`, journals, preferences), keys, VPN profiles and installers are never packed, even if they are in the build folder. The kit ships no `data/`, `cache/` or `logs/` folders. The program creates them at first start.

`proxy-workbench-portable.json` sits next to both executables. `desktop.resolve_layout` looks for the marker in exactly that place, so both programs choose portable mode:

| Situation | Data folder |
| --- | --- |
| kit marker present (as shipped) | `data\`, `cache\`, `logs\` next to the executables, regardless of inherited paths |
| marker removed and no environment override | `%LOCALAPPDATA%\proxy-workbench` |
| marker removed and `PROXY_WORKBENCH_DATA` is set | the explicit path |

Move the marker outside the program directory to opt out. Restore it to
return to the portable profile. Switching modes does not migrate settings.

### Build

Use the output folder of a verified Windows build from the same revision.
That build must have run `packaging/build_windows.py` without `--no-verify`.
Use x64 Python 3.13 or newer for both frozen executables. The build checks
their x64 PE32+ headers before launch or signing. It also runs the CLI in a
temporary marked folder with spaces and non-ASCII characters. The manifest’s
`verified.detail.portable_cli` records the tested `desktop_mode`
(`x64-native` or `x64-emulated`), `core_target` and `unicode_paths` for that
build host alone. Test the same x64 binaries separately on Windows 11 Arm64
before claiming an emulated launch. The kit accepts stable versions and
numbered `a`, `b` and `rc` previews.

```sh
python packaging/build_portable.py build --dist dist
python packaging/build_portable.py verify dist/proxy-workbench-3.1.0-windows-x64-portable-kit.zip \
    --manifest dist/proxy-workbench-3.1.0-windows-x64.manifest.json
```

The tool reads `proxy-workbench-<version>-windows-x64.manifest.json` from the build folder. It stops with exit code 2 in these cases:

- the manifest does not record a launched GUI, a windowed GUI and a console CLI, or the size and SHA-256 of both executables;
- an executable is missing, is a link, has changed since the build verified it, is not an x64 PE of the recorded subsystem, or matches a pinned external core;
- the `core` folder of the build does not hold exactly the pinned archive of the network component, its licence and its source note;
- the build folder or output folder is a link;
- the kit or its `.sha256` file already exists. Nothing is overwritten. Output paths that are symbolic links are not followed.

Each executable is hashed while it is written into the archive. The packed bytes are the verified bytes. The tool then checks the finished archive before publishing it. If any step fails, no output file is left behind.

The archive is reproducible. Member order, timestamps and permissions are fixed, and the marker records the build time from the manifest. The same build therefore produces the same SHA-256. The checksum is written to `<kit>.sha256` in `sha256sum` format, so a user can check a download with `packaging/check_download.py <kit>`.

### Verify or unpack

`verify` reads the archive without running or unpacking anything. It accepts an archive only when all of these are true:

- it contains exactly the files listed above, inside one folder whose name matches the file name. The three files of the network component come together, or not at all in a kit of 3.3.3 or older. The archive must have the pinned SHA-256 if it is the version that this tool knows;
- no entry is a link, directory or encrypted entry, uses `..`, starts with `/`, contains `\` or a drive letter, or is a duplicate when case is ignored;
- the marker is a marker that this product writes;
- the executables are x64 programs of the right kind and, with `--manifest`, match the build.

`build_portable.extract_kit(kit, folder)` runs the same check first. It then unpacks only into an empty folder that is not a link, using exclusive creates.

### Install or update from an archive

`install` puts an archive you already have into a program folder. It checks the archive first and refuses before writing anything if a check fails.

```sh
python packaging/build_portable.py install proxy-workbench-3.1.0-windows-x64-portable-kit.zip \
    --into E:\ProxyWorkbench --sha256 <SHA-256 from the release page> [--dry-run]
python packaging/build_portable.py install proxy-workbench-3.2.0-windows-x64-portable-kit.zip \
    --into E:\ProxyWorkbench --sha256 <SHA-256> --update [--manifest FILE]
```

- `--sha256` is required. It is the trusted checksum from the release page, not one read from the download. The tool compares it with the archive before the archive is opened as a ZIP, and again after all checks.
- `--into` is the program folder itself. The executables, the marker and `data\`, `cache\` and `logs\` sit directly in it. A fresh install needs a new folder with an existing parent, or an empty folder.
- `--update` replaces only the program files of an existing portable folder. The network component of the old version goes away with them. The folder may hold only the known files, the install receipt and the `data`, `cache` and `logs` folders. Anything else is refused: an unknown name, a link or junction, a foreign marker or receipt, a non-x64 program, or a file left by an interrupted install. Installing an older version over a newer receipt is also refused.
- The tool never opens `data`, `cache` or `logs`. An update keeps the existing marker byte for byte. If the user deleted the marker, the update does not restore it.
- `--dry-run` runs every check and prints the plan. It writes nothing.
- `--manifest` also compares both executables with a build manifest.

Two archive formats are accepted, chosen by file name and then checked strictly:

| Archive | Contents | Marker after a fresh install |
| --- | --- | --- |
| `...-portable-kit.zip` (this kit) | the files listed above in one folder, checked as by `verify` | installed, so portable mode is on |
| `...-portable.zip` (the older Scoop zip) | exactly the two programs, `portable-README.txt` and the network component at the root | none, so portable mode stays opt-in as before |

New files are written next to their final names with exclusive creates and are checked against the archive's member hashes. Only then are they renamed into place. The old files are kept under temporary names until the last file is placed. On failure, the installer tries to restore the previous files and remove any empty folder it created. It reports an incomplete rollback or leftover backup files as a failure. Each installed file is hashed again at the end. `proxy-workbench-install.json` records the version, the format, the archive's SHA-256 and each installed file's hash.

Exit codes: `0` installed, updated or planned, with the JSON plan on stdout; `2` refused, with the reason on stderr.

### After an interrupted Windows install

The Windows launchers stop before opening a profile if the program folder
contains any `.pw-install-*` entry or is a `.pwb-upgrade-*\copy` staging
directory. This applies even before a fresh install has its portable marker.
Signed upgrades and restores also keep a `.pw-install-profile` flag while
copying and verifying the profile so that a moved partial copy stays blocked.
Older executables may lack this check. Never start a staged EXE, delete a
flag to bypass the check or combine programs from different versions.

* **Signed `upgrade` or `restore`.** Leave the temporary copy alone. Return
  to the original folder or repeat the [restore from your verified backup](#recover-a-signed-windows-kit-after-a-failed-upgrade)
  into a new private folder. Use a fresh preview and wait for `ready`.
* **Fresh `install`.** Repeat the verified installation in a different empty
  folder.
* **In-place `install --update` of a marked kit.** Stop all writers. Keep
  the interrupted folder intact and prefer your pre-update backup. If only
  the program replacement was interrupted and the original profile is intact,
  install the intended verified kit into a new private folder. Before first
  launch, copy the complete original `data`, `cache` and `logs` directories,
  including hidden files and SQLite sidecars. Keep the new program files,
  receipt and marker. Check `--print-paths` and `profile list --json` in the
  new copy. Keep the original until you verify your profiles and vault.
  For a deliberately unmarked installation, preserve that choice and keep
  using the same per-user data location.

### Signing and publishing

The kit records the executables' signature state from the build manifest. It does not sign anything, and the ZIP itself is unsigned. The kit is not listed in the Windows build manifest. The Scoop contract in `packaging/package_managers.py` expects the existing `-portable.zip` to keep exactly two executables, the opt-in note and the network component, where portable mode is off by default. Publish the kit next to its `.sha256` file.

## N32 status

Run `python -B -m unittest tests.desktop.updates.test_portable_acceptance150` as a regular
POSIX user with the project dependencies installed. This offline test uses
synthetic Windows executables and a simulated AppImage mount. It runs the
packaged Python launchers and CLI, copies a saved profile between private
folders and checks the no-argument launch up to desktop host creation.
The [gallery destination tests](../../tests/desktop/updates/test_portable323.py) leave both
copies writable, reject the old database and verify that the new CLI
and desktop launcher select the same profile.
The [Windows interruption tests](../../tests/desktop/updates/test_portable321.py) terminate
the Python installer between EXE replacements and check both launcher
routes, relocation and recovery from a clean kit. Windows ACLs and
signature checks are simulated on POSIX.
A separate offline check ran the real arm64 AppImage with
`--appimage-extract-and-run` on Ubuntu Base 24.04.5 without an installed
Python. It verified the bundled resources, moved a saved profile and
confirmed that the launcher refused a read-only database or data directory
without changing the files. A separate Xvfb check ran the arm64 image
without application arguments as UID 1000, followed the browser handoff
to the local HTTP interface, saved a gallery profile and confirmed the
same profile ID after moving the image.

The arm64 image also passed a normal FUSE launch on Ubuntu Base 24.04.5
with Xvfb, only loopback networking and no system Python. Before and after
moving the image and its sibling profile, the check confirmed that the
executable ran from a read-only FUSE mount owned by UID 1000. Both launches
returned HTTP 200 for the local interface and released the mount after
`--quit`. The saved gallery profile retained its ID and contents.

<a id="x86-64-fuse"></a>
**Linux x86-64 from source after 3.2.0.** The offline image built from
`df150144` booted twice without arguments in a QEMU guest running
Debian 13.8 and Linux 6.12.117 for x86-64. The guest had only loopback,
Xvfb and FUSE 3.17.2, with no system Python. A regular user (UID 1000)
started the executable from a read-only FUSE mount. A recorder captured
the browser URL, where the Desktop page returned HTTP 200. After
`--quit`, the mount disappeared. Copying the image and sibling profile
out of a folder with a Cyrillic name and making the old path unavailable
preserved the image checksum, profile ID and complete saved gallery entry.
The second start and unmount gave the same results.

The same image also passed the extraction path under user-mode emulation,
including refusal on a read-only database and data directory. These tests
used emulation on an Apple Silicon host. The local image was unsigned.

The [USB probe](../../tests/project/test_portable215.py) ran the 3.2.0b6 arm64
AppImage in two fresh, loopback-only Ubuntu Base 24.04.5 VMs. The same
256 MiB ext4 virtual USB mass storage device moved from
`/media/Первый USB` to `/run/media/traveller/USB B` after a clean unmount
and shutdown. The USB device exposed a fixed medium (`removable=0`).
On each guest the probe ran Desktop twice as UID 1000 with a read-only
FUSE mount, checked the HTTP interface and stopped it with `--quit`.
It verified the image digest, full saved gallery profile, new data paths
and a synthetic credential decrypted after unlocking the file vault.
An inotify watch detected no writes to the empty login home. A URL recorder
stood in for the browser.

To repeat this opt-in test, use two disposable Linux guests with different
machine IDs, FUSE, an X display, Python 3.11+ for the test driver and
only loopback networking. Attach the same private USB disk as `/dev/sda`,
first to A, then to B. Prepare an empty private `Kit` folder on the
mounted disk for the same unprivileged UID. Supply both guests with the
same random test passphrase in `/lab/key` and set `PWB_TEST_IMAGE_SHA256`
from a trusted build record. Only A needs the image at `/lab/image` and
the example `/lab/service-basic.json` from `examples/gallery`. Set
`PWB_TEST_USB215` to `A` or `B` and `PWB_TEST_MOUNT215` to the guest's
absolute mount point. Use a different mount point on B. From a private
working directory with an empty login home run
`python3 -I -B /lab/test_portable215.py -v` in each guest. Unmount
the drive cleanly after each pass. The probe skips outside this setup.

The [FAT32 probe](../../tests/desktop/test_portable216.py) repeated the two-guest
move with an unsigned local arm64 build containing the portable fixes.
A Linux USB mass storage gadget and virtual host controller exposed a
256 MiB removable disk (`removable=1`). The guest formatted it as FAT32.
Four ordinary Desktop launches preserved the profile and recovered the
synthetic credential. Each verified a mode 0600 control socket in a
mode 0700 directory, successful `--quit` and socket cleanup. The guest
checked the filesystem after each clean unmount.

To repeat, use the USB setup above with an executable private FAT32 mount,
copy both probes to `/lab`, set `PWB_TEST_FAT216=1` and run
`python3 -I -B /lab/test_portable216.py -v FatTransfer`. In the isolated
lab only, after A stops, remount the synthetic fixture with one mask at
0022 and the other at 0077, then swap the masks. For each unsafe mount,
set `PWB_TEST_FAT_REFUSAL` to the mask pair and repeat the probe. It
expects exit 2 with unchanged saved files. Unset the variable and restore
both private masks before moving to B. Never use real data for these tests.

The [gallery transfer probe](../../tests/project/test_portable323_usb.py) also ran
on this removable FAT32 setup using a local unsigned arm64 AppImage.
Desktop reused the CLI profile ID on both guests. On B, an install aimed
at a separate writable copy failed without changing that database.
Desktop then installed a second profile. After `--quit`, the CLI read
back its ID and content digest. The probe uses the local HTTP interface
with a URL recorder. To repeat, add the third probe and both
`examples/gallery/service-basic.json` and `examples/gallery/service-search.json`
to `/lab` in both guests. Run
`python3 -I -B /lab/test_portable323_usb.py -v GalleryTransfer`
with the FAT32 settings above.

A separate offline Linux arm64 CLI check used two real AppImage builds with
`APPIMAGE_EXTRACT_AND_RUN=1` as UID 1000. The confirmed upgrade preserved
the gallery profile ID and contents in the new directory, left the original
files unchanged and reopened the same profile with the original image.
The upgrade utility ran from source with Python available.

The offline test `tests.base.storage.test_portablelinux211` exercises backup, upgrade,
a first launch refused on a read-only database and recovery after moving
the original out of reach. It checks the saved profile through the Python
launcher using synthetic type-2 images and a simulated mount. It also
injects a full-disk error before publication and checks a successful retry.
The native recovery run below complements those simulated failures.

### FUSE upgrade and recovery on ARM64

In an isolated Ubuntu Base 24.04.5 ARM64 guest, a regular user backed
up the AppImage from `a72cfb31`, upgraded to `637aa901` in a new folder
and backed up the new pair. Both original folders were then moved out
of reach. The recovery utility restored both versions into new folders.
Each pair rejected an incorrect backup ID and passed with the saved
one. Verification left file contents, modification times, status change
times and permissions unchanged.

Desktop started from four separate FUSE mounts. The old, new and two
recovered copies each returned HTTP 200 on loopback and released the
mount after `--quit`. All four showed the same gallery profile ID and
contents. This run used the source recovery tool with a separate Python
runtime outside Desktop's search path. It simulated the loss of the
two original folders.

The second run upgraded the same original version to `860ed971` using
only a separate working AppImage. The ARM64 guest had no Python installation.
The [packaged commands](#manage-a-linux-appimage-without-a-python-installation)
created both backups, upgraded the profile, restored both pairs and
rejected an incorrect backup ID for each pair. The separate tool created
no profile of its own. The recovered new image verified its own pair
before first launch and returned the same result as the separate tool.
All four Desktop launches preserved the gallery profile and returned
HTTP 200. The extraction check also verified recovery through
[the Linux CI command](../development/ci-checks.md#что-проверяется-после-сборки) locally.

### FUSE upgrade and recovery on x86-64

In a Debian x86-64 guest under emulation with only loopback, the source
utility upgraded the AppImage from `df150144` to `637aa901`. After the
original folders were moved away, the utility restored both versions.
Each copy rejected an incorrect backup ID before verifying the right one.
All four Desktop launches used FUSE, served the local interface over
HTTP and unmounted on exit. The gallery profile was identical across
the four runs. This test used the recovery utility from source. The
AppImages in this run predate the built-in recovery command.

A later x86-64 run used the built-in commands from `b3d521e2`. Debian
had no installed Python, a virtual display and no external network
adapter. Desktop ran from FUSE before backup and after recovery.
After moving the original away, the separate trusted image restored
the backup, rejected an incorrect ID and verified the restored pair.
The restored program ran `appimage verify-restored` against itself
before the first normal launch. Both checks agreed. File contents
stayed the same, the gallery profile matched and both mounts were
released after `--quit`.

The desktop checks used a program that recorded the browser URL.
The simulated Windows fixture does not verify native
Windows startup. `tests.desktop.updates.test_winportable209` runs the Windows kit upgrade
command with synthetic PE files and simulated Windows platform, ACL handles
and signature tools. The packaged Python CLI reopens the same saved profile
from each folder. `tests.desktop.updates.test_upgrade226` uses the same simulation to back
up a stopped kit, upgrade it and recover from a relocated backup with the
original folder and ZIP unavailable. It checks refusal on tampering,
signature failure, disk exhaustion and a competing destination.

| Part | State |
| --- | --- |
| Portable marker, `--portable`, `PROXY_WORKBENCH_PORTABLE=1`, data next to the program | existing (`proxy_workbench/desktop/host.py`) |
| Scoop ZIP with portable mode off by default | existing (`packaging/build_windows.py`) |
| Windows portable kit with the marker, verified contents, reproducible checksum | this tool |
| Checked install and in-place update from the kit or the older zip, data kept | this tool (`install`) |
| Portable kit in pull requests | [Windows CI](../development/ci-checks.md) stages and runs the kit. The release workflow still ships the previous ZIP. |
| Reproducible Linux source ZIP | `--zip` and `--verify-zip` |
| Verified Linux source folder | `packaging/build_linux_portable.py` |
| Linux portable source launch | `packaging/linux_portable.py` |
| AppDir and Linux type-2 AppImage builder | `packaging/build_linux_appimage.py` builds offline. FUSE and extraction checked on arm64 and [emulated x86-64](#x86-64-fuse). |
| Portable updates | Windows [signed kit upgrade](#upgrade-a-signed-windows-kit-and-keep-the-previous-copy) keeps the old folder. [Backup and restore](#recover-a-signed-windows-kit-after-a-failed-upgrade) can recover the old kit and profile on another disk. Windows verified `install --update` preserves the marker decision. Linux [confirmed side-by-side upgrade](#upgrade-a-linux-appimage-and-keep-the-previous-copy) keeps the old pair. No unattended binary replacement. |
| Signed builds, antivirus false-positive work | separate tasks. The kit only records signing state |

## Pass an echo key to one AppImage session

This works with both self-contained Linux images. The normal launcher
clears inherited Workbench variables, including `PROXY_WORKBENCH_UDP_ECHO`
and `PROXY_WORKBENCH_UDP_ECHO_KEY`. To authorize one session, make
`--udp-echo-stdin` the first Workbench argument after any AppImage runtime
option. Supply a single line through an anonymous pipe. The line contains the
echo host's public IPv4 and port, one space, a 64-digit hexadecimal key,
and a newline. A terminal, ordinary file or malformed line is rejected.
The setting lives only in this process. No secret goes into the portable
profile, command arguments or environment. The normal account, service and
live measurement checks still apply.

This example starts Desktop from a trusted interactive Python 3 shell.
Enter the key only at the hidden prompt. Keep the sender and Workbench on
the same trusted account. Never print or log the input block.

~~~python
from getpass import getpass
import subprocess

image = "./Proxy-Workbench-linux-arm64.AppImage"
endpoint = input("Your UDP echo IPv4 and port > ")
key = getpass("Echo key > ")
if any(c in endpoint + key for c in "\r\n"):
    raise ValueError("Invalid input")
subprocess.run([image, "--appimage-extract-and-run", "--udp-echo-stdin"],
               input=f"{endpoint} {key}\n".encode("ascii"), check=True)
~~~

In Desktop, [choose your account and confirm the UDP target](../proxies/personal.md#socks5-udp-for-one-service).
To run [the CLI](../automation/proxybroker.md#relay-udp-to-one-application-on-your-own-server)
instead, append the confirmed `proxybroker serve` arguments, including
`--confirm-owner`, `--udp-target`, `--confirm-udp` and `--passphrase-stdin`.
Send the encrypted vault passphrase as a separate second line in the same
pipe and close the sender. Use the data path reported by this image's
`--print-paths`. Do not reuse the echo key as the vault passphrase.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
