# Offline desktop update preview

**No current release supplies the signed update pointer required by this command.** The existing release manifests, GitHub attestations and SHA-256 files serve different purposes. A downloaded installer and a checksum alone cannot pass this preview. For ordinary release checks see [Verify a download](signing.md) and [Download warnings](download-warnings.md).

The command is for testing the update contract with an independently authenticated publisher key. It never downloads, launches, mounts, extracts, installs or replaces a package. It does not create backups, change settings, migrate SQLite or request administrator privileges.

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
* `min_data_schema` and `max_data_schema` are inclusive input bounds. `target_data_schema` is the version written after launch. All three are integers. The preview refuses downgrades and target schemas beyond the current program's support.
* `key_id` is the lowercase hexadecimal SHA-256 of the raw trusted public key. `signature` is a standard Base64 Ed25519 signature.

The signed message starts with the ASCII bytes `proxy-workbench-update-v1` and a single zero byte. Append the UTF-8 encoding of the JSON object without the `signature` field, serialized with Python `json.dumps(fields, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)`.

## Recovery plan

Before a separate installation, stop all writers. Keep the old program and a verified pre-update database and settings backup until the new version has launched and opened the data successfully. If it fails, set the newer data aside and restore the old program with its matching verified backup. Keep later changes separate for recovery. A preview is time-specific and grants no authorization to install later.

The legacy isolated-file transfer helper cannot replace the running interpreter, executable files or installer packages. It preserves a previous copy and pending receipt, blocks replacement of an unresolved copy, and checks the saved file, backup contents and compatible schema before rollback. It is not called by this command.
