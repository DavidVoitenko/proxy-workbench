# Assess a saved list before enabling it

Use a local copy you already have permission to read. Close Workbench and
its workers. Choose the collection you would add the list to and the profile
you use to check that collection. Run the command from the project directory,
replacing the example paths and profile ID with your own.

```sh
python -m proxy_workbench.source_assessment --data ./workbench-data \
  --input ./saved-list.txt --source-format line \
  --collection public-base --profile my-profile --profile-revision 1
```

This reports overlap with existing members and the outcomes already saved
for them. It sends no requests, changes no selection and imports nothing.
For a catalog URL lookup or a proposal, see [Suggest a source](source-proposal.md).

The command prints one JSON object. Add `--output ./assessment.json` to
create a new file outside the data directory instead. Existing files are
never overwritten. Reports omit addresses, URLs, paths, collection and
profile identifiers. Errors return exit code 2 and a short JSON diagnostic
on standard error.

## Read the counts

- `records` counts the adapter's input records, including `rejected_records`
  that produced no acceptable public endpoint. A record can declare multiple
  protocols. Bare line entries default to HTTP.
- `unique` counts distinct normalized protocol, IP and port combinations.
  `duplicates` counts repeated occurrences within this file.
- `known` and `new` split `unique` by current membership in this collection.
  An address that occurs only in a different collection is new here.
- `passed` and `failed` use fresh stored results for the selected profile
  revision, network and public access. A measured zero, a score below the
  saved threshold or an explicit connection or handshake failure counts
  as failed. URL profiles without a saved threshold use two thirds.
- `unknown` includes all new endpoints. It equals `no_result` plus `expired`
  plus `inconclusive`. Missing or unreadable results, missing expiry times,
  future timestamps, target outages and local refusals cannot prove a pass
  or a failure. Claims from the list publisher do not count as measurements.
- `pass_rate` divides passes by passes plus failures, rounded to four decimal
  places. It is `null` if neither was observed. For example, 8 passes and 2
  failures among 100 unique endpoints give 0.8 with 90 outcomes unknown.
  That fraction says nothing about how many of the 90 would work today.

## Input and storage limits

Use one regular local UTF-8 file. The default `line` format accepts one
address per line. Use `fields` for delimited text with `ip`, `port` and
`protocol` columns, or `json-records` for objects with a protocol and
address or IP and port. See `--help` for all registered formats. Only the
supplied page is parsed. Pagination links are ignored.

The limits are 2 MiB, 10,000 records and 30,000 protocol candidates before
deduplication. The file may contain at most 20,000 LF and 20,000 CR
characters. Line formats allow 4,096 bytes per line. Parser size and shape
limits also apply. Matching database payloads are capped at 48 MiB in total
and SQLite values at 4 MiB. An oversized or
truncated list produces no report. Profile revision defaults to 1.
The data directory must contain a closed database matching this version of
Workbench. Lock conflicts, SQLite journal files and changes during the read
cause the command to refuse the report. It never migrates or repairs the
database. If the database is busy, close the writer and retry. Leave any
SQLite recovery files intact.
