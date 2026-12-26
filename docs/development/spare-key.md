# Switch to a spare desktop update signing key

[Русский](spare-key.ru.md)

First distribute a build that can verify a key change. The previous signer must still be available and trusted. Store the spare private key separately. This procedure covers only the desktop update catalog.

## Authorize one release

Prepare the public keys `old.pub` and `next.pub`. Independently verify the SHA-256 fingerprint of the raw 32 bytes of each public key. Put the verified fingerprints in `OLD_SHA256` and `NEXT_SHA256`. Replace `4.5.1` with the exact target version and choose a new output file.

Run this command on the previous signer’s machine. Enter the private key at the hidden prompt. Authorization lasts seven days by default. You can choose from 1 to 90 days.

```sh
python3 packaging/rotate_update.py --current old.pub --current-sha256 "$OLD_SHA256" --issue next.pub --new-sha256 "$NEXT_SHA256" --version 4.5.1 --valid-days 7 --output change.json
```

## Build and sign the catalog

1. Transfer only the public keys and the public authorization `change.json`. Build the target version with the new public key and fingerprint in `UPDATE_PUBLIC_KEY` and `UPDATE_PUBLIC_KEY_SHA256`.
2. For GitHub Actions, set `UPDATE_TRANSITION` to the contents of `change.json` and `UPDATE_PREVIOUS_SHA256` to the verified previous fingerprint. For local signing, add `--transition change.json` to `packaging/sign_update.py --release-dir ...`.
3. Sign the catalog with the new key using the usual protected input.

## Verify the change

From the previous version, verify the authorization and the signed catalog. Replace `updates.json` with the path to the resulting catalog and choose a new output file.

```sh
python3 packaging/rotate_update.py --current old.pub --current-sha256 "$OLD_SHA256" --verify change.json --catalog updates.json --output verified.pub
```

Compare the fingerprint and test the upgrade on a separate installation. Confirm that the new build trusts the new key. The app leaves any pinned key in place. If you use a separate trust file, install the verified public key manually.

Clear both temporary transition variables for subsequent releases. Installations that missed the change need a fresh authorization for the exact target version. Expired authorizations and those without an expiry date are invalid.

Need help? Ask an AI or contact the project.
