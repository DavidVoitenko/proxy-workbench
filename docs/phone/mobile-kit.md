# Transfer an Android client offline

Use `proxy-workbench mobile-kit` or `python -m proxy_workbench.mobile_kit` on
a trusted computer. Carry the folder separately from the [core kit](../proxies/offline-kit.md).
The tool works with one local APK supplied by the operator. Creation,
signing and verification leave Android devices alone. Only an explicitly
confirmed `install` requests installation. The tool brings no
APK of its own and never downloads, launches or repackages one. The project has its own Android app,
[Workbench VPN](personal-vpn-android.md). You can [pass it on without internet](../start/without-internet.md)
without this tool.

## Prepare a folder

Use a release you have permission to share. Obtain its SHA-256 independently
from a trusted publisher channel. Supply the actual license text and the
HTTPS URL for the corresponding source. The example uses fictional labels.
Replace them and set `APK_HASH` to the independently obtained 64 hex digits.

```sh
proxy-workbench mobile-kit create --kit ./android-kit \
  --apk ./downloads/example.apk --apk-sha256 "$APK_HASH" \
  --name "Example Client" --version 2.0.1 \
  --source-url https://example.invalid/client/source/v2.0.1 \
  --license LicenseRef-Example --license-file ./downloads/LICENSE.txt \
  --confirm-redistribution
```

The confirmation records your decision. Workbench cannot determine your
redistribution rights or whether a link alone meets the license terms.
Supply any additional required materials separately. Use public labels and
a source URL without credentials, query strings or fragments. The destination
must be new and have an existing, trusted parent folder.

The sender gets a JSON receipt. Save its `manifest_sha256` separately. The
folder contains exactly four files.

| File | Contents |
| --- | --- |
| `client.apk` | Unchanged APK bytes |
| `LICENSE.txt` | Supplied UTF-8 license text |
| `READ-ME.txt` | English and Russian verification instructions |
| `MOBILE-KIT.json` | Client labels, source URL, redistribution confirmation, file sizes and SHA-256 values |

## Verify the transferred folder

Use your own trusted copy of Workbench and the independently obtained APK
digest. Set `KIT_HASH` to the manifest digest received through a trusted
channel separate from the folder.

```sh
proxy-workbench mobile-kit verify --kit ./android-kit \
  --apk-sha256 "$APK_HASH" --manifest-sha256 "$KIT_HASH"
```

Alternatively use the sender's detached signature below. The APK digest
remains mandatory in either case. When both forms of proof are supplied,
both must pass. Check for exit code 0 and `ok: true`. Code 1 means refusal,
and code 2 means invalid arguments. Recopy missing, extra or changed files
from an independently trusted source before trying again.

## Use a detached Ed25519 signature

The signer needs the trusted manifest digest from creation and a private
Ed25519 seed supplied by a pipe or redirected stdin as 64 hex digits.
Keep the seed on the signing machine. Store the signature outside the
kit. An existing output is never overwritten.

```sh
proxy-workbench mobile-kit sign --kit ./android-kit \
  --apk-sha256 "$APK_HASH" --manifest-sha256 "$KIT_HASH" \
  --public-key-file ./trusted/signer.pub --signature ./android-kit.sig \
  --key-stdin < ./private/signer.seed
```

The recipient needs the detached signature and a public key obtained
independently from the signer. The public key file contains 64 hex digits.
Keep both files outside the kit.

```sh
proxy-workbench mobile-kit verify --kit ./android-kit \
  --apk-sha256 "$APK_HASH" --public-key-file ./trusted/signer.pub \
  --signature ./android-kit.sig
```

The raw 64-byte signature covers the ASCII prefix
`proxy-workbench/mobile-kit/v1`, one zero byte and the exact canonical
manifest. `signature_verified` refers only to the transfer signature.

## Install on your own USB device

This optional command requires a computer with a trusted Android SDK
(Platform Tools and a specific Build Tools release), a compatible JDK
and an **already authorized**, physically connected Android device.
Use absolute, non-linked SDK and JDK directories outside the transfer
folder. The tools used are `platform-tools/adb`, `build-tools/VERSION/aapt2`
and `build-tools/VERSION/lib/apksigner.jar` with that JDK's Java executable.
Use local installations you trust. The command does not download tools.

The existing local ADB server must answer at `127.0.0.1:5037` with the
same protocol version as the selected ADB client. The command does not
enable debugging, authorize devices, request pairing, connect over Wi-Fi
or change the device's active user. The active Android user must be 0.
Use a private machine with a trusted ADB server. Do not reconnect devices
or restart the server between preview and confirmation.

Obtain the exact USB serial from the authorized device list. Obtain the
expected application ID and the SHA-256 fingerprint of the **Android signing
certificate** independently from the publisher. Use 64 hexadecimal digits
without colons for `CERT_HASH`. It differs from both the APK hash and the
sender's Ed25519 key. The examples below use a POSIX shell and a local SDK
version selected through `BUILD_TOOLS`, such as `35.0.1`.

### Preview

```sh
proxy-workbench mobile-kit install --kit ./android-kit \
  --apk-sha256 "$APK_HASH" --manifest-sha256 "$KIT_HASH" \
  --sdk "$SDK" --build-tools "$BUILD_TOOLS" --java-home "$JDK" \
  --package-id "$PACKAGE_ID" --cert-sha256 "$CERT_HASH" --serial "$SERIAL"
```

The ordinary kit checks run first. As in `verify`, you can replace
`--manifest-sha256` with the trusted public key file and detached signature.
The preview copies the verified APK into a private temporary directory,
checks the APK signature and single signing certificate with `apksigner`,
and reads the application ID and numeric version code with `aapt2`.
It requires one exact serial match in the authorized device list and
selects that device's USB transport ID. Unsupported or ambiguous device
or package output stops the operation.

Review `action`, `package_id`, `signer_sha256`, `device_fingerprint`,
`installed_version_code` and `target_version_code`. The device fingerprint
binds the serial, USB path, transport ID and Android build fingerprint.
The `install_preview` digest also binds the kit, operation and local tool
file identities. A successful preview has `preview: true` and
`attempted: false`. It installs nothing.

### Confirm the exact preview

Use the reviewed `install_preview` value for `PLAN_HASH`. Re-enter the exact
device serial as `CONFIRMED_SERIAL`. Repeat the original arguments unchanged.

```sh
proxy-workbench mobile-kit install --kit ./android-kit \
  --apk-sha256 "$APK_HASH" --manifest-sha256 "$KIT_HASH" \
  --sdk "$SDK" --build-tools "$BUILD_TOOLS" --java-home "$JDK" \
  --package-id "$PACKAGE_ID" --cert-sha256 "$CERT_HASH" --serial "$SERIAL" \
  --confirm "$PLAN_HASH" --confirm-serial "$CONFIRMED_SERIAL"
```

The default action allows only a new installation. For an existing
installation, add `--allow-update` to **both** commands and review a new
preview. The update must have a higher numeric version code. Android's
package manager enforces signing compatibility. An update can affect
other users of the same installed package. The tool refuses equal versions,
downgrades and ambiguous retained-data states. It never uninstalls the
package, clears app data, forces a downgrade or grants runtime permissions.
An app's own data migrations remain the publisher's responsibility.

Confirmation repeats the trust and device checks, then streams only the
verified APK to Android's package manager on the selected transport.
No transfer keys, profiles or kit metadata accompany it. The CLI issues
no application-launch command. Follow any confirmation shown on the device.

Require `installed: true` and `code: installed` or `code: updated` for success.
The result requires a package-manager success response and a subsequent
matching version on the selected device. If the device disconnects or
times out, `installation_unconfirmed` means the outcome is unknown. Inspect
the device before retrying. Do not remove the existing app to resolve a
signing mismatch. Recheck the device, publisher and intended release.

## Limits

The tool checks a bounded ZIP container and the binary XML envelope of
`AndroidManifest.xml`. It supports single APK files up to 512 MiB with
stored or deflated members, an Android manifest up to 4 MiB and a license
up to 512 KiB. It refuses links and extra files. The operator supplies
the client name, version and license. These labels are not extracted from
the APK by the transfer commands. Those commands return
`apk_certificate_verified: false`. Only the optional installation preview
and confirmed installation compare the actual signing certificate. They
require an ordinary single APK, one signer, and supported Android tools
and device shell commands. These checks do not establish code safety or
device compatibility.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
