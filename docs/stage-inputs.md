# Resume a large TXT upload from the terminal

**After 3.2.0, from source.** Use `stage-inputs` to prepare your own TXT
files for a private collection on the loopback API. Staging returns IDs.
It leaves membership unchanged and starts no checks.

## Preview and stage

This example uses a POSIX shell and a Python environment with the current
checkout installed. Start in a private local directory that contains
`first.txt` and `second.txt`. Set `COLLECTION_ID` to an existing private
collection. Use one credential-free address per line in UTF-8. Blank lines
and lines starting with `#` are ignored. Each file needs a usable address.
For local addresses or hostnames you own, add `--allow-private-endpoints`
before previewing and keep it for all subsequent commands.

```sh
set -- stage-inputs --collection "${COLLECTION_ID:?}" --api-port 8765 \
  --chunk-kib 1024 --input ./first.txt --input ./second.txt
python -m proxy_workbench "$@"
```

Preview works offline without a key. Verify the collection, port, policy
and totals. `rows` counts address lines and `candidates` counts normalized
addresses after removing duplicates within each part. Parts end on a line
boundary. Choose 64–2048 KiB per part and keep the total at 128 parts or
fewer. See the [input limits](api.md#stage-files-from-the-terminal).

Start your loopback API and set `PROXY_WORKBENCH_KEY` privately in the
environment. The key needs `import.read` and `import.commit` for the
collection. Use a fresh checkpoint path for a new upload. Paste the
reviewed `approval_sha256` value when prompted.

```sh
printf 'Reviewed approval_sha256: '
read -r APPROVAL
set -- "$@" --confirm "${APPROVAL:?}" --resume ./morning.stage
python -m proxy_workbench "$@"
```

Keep `morning.stage`, its companion `.lock` file and the original inputs
private. Only the local API at 127.0.0.1 receives the normalized addresses.
The checkpoint holds IDs, hashes, part positions and counts, and recovery
data authenticated with the key. It contains no paths, addresses, comments
or API secret.

## Check progress offline

After an interruption, reuse the confirmed arguments in the same shell.
In a new shell, rebuild both `set --` commands with the same values,
including the original approval. Set the same API key for verification.

```sh
python -m proxy_workbench "$@" --status
```

This checks the existing checkpoint and inputs locally. It makes no
requests, writes no checkpoint and omits the private IDs. For example, if
the last reply was lost, these fields may appear alongside the totals.

```json
{"state":"incomplete","parts":32,"acknowledged_parts":31,"remaining_parts":1,"pending_reply":true}
```

`acknowledged_parts` counts saved IDs. `remaining_parts` includes the part
with an uncertain outcome. `pending_reply` means the client saved a request
for replay. The API may already have accepted that part. A completed
checkpoint reports `staged` and zero remaining parts. Local status cannot
verify that the server still holds the files.

## Continue and retrieve IDs

Use the original API workspace and repeat the confirmed command.

```sh
python -m proxy_workbench "$@"
```

The client verifies the key and recalculates the approval over every input
byte, including comments, file boundaries and order, the collection, port,
chunk size and endpoint policy. It reuses the authenticated normalization
results for acknowledged parts. Remaining parts are parsed again. An older
checkpoint requires a full pass and gains the extra metadata on the next
checkpoint write.

Before each commit the client saves its preview digest and the information
needed to repeat the same idempotency key. A lost response can therefore
recover the original ID, even across a server restart. If all parts were
already acknowledged, the command returns the saved receipt offline.

- On `preview_expired`, verify the service and collection, then repeat the
  same command for a new preview of the unfinished part.
- On `approval_changed` or `input_changed`, restore the original inputs
  and options. For a deliberate change, review a new preview and use a
  separate checkpoint.
- On `invalid_resume`, check the key, checkpoint path and file permissions.
  Status requires an existing checkpoint. Keep the original file intact
  while investigating a missing reply.

Save the ordered `local_input_ids` from the completed receipt. To start a
check separately, use the same key with `jobs.submit` and follow
[step 3 of the local list workflow](api.md#check-a-large-local-list).
