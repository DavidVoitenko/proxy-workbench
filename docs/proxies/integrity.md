# Check the integrity of your site

## Read a result in My proxies

Enter the exact HTTP or HTTPS URL of your static text or JavaScript file.
If the path already has a saved default or is one of the two published
test files below, an ordinary check compares the response automatically.
For another file, choose **Compare with a local file** beside the URL
before clicking **Check all now** or **Check selected**. You can save the
fingerprint under **Checks and profiles** for future use.

By default the comparison uses the single GET you requested. You can
[select two saved files for your personal profile](#check-a-saved-pair-with-a-personal-profile)
to check them together and [use that pair by default](#default-pair-for-new-personal-checks)
on your service. Workbench never guesses a second path, contacts
an external reference service or runs JavaScript. Without a reference
there is no integrity verdict.

Read the comparison separately from the service result.

| What you see | What was measured |
| --- | --- |
| Matches reference | The complete decoded bytes match the expected size and SHA-256. |
| Content modified | The decoded size changed, or the sizes match and the SHA-256 differs. Check the trusted copy, server version and CDN before attributing a difference to the proxy. |
| Comparison unavailable | The check could not establish the complete contents. This can happen on a refusal, an interrupted transfer or an unsupported encoding. The skipped comparison adds no proxy failure. |
| HTTPS via CONNECT confirmed | An HTTPS target responded through an HTTP or HTTPS proxy. A plain HTTP check, rejected CONNECT, TLS failure before the response or SOCKS connection cannot establish this. |

The row shows gzip or deflate when reported by the server. A complete
compressed response can match after decoding. For a changed file the
details show expected and decoded byte counts, or a difference at equal
size. The body and raw headers are discarded. Older saved results can
lack these details. If the service requests a pause, the skipped count
increases and deferred rows retain their previous timestamps and results.

In the profile filter, **Only honest proxies** requires a successful
last recorded check and a matching reference on that same observation
within seven days. The two other general choices show modified or
unverified files. A newer unrelated check supersedes an earlier match.
Choose an individual profile to inspect its own last result. Export
reapplies the selected condition in the desktop process. A match for one
file cannot establish the integrity of other traffic.

## Get ready-to-host text and JavaScript files

Open **Sources → My proxies → Checks and profiles**. Enter a URL on a
domain you control, then choose **Download test files for my site**.
Only the origin goes to the local package builder. The builder makes no
request to your site. The same ZIP is available from the terminal.

~~~sh
python -m proxy_workbench integrity site-files --origin https://owned.example --out controls.zip
~~~

1. Extract the archive. Keep `checks.json` local. Upload the **contents**
   of `public` to the site, including the hidden `.well-known` directory.
   Serve files as-is with HTTP 200. Disable transformations at your CDN.
2. Select one of the two URL buttons to fill in the target. This selects
   HTTP 200 and resets the keyword, exit lookup and manual file reference.
   Start the check separately. You can also use `checks.json` as the
   configuration for both files in the CLI.
3. Look for **Matches reference** or **Differs from reference** and
   filter by the last check for that profile. A difference alone cannot
   identify the party responsible. A proxy could also recognize a public
   control file. For an independent check choose your own trusted file.

The two exact paths are `/.well-known/proxy-workbench/v1/check.txt` and
`/.well-known/proxy-workbench/v1/check.js`. Workbench compares the bytes
during the original GET, without executing scripts or sending a second
request. The built-in comparison applies to the plain check of either
path and to the generated config. The private check records an independent
comparison. Explicit file references take precedence. Other paths,
custom rules and URL queries do not opt into this fixture.

The site kit also accepts an explicit HTTP origin for testing the
unencrypted path with these public files. HTTP carries no proof of
authenticity. Keep credentials and personal information out of this check.
The browser downloads a ZIP. It does not publish files or change the server.
The separate `rule` and `bundle` commands below still require HTTPS.

## Check a list against one hosted control

After publishing the site files, select one exact control URL on your
own server. The standard `test` command recognizes it without a hash,
extra configuration or a separate download.

~~~sh
python -m proxy_workbench test --input my-list.txt \
  --url http://owned.example/.well-known/proxy-workbench/v1/check.js --json
~~~

Each measured address and target with a reference has a `reference_state`
in the JSON report. The regular terminal output shows the same conclusion.

- `matched` means the complete decoded response matched the reference.
- `changed` means a confirmed difference, including an inserted line.
- `unverified` means the comparison could not be completed. For example,
  a range response cannot prove that the entire file changed. The chosen
  URL still has its ordinary HTTP status requirements.

Without a reference, these labels are absent. Selecting an unrelated URL
does not cause a background request to another host. The address-only
output of `--passed-only` remains suitable for scripts.

Run `python -B -m tests.sites.test_integrity_run` in the checkout to measure
the cost on two loopback listeners. It alternates 20 pairs of warmed-up
CLI runs, serving the same 49-byte JavaScript file with and without a
query string. The plain URL triggers verification. Both runs must use
six GETs and 294 response bytes with the default three attempts. The
benchmark reports median elapsed times in milliseconds. Use the paired
difference to assess local noise. Run
`python -B -m unittest tests.sites.test_integrity_run` for the separate
insertion test. The default failure threshold stops the altered response
after two failed attempts, while the unchanged one completes all three.

## Compare a private check with a local file

In **Sources → My proxies**, enter the URL of a static file you control.
Click **Compare with a local file** beside the URL and select a known good
copy. You can also use **Trusted reference file** under **Checks and profiles**.
The picker clears immediately. When the browser finishes reading the file,
the first 16 characters of its SHA-256 digest appear beside the URL.

The local picker compares one file at a time. To check both files together,
save each as a default and [select the pair](#check-a-saved-pair-with-a-personal-profile).
A reference must be nonempty and no larger than 128 KiB. Turn off exit lookup and use
HTTP 200. If you change the URL, choose the reference again or remove it.

The browser computes the size and SHA-256 locally. The desktop receives
only that pair for the reference. It does not receive the file name,
path or contents. Save a profile in the current session or the unlocked
encrypted file to reuse the comparison in later checks. Older clients
ignore the reference profiles and can still read ordinary profiles.

A check compares the body during the existing GET. It makes no extra
request. The result is independent of the usual status and keyword rule.
Only a complete HTTP 200 response with a known end can be compared.
A single complete gzip member or zlib-wrapped deflate stream is compared after decoding. Raw deflate is unsupported. A byte cap,
ambiguous length, range or unsupported encoding leaves the result
unverified. A service refusal or temporary outage is not proof of a
content change. The HTTPS CONNECT indication requires a response through
an HTTP or HTTPS proxy.

Review the latest measurement for the specific profile. The matching
filter requires both a matching file and a passed check. The changed
filter also includes a different body which failed the keyword rule.
Exports repeat those checks in the desktop process. The comparison
cannot identify which party changed a response. Check whether your
service deployed a new version before blaming the proxy.

## Remember a static reference for ordinary private checks

Use this option to compare your own static files whenever you enter an
exact URL in **Sources → My proxies**.

### Save or remove a single path in the desktop

1. Enter the complete HTTP or HTTPS URL of a static file on a site you own.
   Leave the field to see whether a default exists. To refresh that status,
   open **Checks and profiles** and choose **Check saved default**.
2. Select a trusted local copy under **Trusted reference file**. Choose
   **Save as default for this path** and confirm the exact URL. The browser
   sends only the file size and SHA-256 fingerprint with the URL and review
   information. The local file name and contents stay in the browser.
3. To stop using the default, choose **Remove saved default** and confirm.
   This affects only the displayed path. The file selection for the current
   check, saved profiles, other paths and previous observations stay intact.

The desktop and CLI share one revision per origin. If another window or
command changes any path on that origin, refresh the saved status and review
the URL before confirming again. A saved default remains in the Workbench
data directory across sessions. Its presence does not indicate that a
check has run. The file picker and explicit rule still take precedence.

### Manage all paths for one origin from the terminal

The registration command is offline. Choose the same Workbench data
directory as the desktop. Supply an HTTP or HTTPS origin you control and
trusted local UTF-8 copies of the files.

~~~sh
python -m proxy_workbench.reference_store set --data ./data --origin https://owned.example \
  --pair /status.txt ./trusted/status.txt --pair /assets/current.js ./trusted/current.js --confirm
python -m proxy_workbench.reference_store show --data ./data --origin https://owned.example
~~~

Enter `https://owned.example/assets/current.js` in the ordinary private
check. Leave the reference picker and keyword empty, turn off exit lookup,
and use the default status or HTTP 200. The desk takes one snapshot of the
matching rule before the batch. The existing GET compares the decoded
bytes against the saved size and SHA-256. No additional resource is
requested, redirects are not followed and JavaScript is never executed.
The local copies are no longer needed for that check.

A complete, different body records `changed` separately from the normal
HTTP result. A redirect, incomplete transfer, ambiguous framing or failed
request cannot establish a change. The normal service backoff still applies.
A deferred check can leave the preceding observation intact. Check its
timestamp. HTTP cannot establish authenticity.

- The scheme, DNS name, effective port and exact case-sensitive path must
  match. The default port may be explicit. Use a qualified ASCII host
  and paths such as `/release/v2/check.js`. Path segments may contain
  letters, digits, periods, underscores, hyphens and tildes. Empty,
  dot and parent segments, URL parameters, percent escapes, wildcards,
  queries and fragments are outside this format.
- Choose one to eight nonempty files, each at most 128 KiB. No partial
  rules are saved on an invalid input. The two built-in control paths
  retain their versioned definitions. An explicitly supplied reference,
  keyword, different response status or exit lookup takes precedence.
- Routine private checks use a profile identity that includes the reference
  digest and byte count. Updating a file creates separate evidence.
  Existing named profiles and their keys are unchanged. Scheduled jobs
  and provider comparisons keep their explicitly approved profile.
- The private `personal-references` directory holds the revision, hashed
  origin and paths, sizes and content digests. It stores no file contents,
  local filenames, plaintext URLs or credentials. Hashes of predictable
  names or files can be guessed. Protect this directory with the rest of
  your private data. A damaged record stops a matching check before dispatch.

`show` returns the current revision and number of paths. An origin starts
at revision 0. To update the files, repeat `set` with the full desired list
and `--revision N` from `show`. A stale revision cannot overwrite a newer
selection. To disable all defaults for that origin, run the following
command with its current revision.

~~~sh
python -m proxy_workbench.reference_store remove --data ./data --origin https://owned.example --revision 1 --confirm
~~~

Removal keeps the new revision number with an empty list. All three commands
return JSON. Exit 2 reports a refusal without showing a path or address.

For a reproducible local measurement run `python -B -m tests.proxies.own.test_saved_reference140`.
It alternates 20 pairs of warmed-up private check workers with and without
the saved default on the same origin, URL, access and synthetic JavaScript
response. It checks every GET count and reports the median worker duration
in milliseconds. The HTTPX mock makes no network requests.

## Update several Desktop defaults from local files

Use `reference-pack` when publishing a new version of your own pages.
It merges selected paths into the same local store used by Desktop.
Paths omitted from the pack keep their saved defaults. Workbench never
contacts the site or runs the files. Confirm ownership and the contents
of each trusted copy yourself.

Put `pages.json`, `health.txt` and `current.js` in the same local directory.
Use UTF-8 for the manifest and page copies. Each file name is a single
name beside the manifest, without a drive, folder or parent traversal.
Use ordinary files. Symbolic links, empty pages, NUL bytes and changes
during a read are refused. Each page can contain up to 128 KiB. The
manifest can contain up to 64 KiB, with 1–8 entries.

~~~json
{
  "schema": 1,
  "entries": [
    {"url": "https://owned.example/health.txt", "file": "health.txt", "expected_sha256": null},
    {"url": "https://owned.example/assets/current.js", "file": "current.js"}
  ]
}
~~~

The URL supplies the scheme, DNS name, effective port and exact path.
Use one origin per pack. All the path restrictions above still apply.
The first entry is add-only because its `expected_sha256` is null.
To require a particular old version, set this field to its 64 lowercase
hex digits from the previous report. Omit the field for an addition or
replacement subject to review. A file's name never determines the URL.

### Preview and save

Point `--data` at the directory used by Desktop.

~~~sh
python -m proxy_workbench reference-pack preview --data ./data --manifest ./trusted/pages.json
~~~

Match each `rows[].index` to its entry in the manifest, starting at 1.
Read `before` and `after` for the SHA-256 and exact size in bytes.
The report counts `added`, `changed`, `unchanged` and `conflict` separately.
It omits file names, URLs and contents. Keep the report private because
hashes can identify predictable files.

| Conflict | What to do |
| --- | --- |
| `duplicate_target` | Keep one entry per exact target. An explicit default port refers to the same origin. |
| `invalid_target` / `other_origin` | Correct the URL or put a second site in its own pack. |
| `invalid_reference` | Supply a readable, stable UTF-8 file beside the manifest within the size limit. |
| `unexpected_previous` | Review the saved version before changing the precondition. |
| `reference_limit` | The merged origin would exceed eight paths. Review existing defaults before freeing a slot. |

A conflict blocks the entire save. An unchanged pack leaves the revision
and any previous undo opportunity intact. Only `state: "ready"` has a
`review` value. Substitute those 64 characters for `REVIEW_FROM_PREVIEW`.

~~~sh
python -m proxy_workbench reference-pack apply --data ./data --manifest ./trusted/pages.json \
  --review REVIEW_FROM_PREVIEW --confirm
~~~

The command rereads the manifest, page files and current defaults under
the shared writer lock. The review binds the operation, data and manifest
locations, manifest bytes, page fingerprints and current origin state.
After a change, preview again. A successful save increments the revision
once and returns `applied`. The next eligible ordinary Desktop check uses
the new defaults. An already started batch keeps its snapshot.

### Undo the latest import for one origin

You can undo without the original files. Preview first, then use the
**new** review value for the undo command.

~~~sh
python -m proxy_workbench reference-pack undo-preview --data ./data --origin https://owned.example
python -m proxy_workbench reference-pack undo --data ./data --origin https://owned.example \
  --review REVIEW_FROM_UNDO_PREVIEW --confirm
~~~

`removed` undoes a new path and `restored` puts back a previous fingerprint.
The indices refer to the imported manifest. The active fingerprints and
the immediately preceding values of changed paths share one atomic record.
Only one undo is retained per origin. A new pack replaces it. Any subsequent
ordinary edit on the same origin, including an edit to another path, clears
it to protect later work. Edits on other origins leave it intact. Undo
increments the revision and consumes the rollback. No local page files,
saved observations or profiles are changed.

Older schema 1 records remain readable. An origin with pending undo uses
schema 2, which requires a version of Workbench with pack support.
The record digest detects accidental changes. It does not authenticate
the person who wrote the file. Protect the data directory as usual.

Exit 0 returns JSON for a successful preview, unchanged pack or completed
write. Exit 1 returns the conflicting preview. Exit 2 reports a refusal
on standard error. For `review_changed` or `revision_changed`, start a
fresh preview. `undo_unavailable` means there is no pending rollback.
Malformed manifests, duplicate JSON keys and a pack with no valid URL
are refused before a plan can be built.

## Check a saved pair with a personal profile

Use this option for a service **you operate** through your own private
accesses. First save the two fingerprints in Desktop or import a
[reference pack](#preview-and-save). Leave the option off to keep your
single-request check.

1. In **Sources → My proxies**, enter the service URL in **Site to check**.
   Use the default status or HTTP 200 and turn off exit lookup. A keyword
   applies only to the service URL. Clear any single-file reference.
2. Select **Check my saved text and JavaScript files**. Enter the full
   saved `.txt` and `.js` URLs. Repeat the hostname you control. For
   example, use `https://owned.example/health`, `https://owned.example/status.txt`
   and `https://owned.example/assets/current.js` with `owned.example`.
   All three URLs must have the same scheme, host and effective port.
   Use simple paths without credentials, queries or fragments. Choose
   HTTPS for server authentication.
3. Choose **Check selected** or save the check under **Checks and profiles**.
   A saved profile keeps both URLs, sizes and SHA-256 digests in the session
   or unlocked encrypted file. Saving and loading send no service requests.
   To repeat the check, select the private accesses and confirm the schedule
   for that profile. Review the service and both file URLs in the prompt.
4. Read the `.txt` and `.js` results separately in the row. The profile
   counts as a match only when both complete files match. A confirmed
   change in either file triggers the warning, even if the other file was
   unavailable. Otherwise a missing comparison gives **Comparison unavailable**.
   Inspect the service version or CDN before attributing a change to the proxy.

After a successful service GET, each selected access makes at most two
extra GETs. If the service URL is one of the files, its response is reused.
Requests run one at a time per access, through the same pinned proxy address,
with the ordinary pacing, stop control, eight-second time limit and shared
256 KiB decoded body allowance. Use small files so all responses fit. A
redirect, incomplete transfer, exhausted allowance or unavailable file
cannot establish a match. Service pauses such as HTTP 429 stop further
dispatch. The main service result and latency remain separate from any
companion file failure. Traffic includes the companion reads.

A saved profile and its schedule retain the approved pair when you update
or remove defaults. To use new defaults, turn the pair off and back on,
verify both URLs and save again. Changed paths or fingerprints get a new
profile ID and separate history. Replace any old schedule you no longer
want. The pair is unavailable for one-request provider trials and for
manual checks using an approval scoped to a single TLS target.

## Default pair for new personal checks

1. Save a [paired profile](#check-a-saved-pair-with-a-personal-profile)
   for a service you operate. In **My proxies → Checks and profiles**,
   choose **Use pair by default** beside that profile. Review the origin,
   both URLs, SHA-256 values and storage before confirming. This step makes
   no service requests.
2. Enter another simple URL on that same scheme, hostname and effective port
   in **Site to check**. The checked box shows both URLs before you start.
   The pair uses up to two extra GETs per access within the usual shared
   limits. Only the pair carries over. Set the keyword and minimum interval
   separately or load a profile to use its saved rules.
3. Clear **Check my saved text and JavaScript files** to skip both files
   for this check. A single exact-path comparison can still use the main
   GET. Choose **Reset default pair** beside the profile to stop automatic
   selection. Reset before choosing a different pair.

The choice lasts for the session or stays with its encrypted profile while
the file is unlocked. Deleting the profile clears its choice. If unlocking
reveals two choices for one origin, reset one before using the default.
Loading a profile keeps its own rules. Schedules, command-line checks and
requests without a selected pair never gain extra reads from this setting.

If a saved size or digest changes or a reference disappears, the pair
pauses. A stale selection at launch stops before any service request.
Reopen **My proxies**, reset the old choice, verify both files and save
a new paired profile to approve changed fingerprints.

## Check both saved files in one run

Use `proxy-workbench integrity-pair` or the equivalent module command below.

Use this command for **your own site and private addresses**. First save
the two defaults using either method above. If you have the two-entry
`pages.json` from `reference-pack`, run the following command.

~~~sh
python -m proxy_workbench.integrity_pair --data ./data --input ./my-proxies.txt \
  --manifest ./trusted/pages.json --confirm-owner owned.example
~~~

The manifest supplies one `.txt` URL and one `.js` URL in either order. The
command uses the currently saved fingerprints. It does not import files,
read the local page copies or apply the manifest's update preconditions.
The store only keeps hashes of paths. Without the manifest, specify the
two exact paths from `reference-store` or Desktop.

~~~sh
python -m proxy_workbench.integrity_pair --data ./data --input ./my-proxies.txt \
  --origin https://owned.example --text /status.txt --js /assets/current.js \
  --confirm-owner owned.example
~~~

Repeat the hostname you control in `--confirm-owner`. Both saved paths
must share the same scheme, host and effective port. A missing reference
or a different origin stops the run before dispatch. HTTP is supported
but cannot authenticate the service.

Use a local UTF-8 input file with one private proxy URL per line, up to
1,000 lines and 2 MiB. Keep credentials private. Blank lines, duplicate
accesses and invalid rows stop the run. The command uses an in-memory
session and the local denylist. It leaves Desktop history unchanged.

One snapshot supplies both comparisons for the whole run. Each address
gets up to two GETs, one per file, with shared pacing and service pauses.
Redirects are never followed. The command makes no exit lookup and never
runs JavaScript. JSON identifies addresses by **one-based input line**.

~~~json
{"revision":1,"rows":[{"line":1,"text":"matched","js":"matched","state":"matched"},
{"line":2,"text":"matched","js":"changed","state":"changed"}],"matched_lines":[1],"stop_reason":null}
~~~

- `matched_lines` selects only addresses with two successful checks and
  two complete matches in this run. Use the same input file in the same
  order. Add `--matched-only` to print just that JSON array.
- A confirmed difference in either file gives `changed`, even when the
  other could not be measured. Review server and CDN changes before
  attributing the difference to a proxy.
- Otherwise a missing comparison gives `unverified`. A service pause
  sets `stop_reason` and leaves outstanding comparisons unverified.
  An unavailable page does not count as a proxy failure.

Exit 0 means every pair matched. Exit 1 means at least one difference,
2 indicates refusal, and 3 means at least one incomplete comparison
without any confirmed difference.

## Use saved defaults with test, scan and run

The same `reference-store` rules apply to plain GET targets in `test`,
`scan` and `run` when you use the same `--data` folder. For example, after
saving the two references above, run a check of your own supplied addresses.

~~~sh
proxy-workbench test --data ./data --input ./my-proxies.txt \
  --url https://owned.example/assets/current.js --json
~~~

Workbench loads the relevant origin once per profile and binds the matching
fingerprints before computing its identity. Replacing a reference changes
the next profile identity. The bytes are checked during the original GET.
A confirmed mismatch fails the target. An unavailable or incomplete
response cannot establish a changed file. This differs from personal
checks, where the comparison is recorded separately from the service result.

Explicit body rules, custom headers, HEAD, targets excluding HTTP 200,
a query string and an explicit `--check-bundle` retain their own behavior.
The command makes no additional request to an unrelated server. On a
URL with no built-in or saved reference there is no integrity verdict.

## Build and inspect offline rules

`python -m proxy_workbench.integrity` turns local reference files into a standard check rule or multi-file bundle config and explains saved results. It makes no network requests, opens no database and never prints response bodies, file names or proxy addresses — only sizes, offsets, SHA256 digests and counters. JSON inputs are parsed with `json`; nothing is evaluated or executed.

Use it only for an HTTPS service you run yourself. The tool cannot verify ownership; you name the URL explicitly.

When using `report` with a multi-target config, choose the zero-based
`--target-index` for the supplied reference. This selects the same target
in both `--config` and `--results`. An index outside the config is rejected.
Without a selection, each configured hash is compared to the same reference.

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

- `sha256` hashes the bytes delivered by the built-in HTTP client after HTTP content decoding. No character set conversion or newline normalization is applied to those bytes.
- `min_body_bytes` = `max_body_bytes` is the known length. An oversized response reaches the body limit (`response_limit`). A shorter response fails the minimum size rule. In both cases the digest stays `unverified`. The checker records confirmed length differences separately. `--no-exact-length` leaves only the hash. If the length exceeds 1 MiB, run the check with `--max-bytes` at least that large (the tool prints the value).
- `--bom keep|strip` and `--newlines keep|lf|crlf` normalize the reference before hashing. Use them when the copy on disk differs from what the service serves only by a UTF-8 BOM or line endings (for example, a Windows checkout). Newlines in UTF-16/32 files are refused rather than corrupted.
- `--status` (repeatable) replaces the expected status list `[200]`.
- Refused URLs: anything but `https://`, user info, a `#fragment` (never sent to the server), and query parameters named like secrets (`token`, `key`, `api_key`, `sig`, `session`, …) — the config file must not store them.
- `--out` writes a new file and never overwrites; `--json` prints the config together with source/rule facts (length, BOM, newline style).

## Build a multi-file bundle

```sh
python -m proxy_workbench.integrity bundle \
    --pair https://status.example.org/health.txt health.txt \
    --pair https://status.example.org/app.js app.js \
    --out service-bundle.json
./run.sh test --input my-list.txt --config service-bundle.json --json > saved.json
```

`bundle` (also available via `python -m proxy_workbench integrity bundle ...`) combines up to 8 local reference files (for example, a text document and a JS file) with explicitly chosen `https://` URLs into one `--config` for the standard checker.

- Repeatable `--pair URL FILE` binds each explicit HTTPS URL to a local regular file. No reference is downloaded automatically, and file contents are hashed as bytes without execution or evaluation.
- Only local regular files are accepted: symbolic links, directories, FIFOs/special files, empty files, URLs or UNC paths (`\\server\share\...`, `//server/share/...`), and files modified while being read are refused.
- `--max-bytes` caps each file (default 1 MiB, up to 8 MiB); `--max-total-bytes` caps the combined volume (default 8 MiB, up to 64 MiB).
- Every target receives an unambiguous `sha256` and exact known length (`min_body_bytes` = `max_body_bytes`). Duplicate or equivalent HTTPS URLs (such as case differences, trailing dot, explicit `:443`, dot-segments like `/./` or `/a/../b`, equivalent percent-encoding, or empty `?`) are refused.
- Config and `--json` output keep only protected target fields (`name`, `url`, `method`, `statuses`, `sha256`, `min_body_bytes`, `max_body_bytes`) and byte/digest facts; local file names, paths, secrets and raw contents never appear in config or error messages.
- `--out` never overwrites an existing file or symlink and writes nothing if reading or validating any file in the bundle fails (no partial file on disk).
- Inspect per-target results in saved checks with `python -m proxy_workbench.integrity report --reference app.js --results saved.json --target-index 1`.

## Read the length and digest separately

The default GUI target checks for a phrase. Outside the hosted control paths, a page that still contains the phrase can pass after a line was added unless you configure a reference rule.

With an exact-length SHA-256 rule, inspect the row and its target in the JSON output of `test`. An added line can produce both fields below.

```json
{"reference_length_checks": {"longer": 1}, "reference_checks": {"unverified": 1}}
```

The checker counts `longer` or `shorter` only for an unencoded HTTP 200 GET whose received byte count agrees with a single Content-Length. For an oversized response, the last chunk already delivered by the client must contain the rest of the response. The checker makes no extra read, retains no excess bytes and keeps the existing byte cap. A same-length replacement instead gives `reference_checks.mismatch` when the digest differs.

The length counters are absent when no difference could be confirmed. A header alone, a reduced run budget, a partial transfer, content or transfer encoding, a range response or a transport failure cannot establish a length difference. The counters describe the response. The cause might be a service update, a different representation or a change along the path. The offline `report` command below explains these counters next to the digest checks (see [Confirmed length differences](#confirmed-length-differences)).

## Filter saved checks

For a plain GET of the [exact saved URL](#use-saved-defaults-with-test-scan-and-run)
or a hosted test file, Workbench compares the bytes automatically during
the request. In **Results**, read the badge in the **Cleanliness** column.
If you hid this column, turn it on under **Columns**.

- **Only honest proxies** opens **Fresh** and requires a confirmed digest
  match with no unresolved or conflicting comparisons. Switching to another
  tab keeps the comparison filter as **Matches reference**. A match only
  covers the measured file and does not establish that all traffic is safe.
- **Differs from reference** shows **Content modified** for a confirmed
  SHA-256 mismatch or a verified change in the exact response length.
  A site update or a CDN can also change the bytes.
- **Reference check incomplete** shows inconclusive comparisons, including
  an unavailable response or a matching length without a digest. A check
  without any reference has no badge and matches none of these filters.

**All** still respects the published selection. A failed comparison may
keep an address out of that selection. For a recent job on the public
collection, choose **Differs from reference** or **Reference check incomplete**
and follow **Local check failures**. Select the job by time and check the
row number within that job. The dialog shows the comparison beside the
failure reason. Open an attempt for details. The dialog does not reveal
addresses or add rejected rows to the publication.

The local results API accepts `quick=reference_matched`,
`quick=reference_changed` and `quick=reference_unverified`. A returned row can have `reference_state`
set to `matched`, `changed` or `unverified`. The table derives this
field from saved evidence. Supplying a display label alone has no effect.
These filters also work with saved views and bulk actions. The fresh
download and export still enforce admission and freshness. A failed
verification never gains permission to enter the publication.

For example, filter an existing local export with
`python -m proxy_workbench export --export-quick reference_matched`.
This rebuilds the selection from saved results. No reference is downloaded
when you change a filter. Set up a rule first to check your own service.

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
| `--sample` | A response body you saved earlier. Explained as `identical`, `bom_only`, `newlines_only`, `bom_and_newlines`, `truncated`, `extended`, `prefixed`, `same_length_changed`, `changed` or `empty_sample`, with the first differing offset and byte counts. Without a content coding, a sample above `--max-bytes` is read partially and reported as such. |
| `--sample-encoding` | Explicitly decode a single saved `gzip` or `deflate` stream before comparison. Requires `--sample`. |
| `--results` | Saved check output (`test --json`, a list of rows, or JSONL). Counters come from `reference_checks`, or from `samples[].reference` in raw rows: `matched`, `mismatch`, `unverified`. `--target-index` selects one target of a multi-target config. |
| `--config` | Whether each selected target's `sha256` equals the reference as is, only after BOM/newline normalization, or not at all; and whether its exact length agrees. The config is validated by the application's own loader first. |

### Compressed response samples

Use this option only if you saved the compressed HTTP body itself. For example, when the response had `Content-Encoding: gzip` and your capture kept that encoding, run the following command.

```sh
python -m proxy_workbench.integrity report --reference health.txt \
    --sample response.bin --sample-encoding gzip --json
```

For HTTP `deflate`, use `--sample-encoding deflate` with a zlib-wrapped stream. If the client already decoded the body, omit the flag. The default compares the bytes exactly as saved, regardless of the file extension. The reference always stays uncompressed.

- The report accepts one complete stream and checks its checksum. It refuses raw DEFLATE without a zlib wrapper, stacked encodings, concatenated streams, trailing bytes, damaged checksums and truncated streams. A refused input exits with code 2 and produces no comparison.
- In this mode, the reference and sample must be local regular files that remain unchanged during reading. A symbolic link at either file path is refused. The compressed input limit is 8 MiB plus 64 KiB for overhead. The reference and decoded body each have the ordinary `--max-bytes` limit. A decoded body over the limit never produces a partial verdict.
- In JSON, `sample.encoding` identifies the coding and `sample.encoded_bytes` gives the saved size. `sample.sample_bytes`, offsets, newline and BOM checks, and `--expected-bytes` refer to the decoded body. The `sample_decoded` finding reports both sizes. No decoded file is written.

A saved checker result can remain `unverified` even when the complete local sample matches. If decoded bytes fill the checker's body allowance exactly, a compressed response's `Content-Length` cannot establish that the decoded body ended there. The offline report preserves the original counters.

### Reading saved results

- `unverified` means the digest comparison was inconclusive. Confirmed length evidence for those attempts is reported separately (below).
- No `reference_checks` at all, or only `unverified` without a confirmed length difference, gives *insufficient facts*.
- Matches only: consistent.
- Mismatches only through several addresses: independent paths agree, so the reference is probably stale or the service changed. Through one address: a service change and a path change cannot be told apart. With a changed local sample: the service changed. With an identical local sample: the sample may predate a change, or the response depends on the client or path.
- Matches and mismatches: the service served the reference to some checks; the mismatching addresses are worth a recheck. This is not proof of tampering — responses can vary by time, region or CDN node.

Saved results do not carry the rule hash, by design. The report reminds you to make sure the checks used the same reference.

### Confirmed length differences

`--results` also reads the checker's length evidence: `reference_length_checks` (`longer`, `shorter`) next to `reference_checks` in `test --json` rows and targets, or `samples[].reference_length` in raw rows. One source is used per row, the same one as for the digest counters, so an attempt is never counted twice. These attempts stay in `reference_checks.unverified` and are never added to `mismatch`.

```json
{"results": {"reference_checks": {"matched": 1, "mismatch": 0, "unverified": 2},
  "reference_length_checks": {"longer": 1, "shorter": 1},
  "rows_by_length": {"longer_only": 1, "shorter_only": 1, "both": 0},
  "unverified_without_length": 0, "length_inconsistent_rows": 0}}
```

- `results_length_differs` (*difference*, exit code 1) gives the `longer`/`shorter` counts and the number of addresses. A confirmed length differs from the reference even though SHA-256 could not be checked.
- `shorter` is a complete smaller response, not proven truncation: the checker keeps no body. Save the response and compare it with `--sample` to see whether it is a prefix (`truncated`).
- `results_unverified` splits the unverified attempts into those with a confirmed length (`length_changed`) and the rest (`unproven`). A cut-off or partial transfer proves nothing, including truncation.
- The report never infers tampering from a length difference. It adds context: another check received the reference (recheck these addresses); several addresses agree, or the local sample also differs (the service changed or the reference is stale); one address (no way to tell the service from the path).
- With length differences, `results_matched` and `results_unverified_only` are replaced by `results_length_differs`, because "no differences" or "no conclusion" would be false. Results without length counters give the same findings and exit codes as before.
- Counters that contradict the digest states are ignored and reported as `results_length_inconsistent`. Examples are more length changes than unverified attempts, an unknown key, a negative value, or a length on a matched or mismatched attempt.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Rule or bundle written, or no difference found |
| 1 | A difference was found |
| 2 | Refused input (unreadable, too large, invalid URL or config) |
| 3 | Insufficient facts for a conclusion |

Messages follow the terminal language (`PROXY_WORKBENCH_LANG=ru|en`); the `code` fields in `--json` are stable.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
