# Assess a saved list before enabling it

Use a local copy you already have permission to read. Close Workbench and
its workers. Choose the collection you would add the list to and the profile
you use to check that collection. Run the command with your own paths and profile ID. From a source checkout,
use `python -m proxy_workbench` in place of `proxy-workbench`.

```sh
proxy-workbench source-assessment --data ./workbench-data \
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

## Sample up to 50 entries for a source proposal

For your own local list, choose an existing **private** collection and
a saved profile revision. Close Workbench and its workers. The first
command prints a summary and writes a new aggregate JSON file outside
the data directory. Use `--json` for JSON on stdout instead of text.

```sh
proxy-workbench source-sample --data ./workbench-data \
  --input ./my-list.txt --source-format line --collection "$COLLECTION_ID" \
  --profile "$PROFILE_ID" --profile-revision 1 --size 50 --seed 7 \
  --output ./proposal-sample.json
```

Choose the seed before inspecting outcomes. It is a public integer from
0 to 4294967295, default 0. The sample size defaults to 50 and accepts
1 through 50. The regular source parser and its limits apply. Sampling
ranks distinct normalized endpoints by SHA-256 of a versioned prefix, the
seed and the canonical address. It takes the lowest ranks, without
replacement. Reordering lines or adding duplicates leaves the selection
unchanged. A smaller list includes every acceptable endpoint.

`unique` describes the whole list. The four counts `passed`, `failed`,
`expired` and `unchecked` add up to `sampled`. Here `unchecked` combines
`no_result` with `inconclusive`. A candidate outside this collection
still takes its place in the sample and counts as new and unmeasured.
Only fresh passes and failures contribute to `pass_rate`. Saved
measurements may cover a biased subset of the list. Review the counts
before adding them to a suggestion. The report contains no addresses,
paths, account details, collection or profile IDs, or endpoint hashes.
The command never submits a suggestion.

### Optional check of existing members

Only if you have permission to check the selected members and the
profile's targets, repeat the same parameters with both confirmation
flags. Omit `--output` when queuing a check.

```sh
proxy-workbench source-sample --data ./workbench-data \
  --input ./my-list.txt --source-format line --collection "$COLLECTION_ID" \
  --profile "$PROFILE_ID" --profile-revision 1 --size 50 --seed 7 \
  --queue-check --confirm
```

This saves a new `check` job. Its local text receipt includes the job ID.
The displayed counts precede the check. Each confirmed submission creates
a job, so submit only once. The normal worker can later make network
requests for sampled addresses already in this private collection.
It skips removed members and never replaces missing entries, adds new
members, downloads lists or publishes a gateway snapshot. A changed
profile or unavailable collection stops the job. The limits are two
workers, two requests per second, one at a time per host, 100 requests,
2 MiB and 60 seconds. A budget can stop a check early.

### Continue a paused sample

Keep the job ID from the text receipt or **Jobs**. After an unexpected
shutdown, let Workbench recover the interrupted job to **Paused**. Close
Workbench and its workers before using the CLI. Keep the original arguments
and replace `--queue-check` with `--resume` and that ID.

```sh
proxy-workbench source-sample --data ./workbench-data \
  --input ./my-list.txt --source-format line --collection "$COLLECTION_ID" \
  --profile "$PROFILE_ID" --profile-revision 1 --size 50 --seed 7 \
  --resume "$JOB_ID" --confirm
```

This requeues the same job. The worker keeps completed entries and the
remaining budget. The receipt's `queued_members` counts unfinished entries.
A finished, cancelled or already running job cannot be resumed. A new
`--queue-check` would create a separate check.

Each new sample job saves its seed and local fingerprints of the normalized
input, format, requested size and approved membership. Resume requires those
to match, along with the private collection, profile revision, profile
settings and original queue. Removing and re-adding a sampled member
invalidates the match. Jobs created without this checkpoint cannot be
resumed by this command. No fingerprints appear in the report.

When the worker finishes, close Workbench and its workers and run the
first command again with the same list and seed and a new output file.
For a matching 50-entry request, you can also
[reuse the job in a suggestion](source-proposal.md#continue-or-reuse-a-saved-sample).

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

## Compare with an earlier report

To see what changed since a previous snapshot of the same list, pass a
report this command saved earlier:

```sh
proxy-workbench source-assessment --data ./workbench-data \
  --input ./saved-list-new.txt --collection public-base \
  --profile my-profile --baseline ./assessment-earlier.json
```

The report gains a `baseline_comparison` object. Without `--baseline` the
output is unchanged. Only the two aggregate reports are compared: no
addresses are kept, no list or host is contacted and nothing is published.

- `status` is `comparable` only when both reports use schema version 1,
  the `saved_results` mode, the same `source_format` and the same
  `profile_revision`. Otherwise it is `not_comparable` with
  `source_format_differs` or `profile_revision_differs` in `reasons`, or
  `unknown` with `baseline_schema_unknown`, `baseline_mode_unknown` or
  `baseline_fields_unrecognized`. Counts are compared only when comparable.
- `scope_verified` is always `false`. Reports omit list, collection and
  profile identity, so the command cannot confirm that the baseline came
  from the same list, collection and profile. Choose the file yourself.
- `count_changes` gives current minus baseline for `unique`, `known`,
  `new`, `passed`, `failed`, `expired`, `inconclusive`, `no_result` and
  `unknown`.
- `coverage` is the share of unique endpoints with a measured pass or
  failure, `(passed + failed) / unique`, for the baseline, the current
  report and the change. `pass_rate` shows the same three values for the
  reliability rate. A value is `null` if it cannot be computed, and the
  change is then `null` as well.

The baseline must be a regular local file outside the data directory, at
most 64 KiB, and must be internally consistent: for example `unique` must
equal `known` plus `new`, and `pass_rate` must match `passed` and `failed`.
A malformed or edited file is refused with `invalid_baseline`. A report
that already contains `baseline_comparison` can serve as the next baseline.

## Compare multiple saved lists

To compare 2 to 5 local lists against each other and the closed database in a
single pass, add `--compare-input FILE` up to four times alongside `--input`.

```sh
proxy-workbench source-assessment --data ./workbench-data \
  --input ./list-1.txt --compare-input ./list-2.txt \
  --compare-input ./list-3.txt --source-format line \
  --collection public-base --profile my-profile --profile-revision 1
```

All inputs share the same `--source-format`, collection, profile, profile
revision, timestamp and database snapshot. Overlapping addresses are queried
once across all files. `--compare-input` cannot be
combined with `--baseline` (`baseline_incompatible`), and passing more than
four `--compare-input` flags is refused with `too_many_inputs`.

The output uses `mode: "saved_results_compare"` with `input_count` and keeps
inputs in command-line order.

- `inputs` lists one summary per input identified only by its 1-based `input`
  number. Each entry includes the standard counts (`records`,
  `rejected_records`, `unique`, `duplicates`, `known`, `new`, `passed`,
  `failed`, `expired`, `inconclusive`, `no_result`, `unknown`, `pass_rate`)
  plus `exclusive_unique` (unique endpoints appearing only in this input) and
  `exclusive_passed` (passed endpoints appearing only in this input).
- `union` reports the combined deduplicated set across all inputs.
- `overlap_matrix` and `passed_overlap_matrix` give pairwise counts of shared
  unique endpoints and shared passed endpoints.

Reports omit URLs, paths, IP addresses, hashes, collection and profile
identifiers, and perform no ranking. Missing results, expired rows, target
outages (`TARGET_UNAVAILABLE`), local refusals and unreadable rows stay out of
`passed` and `failed` under `unknown`.

For example, suppose the first list has 12 passing endpoints and the second
has 9. If `passed_overlap_matrix[0][1]` is 7, combining the files gives 14
distinct passing endpoints. The second list contributes 2 that the first
does not contain. New, unmeasured entries are reported separately.

## Explain a drop across recent snapshots

Use `--diagnostics` to save a first snapshot with a breakdown of
inconclusive results. Then add one `--history FILE` for each earlier
snapshot, **oldest first**, up to six. The command appends the current
assessment. It accepts both single-list and multi-list reports. Keep
the same input order, collection and profile across runs.

```sh
proxy-workbench source-assessment --data ./workbench-data \
  --input ./first.txt --compare-input ./second.txt \
  --collection public-base --profile my-profile \
  --diagnostics --output ./day1.json

# After the next measurements have been saved and Workbench is closed
proxy-workbench source-assessment --data ./workbench-data \
  --input ./first.txt --compare-input ./second.txt \
  --collection public-base --profile my-profile \
  --history ./day1.json --output ./day2.json

# On the following run, compare both previous snapshots with today's data
proxy-workbench source-assessment --data ./workbench-data \
  --input ./first.txt --compare-input ./second.txt \
  --collection public-base --profile my-profile \
  --history ./day1.json --history ./day2.json
```

`--history` implies `--diagnostics` and cannot be combined with
`--baseline`. Previously saved reports are read once as aggregates.
Their nested comparisons are ignored. Each history file is subject to
the same 64 KiB and local path rules as a baseline.

Read `history_comparison.inputs` by 1-based position. With multiple
lists, `history_comparison.union` counts overlapping endpoints once.
Each series contains the ordered `passed` counts and one entry in
`changes` per consecutive interval. Positive values mean an increase.
`latest_passed_change`, `summary` and `signals` focus on the last interval.
A smaller list can yield fewer passing endpoints even when the
pass rate among measured endpoints is unchanged.

For example, if passes fell from 12 to 8, check the change in unique
addresses, failures, expired results, missing results and inconclusive
measurements. For equal list sizes, three more expired results and one
more inconclusive result account for a net decline of four when all other
counts are unchanged. The counts cannot identify which addresses moved.
A lower known share describes collection membership. It cannot prove
that a publisher replaced any particular address.

`inconclusive_reasons` counts only explicit, consistent, fresh row-level
codes. `service_unavailable` covers recorded service unavailability and
`local_network` covers local network or device DNS failure. Remaining
inconclusive outcomes go to `other`. An isolated timeout never establishes
an outage. If either snapshot lacks this breakdown, the interval's
`inconclusive_changes` is null. A missing pass rate similarly leaves
`pass_rate_change` null.

Mismatched modes, input counts, formats or profile revisions suppress
all deltas. Unknown methodology also leaves the series empty. Reports
omit source, collection and profile identifiers, and chronology is
supplied by the caller. Even a comparable history has
`scope_verified: false`.

## Input and storage limits

Use regular local UTF-8 files. The default `line` format accepts one
address per line. Use `fields` for delimited text with `ip`, `port` and
`protocol` columns, or `json-records` for objects with a protocol and
address or IP and port. See `--help` for all registered formats. Only the
supplied page is parsed. Pagination links are ignored.

The limits are 2 MiB, 10,000 records and 30,000 protocol candidates before
deduplication. The file may contain at most 20,000 LF and 20,000 CR
characters. Line formats allow 4,096 bytes per line. Parser size and shape
limits also apply. Matching database payloads are capped at 48 MiB in total
and SQLite values at 4 MiB. When `--compare-input` is used, these input size,
record, candidate, newline and database payload limits apply to the combined
set of all inputs (up to 5 files). An oversized or
truncated list produces no report. Profile revision defaults to 1.
The data directory must contain a closed database matching this version of
Workbench. Lock conflicts, SQLite journal files and changes during the read
cause the command to refuse the report. It never migrates or repairs the
database. If the database is busy, close the writer and retry. Leave any
SQLite recovery files intact.
