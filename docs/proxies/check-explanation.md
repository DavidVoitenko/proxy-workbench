# Explain one saved check

## From a desktop result

Open **Results**, open the details of the measurement you want and choose
**Explain check** (**Разобрать проверку**). The report opens in a separate
dialog. It uses the saved attempts for that row without contacting the
proxy or target again. Both the dialog and its offline HTML copy use the
interface language. After changing languages, reopen the report.
Close the details with Esc and open another row to inspect that measurement.
The next report uses only the newly selected row.

For a saved check under **My proxies**, use **Explain check** in the
status column. Select a site in the filter to see its latest measurement.
The button appears when that exact check has a saved lesson. An access
change or a newer measurement for the same profile invalidates the old
selection. Refresh the list if the report is unavailable.

The private desk keeps one short record per profile for up to 32 recent
profiles per access. Each record contains up to 512 bytes of observation
data in the same store as the private history. The list shows profiles
from the last seven days. Both manual and scheduled checks refresh this record when they receive evidence. An older
lesson cannot stand in for a newer check. A private exit-country lookup
does not supply an anonymity rating.

Start with the overall reason. The stage tables distinguish recorded
evidence from conclusions based on protocol order. A dash means no
separate duration was recorded. An unknown stage does not establish a
failure. The report describes the saved check. Today's filters and the
age of the result can separately affect whether it is still usable.

Leave the attempt number blank for the first 32 attempts. To inspect
another attempt, enter its one-based position across all targets and
choose **Explain check** again or press Enter. The overall verdict still covers the
whole measurement. A failure before HTTP can have a stage trace with no
numbered attempts.

Read each attempt in order.

1. **Negotiation.** Read **Recorded fields of this attempt** from top to
   bottom. Look for a recorded SOCKS5 reply byte (REP) or a
   proxy status for HTTP CONNECT. A later stage can imply that the tunnel
   opened without establishing any specific reply bytes. The protocol
   reference below the attempts describes the format only.
2. **Request.** A completed header write confirms that the client sent
   the request headers. It cannot confirm delivery or a complete body.
   The target number, scheme and round identify the intended
   request without its address. If the attempt lacks a method, the
   desktop may show the selected profile’s method as separate context
   when both the target index and saved URL match. That setting cannot
   establish what was sent. A missing response alone cannot establish
   whether transmission occurred.
3. **Reply.** Read the service request’s status separately from the proxy’s
   tunnel status. The byte counter can cover a partial read. A zero
   counter alone does not establish an empty response.
4. **Outcome.** Compare validation and timing evidence with the result of
   this attempt. A later successful retry may explain a positive overall
   verdict despite an earlier failure.

The anonymity judge is a separate measurement for the whole check.
When available, the report shows whether a direct baseline was present,
the status of the proxied judge request and its byte counter. The direct
baseline lets the classifier recognize the device address in the echo.
A match gives **transparent**. Proxy markers without that match give
**anonymous**. The built-in judge needs a verified baseline, an address
in the echo and neither signal to give **elite**. A failed request or a
challenge page leaves the level **unknown**. A missing counter or a zero
counter does not establish that the judge sent an empty body.
Its section explains the saved level, the types of evidence available
and any contradiction. It never substitutes an individual target response
for a missing judge result. An absent measurement differs from an
inconclusive one. Neither establishes that the device address was hidden.

Choose **Save offline report** to keep the displayed report as
`check-report.html`. The file opens without Workbench or a network
connection. It can include the check time, protocol schemes, status
codes and measured durations. It omits proxy addresses, site names,
credentials, headers, response bodies and personal notes.

The local desktop request uses the selected row's signed detail token.
If the measurement, publication or saved profile changed, refresh
**Results** and select the intended row again. A later check of the
same address cannot silently replace the selected measurement.
The desktop asks for `format: "lesson"` and receives fixed identifiers,
counts and measurements. It localizes them with the loaded interface
dictionary and saves the same text and tables without scripts. The
legacy request with `lang` still returns English or Russian HTML.

## From a saved JSON file

`check_explanation` walks through one check that the built-in HTTP client already ran. It reads a saved JSON report, opens no network sockets and measures nothing again. It lists the stages of each attempt with their status and the recorded durations. It then says whether the result is positive, negative or undetermined and who the failure belongs to.

```sh
python -m proxy_workbench.check_explanation check.json
python -m proxy_workbench.check_explanation check.json --json
python -m proxy_workbench.check_explanation check.json --attempt 2 --lang ru
python -m proxy_workbench.check_explanation - < check.json
python -m proxy_workbench.check_explanation before.json --compare after.json
```

`--lang ru|en` selects the language. Without it, `PROXY_WORKBENCH_LANG` and then the system language decide, as in other commands. Exit status 0 means the report was explained. Exit status 2 means the file is unreadable, not UTF-8 JSON, larger than 8 MiB or not a single-check report. In text mode the fixed error message goes to standard error. With `--json`, standard output holds `{"error": "<code>", "message": ...}`.

## Print a saved check offline

```sh
python -m proxy_workbench explain-check check.json --html check.html --lang en
python -m proxy_workbench explain-check - --attempt 2 --evidence --html attempt.html --lang ru < check.json
```

Open the new UTF-8 file locally and use the browser’s Print command.
The report needs no script, external font, server or network connection.
It contains the overall verdict and a table for each displayed attempt.
Selecting `--attempt N` limits the tables while the verdict still covers
the full check. Without a selection the first 32 attempts are shown.
For a saved failure before HTTP, the report shows any available stage
trace without inventing an attempt.

The status basis distinguishes recorded marks, protocol order and missing
evidence. The timing source distinguishes separate measurements from a
single attempt total. A dash means no separate measurement is available.
Add `--evidence` to see the fixed names of supporting marks, request
evidence, protocol field definitions, the check-wide anonymity
assessment, failure summary and limits. No raw fields or anonymity header
lists are embedded. If printing to PDF, disable browser-added headers and
footers to keep the local file path out of the printout.

`--html FILE` creates a new file only. A pre-existing file, a symbolic
link at the output path, `--html -`, or a combination with `--json`
returns exit status 2. Invalid input and an out-of-range
attempt are rejected before creating the file.

In Python, call `check_explanation.render_html(report, lang='en', attempt=2,
include_evidence=True)` with a decoded report. It returns a string after
applying the same privacy filter as the terminal walkthrough.

## Accepted reports

The command reads saved engine formats without modifying the input.

| Format | Recognized by | Source |
| --- | --- | --- |
| Result row | `samples`, `probe_targets` or `proxy` with `checked_at` | `results.payload`, written by a CLI or GUI check |
| Array with exactly one result row | a single-element JSON array | the same row copied from an export |
| Plan outcome | `endpoint`, `ok`, `evidence`, `targets` | `probes.PlanOutcome.to_public()` |
| Direct test | One unique, completed item with target summaries and no pending items | `test --json` |

Duplicate JSON keys are rejected as `invalid_json`. Out-of-range timestamps are omitted. Each attempt in `samples` and each entry in `targets` must be an object with a boolean `ok`. Other shapes return `unsupported_format`, `invalid_sample`, `invalid_target` or `invalid_verdict`.

## Stages

Every attempt has the same seven stages in protocol order:

1. `dns`: name resolution, if one was needed.
2. `connect`: TCP connection to the proxy.
3. `handshake`: proxy login, `CONNECT` or SOCKS negotiation.
4. `tls`: TLS with the site. `skipped` for an `http://` target, unless TLS to an `https://` proxy failed.
5. `response`: the HTTP status from the site.
6. `transfer`: the response body.
7. `checks`: the response rules (status list, type, JSON, substring, hash and size).

A stage is `passed`, `failed`, `stopped` (a limit of this run), `skipped`, `not_reached` or `unknown`. Earlier stages are marked `passed` only when implied by protocol order. A generic `ConnectError` or local network failure leaves DNS `unknown`. A saved `DNS_TIMEOUT` identifies the resolver timeout, even before an HTTP attempt. A later successful retry alone cannot locate a transient failure.

### Explain one completed direct test

You can pipe a single-endpoint test directly to the reader. Only the
first command performs the requested measurement. Use a target profile
and endpoint you are authorized to test.

```sh
python -m proxy_workbench test "$PROXY" --config targets.json --attempts 1 --json |
  python -m proxy_workbench explain-check - --evidence --json
```

A rejected test returns exit code 1 and can still supply a completed
report. The input from `test` contains the original proxy endpoint.
Keep it private. The explanation retains only the proxy scheme.
The direct report omits target URLs, so the reader cannot infer the
target scheme or identify the origin of a site response. It can identify
an explicit tunnel refusal. The reader reports `source_format: direct_test`.
Batched and pending endpoint reports are rejected, including a filtered
batch with only one displayed item.

When at least one target has retries, `test --json` includes
`items[0].attempt_details` for all measured targets, in measurement order.
Each record has a zero-based target index, a one-based round number, the
attempt result and its own total time when available. Only recognized
status numbers and fixed diagnostic codes are retained. The projection
excludes credentials, request and response data, and free-form text.

For example, suppose target 1 receives a CONNECT refusal in round 1,
target 2 succeeds and target 1 times out in round 2. Use
`explain-check - --attempt 3 --evidence` to see the timeout. The earlier
refusal remains on attempt 1. A timeout without an HTTP status cannot
establish whether a tunnel opened. `target_results` retains the verdict,
success count and number of individual records for each target, even
when displaying one attempt. A skipped target has no verdict.

Missing retry records are reported as `missing_attempt_details`.
Incomplete records keep their saved round numbers. Duplicate or impossible
positions are rejected. Older target summaries without a retry breakdown
cannot establish individual refusals or timings.

### Read a SOCKS5 or HTTP CONNECT handshake

```sh
python -m proxy_workbench explain-check check.json --attempt 1 --evidence --json
python -m proxy_workbench explain-check check.json --attempt 1 --evidence --html handshake.html --lang ru
```

Look at `evidence_report.stage_trace.attempts[].handshake`. It applies to the
selected attempt alone. Unsupported protocols and ordinary forwarded HTTP
without a CONNECT marker have no tunnel breakdown. In comparisons the
corresponding fields are `handshake_before` and `handshake_after`.

On a new result row, `attempts[].wire` and the handshake's `observed`
object contain only the fields available from that attempt. Each SOCKS5
array follows the order below. JSON uses decimal numbers. The walkthrough
prints each byte in hexadecimal.

| Field | What the client observed |
| --- | --- |
| `hello` | Sent version, method count and offered methods. |
| `selection` | Received version and the proxy's selected method. A value of 0xFF means that none was accepted. |
| `command` | Sent version and command. 0x01 requests a tunnel. |
| `reply` | Received version and standard REP. 0x00 means the proxy accepted the request. |
| `connect` | The HTTP client completed the CONNECT header write. |
| `version`, `status` | Parsed HTTP version when available and numeric proxy status. A display such as HTTP/1.1 200 shows only these two fields. |

The client skips the entire SOCKS login exchange, including its length,
and omits the destination, binding address and HTTP reason phrase.
Observation stops at an unexpected SOCKS message boundary. A partial
record can therefore end before the last stage reached by the client.
Unsupported transports and older rows can lack these fields altogether.
The reference section always describes the protocol. It never fills gaps
in an individual measurement. An observed proxy status is separate from
the status of the service or judge. The stored handshake fields have no
role in deciding which endpoints pass.

| Evidence in the saved attempt | What the reader can establish |
| --- | --- |
| SOCKS5 login refusal (`AUTH_FAILED`) | Authentication failed. The code alone cannot establish the selected method or the authentication status byte. |
| Gateway code `SOCKS5_AUTH` | Method selection or authentication failed. The code does not distinguish the two. |
| Gateway code `SOCKS5_REJECTED_5` | The proxy reported connection refusal. The decimal suffix encodes REP, displayed as 0x05. |
| `SOCKS5_BAD_REPLY` or `CONNECT_REFUSED` | Negotiation failed without a reliable numeric reply. |
| `proxy_status` on HTTP CONNECT | The proxy response code, separate from a later target HTTP status. |
| A later response through a tunnel, with no separate reply | Tunnel success follows from protocol order. No reply byte or HTTP CONNECT status is inferred. |

The HTTP checker saves `socks5_rep` only for the eight exact SOCKS5
refusal messages that HTTPcore generates from standard REP codes 1–8.
A malformed reply, an unknown message or an authentication failure does
not supply this number. The checker stores no packet or exception text.
The original transport error, outcome and admission rules stay unchanged.
A single-attempt target in direct JSON retains `proxy_status` or
`socks5_rep`. The reader also recognizes the gateway's exact refusal codes.
It never decodes arbitrary packet fields or searches error descriptions.
A conflicting record leaves `reply_byte` and `proxy_status` null.
`unrecorded_fields` lists the missing protocol values. The separate
`protocol_reference` section is marked `reference_only` and explains
standard field values. It is not a packet capture.

### Reading incomplete negotiations

A saved SOCKS5 greeting, method selection and CONNECT command establish
that the TCP connection was made. For example, the following three
lines alone leave the tunnel result unknown.

```text
VER NMETHODS METHODS = 0x05 0x01 0x00
VER METHOD = 0x05 0x00
VER CMD = 0x05 0x01
```

If the next recorded line is `VER REP = 0x05 0x05`, the proxy reported a
connection refusal. The attempt ended before TLS and the service request.
If the client could not parse a reply, the report leaves REP blank.
The engine’s fallback `target` error label alone cannot establish that
TLS succeeded or that the service failed. Likewise, a timeout after a
CONNECT write can occur before a tunnel opens. When the failure stage is
unknown, the attempt heading can still show the total time while the
stage table contains dashes.

### CONNECT and TLS

For an HTTPS target through an HTTP proxy, reaching TLS implies CONNECT succeeded. Without a separate reply, the trace infers the handshake from protocol order and supplies no status number. With an HTTPS proxy, TLS can fail before CONNECT. If the target also uses HTTPS, the handshake remains `unknown` unless the report distinguishes the two TLS connections. With a plain HTTP target, TLS failure is on the connection to the HTTPS proxy.

A recorded `wire.status` of 2xx confirms that the proxy accepted CONNECT,
even if the site never replied. The walkthrough shows the proxy status
separately from the site status. If the site status is missing, a 2xx
CONNECT reply and an error code alone cannot establish that the service
returned an error. Older records with only a 2xx
`proxy_status` also need a TLS failure or a site response in the same HTTPS
attempt to confirm the tunnel. If the two proxy status fields disagree,
the handshake remains unknown.

For example, a 503 from CONNECT stops the check at the handshake. After
CONNECT 200, a 503 from the site is evaluated against the profile's allowed
statuses. If the profile accepts 503, a later read or content check can
still fail. A saved `hash_mismatch` outcome confirms the digest comparison.
For 502, 503 or 504, an older `HASH_MISMATCH` error alone identifies the
failed rule but leaves the comparison unverified.

`elapsed_ms` is the time from the start of the attempt to the end of the stage. `duration_ms` is the length of the stage. Both are `null` when the report has no measurement. The engine row stores only the total per attempt. It is shown on the failed or last stage when that stage is known. Per-target `ttfb_ms` and `transfer_ms` are used only when the target had a single attempt. The built-in transport writes the same moment into `connect_ms`, `handshake_ms` and `ttfb_ms`. Those are shown as separate stages only when they differ.

## Verdict and owner

| Recorded fact | Verdict | Owner |
| --- | --- | --- |
| Check passed (`is_working` or `ok`) | positive | none |
| Proxy answered 407 or rejected the SOCKS login | negative | proxy |
| No TCP connection to the proxy (`UNREACHABLE`, refused, reset, connect timeout) | negative | proxy |
| Proxy handshake error (`ProxyError`) | negative | proxy |
| Proxy refused the tunnel with another status | undetermined | proxy or site |
| 429, 502, 503 or 504 from the target | undetermined | site through TLS, otherwise proxy or site |
| 429, 502, 503 or 504 in reply to `CONNECT` | undetermined | proxy |
| 403, a verification form, another unexpected status | negative | site through TLS, otherwise proxy or site |
| Wrong format or content (`CONTENT_TYPE`, `JSON_ASSERT`, `CONTENT_MISMATCH`, `HASH_MISMATCH`, size rules) | negative | site through TLS, otherwise proxy or site |
| Slower than the latency threshold | negative | proxy or site |
| DNS failure on this device | undetermined | network |
| No network on this device | undetermined | network |
| Status received, then the transfer broke off | undetermined | unknown |
| TLS error, protocol error, timeout without a response | undetermined | unknown, or proxy or site |
| Byte, request or time budget of the run | undetermined | local settings |
| Excluded by the reputation screen before any request | undetermined | local settings |

Only an answer inside a verified TLS tunnel is attributed to the site. Over plain HTTP, the proxy can produce the same answer itself. A failed TCP connection is attributed to the proxy, as in the diagnostics funnel. The report holds no control check of this device's network, and the text says so. Failures on a target that passed its threshold are excluded from the decision when the saved counts agree with the attempts. Among the remaining failures, the last one matching the row code takes precedence, followed by the last negative and then the last failed attempt. The text marks it with "decided the result". Titles and actions come from the `doctor --explain` catalogue.

### Example with two targets

Suppose an HTTP response differs from the reference, then the same target
passes on retry and meets its saved threshold. An HTTPS target returns 200
but decoding its body fails. The first attempt still records the difference.
Its source remains uncertain over HTTP. The HTTPS status establishes that
a response arrived, while the decoding error leaves the second body
unverified. The first target’s earlier mismatch cannot explain why the
second target failed. Select each attempt with `--attempt N --evidence`.

In a comparison, a change in HTTP status, CONNECT status, target scheme
or recorded integrity counts as a changed pair even if all seven stage
states stayed the same. The integrity values describe each response
against its own reference. They do not prove that the two references
were identical or that a particular party modified the body.

## Privacy

The output contains only fixed codes, numbers and translated sentences. It keeps the proxy scheme and the target scheme. It drops the proxy address, the login and password, target URLs and names, headers, bodies, `detail` strings and reputation records. An error value outside the known code lists is replaced with `null` and marked `code_recognized: false`. Raw handshakes and packets are not stored by the engine, so the walkthrough cannot show them.

## JSON fields

`schema` is `proxy-workbench/check-explanation` with `version` 1. The top level has `verdict`, `owner`, `kind`, `code`, `title`, `reason`, `action`, `decisive_attempt`, `attempts_total`, `attempts_passed`, `attempts_shown`, `attempts` and `network_used` (always false). Each attempt has `index`, `target`, `attempt`, `target_scheme`, `result`, `verdict`, `owner`, `code`, `status`, `proxy_status`, `total_ms`, `bytes` and `stages`. At most 32 attempts are listed. Pick another one with `--attempt N`.

From Python, call `check_explanation.explain(report, lang='en')` with a decoded report and `check_explanation.render(result)` for the text.

## Compare one response with a reference

When a saved attempt records a reference check, its `integrity` field
describes that attempt alone. The field appears in `attempts[]` and in the
local attempt summary. It is absent when the attempt has no reference
evidence. The walkthrough never fetches a reference or repeats the check.

| Value | Meaning |
| --- | --- |
| `matched` | SHA-256 matched the expected digest. A later JSON rule can still fail. |
| `hash_mismatch` | The recorded SHA-256 comparison found different content. |
| `longer` | The recorded response was longer than the exact expected length. |
| `shorter` | The recorded response was shorter than the exact expected length. |
| `length_matched` | The length alone matched. Equally long responses can have different content. |
| `unverified` | A reference check was recorded but the available evidence is incomplete or contradictory. |

For your service, supply a SHA-256 rule or set `min_body_bytes` and
`max_body_bytes` to the same positive integer. An ordinary body cap gives
no expected length. For a length-only rule the checker now records
`samples[].exact_length`. For a digest rule it uses the existing
`samples[].reference` and, where established, `reference_length`.
Length evidence requires a complete HTTP 200 GET with a matching
Content-Length for the observed bytes, no content or transfer encoding,
no range response and no smaller run budget. This uses only bytes already
received. In particular, the stored byte count can equal the cap even
when the checker confirmed a longer response.

The reader never copies the expected digest, headers or response content.
It never infers an individual result from a target summary, another retry
or the current profile. A difference alone cannot establish who changed
the content. Review the reference version and encoding before interpreting
it. Older checks without an exact-length marker cannot establish direction
from a size error alone.

### Reading the evidence for an individual attempt

With `--evidence`, the selected `evidence_report.stage_trace.attempts[]` entry
includes `integrity_basis` and a localized `integrity_reason` when a comparison
was recorded. The trace distinguishes length-only measurements, SHA-256
results, and the combined comparison from a private GET. A private
`reference_status` of `matched` confirms both length and SHA-256. A value of
`changed` confirms that at least one differed. It does not show which one
or why. This optional comparison can differ even when the HTTP check passed.

For an unverified result, the trace identifies a recorded decoding failure,
a transfer cut short by the run budget, or a request that yielded no usable
response. Absent or contradictory evidence never establishes a difference.
The run-wide `reference_skipped` counter cannot identify an individual
attempt or prove that a reference file was unavailable. The reader does
not infer an encoding from a size mismatch or read files to fill gaps.

## One attempt in a local failure report

Use the desktop's read-only SQLite snapshot. Choose a job from
`local_failures.recent(conn)` and request attempt numbers only for the
displayed page.

```python
from proxy_workbench import local_failures

page = local_failures.build(conn, {"job_id": job_id, "include_attempts": True})
for row in page["rows"]:
    if row["attempt_numbers"]:
        summary = local_failures.explain(conn, {
            "job_id": job_id, "item": row["item"], "attempt": row["attempt_numbers"][0]
        })
        break
```

`item` counts from 1 in the original job queue, before filtering and
pagination. `attempt` counts from 1 in the observation's saved `samples`
array, across all targets. The optional `attempt_numbers` lists the first
32 eligible positions. A missing or contradictory sample leaves a gap.
For example, `[2, 4]` selects the second and fourth original samples. An
explicit request can select a later valid position. Omitting
`include_attempts` preserves the usual report format.

The reader checks eligibility again against the 20 most recent terminal
public jobs. It follows the queue item's original observation and checks
the job, endpoint, anonymous access, profile revision and measurement time.
A later check of the same address cannot supply a missing result. A job
paused for a rate limit may have no saved attempt. In a row with failures
or missing evidence, a successful sibling can be inspected separately.

The response describes the selected attempt only. It contains `verdict`,
`owner` (null on success), `kind`, `status`, `proxy_status`, `total_ms` and
seven `stages`. Each stage contains only `stage`, `status`, `elapsed_ms` and
`duration_ms`. Missing HTTP codes or timings are null. The reader withholds
per-target timings when another attempt could share them. No addresses,
target labels, credentials, headers, raw error text or packet bytes leave
this interface. It never repeats a request.

`LocalFailureError.code` is `invalid_request` for malformed input,
`job_unavailable` for an inaccessible or ineligible job, and
`attempt_unavailable` when the selected position lacks usable evidence
in the failure report.

## Comparing two saved checks

`--compare PATH` compares the report with a second saved report of an accepted format. The first file is "first" (`before`), the `--compare` file is "second" (`after`). Both go through the same rules and the same privacy filter as a single walkthrough. Nothing is measured again. Only `--html FILE` writes a file. One of the two paths may be `-` for stdin. Without `--compare` the command and its output are unchanged.

The comparison shows:

* both verdicts, codes and reasons, and whether the verdict changed;
* the change of the plan duration (`duration_delta_ms`), when both reports have it;
* attempt pairs. Attempts are paired by target and attempt number; plan targets are paired by position. For each pair, every stage shows its status in both checks, `elapsed_*_ms` and `duration_*_ms` in both checks and their differences. Differences are `null` when a side has no measurement;
* `first_divergence`: the first pair and stage whose status differs;
* `incomplete_reasons`: undetermined failed attempts grouped by cause, with counts in the first and second check and the fixed reason sentence;
* `comparable` and `mismatches`: where the comparison stops being like for like.

| `where` | Meaning |
| --- | --- |
| `source_format` | a result row is compared with a plan outcome |
| `proxy_scheme` | the proxy schemes differ |
| `mode` | the check modes differ |
| `targets` | the numbers of targets differ |
| `target_scheme` | the pair targets a different scheme (`pair` is set) |
| `attempt_missing` | Only one report includes a record for this position. |
| `positions_only` | Direct test reports omit target and profile identities. Matching numbers alone cannot confirm the same test. |
| `profile_changed` | The recorded profile identifier or revision differs. |
| `target_changed` | The stored target URLs differ at that position. The URLs are never printed. |
| `missing_attempt_details` | Individual records are missing for some of the reported attempts. |

The comparison does not contain `action` texts and does not suggest what to do. `--attempt N` selects pair N. At most 32 pairs are listed. The JSON has `schema` `proxy-workbench/check-comparison` with `version` 1. When an input is rejected, the JSON error also has `input`: `report` or `compare`. Passing `-` twice returns `stdin_twice`.

From Python, call `check_explanation.compare(first, second, lang='en')` and `check_explanation.render_comparison(result)`.

### Comparing two direct tests

For two `test --json` reports, the table is ordered by round and then by
target index. The displayed target number starts at 1. A sole recorded
measurement occupies round 1. Reordering the records does not affect the
positions. If only one report contains a round, the other side is shown
as missing. Skipped targets and older pooled summaries do not supply
individual observations. The per-run target summaries still show their
coverage. `--attempt N` selects position N in the union of recorded slots.

The direct test format cannot confirm that targets remained in the same
order or that two profiles were identical. These positions are marked
`comparable: false`. Timing differences and a first divergent stage are
withheld. A different outcome at the same position is not proof of a
change at the same service. The HTML report and JSON `recorded_replies`
count actual observations independently across **all** recorded positions,
even if the display is limited to one. For example, HTTP 503 during
CONNECT is counted separately from HTTP 503 in response to a request.
The second response alone cannot identify its origin. SOCKS5 refusals
are grouped by their confirmed REP byte.

### Print a comparison

```sh
python -m proxy_workbench explain-check first.json --compare second.json --html comparison.html
python -m proxy_workbench explain-check first.json --compare - --html pair.html --attempt 2 --lang ru --evidence < second.json
```

The two verdicts and their reasons cover the complete reports. Each printed
pair shows both attempt results, response codes, any saved integrity
comparisons and the seven stages in order. With `--evidence` the report
also shows response origin, timing sources and the failure layer.
`--attempt N` selects a pair by its comparison number. Without a selection,
the report prints up to 32 pairs.

Times are shown in input order. Each signed difference is the second value
minus the first. A dash means no value was recorded. Missing attempts
remain visible on the side where they occurred. The report withholds
stage differences when a measurement is missing, its timing source changed
or the comparison detected incompatible conditions for that pair.
A change in timing alone does not count as a change in outcome.
Pairing by position or attempt number cannot establish that the reports
used identical endpoints, content or references.

The output has the same privacy filter and create-only behavior as a
single check. In Python, use `check_explanation.render_comparison_html(first,
second, lang='en', attempt=2, include_evidence=True)` with two decoded reports.

## Detailed evidence and anonymity explanation (`--evidence`)

Passing `--evidence` (or `include_evidence=True` from Python) attaches an offline evidence analysis to the walkthrough without changing the default output when the flag is omitted. It reads saved marks offline. Detailed mode omits the diagnostic catalogue's recovery actions. A refusal identifies a responder without establishing the underlying cause.

The overall verdict and failure counts cover the full check. `--attempt N` limits the displayed trace to one attempt or comparison pair. A successful verdict uses response origins from successful attempts only. Conflicting markers leave attribution undetermined. An HTTP error code without a recorded status does not establish a verified service response.

If request counts indicate missing retries, per-target timings are withheld. A plan target with several attempts may combine a success threshold, the last error and a pooled byte count. Only the target verdict and attempt count are retained from that summary. Impossible timing sequences are also withheld.

```sh
python -m proxy_workbench explain-check check.json --evidence
python -m proxy_workbench explain-check check.json --evidence --json --lang ru
python -m proxy_workbench explain-check before.json --compare after.json --evidence
```

From Python, call `check_explanation.explain(report, lang='en', include_evidence=True)` (adds `evidence_report`) or `check_explanation.compare(first, second, lang='en', include_evidence=True)` (adds `evidence_comparison`). `render()` and `render_comparison()` print the added sections automatically when present.

### Anonymity explanation and closed signal allowlist

When a `result_row` includes an `anonymity` block, `evidence_report.anonymity` explains the stored level (`transparent`, `anonymous`, `elite`, `unknown`) strictly from recorded signals and response origin:

* **Closed signal allowlist (`check_evidence.RECOGNIZED_SIGNALS`)**:
  * IP leak (`ip_leak`): `real_ip`
  * Proxy header markers (`proxy_header_marker`): `via`, `x-forwarded-for`, `x-forwarded`, `forwarded-for`, `forwarded`, `x-real-ip`, `client-ip`, `x-client-ip`, `x-originating-ip`, `x-proxy-id`, `proxy-connection`, `x-bluecoat-via`
  * Judge diagnostics (`judge_diagnostic`): `empty_body`, `body_too_large`, `challenge_page`, `no_baseline`, `judge_unverified`, `no_echo_address`
* Any signal outside this closed list is dropped without echoing, increments `unrecognized_signals_count` and emits `anonymity_unrecognized_signals`.
* `exit_ip` is validated syntactically and exposed only as the boolean `exit_ip_recorded`; raw IP addresses are never copied into the output.
* A missing `anonymity` block yields `not_recorded`. Malformed or contradictory evidence, an explicit negative confirmation for a claimed level, or unknown signals on a claimed level yield `status: "corrupted"` or `consistent: false` instead of promoting an unconfirmed level.
* The report contains no advice on masking traffic, bypassing blocks, solving CAPTCHAs or increasing anonymity.

### Stage trace provenance and service vs. transport separation

For every attempt, `evidence_report.stage_trace` records for each of the seven stages (`dns`, `connect`, `handshake`, `tls`, `response`, `transfer`, `checks`):

* `provenance`: `recorded_mark` (directly supported by stored marks in `check_evidence.TRUSTED_MARKS`), `protocol_order` (implied only by protocol progression to a later stage or non-execution after an earlier failure), or `unrecorded` (`unknown` stage).
* `timing_source`: `stage_measured`, `attempt_total_only`, `collapsed_transport_mark` (equal transport timestamps withheld), `shared_target_withheld` (target shared by multiple attempts), or `none`. Missing timings are never fabricated.

`evidence_report.failure_separation` separates transport failures (`transport`: proxy TCP/auth/handshake/CONNECT refusal, local DNS/network, TLS/timeout/incomplete transfer) from service failures (`service`: HTTP status/format/size/latency rules) and local policy stops (`local`: run budget or reputation screen). Responses are attributed to `site` only inside a verified HTTPS TLS tunnel (`site_via_tls`); plain HTTP replies remain `proxy_or_site_plain_http`.

### Missing-evidence warnings

`evidence_report.missing_evidence` emits fixed warning codes (`check_evidence.WARNING_CODES`) for absent or unverified evidence, including `no_network_control`, `no_per_stage_timings`, `collapsed_transport_timings`, `shared_target_timings_withheld`, `no_timings_recorded`, `plain_http_origin_unverified`, `target_scheme_missing`, `proxy_scheme_missing`, `unrecognized_error_code`, `conflicting_attempt_markers`, `no_attempts_recorded`, `no_reference_integrity`, `reference_integrity_unverified`, `anonymity_not_measured`, `anonymity_record_corrupted`, `anonymity_unrecognized_signals`, `anonymity_inconsistent`, `anonymity_exit_address_missing`, `judge_origin_unverified`, `proxy_reason_not_stored`, `wire_headers_not_stored`, `legacy_row_fields_missing`, `evidence_level_below_transfer`, `dns_stage_unobservable` and `attempts_truncated`.

### Separate offline synthetic calibration

`proxy_workbench.reports.check_evidence` provides an isolated in-memory calibration suite that uses only synthetic checks (`synthetic: true`, `real_check: false`, `network_used: false`):

```sh
python -m proxy_workbench.check_evidence
python -m proxy_workbench.check_evidence --json --lang ru
```

From Python, call `check_evidence.calibrate(lang='en')` and `check_evidence.render_calibration(report, lang='en')`.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
