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

## Regression checks

Run `python -m unittest tests.test_large_export` for the synthetic streaming cases. The tests check that both ranked files receive bytes before the last input, compare output against the standalone renderers, check compatibility counts and limits, and verify that failed writes and name collisions preserve the previous publication.
