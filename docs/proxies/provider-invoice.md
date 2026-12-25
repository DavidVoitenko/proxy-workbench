# Compare a provider invoice with gateway traffic

Open **Sources → Compare provider invoice**. You can also start from
**Traffic by account** to carry over the selected provider and storage.
This comparison reads the saved [account ledger](provider-budget.md).
It does not contact the provider, open a payment page, change a quota or
edit a session.

## Compare two provider counters

Open **Sources → Compare provider counters** or use the same button in
**Traffic by account**. This works with [IPRoyal Residential](iproyal.md#connect-iproyal-residential-by-api),
IPRoyal Datacenter and other providers when you have cumulative usage
**for each login**. Two logins may share one endpoint. Keep their readings
separate. Do not divide a shared total among logins or use remaining quota.

1. Select the storage and provider label. Enter the UTC times when you
   took the two readings. Use a completed interval up to 366 days long.
   The start is inclusive and the end exclusive. Keep both readings in
   one counter period, with no reset or change of login.
2. Choose one unit and decimal separator for both readings. KB, MB and GB
   use powers of 1000. KiB, MiB and GiB use powers of 1024. Choose **B**
   for exact bytes. Use unsigned decimal numbers without grouping or
   exponents. Each reading must convert exactly to a whole number of bytes.
3. Choose **Load account IDs**. Match the `personal-` suffix to the entry
   in your personal export. Type both cumulative values into the row for
   each entry, or load either column from its own CSV. Changing a setting
   clears the table. The full 32-character ID appears next to the suffix.
4. Choose **Compare with local traffic**. For each login, the app subtracts
   the initial reading from the final one, then subtracts the gateway bytes
   from this change. Both directions and bytes in failed requests already
   count toward gateway usage.

Each optional CSV must contain only the four columns shown below, one row
per ID. Use UTF-8, at most 256 KiB per file, and the selected delimiter.
Each row must use the exact unit and time for that column. Enter UTC with
seconds and `Z`, or integer Unix seconds. For example, these synthetic
readings cover one hour on March 4, 2026.

**Initial reading**

```csv
account_id,at,unit,used
aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa,2026-03-04T10:00:00Z,B,100
bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb,2026-03-04T10:00:00Z,B,500
```

**Final reading**

```csv
account_id,at,unit,used
bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb,2026-03-04T11:00:00Z,B,540
aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa,2026-03-04T11:00:00Z,B,217
```

The order can change. The first login used 117 bytes and the second used
40. If the gateway recorded 100 and 50, their differences are +17 and −10.
The combined difference of +7 alone would hide part of the discrepancy.

The entire comparison stops for a falling counter, duplicate, missing or
unknown ID, changed entry or connection, or a gap in the local history.
Every login needs at least one complete verified session in the interval.
Unattributed sessions, unfinished sessions or sessions crossing a boundary
prevent a result. The retained sessions for each login must also add up
to its lifetime gateway bytes. Older pruned traffic can prevent that check.
Try a complete interval with the same logins, or use an invoice export
below to investigate partial measurements. Never fill missing readings
with zero.

The app uses the local journal only. Keep usernames, credentials, API keys
and payment details out of the files. **Download anonymous JSON** saves a
`provider-readings/1` report with numbered accounts, times and byte counts.
The mapping and original files stay out of the download. Reporting delays,
other clients and a reset hidden between readings can affect the result.
These readings cannot establish the billing period, overbilling or payment.

## Compare saved counter CSVs from the CLI

Run this command from a source checkout with the two CSV files described
above. Replace `DIR` with the existing **System** data directory containing
`personal.sqlite3`. Use the local provider label and the full account IDs
from **Load account IDs**. The command reads the local ledger without
opening the password store, contacting the provider or saving a baseline.

```sh
python -m proxy_workbench provider-invoice readings --data-dir DIR \
  --provider "Example provider" --snapshot initial.csv --snapshot final.csv
```

Each file supplies one timestamp and one cumulative reading per login.
Use the same unit throughout. The command takes the unit from the CSV,
assumes a decimal point and uses comma-separated columns. For a decimal
comma and semicolon-separated columns, add `--decimal , --delimiter semicolon`.
Use `--delimiter tab` for tabs. Fields may be quoted. Blank lines and an
initial UTF-8 BOM are allowed. Use regular local files without links, up
to 256 KiB and 2,048 data rows each. Each adjacent pair must cover the
same accounts within a completed interval of at most 366 days.

For several intervals, supply 2–32 files in strictly increasing time order.
For example, the middle reading below ends the first interval and starts
the second. The command checks both against one snapshot of the journal.

```sh
python -m proxy_workbench provider-invoice readings --data-dir DIR \
  --provider "Example provider" --snapshot morning.csv \
  --snapshot noon.csv --snapshot evening.csv
```

With two files, standard output contains the same anonymous
`provider-readings/1` JSON as the Desktop download. With three or more,
`provider-readings-series/1` contains those reports in the `periods`
array, in input order. Exit status 0 means every interval could be checked.
Read `totals.different` for the number of logins with a nonzero difference.
Opposite differences can cancel in `totals.provider_minus_gateway_bytes`.

Exit status 2 means the **whole comparison** stopped. The JSON gives an
`error` code and, when available, the one-based `snapshot` or `period`
number. It contains no partial results, file names, labels or account IDs.

| Error | What to check |
| --- | --- |
| `invalid_arguments`, `invalid_request` | Check the options and local provider label with `provider-invoice readings --help`. |
| `invalid_file`, `invalid_time`, `unit_mismatch`, `invalid_number` | Check the CSV format, order, matching timestamps, units and exact byte conversion. |
| `counter_mapping` | Check for missing, repeated or unknown account IDs. |
| `counter_reset` | A counter fell. Choose readings from one counter period. |
| `login_changed` | Check the saved entry revision and provider connection. |
| `history_gap`, `unassigned`, `unverified_session` | The journal cannot establish complete usage for every login. |
| `session_overlap`, `unfinished_session` | Wait for settlement and choose boundaries outside sessions. |
| `unavailable` | Check access to the existing System index. |

## Forecast a shared balance from CSV readings

From a source checkout, use 3–32 snapshots for **one shared allowance**.
Check that all logins under the selected System label actually spend the
same allowance and have the same next reset. Keep them unchanged throughout
the series, with no reset between readings. Use the same source connection
for all logins, or use only manual entries. A matching label alone cannot
confirm a shared plan.

Supply both options below. Use the **remaining bytes at the last snapshot**
once for the whole group. Keep the CSV columns as cumulative usage per login.
Enter the next reset as Unix seconds or an ISO timestamp with seconds and
an explicit time zone. It must fall after the final snapshot and within
366 days of it. Replace the sample times and amounts with your own.

```sh
python -m proxy_workbench provider-invoice readings --data-dir DIR \
  --provider "Example provider" --snapshot morning.csv \
  --snapshot noon.csv --snapshot evening.csv \
  --remaining-bytes 3000000000 --reset-at 2027-01-01T00:00:00Z
```

The anonymous `provider-readings-forecast/1` JSON uses the final snapshot
as `as_of`. This is a projection from that instant, even for historical
files. For a current estimate, take a fresh last snapshot and check the
remaining allowance again. The command leaves the local budget unchanged.

- `periods` retains each comparison. Its `totals.absolute_difference_bytes`
  is the magnitude of the signed difference for that interval. The overall
  `totals.absolute_period_differences_bytes` sums those magnitudes. For
  instance, +7 then −7 gives 14 bytes despite a net difference of zero.
  `absolute_login_differences_bytes` adds the magnitudes for individual
  logins before any cancellation, within each interval and across the series.
- `average` divides the total increase in provider counters by the total
  elapsed seconds. `slowest` and `fastest` use the lowest and highest
  observed interval rates and identify the one-based `period` used.
  The range illustrates past variation. Future rates can fall outside it.
- In each scenario, `projected_bytes` is additional demand up to reset.
  `remaining_at_reset_bytes` is the unused balance just before reset and
  `excess_bytes` is demand above it. The state is `within_limit`,
  `at_risk` for excess demand, or `exhausted` for an initial zero balance.
  `exhaust_at` is an estimated Unix second only for a positive balance
  projected to run out strictly before reset. Otherwise it is null.
  The calculation rounds up only at the final byte and second.

Read `warnings` alongside the estimates. The provider period and the
supplied balance are unverified. Opposing login discrepancies or unchanged
provider counters can indicate reporting delays. The CLI cannot detect a
reset hidden by later traffic or confirm payment.

On an invalid snapshot or failed interval check the CLI returns status 2
with `warning: "incomplete_series"`, an error code and the snapshot or
period number. It omits all estimates and partial results. For
`mixed_sources`, select one connection or one set of manual logins sharing
a single allowance. Missing or repeated options give `invalid_arguments`.
The balance must be an unsigned integer. Each byte count, total and
projection must fit within 9,007,199,254,740,991 bytes (`invalid_number`).

## Compare two saved Decodo readings

Use this source-checkout command for the single [Decodo Residential sub-user](provider-adapters.md#decodo-residential) connected in **System**
storage. The provider can count other clients using that login. This
comparison measures the change in its reported counter between two local
sync times. It cannot verify a billing period, payment or invoice.

1. With the personal gateway stopped, use the saved reading from a
   successful Decodo connection or refresh. In the commands below, replace
   `DIR` with the existing data directory containing `personal.sqlite3`.
   Save the starting reading **before** using the gateway.

   ```sh
   python -m proxy_workbench provider-invoice start --data-dir DIR
   ```

2. Use the managed entry through the personal gateway. Start in a later
   second than the first sync. Stop the gateway, let the last second of
   the session finish, then use **Refresh Decodo** once in **Sources**.
   A scheduled refresh also counts. Keep the gateway stopped until the
   comparison finishes.

   ```sh
   python -m proxy_workbench provider-invoice compare --data-dir DIR
   ```

Both commands work offline. The separate Desktop refresh contacts
Decodo. Neither command resolves credentials. Each `start` replaces
one private baseline with the sync time, counter, limit, local lifetime
bytes and an opaque binding to the connection and entry. Disconnecting
Decodo removes the baseline. `compare` is read-only and can be repeated.
The JSON contains no account names or IDs. Treat its timestamps and
traffic data as private.

The interval uses the two saved sync times in UTC Unix seconds, including
`start` and excluding `end`. The time a provider processes traffic can
differ. For example, a rise from 1.13 to 1.130000117 GB gives
`provider_change_bytes` of 117 at 1,000,000,000 bytes per GB. If
`gateway_bytes` is 100, `provider_minus_gateway_bytes` is 17.
Local bytes include both directions and already include `failed_bytes`.
Rounding, reporting delays and other clients can affect the difference.
Even a rising counter can conceal a reset between readings. The saved
data lacks a provider period ID, so `billing_period_verified` is always
false. Use a provider export below for a known billing period.

On error the CLI exits with status 2 and omits the difference. For
`new_sync_required`, obtain the next successful reading. For a missed
refresh (`reading_gap`), falling counter, changed limit or login, start
a new interval. The same applies if a session straddles either boundary,
the meter ran after sync, or there are missing, unfinished, unverified
or unattributed sessions. Only whole sessions for the exact entry count.
Their sum must match the change in its settled lifetime counter.

## Prepare the CSV

Use an invoice export for one provider, one storage location, one currency
and one traffic unit. Remove credentials, IP addresses, card details, API
keys and payment instructions before opening it. Keep only the reference
and counters you intend to compare. The app accepts UTF-8 with an optional
BOM, a header, up to 64 columns, 1–4096 data records and at most 256 KiB.
Choose comma, semicolon or tab as the column separator. Fields can be
quoted with double quotes. Escape a double quote by doubling it.

For example, the following synthetic records contain two charges for the
same billing reference and one charge for a second reference.

```csv
reference,traffic,amount,at
A17,0.250,1.25,2026-03-04T10:00:00Z
A17,0.125,0.63,2026-03-04T18:00:00Z
B19,1.000,5.00,2026-03-05T13:00:00+02:00
```

1. Select the storage and enter the provider label used when the sessions
   began. An encrypted store must already be unlocked. Use the old label
   to review sessions recorded before a rename.
2. Set the exact billing interval in UTC. The start is inclusive and the
   end exclusive. Use a completed interval of at most 366 days. For this
   example, March 4 at 00:00 through March 6 at 00:00 UTC covers all rows.
3. Choose the CSV and separator. Pick different columns for the reference
   and traffic, and optionally the charge and time. Select MB for the
   example above. KB, MB and GB use powers of 1000. KiB, MiB and GiB use
   powers of 1024. The interface shows the exact bytes per unit.
4. Choose a decimal point or comma. Omit thousands separators, signs,
   currency symbols and scientific notation. Each traffic value must yield
   a whole number of bytes. If a rounded export cannot do that, obtain the
   byte counters. Charges accept up to six decimal places. A missing charge
   suppresses the affected monetary total. No currency conversion is made.
5. If you select a time column, use integer Unix seconds or ISO 8601 with
   seconds and an explicit zone such as `Z` or `+02:00`. Rows outside the
   billing interval are counted separately and excluded. Without a time
   column every row must belong to the exact selected interval.

## Match accounts and read the results

Choose **Match accounts**. An exact full 32-character local ledger ID
matches automatically. For any other reference, use the number of its
first CSV record to identify it in your original spreadsheet. The header
is record 1. Blank lines are ignored and a quoted multiline field stays
inside one record. Pick the appropriate local ID from the list. The
`personal-` suffix corresponds to the entry name in personal exports.
Repeated references use the same mapping. Leave uncertain mappings blank.
Never guess a login from a shared provider label or an address.

Choose **Compare with local traffic**. The app reads the ledger again.
Every included line contributes once. Repeated lines are summed, so
remove duplicate invoice exports before comparison. The example totals
1,375,000 bytes and 6.88 in the selected currency.

- A positive difference means the invoice reports more bytes. A negative
  difference means the local private gateway measured more.
- Whole verified gateway sessions include both directions and failed
  traffic. Tunnel negotiation, transport overhead and other applications
  can account for discrepancies. A difference alone cannot establish
  overbilling or whether the account was paid.
- A missing invoice row, missing local history or a session crossing a
  boundary produces a gap. A dash is not zero. Sessions with no recorded
  account link stay in the provider subtotal only. Unmatched invoice rows
  remain in the invoice totals. Either ambiguity suppresses per-login
  differences, since the missing attribution might affect any account.
- The overall difference appears only when the entire period and all
  accounts can be compared. Partial totals remain visible for investigation.

## Privacy and local API

The browser reads the CSV in memory. It sends only the selected numbers,
times, mapped opaque IDs, provider label and comparison settings to the
authenticated local app. The original file, other columns and external
reference strings stay in the browser. The report is not stored by the
service. **Download anonymous JSON** saves just the `provider-invoice/1`
report with numbered accounts, UTC boundaries, totals, gap reasons and
differences. It omits identifiers, file paths, names and the mapping.
Periods, amounts and byte counts can still be sensitive.

All three Desktop actions use `POST /api/provider-invoice`. Supply `storage`,
`provider`, `start` and `end` in UTC Unix seconds. Set `action` to
`accounts` to obtain the local mapping. For `compare`, include `unit`,
`decimal` (`.` or `,`), `currency` (or null), `timed` (boolean) and
`rows`. Each row is an array of four fields in order — local account ID
or null, traffic as text, charge as text or null, and timestamp as text
or null. A successful response contains `ok`, the private `accounts`
mapping and, for comparisons, `report`. Export only `report`. Errors
contain `ok: false`, a fixed `code` and an optional CSV record number.

For cumulative counters use `action: "readings"` with the same `storage`,
`provider`, `start` and `end`, plus `unit`, `decimal` and `rows`. Supply two
rows per account, up to 4096 rows total. Each row contains four strings
in CSV order — local ID, timestamp, unit and cumulative usage. Every
timestamp must match one of the two boundaries. Each reading and the
combined usage change must fit within 9,007,199,254,740,991 bytes.
The response keeps the local account mapping separate from `report`.
An error returns no report or partial differences.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
