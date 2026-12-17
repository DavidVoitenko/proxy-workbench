# Compare a provider invoice with gateway traffic

Open **Sources → Compare provider invoice**. You can also start from
**Traffic by account** to carry over the selected provider and storage.
This comparison reads the saved [account ledger](provider-budget.md).
It does not contact the provider, open a payment page, change a quota or
edit a session.

## Compare two saved Decodo readings

Use this source-checkout command for the single [Decodo Residential
sub-user](provider-adapters.md#decodo-residential) connected in **System**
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

Both operations use `POST /api/provider-invoice`. Supply `storage`,
`provider`, `start` and `end` in UTC Unix seconds. Set `action` to
`accounts` to obtain the local mapping. For `compare`, include `unit`,
`decimal` (`.` or `,`), `currency` (or null), `timed` (boolean) and
`rows`. Each row is an array of four fields in order — local account ID
or null, traffic as text, charge as text or null, and timestamp as text
or null. A successful response contains `ok`, the private `accounts`
mapping and, for comparisons, `report`. Export only `report`. Errors
contain `ok: false`, a fixed `code` and an optional CSV record number.
