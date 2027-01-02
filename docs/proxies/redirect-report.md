# Redirect report from a HAR file

`proxy_workbench.sites.regions.redirect_report` checks redirect chains of **your own site** in HAR 1.2 files that you already recorded, for example with the browser developer tools ("Save all as HAR"). It works fully offline: it reads local files and prints a JSON report.

It never sends, repeats or replays a request, never records traffic, never connects to a browser, never creates certificates and never decrypts or intercepts anything. It has no options for hiding who you are or getting around blocks. Use it only for sites you own or are explicitly allowed to test.

To record a new trace while checking a site you own, use
[region-run --trace-redirects](region-report.md). Its JSON opens in
**Results → Site availability by country**. Use the HAR workflow below for
existing browser captures and comparisons across explicitly allowed domains.

## Usage

```sh
python -m proxy_workbench.redirect_report --domain example.test \
    --run de exports/de.har --run fr exports/fr.har
```

| Option | Meaning |
| --- | --- |
| `--domain HOST` | Required. Allowed domain; its subdomains are included (`www.example.test`), look-alikes are not (`badexample.test`). A bare host name: no scheme, port, path, wildcard or IP address. Repeatable, up to 16. |
| `--run REGION HAR` | A local HAR file and your region label for it. Repeatable, up to 64 files. |
| `--input HAR` | A HAR file without a label. It is grouped as `unlabeled`. |
| `--max-steps N` | Redirects followed per chain, 1–50, default 10. |
| `--max-bytes N` | Largest accepted file, default 64 MiB. |
| `--output FILE` | Write the report to a new file. An existing file is never overwritten. |

At least one `--run` or `--input` is required. Region labels are your own text: 1–40 letters, digits, `_`, `.`, `:` or `-`. They are copied to the report as they are, so do not put private names into them. The tool does not check that a recording really comes from that region; record it through your region setup first (see [regional-qa.md](../development/regional-qa.md)).

Exit codes: `0` — report written, nothing to look at; `1` — report written, with problem chains, issues or regional differences; `2` — input error, no report. Input errors are printed as `error: run r2 (fr): ...` and never contain file contents or paths.

## How chains are built

1. Entries are taken in the file order. When every entry has a valid `startedDateTime`, they are sorted by it.
2. Only recorded responses with status **301, 302, 303, 307 or 308** count as redirects. `300`, `304` and other codes are ordinary responses.
3. The target comes from the `Location` response header, or from the HAR `redirectURL` field when the header is absent. Relative (`/de/`, `de`) and scheme-relative (`//www.example.test/`) values are resolved against the request URL. Host case, the default port and the `#fragment` are ignored when comparing URLs; path and query must match exactly.
4. The next hop is the first **later** recorded request to exactly that URL that is not already part of another chain. A redirect that is not itself such a hop starts a chain.
5. Requests to hosts outside `--domain` and non-HTTP entries (`data:`, `blob:`, extensions) are only counted. A chain that redirects outside the domain ends there as `left_domain`.

### Outcomes

| Outcome | Meaning | Problem |
| --- | --- | --- |
| `final` | Ended on a non-redirect response; `final_status` holds it. | no |
| `left_domain` | Redirected to a host outside the allowed domains. | no |
| `loop` | Redirected to a URL already visited in this chain with the same method. A form that returns to its own page with `GET` is no loop. | yes |
| `step_limit` | More redirects than `--max-steps`. | yes |
| `missing_location` | A redirect without `Location` or `redirectURL`. | yes |
| `invalid_location` | The target is not an `http`/`https` URL. | yes |
| `target_not_observed` | The target was never requested later in the file (gap). | yes |
| `no_response` | The target was requested but has no response (status `0`, broken chain). | yes |

### Issues

| Issue | Meaning |
| --- | --- |
| `https_downgrade` | A hop goes from `https` to `http`. |
| `method_not_preserved` | After `307`/`308` the method changed, or after `303` the next request is not `GET`/`HEAD`. |
| `final_error_status` | The chain ended on a `4xx`/`5xx` status. |

## Report

The report contains status codes, categories, counters, your region labels and identifiers numbered inside this one report. It omits recorded URLs, host names, paths, queries, headers, cookies, bodies, IP addresses, timings, HAR creator and file names. Any identifying information you put in region labels remains visible.

```json
{
  "schema": 1, "kind": "redirect_report", "max_steps": 10, "allowed_domains": 1,
  "totals": {"runs": 2, "chains": 2, "problem_chains": 0, "chains_with_issues": 0,
             "issue_count": 0, "inconsistent_patterns": 1},
  "regions": {"de": {"runs": 1, "chains": 1, "problem_chains": 0, "unrelated": 13,
                     "out_of_scope": 3, "outcomes": {"final": 1}, "issues": {}}},
  "patterns": [{"id": "p1", "regions": {"de": ["302>200"], "fr": ["302>302>200"]},
                "consistent": false, "not_seen_in": []}],
  "runs": [{"run": "r1", "region": "de",
            "summary": {"entries": 18, "in_scope": 15, "out_of_scope": 3, "not_http": 0, "malformed": 0,
                        "unrelated": 13, "chains": 1, "problem_chains": 0, "max_steps_observed": 1,
                        "outcomes": {"final": 1}, "issues": {}},
            "chains": [{"id": "r1c1", "pattern": "p1", "signature": "302>200", "steps": 1,
                        "outcome": "final", "final_status": 200, "issues": [],
                        "hops": [{"status": 302, "location": "relative", "host": "same", "scheme": "same"}]}]}]
}
```

- `signature` — redirect statuses joined by `>`, ending with the final status or the outcome.
- `hops[].location` — `relative`, `scheme_relative` or `absolute`; `host` — `same`, `allowed_other` or `outside`; `scheme` — `same`, `upgrade` or `downgrade`.
- `patterns` — chains that start at the same URL get the same `pN` across all runs of this report, so regions can be compared without showing the URL. `consistent` is `false` when the signatures differ; `not_seen_in` lists regions whose recordings do not contain that start. The numbers are assigned per report and mean nothing in another report.
- `unrelated` — in-scope requests that are part of no chain (pages without redirects, assets).
- `malformed` — entries without a text `request.url` or an integer `response.status`; they are skipped.

## Limits

- HAR `1.2` (and `1.1`) only; up to 200,000 entries per file.
- Redirects served from the browser cache appear only if the browser wrote them to the HAR file.
- If the same URL is requested again, each redirect is linked to the first unused later request, so a reloaded page forms a second chain.

## Export saved runs to HAR

Use `har-export` to open a saved [regional check](region-report.md) of your own
site in a local HAR viewer. It reads a linked `region-report/1` JSON file
(up to 256 KiB) with redirect tracing enabled. The command works offline.
The summaries produced by `redirect-report` lack the original trace and
cannot be used here.

```sh
proxy-workbench har-export --input site.json --output site.har
```

For a before/after comparison, export **both runs together**. Use distinct
reports in time order from the same traced series with the same page binding,
viewport, slow threshold and countries. Use new file names for both outputs.

```sh
proxy-workbench har-export --input run-000001.json --output first.har \
  --after run-000002.json --after-output second.har
proxy-workbench har-compare --domain trace.invalid --before first.har \
  --after second.har --output changes.json
```

- The HAR 1.2 files contain one main-document history per country. Identical
  observations within a country collapse to one. The entries follow the saved
  redirect order and include the final HTTP response when observed. A blocked
  redirect can lack a destination. A stopped chain has no invented final request.
- In the viewer, `https://trace.invalid/c1/start` identifies the first country’s
  initial request. `r2-1` means the first visit to destination 2. Destination
  numbers match across the pair. They distinguish approved pages in owned chains.
  Ordinary traces omit queries, so query-only changes can go undetected. A random
  export identifier lets `har-compare` reject separately numbered files.
- The files omit original addresses, country names, labels, run and page IDs,
  IPs, headers, cookies and bodies. Keep the files private because response codes
  and route patterns remain visible.
- Request methods, HTTP versions, sizes and per-request timing are unknown.
  Viewers may show `UNKNOWN`, empty fields, size −1, the Unix epoch or zero
  durations. These are placeholders. `har-compare` reads `_timingsUnavailable`
  and reports missing times, so **exit 1 is expected even for unchanged routes**.
  Check `totals` and `changes` in the comparison.

Export exits 0 on success and 2 on error. Output uses new files with mode
`0600` on POSIX. Missing traces, stale or unverified observations, conflicting
routes, redacted paths and countries with no recorded HTTP responses prevent
export. Use the original regional report to investigate these gaps.

## Before and after a network change

Desktop can [compare a pair of Workbench HARs](#compare-two-workbench-hars-in-desktop)
without a command line. For ordinary browser recordings, use the command below.

With Workbench installed, use `proxy-workbench har-compare` for two files
or `proxy-workbench redirect-report` for one redirect-chain report.
The options are identical to the module commands below.

Compare two local HAR exports of the same workflow in your own application.
This command includes direct requests and intermediate redirect steps. It works
offline and never sends requests. Keep the original HAR files private.

```sh
python -m proxy_workbench.har_report_compare --domain example.test \
    --before exports/before.har --after exports/after.har \
    --output changes.json
```

Omit `--output` to print the report. JSON is the default. Use
[`--format text` for a timing and failure table](#finding-slowdowns-and-failures).
The output file must be new and is created with
mode `0600` on POSIX. You can repeat `--domain` up to 16 times. Each UTF-8 HAR
1.1 or 1.2 file can contain up to 200,000 entries and 64 MiB. Use `--max-bytes`
to lower the per-file limit. The redirect chain limit is `--max-steps` (1–50,
default 10).

1. Check `before` and `after` for the number of in-scope requests, redirects,
   broken chains, HTTP errors, unanswered requests and missing durations. Entries
   with a missing URL or non-integer status are counted as `malformed` and skipped.
   A non-positive status means `no_response`. A status of 400–599 means
   `http_error`. Other positive codes outside 100–599 are rejected in scope.
2. Check `totals` for added, removed, changed and unchanged requests. The command
   pairs occurrences by method and normalized URL in the order described under
   [How chains are built](#how-chains-are-built). Missing or blank methods
   default to GET. The first occurrence matches the first, the second matches
   the second, and so on. If a repeat disappears or a query changes, check the
   original files before drawing conclusions. A gap describes what was recorded.
   It cannot prove a network failure or identify its cause.
3. Find each change using `before.entry` and `after.entry`, the **one-based
   positions in the original HAR entries arrays**, even if timestamps changed
   the comparison order. A null side means the request was added or removed.
   For matched pairs, `new_failures` and `recovered` count transitions into
   and out of the two failure categories. `redirect` in `fields` flags a changed
   redirect code, destination or chain outcome. `redirect_target_changed` also
   detects a new destination when both responses have the same redirect code.
   Only chain starts carry a `chain_outcome`.
4. Read `delta_ms` as the later HAR entry's `time` minus the earlier one.
   A positive value means the request took longer. `phase_changes_ms` lists
   changed values for blocked, DNS, connect, SSL, send, wait and receive.
   Durations are in milliseconds rounded to three decimal places. Missing,
   negative or unusable durations are `null`. They never count as zero or
   contribute to `faster` or `slower`. A missing phase may simply be unmeasured.

The report includes counts for all in-scope entries. `changes` lists up to
200 rows by default (`--max-rows` accepts 1–5,000). Changes to status, redirects
and request presence appear before timing-only differences. `totals.omitted`
counts additional changed rows. No URLs, domain names, methods, headers, cookies,
bodies, error strings, absolute timestamps or file names appear in the report.

Exit `0` means no observed changes or warnings. Exit `1` writes a report with
`review_required` set for any change, failure, broken chain, malformed entry,
missing total duration or capture with no in-scope requests. Exit `2` signals an
input or output error.

### Finding slowdowns and failures

Run this comparison on two saved captures of the same workflow.

```sh
proxy-workbench har-compare --domain example.test --before morning.har \
    --after evening.har --format text --max-rows 10
```

The table and the JSON `diagnostics` section cover **all** in-scope pairs,
including unchanged requests and changes beyond `--max-rows`. Both formats
use the same input checks, private output and exit codes.

1. Look at **Failures** first. For example, `new 1  #7 200 -> #4 503` means
   the seventh entry in the earlier file matched the fourth in the later
   file. That request now returns 503. `persistent` counts failures on both
   sides, even if the status changed. `recovered` counts failures only on
   the earlier side of a pair. Unmatched failed requests appear separately
   under `added` or `removed`. Each group in `diagnostics.failures` gives a
   count and the first example in comparison order, or `null` if empty.
   Matched examples show phase changes in milliseconds.
2. Read **Timing** for the largest increase in total duration and each
   phase. Each row in `diagnostics.timings` counts pairs with both readings
   (`measured`), at least one unavailable reading (`unknown`), increases
   (`slower`) and decreases (`faster`). A measured zero counts. The
   `largest_increase` gives both entry numbers, durations and the positive
   difference. Ties keep the first pair. A dash (`null` in JSON) means
   there was no measured increase. Failed requests also count when timed.
3. Check **Largest total increase** for the phase differences of that
   specific pair (`total.largest_increase.phase_delta_ms`). For example,
   `connect +13.000`, `ssl +10.000` and `connect_without_ssl +3.000`
   mean the connection took 13 ms longer, including 10 ms more for TLS.
   The remainder is unknown when either reading is missing or SSL exceeds
   connect on either side. A question mark (`null`) marks an unknown
   difference. A phase's largest increase can belong to a different
   request. Never sum the maxima or add SSL to connect.

The durations describe the recorded exchange. For example, a longer
`wait` can include network and service time. A missing phase or a short
failed request cannot establish where the failure occurred.

### Signed desktop GET recordings

For two [private recordings from /api/fetch](owner-fetch.md#record-one-private-har),
use the placeholder domain alone. Keep the same page, signing identity,
group, country option and [named preset](owner-fetch.md#named-request-presets).

~~~sh
proxy-workbench har-compare --domain owner.invalid --before before.har --after after.har
~~~

The offline command compares opaque scope tags and requires one GET per
recording. It never needs a real domain, key, credential or running desktop.
A different scope, missing tag on a legacy recording, malformed signed GET
or pairing with a browser HAR returns exit 2. A matching tag cannot prove
that a file is genuine. Compare your own unmodified exports.

For these files, changed rows also include `result`, `request_header_bytes`,
`response_header_bytes`, `transfer_bytes`, `received_bytes` and `body_bytes`
for each side. On older recordings the first two response wire counts
are unknown (−1). See [what is counted](owner-fetch.md#record-one-private-har).
The last field is −1 for
an incomplete or skipped body. The corresponding field names in `fields`
identify changes. Each summary counts `transfer_errors`, including errors
after a successful HTTP status. These require review even when the error
repeats unchanged. A failure after a 2xx status appears as `transfer_error`
and counts toward `new_failures` or `recovered` on a transition. A missing
response retains `no_response`. The report omits the scope tag. Redirect
targets are withheld in these recordings, so they cannot be compared.

### Compare two Workbench HARs in Desktop

1. Enable advanced mode and open **Results → Regional redirect review (HAR) →
   Compare two Workbench HARs**. Choose a recording type and select the earlier
   and later files. Use your own original UTF-8 exports from the current Workbench
   version. You do not need to enter a domain, key, URL or header.
2. Set **Maximum change rows** to 1–5,000 (default 200). For a regional pair,
   **Max redirect steps** accepts 1–50 (default 10). Select **Compare HAR files**.
3. Check the counts and first example of each failure type. A transfer can fail
   even after HTTP 200. For diagnostics, a refused CONNECT belongs to the proxy.
   A CONNECT and a GET have different methods and appear as separate requests.
4. Read the largest increase for each measured phase, then the **Δ** column
   for the single pair with the largest total increase. Check **Changes by request**
   for original entry numbers, status, duration, changed sizes and phase values.
   The [timing and failure rules](#finding-slowdowns-and-failures) match the CLI.
   The row limit affects only the list of changes. Summary counts, first failures
   and peaks still cover the complete recordings.
5. **Download private JSON** saves `har-compare.json`, the same report as
   `har-compare` with the same limits. It contains measurements, counts, status
   codes, failure categories and entry numbers. It excludes URLs, domains, file
   names, scope tags, headers, bodies, cookies and absolute timestamps. Keep it
   private. The browser manages download permissions.

| Recording type | Compatible pair | Maximum per file |
| --- | --- | --- |
| Signed GET | Two plain [owner-har](owner-fetch.md#record-one-private-har) recordings of the same request | 4 KiB |
| Diagnostic recordings | Two individual diagnostic recordings of that request | 4 KiB |
| Timeline | Two owner-har timelines for that request, up to 100 entries each. The first entry matches the first, the second matches the second, and so on. | 400 KiB |
| Regional export | Two files [exported together](#export-saved-runs-to-har) with `har-export --after`. The timing placeholders count as missing measurements. | 4 MiB |

Both files go to the authenticated local Desktop process for in-memory checks.
Workbench does not save copies, contact recorded sites or repeat requests.
It checks the complete recorder layout of each file, including the placeholder
addresses and the absence of arbitrary headers and bodies. Matching scope tags
or regional aliases establish compatibility only. They do not prove authenticity
or chronological order. Identical recordings are valid for this comparison.
For test bodies or diagnostic journals, use the separate
[owner HAR tools](owner-fetch.md).

Changing a selection or limit clears the previous report and download.
**Clear** resets the pair form. Switching back to **Regional redirect review (HAR)**,
leaving Results, changing the language or unloading the page clears the files
and report. Existing downloads remain on disk.

## Comparing regions

`proxy_workbench.sites.regions.redirect_compare` compares redirect chains of **your own site** across **2–12 saved HAR files**, one per region, that you recorded beforehand (see [regional-qa.md](../development/regional-qa.md)). It uses the same chain rules as above and works on the same terms: it only reads local files, never sends, repeats or replays a request and never intercepts anything.

```sh
python -m proxy_workbench.redirect_compare --domain example.test \
    --region de exports/de.har --region fr exports/fr.har --region pl exports/pl.har \
    --output reports/compare.json
```

| Option | Meaning |
| --- | --- |
| `--domain HOST` | Required, as for `redirect_report`. |
| `--region LABEL HAR` | A saved HAR file and your label for its region. Required 2–12 times. Labels follow the rules above and must differ (also by letter case). |
| `--baseline LABEL` | Region the others are compared with. Default: the first `--region`. |
| `--max-steps N`, `--max-bytes N` | As for `redirect_report`. |
| `--max-total-bytes N` | Largest size of all files together, default 256 MiB, at most 1 GiB. |
| `--show-hosts` | Also name final hosts that are inside `--domain` (host name only). Off by default. |
| `--format json\|text` | JSON report (default) or one line per start. |
| `--output FILE` | Write the report to a new local file with owner-only permissions (`0600`). An existing file is never overwritten. |

Input errors (exit `2`, no report): fewer than 2 or more than 12 regions, a repeated label, the same file for two regions, two files with identical recorded entries (the same export saved twice), files over the size limits and every error of `redirect_report`. Messages name the region (`region 2 (fr): ...`), never file contents or paths.

Exit codes: `0` — every start behaves the same in all regions and no chain is broken; `1` — report written with differences, gaps, ambiguous starts or broken chains; `2` — input error.

### How starts are matched

A chain start is the first request of a redirect chain (see above). Starts are matched across regions only when the **request method and the normalized start URL** are equal: scheme, host, port, path and query must match exactly; host case, the default port and the `#fragment` are ignored. So `/a?x=1` and `/a?x=2`, `POST /form` and `GET /form`, `http://` and `https://`, `/a` and `/a/` are always different starts. Query parameters in another order are different starts too. The URL is kept only in memory; the report numbers starts `s1`, `s2`... in the order of first appearance (regions in your order).

- If a start redirects in one region but the same request was answered directly in another region, the other region gets a zero-step result (`"signature": "200"`).
- If a region has no such request, the region is `not_recorded` and the start is `incomplete` (or `different`, if the recorded regions differ).
- If a region recorded the start several times with **different** results, the region is `ambiguous`, every variant is listed and the start is not compared at all (`"result": "ambiguous"`, empty `differences` and `step_diff`). Record that region again, for example with a clean browser profile. Repeats with the same result are fine and counted in `occurrences`.

### Compare report

```json
{
  "schema": 1, "kind": "redirect_compare", "max_steps": 10, "allowed_domains": 1,
  "baseline": "de", "host_names_shown": false,
  "totals": {"regions": 2, "starts": 1, "same": 0, "different": 1, "incomplete": 0, "ambiguous": 0,
             "final_host_changes": 1, "break_changes": 1, "starts_with_breaks": 1},
  "regions": {"de": {"entries": 3, "in_scope": 3, "out_of_scope": 0, "not_http": 0, "malformed": 0,
                     "chains": 1, "broken_chains": 0}},
  "starts": [{
    "id": "s1", "method": "GET", "result": "different", "reference": "de",
    "regions": {
      "de": {"status": "observed", "occurrences": 1, "steps": 1, "signature": "302>200", "outcome": "final",
             "final_status": 200, "issues": [], "hops": [{"status": 302, "location": "relative",
             "host": "same", "scheme": "same"}], "final_host": {"id": "h1", "relation": "start_host"},
             "final_resource": "t1", "break": null},
      "fr": {"status": "observed", "occurrences": 1, "steps": 1, "signature": "301>no_response",
             "outcome": "no_response", "final_status": null, "issues": [], "hops": [],
             "final_host": null, "final_resource": null, "break": "no_response"}},
    "differences": {"fr": {"fields": ["hop_status", "hop_route", "outcome", "final_status", "final_host",
                                      "final_resource"], "first_different_step": 1}},
    "not_recorded_in": [], "ambiguous_in": [],
    "step_diff": [{"step": 1, "regions": {"de": 302, "fr": 301}, "same": false},
                  {"step": "final", "regions": {"de": 200, "fr": "no_response"}, "same": false}]}]
}
```

- `totals` — starts per `result`; `final_host_changes` — starts whose final host differs from the reference in some region; `break_changes` — starts whose outcome differs and at least one region is broken; `starts_with_breaks` — starts broken in at least one region.
- `result` — `same`, `different`, `incomplete` (no differences, but some regions lack the start) or `ambiguous`.
- `reference` — the region the others are compared with: the baseline, or the first recorded region if the baseline lacks this start.
- `differences.<region>.fields` — any of `steps`, `hop_status` (redirect status codes), `hop_route` (location kind, host or scheme change of a hop), `outcome` (including break reasons such as `loop` or `no_response`), `final_status`, `final_host`, `final_resource` (the final page differs, even with equal status codes), `issues`. `first_different_step` is the first differing hop, `steps + 1` when only the ending differs, or `null` when hops and ending match.
- `break` — the outcome when the chain is broken (one of the problem outcomes above), otherwise `null`.
- `final_host` — `hN` alias of the host that answered last (for `left_domain`, of the outside target) and its `relation`: `start_host`, `allowed_other` or `outside`. With `--show-hosts` it also has `name` for hosts inside `--domain`; outside hosts are never named. `null` for broken chains.
- `final_resource` — `tN` alias of the final URL. Equal aliases mean the same final page; the URL itself is never written.
- `step_diff` — redirect status per step and region (`null` when the region has fewer steps), plus a `final` row with the final status or outcome.
- Aliases `sN`, `hN` and `tN` are assigned per report and mean nothing in another report.

The compare report omits recorded URLs, paths, queries, headers, cookies, bodies, IP addresses, timings and file names. Only `--show-hosts` includes recorded host names inside your allowed domains. Your region labels are always included verbatim.

## Browser review (`/api/redirect-review`)

Open **Results → Regional redirect review (HAR)**. Enter the allowed domains,
choose one saved HAR per region, assign distinct labels and choose a baseline
or keep the first region. Select **Compare redirects**.

**Before selecting files**, remove sensitive data from copies. HAR files can
contain credentials, cookies, headers, form data and response bodies, even for
unrelated sites. On submission the browser sends the entire UTF-8 HAR text,
domains and labels to the authenticated local Workbench process. The domain
filter applies only during analysis. Workbench parses the text in memory
without creating temporary HAR files or contacting the recorded sites.
Editing a URL, method or redirect target in a copy can change how chains match.

**Download private JSON** saves the full comparison as `redirect-review.json`,
including rows hidden by display filters. The browser report uses aliases for
starts, hosts and final pages. It omits recorded URLs, headers, cookies, bodies
and file names, but retains method categories and your region labels. Use
neutral labels such as `de` and `fr`. The report does not sanitize the original
HAR or verify the recording location.

Changing a domain, label, file, baseline, step limit or region list clears
the previous result and download button. Starting another comparison does
the same, even if validation fails. Inputs and **Clear** are disabled during
analysis. To reset the panel, select **Clear**, leave Results, change the
language or unload the page. Collapsing it keeps the selection. A late response
cannot restore a cleared report. Original files and existing downloads
remain on disk.

The local endpoint accepts one comparison at a time. It passes
`POST /api/redirect-review` to `proxy_workbench.sites.regions.redirect_report.desktop(payload)`
with host disclosure disabled. The CLI-only `--show-hosts` option is unavailable.

### Request schema

For regional redirect review, send a list of labelled recordings.

```json
{
  "domains": ["example.test"],
  "regions": [
    {"label": "de", "har": "{\"log\": {...}}"},
    {"label": "fr", "har": "{\"log\": {...}}"}
  ],
  "baseline": "de",
  "max_steps": 10
}
```

- Only `domains`, `regions`, optional `baseline` and optional `max_steps` are accepted; each item in `regions` must contain only `label` and `har`.
- Limits: `1–16` domains, `2–12` regions, `max_steps` `1–50` (default `10`), at most `4 MiB` and `20,000` entries per HAR, at most `12 MiB` and `60,000` entries across all HARs, and at most `1,000` distinct redirect starts.

### Request schema for a Workbench pair

The same authenticated `POST /api/redirect-review` accepts a separate payload
for [two Workbench recordings](#compare-two-workbench-hars-in-desktop).
Send `mode` (`signed`, `diagnostics`, `timeline` or `regional`), `before` and `after`
(each the original HAR JSON **text**), and optionally integer `max_rows` and
`max_steps` as described above. No other fields are accepted. Duplicate JSON
keys, unsupported recording layouts and non-finite numbers are rejected.
The response is the private `har_report_compare` schema 1 report.

### Fixed `ValueError` codes

On invalid input, `desktop(payload)` raises `ValueError` with one of these fixed codes (never echoing domains, labels, paths or HAR contents):

- `invalid_request` — malformed payload, unknown keys, or invalid region entry keys.
- `invalid_domain` — missing, empty, invalid or >16 domains.
- `invalid_region_count` — fewer than 2 or more than 12 regions.
- `invalid_region_label` — use 1–40 ASCII letters, digits, `_`, `.`, `:` or `-`, starting with a letter or digit.
- `duplicate_region_label` — repeated region label (case-insensitive).
- `duplicate_har_content` — two non-empty regions have identical recorded HAR entries.
- `invalid_baseline` — `baseline` is not one of the submitted region labels.
- `invalid_max_steps` — `max_steps` is not an integer in `1–50`.
- `har_too_large` — HAR text or entry count exceeds per-file or total limits.
- `invalid_har` — empty, non-UTF-8, invalid JSON (`NaN`/`Infinity` included), deeply nested or unsupported HAR structure.
- `too_many_starts` — more than `1,000` distinct starts across the submitted HARs.
- `invalid_max_rows` — the change row limit must be an integer in `1–5,000`.
- `invalid_before` or `invalid_after` — missing file, excessive size or invalid recording for the selected mode.
- `incompatible_hars` — different signed request scopes, regional alias sets or country counts.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
