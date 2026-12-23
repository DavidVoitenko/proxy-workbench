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
fewer. See the [input limits](../automation/api.md#stage-files-from-the-terminal).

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
[step 3 of the local list workflow](../automation/api.md#check-a-large-local-list).

## Allow for a rolled-back batch

**After 3.2.0, from source.** SQLite can roll back a batch after the worker
has already spent the bytes to read it. To plan for one such interruption,
add `--retry-parts 1` to the preview and confirmation above. You can also
run it with the original confirmed arguments after staging.

```sh
python -m proxy_workbench "$@" --retry-parts 1
python -m proxy_workbench "$@" --status
```

The first command saves the choice in the signed checkpoint. On a completed
upload it verifies the files and reuses the saved IDs offline. On an
incomplete upload it continues staging. Later calls remember the choice.
To revise it, repeat the confirmed command with the new option. A read-only
`--status` cannot change it. The upload approval covers the same original
inputs and destination as before.

- `input_bytes` includes the canonical lines and their newlines. The original
  `source_bytes` can include comments and duplicates.
- `--retry-parts N` reserves N times the size of the largest canonical part.
  A single batch can cover at most one part. Use `--retry-bytes N` instead
  for a specific allowance, including zero. Both accept nonnegative integers
  with a resulting total below 2⁵³ bytes.
- Review `retry_plan.reserve_bytes` and `retry_plan.collect_budget.max_bytes`.
  To use the plan, include the latter as `collect_budget.max_bytes` in
  [your new run request](../automation/api.md#check-a-large-local-list). Keep any other
  limits you need. The command never submits a run or changes a job's limit.
  Changes to parsing rules can require rereading several whole parts.

## Check the remaining budget before resuming

Use the **run** ID with the original collection and a key with `jobs.read`.
This separate command makes one loopback GET without opening your files or
upload checkpoint.

```sh
python -m proxy_workbench stage-inputs --collection "${COLLECTION_ID:?}" \
  --api-port 8765 --run-budget "${JOB_ID:?}"
```

In a [three-part test](../../tests/proxies/jobs/test_stage_inputs181.py) the worker exited
after rolling back a batch in part two. Both runs had 80,044 canonical
bytes, 25,622 bytes saved and 51,222 bytes charged. The extra 25,600 bytes
were spent on the lost batch. The remaining 54,422 bytes include that batch.

| Field at the pause | Exact file size | One part in reserve |
| --- | ---: | ---: |
| `max_bytes` | 80,044 | 160,044 |
| `extra_charged_bytes` | 25,600 | 25,600 |
| `required_max_bytes` | 105,644 | 105,644 |
| `budget_bytes_remaining` | 28,822 | 108,822 |
| `budget_shortfall_bytes` | 25,600 | 0 |
| `reserve_bytes_remaining` | 0 | 54,400 |

`extra_charged_bytes` is the difference between `charged_bytes` and the
committed position `bytes_saved`. It can include previous retries or a
stopped read. `required_max_bytes` adds the full unread tail
(`bytes_remaining`) to charges so far, assuming unchanged rules and no
further interruptions. Without a byte cap, the limit, balance, shortfall
and remaining reserve are `null`.

A paused job with no byte shortfall includes a `resume_request` template.
Check the pause reason and other limits first. Use the original key with
`jobs.control` and the original submission permissions, a fresh
`Idempotency-Key` and an empty JSON object for
`POST /v1/jobs/{id}/resume`. Recheck the balance after resuming.
If there is a shortfall, the existing limit cannot cover the unread tail.
For a separate new run you can use the same staged IDs and explicitly
plan for the observed overhead with `--retry-bytes 25600` in this example.
A new run starts its own queue and may repeat checks.
