# Offline kit for another computer

Use the offline kit to move the [pinned mihomo core](../development/vpn-distribution.md) to a computer without internet access. Copy the kit folder to a USB stick or another local medium. The kit contains exact copies of the official release archives you already downloaded, plus one text listing. Workbench checks the kit against the release manifest packaged with Workbench on each computer. It downloads nothing, runs nothing and repacks nothing.

Since 4.0.0 the Windows installer and ZIPs, the Mac app and the AppImages have the core for their own system inside. To hand one of them to somebody without internet, the file alone is enough: do not add a kit. Use a kit for pip and source installations, for a computer with another processor, and for older Intel or AMD computers that need the `compatible` build.

In a desktop package `offline-kit create --kit ./my-kit` without an archive takes the core from the package itself, so you can make a kit for another computer of the same kind without downloading anything.

## Carry the Python dependencies separately

Use a trusted local wheelhouse and the exact pins in the project's
`requirements.txt`. Run the sender command in a working Workbench environment
matching the destination Python version, OS and CPU. The output must be a
new folder separate from any core kit, application or delivery folder.

```sh
python -m proxy_workbench offline-kit create --python-wheels \
    --kit ./python-kit --requirements ./requirements.txt ./local-wheels
```

The command selects local wheels for this interpreter and follows active
dependencies, including extras such as `httpx[socks]`. It checks wheel names,
metadata, Python and platform tags, and the sizes and SHA-256 values in
`RECORD`. Keep just one compatible version per required dependency in the
source directory. Missing, ambiguous or incompatible choices, direct URLs
and non-exact root pins stop creation. Source archives are never built.
Limits are 128 wheels, 64 MiB per wheel and 256 MiB of wheel files in total.
The output contains the selected wheels, normalized root pins without
comments, and a hash-pinned `requirements.lock`. The output contains no Python
interpreter. Use wheels you trust. A valid RECORD does not identify a publisher.

Save the printed `lock_sha256` independently. Copy the complete new directory.
On a destination with Workbench available, set `TRUSTED_LOCK_SHA256` to that
independent digest and run

```sh
python -m proxy_workbench offline-kit verify --python-wheels \
    --kit ./python-kit --lock-sha256 "$TRUSTED_LOCK_SHA256"
```

Before Workbench is installed, carry a separately trusted copy of
[`delivery/portable_wheels.py`](../../proxy_workbench/delivery/portable_wheels.py) outside the
kit. Use Python 3.11+ with an existing `packaging` module or pip that bundles
it. Both entry points perform the same verification and never run wheel code.

```sh
python3 -I -B delivery/portable_wheels.py --kit ./python-kit --lock-sha256 "$TRUSTED_LOCK_SHA256"
```

Stop on any verification failure. A successful result reports the interpreter
target, wheel count and lock digest. To check installation feasibility without
installing anything, run the following in the intended environment using a
current pip with no additional configuration.

```sh
python3 -m pip --disable-pip-version-check --no-cache-dir install --dry-run \
    --ignore-installed --no-index --only-binary=:all: --require-hashes \
    --find-links ./python-kit -r ./python-kit/requirements.lock
```

The dry run checks dependency resolution. It does not import native extensions
or prove that the application runs. A macOS kit cannot serve a Linux target.
After preparing the environment, check the [portable folder](../program/portable.md)
with `--verify-bundle`.

## What the core kit contains

```text
my-kit/
├── OFFLINE-KIT.txt
├── mihomo-linux-amd64-v1.19.35.gz
└── mihomo-windows-amd64-v1.19.35.zip
```

- Archives use the official file names from [`vpn-cores.json`](../../proxy_workbench/vpn-cores.json). Use the current pinned release only. The six standard builds are `darwin-arm64`, `darwin-amd64`, `linux-arm64`, `linux-amd64`, `windows-arm64` and `windows-amd64`. The three additional builds are `darwin-amd64-compatible`, `linux-amd64-compatible` and `windows-amd64-compatible`. Each build can appear once.
- `OFFLINE-KIT.txt` records each archive's platform, size, archive SHA-256 and program SHA-256, plus its official download link. It also links to the source code at the exact tag and to the [upstream license](https://github.com/MetaCubeX/mihomo/blob/v1.19.35/LICENSE) (GNU GPL v3). The text has no dates, local paths or user data.
- The kit never contains configuration, profiles, subscriptions, servers, passwords, keys, logs, the Workbench data folder or an unpacked program. The original archives stay byte-for-byte unchanged. Workbench does not repackage the core into its installer or ZIP.

mihomo is a separate project. Its authors distribute the archives under their license. If you give a kit to someone else, you share these unmodified archives and the license obligations that come with them. The listing points to the matching source code. Bring that source along as well if the other person can't reach it.

## Create

Give the kit a new folder name. Pass the archives you downloaded earlier. Their file names don't matter. Each file is identified only by its exact size and SHA-256 in the packaged manifest. The program inside each archive is also checked before anything is written.

```sh
python -m proxy_workbench.offline_kit create --kit ./my-kit ./downloads/mihomo-linux-amd64-v1.19.35.gz
```

The command refuses an existing path (`kit_exists`) and never overwrites it. It also refuses unknown or changed files (`archive_mismatch`, `binary_mismatch`) and two copies of the same build (`duplicate_platform`). It refuses links and paths with `..` as well (`unsafe_path`). If writing fails, the command removes only the files it created, then removes the folder if it is empty.

## Verify and install on the other computer

The other computer needs the same Workbench release, because the trusted hashes come from its packaged manifest.

```sh
python -m proxy_workbench.offline_kit verify --kit /Volumes/USB/my-kit
python -m proxy_workbench.offline_kit install --kit /Volumes/USB/my-kit --data ./data
```

`verify` accepts a folder only when all of these are true:

- the kit itself is a real folder reached without links;
- every entry is `OFFLINE-KIT.txt` or the official name of a current archive. Anything else is refused, including subfolders, links, hard links, renamed archives, `.DS_Store` and stray `.exe` files (`unexpected_file`, `unsafe_path`);
- the size and SHA-256 of each archive and of the program inside it match the packaged manifest (`archive_mismatch`, `binary_mismatch`, `invalid_archive`). The hashes in the listing are never used for this check;
- the listing is byte-for-byte the text Workbench would write for those archives (`listing_mismatch`, `listing_missing`). An edited link or hash is refused;
- the kit holds at least one archive (`empty_kit`), and the folder didn't change during the check (`changed_file`).

`install` runs the same checks first. It then gives this computer's archive to `vpn_distribution.install`, which checks it again and installs it into private storage. If the kit has no archive for this computer, the result is `platform_not_in_kit`. Installation never runs the core. Use `python -m proxy_workbench.vpn_distribution --data ./data --status` to check the result.

Each command prints JSON without paths or local names. The exit code is 0 on success, 1 for a refusal and 2 for invalid arguments. From Python, `create(kit, archives)`, `verify(kit)` and `install(kit, data, cpu=None)` return the same summary or raise `vpn_exits.VpnError`.

## Carry a compatible build for an older Intel or AMD computer

For a 64-bit Intel or AMD destination you can carry the baseline x86-64
build alone or alongside the standard build. Choose the file for the
destination OS. macOS uses the `darwin` prefix. Windows uses a ZIP.
ARM64 computers use their standard ARM64 build.

For example, prepare both Linux builds on the sender. For a smaller kit
omit the standard file. The same archive arguments work with
`create-delivery` when you also need the application.

```sh
python -m proxy_workbench offline-kit create --kit ./linux-kit \
    ./downloads/mihomo-linux-amd64-v1.19.35.gz \
    ./downloads/mihomo-linux-amd64-compatible-v1.19.35.gz
```

Transfer the whole folder. Use a trusted Workbench copy with the same pins.
For a [signed delivery](#authenticate-the-complete-delivery-with-ed25519),
verify the detached signature first and use `./my-delivery/cores` as the kit.
Stop on any error. Check that the expected build appears in `platforms`.

```sh
python -m proxy_workbench offline-kit verify --kit ./linux-kit --details
```

To select the compatible build and check the whole kit again, run

```sh
python -m proxy_workbench offline-kit install --kit ./linux-kit --data ./data --cpu compatible
python -m proxy_workbench vpn --data ./data --status
```

On Linux x86-64, expect `platform` to be `linux-amd64` and `cpu` to be
`compatible`. You can also install just the verified archive with the
following command. This form rechecks the selected file only.

```sh
python -m proxy_workbench vpn --cpu compatible --data ./data \
    --archive ./linux-kit/mihomo-linux-amd64-compatible-v1.19.35.gz
```

Without `--cpu`, installation keeps the existing selection and uses the
standard build on a clean device. A missing build returns
`platform_not_in_kit`, even when the kit contains another build for the
same OS. To switch back, use `offline-kit install` with `--cpu standard`
and a kit containing the standard archive. On ARM64, `--cpu compatible`
returns `unsupported_platform`.

## Diagnose an incomplete copy

Run the read-only check with `--details` to see which archives need another copy.

```sh
python -m proxy_workbench offline-kit verify --kit ./my-kit --details
```

For example, the Linux archive arrived intact and the Windows archive is missing.

```json
{
  "ok": false,
  "code": "listing_mismatch",
  "listing": "canonical",
  "listed_platforms": ["linux-amd64", "windows-amd64"],
  "components": {"linux-amd64": "matches_pin", "windows-amd64": "missing"}
}
```

- `listing: "canonical"` means the entire text matches a listing Workbench can generate from its own manifest. `listed_platforms` describes that text. It cannot prove which files the sender originally chose. With an absent, unsafe or damaged listing the field is `null`, and the check reports only the recognized archives it found.
- `components` uses trusted platform identifiers. `matches_pin` means both the archive and its program matched the packaged sizes and SHA-256 values. `missing` means a listed archive was absent. Other codes such as `archive_mismatch`, `binary_mismatch`, `invalid_archive` and `unsafe_path` identify failures. Unknown files cause `unexpected_file` without disclosing their names.
- Only a top-level `ok: true` means the kit passed. A single matching component cannot authorize installation. A changed folder or a file replaced during verification can invalidate the whole report (`changed_file`).

Copy missing or damaged files again from the original kit. If the listing is unavailable or inconsistent, check the intended platforms with the sender and copy the complete kit again. Run `verify` before installing. The ordinary commands and exit codes are unchanged. In Python, `verify(kit, details=True)` returns a detailed report for a stable, readable folder, including component failures. Unsafe or unstable input can still raise `VpnError`.

## Limits

The checks cover file names, types, sizes and hashes. They don't cover Windows alternate data streams or folder ACLs. Copy the kit with an ordinary file copy. Archive tools and sync clients can add extra files.

Windows can finalize a file's modification time when the writer closes it. If that happens during kit creation, Workbench checks the closed file's identity and SHA-256 again before publishing the folder. A replacement or a changed digest stops publication.

## Portable offline delivery folder (application + cores + guide)

When you also want to carry a locally verified Proxy Workbench package or installer to a clean device in the same bundle, use `create-delivery` and `verify-delivery`. The original core-only commands (`create`, `verify`, `install`) and the `OFFLINE-KIT.txt` format remain unchanged.

```text
my-delivery/
├── OFFLINE-DELIVERY.json
├── OFFLINE-GUIDE.html
├── OFFLINE-GUIDE.txt
├── app/
│   └── proxy-workbench-3.1.0-macos-arm64.dmg
└── cores/
    ├── OFFLINE-KIT.txt
    ├── mihomo-darwin-arm64-v1.19.35.gz
    └── mihomo-windows-amd64-v1.19.35.zip
```

### What the checks establish

- Use an independently trusted SHA-256 for the exact application release on both computers. Never take it from the delivery folder alone. Run the verifier from a trusted checkout or Python environment with the same Workbench code and core pins. A 3.1.0 installer alone may lack these newer commands.
- The tool copies the entire supplied file. It checks its SHA-256 and basic container markers for `.dmg`, `.exe`, `.zip`, `.msi`, `.whl`, `.pkg`, `.appimage` and `.tar.gz`. It cannot establish the package's identity, version, suitability for a platform or absence of private data by inspecting a header. Use a trusted release file with a public filename. The name appears in the guides, manifest and successful CLI output.
- Pass `--app-name` and `--app-version` during verification to compare these labels with independently known values. Without them the labels come from the folder. Compare the returned platforms with your intended list. The app digest alone cannot authenticate that list.
- The tool hashes each core archive against its packaged pin and decompresses the program for a separate size and hash check. It never runs the program. The standard `verify` and `install` commands work directly with `--kit ./my-delivery/cores`.
- Both creation commands require a new destination in an idle, private directory. They verify the staged files, then use an atomic rename that refuses an existing destination. Unsupported filesystems may reject this operation. Cleanup skips replacements and unexpected files, so an interrupted or contested operation can leave a hidden `.pwb-kit-*` directory.
- Verification rejects links, extra files, changed contents, noncanonical guides and mismatched hashes. Treat a failed check as a stop signal, even if `--details` reports some matching components. Use trusted instructions until verification succeeds.

### Commands

Set `TRUSTED_APP_SHA256` independently on each computer before running the relevant command.

```sh
python -m proxy_workbench.offline_kit create-delivery \
    --delivery ./my-delivery \
    --app ./dist/proxy-workbench-3.1.0-macos-arm64.dmg \
    --app-sha256 "$TRUSTED_APP_SHA256" \
    --app-version 3.1.0 \
    ./downloads/mihomo-darwin-arm64-v1.19.35.gz \
    ./downloads/mihomo-windows-amd64-v1.19.35.zip

python -m proxy_workbench.offline_kit verify-delivery \
    --delivery ./my-delivery \
    --app-sha256 "$TRUSTED_APP_SHA256" \
    --app-version 3.1.0 \
    --app-name proxy-workbench-3.1.0-macos-arm64.dmg \
    --details
```

### Verify a portable source ZIP

Use `--portable-zip` on both delivery commands for a
[portable source ZIP](../program/portable.md#transfer-a-reproducible-linux-source-zip).
Set `TRUSTED_APP_SHA256` to the independently obtained `zip_sha256` of
the **entire ZIP** on each computer. Keep that value separate from the
folder and its guides.

```sh
python -m proxy_workbench offline-kit create-delivery \
    --portable-zip --delivery ./my-delivery --app "./Proxy Workbench.zip" \
    --app-sha256 "$TRUSTED_APP_SHA256" ./downloads/mihomo-linux-amd64-v1.19.35.gz

python -m proxy_workbench offline-kit verify-delivery \
    --portable-zip --delivery ./my-delivery --app-name "Proxy Workbench.zip" \
    --app-sha256 "$TRUSTED_APP_SHA256" --details
```

The extra check compares the exact ZIP structure, allowed paths, metadata,
file contents and reconstructed SHA-256 manifest without extracting or
executing the app. It runs before creation can publish a folder and after
the ordinary delivery checks succeed on the receiving side. The flag is
local to each invocation. The format-1 delivery files remain compatible.
Without the flag, generic ZIPs retain the basic header and whole-file hash
checks.

A successful result includes `portable_zip` with `zip_sha256`, `manifest_sha256`,
`files` and `bytes`. A missing application gives `app_missing` in the delivery
report. A digest mismatch gives `app_mismatch`. A matching digest with a
noncanonical ZIP gives `invalid_portable_zip`. If another delivery check
failed, `components.portable_zip` can be `not_checked`. Require top-level
`ok: true` before using the delivery.

For the application alone, without any cores, use either command below.
The second needs only Python 3.11+ and one trusted copy of
[`delivery/portable_verify.py`](../../proxy_workbench/delivery/portable_verify.py) obtained separately.
It works without installing Workbench. Neither command checks the surrounding
guides or core files. Workbench up to 3.3.3 refuses the ZIP of a newer release,
so use a program or verifier at least as new as the ZIP.

```sh
python -m proxy_workbench offline-kit verify-portable \
    --app "./Proxy Workbench.zip" --app-sha256 "$TRUSTED_APP_SHA256"
python3 -I -B delivery/portable_verify.py --verify-zip "./Proxy Workbench.zip" \
    --sha256 "$TRUSTED_APP_SHA256"
```

After successful ZIP verification, unpack into an empty private folder.
Use the returned `manifest_sha256` with [`--verify-bundle`](../program/portable.md#transfer-a-linux-source-folder)
to check the unpacked files and dependency metadata.

### Authenticate the complete delivery with Ed25519

Use `proxy-workbench delivery-signature` or the standalone module below.
Both sender and recipient need a trusted Workbench copy with the same core
pins. Supply the application's independently trusted SHA-256 on both sides.
Obtain the signer's public key through an independent trusted channel before
accepting the delivery. Keep it outside the delivery folder.

The public key file contains the 32-byte Ed25519 public key as 64 hexadecimal
digits. The sender supplies the matching 32-byte private seed in the same hex
format through a pipe or redirected standard input. A single final LF or CRLF
is allowed. Keep the seed in private storage on the signing machine. Never
include either key in the arguments, delivery folder or signature file.
The example redirects an existing private file without putting its contents
in shell history. Interactive terminal input is refused.

```sh
python -m proxy_workbench.delivery_signature sign \
    --delivery ./my-delivery --app-sha256 "$TRUSTED_APP_SHA256" \
    --public-key-file ./trusted/signer.pub --signature ./my-delivery.sig \
    --key-stdin < ./private/signer.seed
```

Transfer the original folder and the separate 64-byte `my-delivery.sig`.
Signing refuses an existing output file. On the receiving machine run

```sh
python -m proxy_workbench.delivery_signature verify \
    --delivery ./my-delivery --app-sha256 "$TRUSTED_APP_SHA256" \
    --public-key-file ./trusted/signer.pub --signature ./my-delivery.sig
```

For a portable source ZIP, add `--portable-zip` to **both** commands.
Use `--app-name` and `--app-version` for additional comparisons with expected
release labels. Both commands repeat the ordinary delivery checks, including
the program inside each pinned core archive. The detached signature covers
the ASCII prefix `proxy-workbench/offline-delivery/v1`, one zero byte and
the exact verified bytes of `OFFLINE-DELIVERY.json`. That manifest binds
the application and its labels, the selected platforms, exact CPU builds and core digests,
the listing and both guides. The original delivery format is unchanged.

Accept only exit code 0 and `ok: true`. The receipt includes SHA-256 digests
of the raw public key and manifest. A valid signature authenticates the
delivery against the supplied key. It does not establish freshness or protect
other folders such as a separate Python dependency kit. The original
`verify-delivery` command still checks unsigned format-1 folders and does
not enforce a signature. Use the signature command whenever authentication
is required.

### Signature, update and license limits

- `offline_kit` does not verify OS code signatures (`Developer ID` / `Authenticode`) or Apple notarization (`code_signature_verified: false`, `notarization_verified: false`). Use [`verify_release.py`](../../packaging/verify_release.py) with the complete original release. For signed updates, `python -m proxy_workbench.update_preflight` needs a separately trusted publisher key.
- Creation and verification make no downloads and collect no workspace files. The bilingual guides include license notices for Proxy Workbench and mihomo.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
