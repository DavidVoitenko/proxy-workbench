# Batch integrity check of saved samples

`python -m proxy_workbench.integrity_batch` compares many saved response bodies of your own service with one local reference. It extends `integrity report` (see [integrity.md](integrity.md)) and reuses its stable file reading, `gzip`/`deflate` decoding and difference classification. The tool makes no network requests. The output contains only input numbers, sizes, offsets, SHA256 digests and counters. It never shows contents, file names or paths.

```sh
python -m proxy_workbench.integrity_batch --reference health.txt --dir saved-bodies/ [--json]
python -m proxy_workbench.integrity_batch --reference health.txt \
    --sample a.bin --sample b.bin --sample-encoding gzip
```

## Inputs and numbering

Specify exactly one `--reference` and exactly one of the following inputs:

- `--dir FOLDER`: one local folder, scanned non-recursively. Entries are numbered from 1 in raw file name byte order, which matches `LC_ALL=C ls`. Hidden entries (`.name`) and subfolders are skipped, and only their counts are reported. All other entries become numbered inputs, including symbolic links and special files, so every refusal is visible.
- `--sample FILE` (repeatable): the number is the position of the flag on the command line.

`--sample-encoding gzip|deflate` applies to every sample. Each file must contain one complete stream, as in `integrity report`. Without this flag, bytes are compared exactly as saved.

## Verdicts

| Verdict | Meaning | `reason` |
| --- | --- | --- |
| `matched` | The bytes are identical to the reference. | `identical` |
| `changed` | The bytes differ. The reason uses the `integrity report` classification and includes sizes and the first differing offset. | `truncated`, `extended`, `prefixed`, `bom_only`, `newlines_only`, `bom_and_newlines`, `same_length_changed`, `changed`, `empty_sample` |
| `uncertain` | The tool cannot draw a conclusion for this input. | `unavailable`, `not_local_path`, `symlink`, `not_regular_file`, `size_limit`, `total_limit`, `duplicate` (with `duplicate_of`), `reference_itself`, `unstable_read`, `decode_refused` |

Each input is checked independently. A refused input does not stop the batch, so results for correct samples remain available for diagnosis. `distinct_changed_variants` counts the distinct SHA256 values among `changed` samples. When every sample shows the same change, the service or the reference has probably changed. A `changed` verdict is not proof of tampering.

Exit codes are `0` when all inputs match, `1` when at least one input changed, `3` when some inputs are uncertain or there are no samples, and `2` when the whole batch is refused.

## Limits and refusals

- `--max-bytes`: maximum size of the reference and of each sample after decoding. The default is 1 MiB, and the allowed range is 1 byte to 8 MiB. An encoded file may also use up to 64 KiB of framing overhead. Any file over the limit gets `size_limit` and is not read.
- `--max-samples`: default 200, at most 1000. If a folder or argument list contains more samples, the tool refuses the batch before reading any sample. A folder with more than 10,000 entries is also refused.
- `--max-total-bytes`: total size of the sample files that are read. The default is 64 MiB, and the maximum is 256 MiB. An input that would exceed this total gets `total_limit` and is not read. Later, smaller inputs are still checked.
- Every file is opened without following links, must be a regular file and must not change during the read. Hard links and repeated paths to the same file get `duplicate`. The reference file listed as a sample gets `reference_itself`.
- On Windows, select a local folder directly. A directory junction as `--dir` stops the batch. Workbench checks timestamps for the path and the open file separately so different Windows time fields alone do not trigger `unstable_read`.
- An unavailable, empty, oversized or linked reference refuses the batch with exit code 2. In this case, no sample is compared and no change is claimed. If the reference or the folder changes during the run, the batch is refused and no verdicts are printed.
- A repeated `--reference` or `--dir`, combining `--dir` with `--sample`, more than one encoding, an unknown encoding, a URL as a path and abbreviated flags are refused.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
