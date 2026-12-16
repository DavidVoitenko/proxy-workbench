# Family kit for an offline handover

Use a trusted copy of Proxy Workbench on the sender's and recipient's
computers. Both copies need the same pinned core release. Prepare the
software and its Python dependencies before going offline. The commands
below also work as `python -m proxy_workbench.family_kit`.

The handover contains one existing [Android client kit](mobile-kit.md),
one [core-only offline kit](offline-kit.md), bilingual instructions and
optionally one encrypted device export. It does not install software,
activate a profile, contact a provider or change an existing workspace.

## Sender

1. Prepare the two component folders using their original commands. Include
   only software you are allowed to share. Keep the independently obtained
   APK SHA-256 and the trusted mobile kit manifest SHA-256 separately.
2. Set `APK_HASH` and `MOBILE_HASH` to those values. Choose a new destination
   outside both source folders under an existing, trusted private parent.
3. To transfer the two kits without any personal configuration, run

```sh
proxy-workbench family-kit create --kit ./family \
  --mobile-kit ./android-kit --offline-kit ./my-kit \
  --apk-sha256 "$APK_HASH" --mobile-manifest-sha256 "$MOBILE_HASH"
```

To include one private device profile, use this alternative command.
Review the exact export first. `--confirm-profile` authorizes sharing
**all** its contents, including any embedded credentials. Use only a
profile intended for this recipient. An offline copy can keep working
after an invitation expires.

```sh
proxy-workbench family-kit create --kit ./family-private \
  --mobile-kit ./android-kit --offline-kit ./my-kit \
  --apk-sha256 "$APK_HASH" --mobile-manifest-sha256 "$MOBILE_HASH" \
  --profile ./private/personal-device.json --profile-format sing-box \
  --confirm-profile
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
| `mobile/` | Original APK, license, mobile guide and manifest |
| `cores/` | Original pinned archives and listing |
| `profile.sealed` | Optional encrypted profile |
| `FAMILY-KIT.json` | Component digests, platform selection and integrity information |

Send the receipt's **`manifest_sha256`** to the recipient through a
separate trusted channel. This is the family manifest digest. Keep it
distinct from `mobile_manifest_sha256`. Communicate the passphrase privately
and separately from the transfer medium.

## Recipient

Obtain the APK hash independently and the family digest from the sender.
Use those values for `APK_HASH` and `FAMILY_HASH`. Before relying on any
instructions inside the folder, run the following command on your trusted
computer. Replace `./family-private` with the actual folder.

```sh
proxy-workbench family-kit verify --kit ./family-private \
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
proxy-workbench family-kit receive --kit ./family-private \
  --apk-sha256 "$APK_HASH" --manifest-sha256 "$FAMILY_HASH" \
  --profile-into ./my-private-import --confirm-plaintext
```

The command writes one plaintext file under the new directory, using
the standard Workbench export filename. On Windows this requires Python
3.13 or later for private directory creation. Use a filesystem that
enforces private permissions and supports exclusive directory publication.
Import only into the intended client. Keep the plaintext off shared
storage and out of synchronization folders. The family kit remains sealed.
