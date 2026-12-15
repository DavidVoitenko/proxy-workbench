# Integrity of your own service, offline

`python -m proxy_workbench.integrity` turns a local reference file into a standard check rule and explains saved results. It makes no network requests, opens no database and never prints response bodies, file names or proxy addresses — only sizes, offsets, SHA256 digests and counters. JSON inputs are parsed with `json`; nothing is evaluated.

Use it only for an HTTPS service you run yourself. The tool cannot verify ownership; you name the URL explicitly.

## Build a rule

```sh
python -m proxy_workbench.integrity rule --reference health.txt \
    --url https://status.example.org/health.txt --out service.json
./run.sh test --input my-list.txt --config service.json --json > saved.json
```

The file is read up to `--max-bytes` (default 1 MiB, at most 8 MiB, the checker's per-target body cap). A larger or empty file is refused: no rule is built from part of a file. The output is a `--config` accepted by the existing `target_config` loader:

```json
{"targets": [{"name": "integrity 4a1e67f2fe1d", "url": "https://status.example.org/health.txt",
  "method": "GET", "statuses": [200], "sha256": "4a1e…0f92",
  "min_body_bytes": 12, "max_body_bytes": 12}]}
```

- `sha256` is the checker's standard rule: the hash of the raw response body.
- `min_body_bytes` = `max_body_bytes` is the known length. A longer response is cut off at that length (`response_limit`), a shorter one fails the size rule; both are recorded as `unverified`, never as `matched`. `--no-exact-length` leaves only the hash. If the length exceeds 1 MiB, run the check with `--max-bytes` at least that large (the tool prints the value).
- `--bom keep|strip` and `--newlines keep|lf|crlf` normalize the reference before hashing. Use them when the copy on disk differs from what the service serves only by a UTF-8 BOM or line endings (for example, a Windows checkout). Newlines in UTF-16/32 files are refused rather than corrupted.
- `--status` (repeatable) replaces the expected status list `[200]`.
- Refused URLs: anything but `https://`, user info, a `#fragment` (never sent to the server), and query parameters named like secrets (`token`, `key`, `api_key`, `sig`, `session`, …) — the config file must not store them.
- `--out` writes a new file and never overwrites; `--json` prints the config together with source/rule facts (length, BOM, newline style).

## Explain the evidence

```sh
python -m proxy_workbench.integrity report --reference health.txt \
    --sample saved-response.txt --results saved.json --config service.json \
    --expected-bytes 12 --target-index 0 [--json]
```

All inputs are local files you already have:

| Option | What is compared |
| --- | --- |
| `--expected-bytes` | Reference length against the known length; sample length too. |
| `--sample` | A response body you saved earlier. Explained as `identical`, `bom_only`, `newlines_only`, `bom_and_newlines`, `truncated`, `extended`, `prefixed`, `same_length_changed`, `changed` or `empty_sample`, with the first differing offset and byte counts. A sample above `--max-bytes` is read partially and reported as such. |
| `--results` | Saved check output (`test --json`, a list of rows, or JSONL). Counters come from `reference_checks`, or from `samples[].reference` in raw rows: `matched`, `mismatch`, `unverified`. `--target-index` selects one target of a multi-target config. |
| `--config` | Whether each target's `sha256` equals the reference as is, only after BOM/newline normalization, or not at all; and whether its exact length agrees. The config is validated by the application's own loader first. |

How saved results are read:

- `unverified` (error, cut-off, limit, wrong length) proves neither a match nor a change.
- No `reference_checks` at all, or only `unverified`, gives *insufficient facts*.
- Matches only: consistent.
- Mismatches only through several addresses: independent paths agree, so the reference is probably stale or the service changed. Through one address: a service change and a path change cannot be told apart. With a changed local sample: the service changed. With an identical local sample: the sample may predate a change, or the response depends on the client or path.
- Matches and mismatches: the service served the reference to some checks; the mismatching addresses are worth a recheck. This is not proof of tampering — responses can vary by time, region or CDN node.

Saved results do not carry the rule hash, by design. The report reminds you to make sure the checks used the same reference.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Rule written, or no difference found |
| 1 | A difference was found |
| 2 | Refused input (unreadable, too large, invalid URL or config) |
| 3 | Insufficient facts for a conclusion |

Messages follow the terminal language (`PROXY_WORKBENCH_LANG=ru|en`); the `code` fields in `--json` are stable.
