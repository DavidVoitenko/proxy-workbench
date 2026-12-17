# Private storage and recovery

**System storage** keeps account metadata in `personal.sqlite3` and resolves opaque references through a supported OS keyring. A database copy alone cannot recover the credentials. **This session only** keeps the list and credentials in memory. Both are separate from the public scan database.

**Encrypted file** stores the complete private index and required credentials in `personal.pwv`. The running application keeps an unlocked copy in memory until lock or exit. The passphrase is never stored by the application. Protect access to the computer while the file is unlocked. Closing a tab leaves the desktop process running. A separate local program can imitate browser requests.

The version-one file uses [AES-GCM](https://cryptography.io/en/latest/hazmat/primitives/aead/) with a 256-bit key, random 96-bit nonce for each save and an authenticated format header. A random 16-byte salt accompanies the file. The key is derived with scrypt using N = 32,768, r = 8, p = 3, one of the [OWASP scrypt configurations](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html#scrypt). The file size limit is 64 MiB. A failed authentication never creates a replacement. A save writes ciphertext to a temporary file in the same directory and checks for changes before and after replacement. Avoid editing or synchronizing this local file while it is unlocked.

Lock the file before copying it to a separate backup location. Restore only with the app closed and preserve the existing copy. Open **Sources → Encrypted file** and unlock the restored file. If the passphrase is lost, obtain the credentials again from the provider. Downloaded exports that contain passwords are plaintext.

## Workbench database backups

**Source checkout.** Schema 21 adds six optional fields for endpoint hosting
evidence, measured exit geography and the pool quota unit. On first opening
an existing schema 20 workspace, Workbench verifies a pre-migration backup.
Keep that backup and the matching older application together. Do not open
the upgraded file in an older build or edit the version number manually.

Existing measurements keep their original verdicts. The four new observation
fields remain empty for them. A present-day database cannot establish what an
old measurement showed. Existing valid pool policies supply their count unit.
The [history archive](orphans.md) supports both versions and retains original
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
