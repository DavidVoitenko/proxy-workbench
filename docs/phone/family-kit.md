# Family kit for an offline handover

Use a trusted copy of Proxy Workbench on the sender's and recipient's
computers. Both copies need the same pinned core release. Prepare the
software and its Python dependencies before going offline. The commands
below also work as `python -m proxy_workbench.family_kit`.

The handover contains one existing [Android client kit](mobile-kit.md),
one [core-only offline kit](../proxies/offline-kit.md), bilingual instructions and
optionally one encrypted device export. It does not install software,
activate a profile, contact a provider or change an existing workspace.

## Sender

1. Prepare the two component folders using their original commands. Include
   only software you are allowed to share. Keep the independently obtained
   APK SHA-256 and the trusted mobile kit manifest SHA-256 separately.
2. Set `APK_HASH` and `MOBILE_HASH` to those values. Choose a new destination
   outside both source folders under an existing, trusted private parent.
   For a handover with a PDF, create an empty parent such as `./handover`
   on the sender's computer first.
3. To transfer the two kits without any personal configuration, run

```sh
proxy-workbench family-kit create --kit ./family \
  --mobile-kit ./android-kit --offline-kit ./my-kit \
  --apk-sha256 "$APK_HASH" --mobile-manifest-sha256 "$MOBILE_HASH"
```

To include one private device profile and a printable import sheet, use
this alternative command.
Review the exact export first. `--confirm-profile` authorizes sharing
**all** its contents, including any embedded credentials. Use only a
profile intended for this recipient. An offline copy can keep working
after an invitation expires.

```sh
proxy-workbench family-kit create --kit ./handover/family-private \
  --mobile-kit ./android-kit --offline-kit ./my-kit \
  --apk-sha256 "$APK_HASH" --mobile-manifest-sha256 "$MOBILE_HASH" \
  --profile ./private/personal-device.json --profile-format sing-box \
  --confirm-profile --print-guide
```

The hidden prompt requests a new passphrase twice. Use a unique, strong
passphrase of 12–1,024 characters. For automation, `--passphrase-stdin`
reads a single UTF-8 passphrase from a pipe or redirected input, without
a second prompt. Keep the passphrase out of arguments, logs and the kit.

The supported Workbench exports are `sing-box` JSON, `clash` in the
JSON-compatible YAML form emitted by Workbench, `links` and `base64`.
The limit is 256 KiB. Format recognition does not assess routing rules,
ownership or recipient compatibility. Every included profile is encrypted
with AES-256-GCM using the existing scrypt key derivation and fresh salt
and nonce. The encrypted material includes the format and the original
file bytes. The authenticated context binds it to both component kits.

Creation checks each source and verifies the staged copy before publishing
the new folder. It refuses to overwrite an existing destination. Transfer
the entire folder without adding files.

| Item | Purpose |
| --- | --- |
| `START.txt` | English and Russian instructions |
| `mobile/` | Original `client.apk`, `LICENSE.txt`, source URL in `READ-ME.txt` and APK hash in `MOBILE-KIT.json` |
| `cores/` | Original pinned archives and listing |
| `profile.sealed` | Optional encrypted profile |
| `PRINT.html` | Optional bilingual print sheet with an offline import QR |
| `FAMILY-KIT.json` | Component digests, platform selection and integrity information |

Send the receipt's **`manifest_sha256`** to the recipient through a
separate trusted channel. This is the family manifest digest. Keep it
distinct from `mobile_manifest_sha256`. Communicate the passphrase privately
and separately from the transfer medium.

### Create the entire folder including a PDF

If the sender already has Playwright and its Chromium browser available,
use `--pdf-guide` instead of `--print-guide`. The two options are mutually
exclusive. The recipient needs no browser automation software. Prepare
the profile, component folders and independent hashes as above.

```sh
proxy-workbench family-kit create --kit ./handover/transfer \
  --mobile-kit ./android-kit --offline-kit ./my-kit \
  --apk-sha256 "$APK_HASH" --mobile-manifest-sha256 "$MOBILE_HASH" \
  --profile ./private/personal-device.json --profile-format sing-box \
  --confirm-profile --pdf-guide
```

The sender gets a new directory containing **kit/** and **PRINT.pdf**.
Use `--kit ./handover/transfer/kit` for `verify` and `receive`. The print
sheet is outside the verified subfolder. It carries the family manifest
digest and the APK hash, never the passphrase, profile bytes or account
details. Share the expected `pdf_sha256` separately and compare it before
opening the PDF. A page supplied with the files cannot establish their
authenticity. The QR carries a receipt for `receive --scan`.

Both languages appear on the same A4 page. Enter the printed command
as a single line, with a space before `--scan`. For this layout, `FOLDER`
means `./handover/transfer/kit`. Set `NEW_DIR` to a new private directory
outside **all of** `./handover/transfer`. With `kit/` beside `PRINT.pdf`,
`receive` refuses to write anywhere under that transfer folder, including
beside the PDF. If the files have been renamed or separated, choose a
destination off the transfer medium yourself.

The sender's `create --pdf-guide` receipt includes the PDF hash.
The recipient's `verify` and `receive` commands examine `kit/` alone.
Their `pdf_requires_print: true` refers to the HTML inside it. It says
nothing about the separate PDF.

The isolated browser renders the built-in page in memory with offline
networking. Workbench never feeds an HTML file from the source folder
to the browser. A missing renderer, unavailable browser sandbox or QR
error prevents publication of the folder. For manual printing, start
again with `--print-guide` as described below.

### Print or save the PDF

`--print-guide` requires a confirmed profile. The receipt includes
`print_guide: "PRINT.html"` and `pdf_requires_print: true`. Workbench embeds
its own QR encoder in the local document. **Saving the PDF is a manual
browser step.** No web server or internet connection is needed.

1. On the sender's computer, open the newly created
   `./handover/family-private/PRINT.html` locally. Enable local JavaScript
   for rendering the QR. Check that the code appears in print preview.
2. Choose **Print → Save as PDF**, A4, with browser headers and footers
   off. Save as `./handover/PRINT.pdf` beside `family-private/`. Keep the
   PDF outside the verified subfolder. Extra files there fail verification.
3. Copy the single `handover/` folder to the transfer medium. For Bluetooth
   or Quick Share, preserve the complete directory structure. Give a printed
   copy directly to the intended recipient or send the family digest over
   a separate trusted channel. A PDF travelling with the files is only a
   convenience copy and is outside the verified inventory.

The QR is plain text, `PWBFAMILY1-` followed by the 64 lowercase hex digits
of the **family** manifest SHA-256. It has no password, profile data, service
address, command or network link. Use it with Workbench's `receive --scan`
on the computer. A phone's VPN client cannot import this QR directly.
The profile stays encrypted in the folder until `receive` succeeds.

The printable format (v2) commits to the HTML template with the 64 receipt
digits zeroed. Verification regenerates the page using the actual family
digest and checks every byte, including the embedded QR encoder. Use the
same Workbench build on both computers. Omitting both guide options retains
the original format (v1), including for sealed profiles.

## Recipient

Obtain the APK hash independently and the family digest from the sender.
Use those values for `APK_HASH` and `FAMILY_HASH`. Before relying on any
instructions inside the folder, run the following command on your trusted
computer. Replace `./handover/family-private` with the actual verified
subfolder. With a trusted paper copy, the 64 digits after `PWBFAMILY1-`
are `FAMILY_HASH`.

```sh
proxy-workbench family-kit verify --kit ./handover/family-private \
  --apk-sha256 "$APK_HASH" --manifest-sha256 "$FAMILY_HASH"
```

Require exit code 0 and `ok: true`. A refusal returns 1 and invalid
arguments return 2. Stop on any error. Verification repeats the mobile
and core checks, checks the complete inventory and compares the sealed
profile with the trusted manifest without asking for the passphrase.
The authentication tag and profile format are checked during decryption.

Review `mobile/READ-ME.txt` and the license. Verify the Android signing
certificate independently with the publisher. Use `cores/` with the
ordinary offline kit workflow only if needed on a supported computer.
Neither of those steps needs a decrypted profile.

When `encrypted_profile` is true and you want to import the profile,
choose a new private directory on the recipient's machine outside the
transfer folder. The following command repeats verification before it
asks for the passphrase.

```sh
proxy-workbench family-kit receive --kit ./handover/family-private \
  --apk-sha256 "$APK_HASH" --manifest-sha256 "$FAMILY_HASH" \
  --profile-into ./my-private-import --confirm-plaintext
```

Alternatively, scan the separately trusted sender's sheet as text into a
plain text field. Expect only `PWBFAMILY1-` and 64 lowercase hex digits.
Do not scan into a shell or execute the scan. Set `CODE` to that complete
string and use this command. It performs the same verification, including
the independently obtained APK hash, before prompting for the passphrase.
Use exactly one of `--scan` and `--manifest-sha256`.

```sh
proxy-workbench family-kit receive --kit ./handover/family-private \
  --apk-sha256 "$APK_HASH" --scan "$CODE" \
  --profile-into ./my-private-import --confirm-plaintext
```

The command writes one plaintext file under the new directory, using
the standard Workbench export filename. On Windows this requires Python
3.13 or later for private directory creation. Use a filesystem that
enforces private permissions and supports exclusive directory publication.
Transfer that file directly to your device over a cable and use the
intended client's local file import for the selected format. Keep the
plaintext off shared storage and out of synchronization folders. The
family kit remains sealed.

## Reproduce the offline check

From a source checkout, run `python -m unittest tests.vpn.devices.test_family_kit`
for the browser-free check. On macOS with Playwright, its matching
Chromium and Swift already available, include the PDF check as follows.
Use the local Playwright browser cache path if it differs from the default.

```sh
PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/Library/Caches/ms-playwright}" \
  WORKBENCH_FAMILY_PDF_TEST=1 python -m unittest -v tests.vpn.devices.test_family_kit
```

The test uses synthetic Android and core archives, test release hashes
and English and Russian profile data. Separate CLI processes use temporary
sender and recipient homes. The test checks both languages, reads each QR
from the rendered page, passes the scan to `receive` and compares the
recovered bytes with the original. It also checks refusal of an incorrect
receipt, a wrong passphrase and a destination inside the transfer.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
