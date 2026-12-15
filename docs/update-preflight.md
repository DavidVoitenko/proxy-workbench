# Offline desktop update preview

**No current release supplies the signed update pointer required by this command.** The existing release manifests, GitHub attestations and SHA-256 files serve different purposes. A downloaded installer and a checksum alone cannot pass this preview. For ordinary release checks see [Verify a download](signing.md) and [Download warnings](download-warnings.md).

The command is for testing the update contract with an independently authenticated publisher key. It never downloads, launches, mounts, extracts, installs or replaces a package. It does not create backups, change settings, migrate SQLite or request administrator privileges.

Use a private local directory with no concurrent writers. The download checker, signer and preview require nonempty regular files and reject symbolic links as file inputs. They compare the opened file with the selected path before and after reading. The signer and preview read the digest and container header through the same file descriptor. These checks do not lock the directory or authenticate the source of a download.

## Preview a local candidate

Use an existing, stopped installation's data directory or a complete offline copy. Set `PUBLIC_KEY_HEX` to an independently trusted 32-byte Ed25519 **public** key encoded as 64 hexadecimal digits. Never take the trust key from the candidate or its manifest. Never supply a private key.

```sh
python -m proxy_workbench.update_preflight \
  --manifest /local/update.json \
  --artifact /local/proxy-workbench-VERSION-macos-arm64.dmg \
  --data /local/offline-data \
  --publisher-key "${PUBLIC_KEY_HEX:?trusted public key required}"
```

Substitute the real filename and version. The command prints JSON. Exit 0 and `preview_only` mean the local checks passed. Exit 1 means the candidate was refused. Invalid command syntax returns 2. There is no apply option.

| Result | Next step |
| --- | --- |
| `signed_update_manifest_required`, `trusted_public_key_required`, `publisher_key_mismatch`, `invalid_publisher_signature` | Stop. Confirm the publisher identity and the independent source of the public key. |
| `wrong_artifact_pointer`, `artifact_mismatch`, `unexpected_container`, `changed_during_check` | Leave the file unopened. Verify version, platform, filename and origin. |
| `close_database_first`, `database_changed`, `database_not_verified` | Stop writers and check a consistent local copy. Preserve all journals. |
| `unsupported_database`, `unsafe_schema_transition` | Keep the current program and data together. Never lower the SQLite schema number manually. |
| `pending_update` | Preserve both versions and the backup. Resolve the earlier update before considering another. |

The supported targets are the Windows x64 setup EXE and macOS ARM64 or x86_64 DMG. The tool checks the local target name, package size, SHA-256 and basic PE or UDIF headers. `publisher_verified` applies to the Ed25519 signature on the manifest. `package_verified` means the file matched that signed description and the container header checks. Neither field verifies the full installer internals, Authenticode, Apple notarization or malware safety. Docker and Python installations use their own package managers.

## Signed pointer contract

The UTF-8 JSON object may be at most 64 KiB. Duplicate or extra keys are rejected. The following fields are required.

* `product` equals `proxy-workbench`, `channel` equals `stable`, and `version` is a newer three-part numeric version without a leading v.
* `url` must exactly equal the project GitHub Releases download URL for tag `vVERSION` and the selected filename. It is compared locally. It is never followed.
* `sha256` is the package's 64-digit hexadecimal SHA-256. `size` is its positive integer byte length.
* `min_data_schema` and `max_data_schema` are inclusive input bounds. `target_data_schema` is the version written after launch. All three are positive integers. The preview refuses downgrades and target schemas beyond the current program's support.
* `key_id` is the lowercase hexadecimal SHA-256 of the raw trusted public key. `signature` is the canonical padded Base64 encoding of the 64-byte Ed25519 signature.

The signed message starts with the ASCII bytes `proxy-workbench-update-v1` and a single zero byte. Append the UTF-8 encoding of the JSON object without the `signature` field, serialized with Python `json.dumps(fields, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)`.

## Prepare a signed pointer (maintainers)

`packaging/sign_update.py` writes the pointer described above for one local release file. It works offline: it reads the file to measure its size, SHA-256 and container header. It never downloads, uploads, opens, mounts or installs anything. The project holds no publisher key, and the release workflows do not call this script.

Start with a dry run. It checks the artifact and prints the fields it would sign. It writes nothing and asks for no key.

```sh
python packaging/sign_update.py \
  --artifact dist/proxy-workbench-VERSION-macos-arm64.dmg \
  --min-data-schema 18 --max-data-schema 21 --target-data-schema 21 \
  --public-key "${PUBLIC_KEY_HEX:?published public key required}"
```

* The filename must be an official target: `proxy-workbench-VERSION-macos-arm64.dmg`, `-macos-x86_64.dmg` or `-windows-x64-setup.exe`. `VERSION` is three numeric parts without a leading v or leading zeros. The `url` is derived from it, so a renamed file cannot point to another release.
* `1 <= min_data_schema <= target_data_schema <= max_data_schema` is required. The preview additionally refuses a target above the installed program's schema and a version that is not newer than the installed one. Those checks depend on the user's installation and are not repeated here.
* The DMG must end with a UDIF `koly` trailer. The EXE must have matching PE machine and optional header types. A Windows x64 setup can use an x86 PE32 or x64 PE32+ bootstrap.

Add `--sign --output NEW_FILE` to sign. The private key is the raw 32-byte Ed25519 seed as 64 hexadecimal digits. By default the command asks for it at a hidden prompt and stops if the terminal cannot hide the input. With `--key-stdin` it reads only the first line of standard input. There is no option that takes the key as an argument, and unrecognized arguments are rejected without echoing their values. The key is never printed or written.

```sh
python packaging/sign_update.py ... --sign --output dist/update.json
```

Before writing, the command refuses to continue if the key does not belong to `--public-key`. It then serializes the manifest, reads it back with the same duplicate-key, field and Ed25519 checks the preview uses, and confirms the artifact did not change after hashing. The command checks the local output path before asking for the key. It reads back the temporary file before publishing it atomically, without replacing an existing file. It checks the destination again after publication. If another writer changes or replaces that file, the command reports failure and leaves the destination alone. Treat any output from a failed run as unverified. The command prints JSON. Exit 0 means `dry_run` or `signed`, exit 1 means refused, and exit 2 means invalid syntax.

| Code | Meaning |
| --- | --- |
| `unsupported_artifact_name`, `local_file_required`, `unexpected_container`, `file_unavailable` | Use the original, complete release file with its official name. |
| `invalid_schema_contract` | Correct the schema bounds. |
| `trusted_public_key_required`, `invalid_private_key`, `private_key_required`, `private_key_mismatch` | Check the key pair. Never publish the private key. |
| `changed_during_check`, `output_exists`, `output_write_failed` | Stop concurrent writers, check the files and choose a new local output path. |

Before publishing, run the preview above on a copy of real user data with the independently published public key. Signing proves only that the key holder described these bytes. It does not replace Authenticode, Apple notarization or a malware scan.

## Recovery plan

Before a separate installation, stop all writers. Keep the old program and a verified pre-update database and settings backup until the new version has launched and opened the data successfully. If it fails, set the newer data aside and restore the old program with its matching verified backup. Keep later changes separate for recovery. A preview is time-specific and grants no authorization to install later.

The legacy isolated-file transfer helper cannot replace the running interpreter, executable files or installer packages. It preserves a previous copy and pending receipt, blocks replacement of an unresolved copy, and checks the saved file, backup contents and compatible schema before rollback. It is not called by this command.
