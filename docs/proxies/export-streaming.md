# Memory use when exporting saved results

The normal export of saved measurements uses `proxytool.export` and `exportsvc.write_snapshot`. Existing CLI and desktop commands use the same snapshot writer. There is no new switch, file format or transport.

## What stays in order

The engine still applies the scope, admission rules, freshness checks, filters, sorting and top limit. The writer preserves that order. Each measurement receives its admission decision and passes through redaction once. The writer sends the same row to the CSV and JSON encoders before releasing the full row. Later formats use a smaller record with the address, country and access information.

- `ranked.csv` retains its existing columns, quoting and CRLF record endings. `ranked.json` retains the order of fields, UTF-8 data and original samples.
- `hostport.txt` lists each host and port once, at its first position. Protocol-specific files keep their own ordering.
- Compatibility totals count distinct pairs of format and address. The report expands only the requested number of examples. Permission to include an access reference never permits an authenticated URI.
- Byte counts and SHA-256 values are calculated during writing. A failed write removes the unfinished generation. The old publication remains active until a complete generation is explicitly published.

## Local measurements

One offline comparison on macOS with Python 3.14 measured peak Python allocations using `tracemalloc`. Inputs were synthetic, with one saved sample per row. The mixed case used equal numbers of HTTP, HTTPS, SOCKS5 and SOCKS4 addresses. The baseline was revision `aebe7b8`. Sizes use decimal MB.

| Operation | Rows | Baseline | Streaming |
| --- | ---: | ---: | ---: |
| Full export from temporary SQLite, mixed protocols | 5,000 | 29.74 MB | 23.31 MB |
| Snapshot writer after selection, mixed protocols | 8,000 | 17.91 MB | 7.46 MB |
| Snapshot writer after selection, HTTP only | 8,000 | 14.84 MB | 5.99 MB |

The full export comparison fixed the publication clock and generation name. All 14 output files had identical SHA-256 values. The writer-only measurement starts after input preparation, so its numbers exclude the caller's existing rows and selection.

Memory still grows with the size of the ranking, especially for sorting, admission decisions, compatibility reports, unique addresses and per-address warnings. These measurements exclude native SQLite allocations and operating system buffers. They do not predict peak process memory for a larger database.

## Reading a saved ranking

When a reader requests only summaries, many short attempts can still account for most of a ranking's memory use. For large files, `load_snapshot(..., include_samples=False)` estimates the number of attempts per row from the first 64 KiB. It can use SQLite to validate each row and omit the top-level `samples` array before building Python objects. This also works for short rows with roughly 12 or more attempts. The full reader still returns every attempt. Both paths check the original bytes against the manifest by default.

One offline comparison with Python 3.14 used the same saved generation for seven alternating reads per version. It contained 5,000 synthetic rows with 16 attempts each. Compared with revision `dbf0bb2`, median summary read time dropped from 110.5 to 75.0 ms. Peak Python allocations measured separately with `tracemalloc` fell from 45.4 to 15.8 MB. The ordered public rows had the same SHA-256 digest at a fixed clock time. These numbers measure reopening the files, excluding any higher-level cache.

## Regression checks

Run `python -m unittest tests.proxies.export.test_large_export` for the synthetic streaming cases. The tests check that both ranked files receive bytes before the last input, compare output against the standalone renderers, check compatibility counts and limits, and verify that failed writes and name collisions preserve the previous publication.

Run `python -m unittest tests.proxies.export.test_exportsvc159 tests.proxies.export.test_snapshot_compact_reads` to check summary reads, expiry, malformed attempts, checksum mismatches and fallback when SQLite JSON support is unavailable.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
