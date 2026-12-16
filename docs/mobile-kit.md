# Transfer an Android client offline

Use `proxy-workbench mobile-kit` or `python -m proxy_workbench.mobile_kit` on
a trusted computer. Carry the folder separately from the [core kit](offline-kit.md).
The tool works with one local APK. It never downloads, installs, launches or
repackages the Android client.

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

## Limits

The tool checks a bounded ZIP container and the binary XML envelope of
`AndroidManifest.xml`. It supports single APK files up to 512 MiB with
stored or deflated members, an Android manifest up to 4 MiB and a license
up to 512 KiB. It refuses links and extra files. The operator supplies
the client name, version and license. These labels are not extracted from
the APK. The result always includes `apk_certificate_verified: false`.
Verify the Android signing certificate with the publisher separately.
No check here establishes installability, code safety or device compatibility.
