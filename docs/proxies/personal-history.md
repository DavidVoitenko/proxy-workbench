# Reading private proxy history

Each login has its own check history, even when two logins use the same host and port. Changing the password starts a new revision with a clean history. Deleting the access removes its history from the private index. History and provider comparisons use saved observations and send no new requests.

## Stability

The first-seen date is when the current access was created or rotated, or its earliest recorded observation if that came first. Last success is the most recent check that satisfied the requested response rules.

The 24-hour and 7-day windows roll with the current time. Future observations are excluded. The average latency covers successful checks in the last seven days with a recorded duration, in milliseconds.

| Observation | Stability score | Site success rate |
| --- | --- | --- |
| The response met the profile requirements | Success | Success |
| Confirmed connection or authentication failure at the proxy | Failure | Failure |
| Site refusal, verification page, service error or response mismatch | Excluded | Failure |
| Rate limit, unavailable target, DNS or device network failure, ambiguous timeout, local denial or locked vault | Excluded | Excluded |

A TCP connection timeout can mean the device lost its route to the proxy.
New checks record it as `timeout` and keep the TCP stage in the attempt
report. Even three such checks of one address leave its score and failure
streak unchanged. An explicit TCP refusal still counts as a failure.
Older entries recorded as `proxy_timeout` keep their original classification.

An HTTP 407 on CONNECT or a rejected SOCKS5 password counts against the
access. When the check observes the HTTPS request inside an established
tunnel or a successful SOCKS5 handshake, a subsequent HTTP 407 counts only
against the site. For plain HTTP through an HTTP proxy, a 407 still counts
as a proxy authentication challenge.

Each rate divides successes by checks with a definite outcome for that measure. Unknown observations are counted separately. Without a definite result the rate and score are unavailable.

The **score** is the rounded success percentage of up to ten most recent definite access checks within seven days. Nine successes in ten checks give 90 points. An access qualifies as **stable** at 80 points or more, with at least five such checks, a success in the last 24 hours and no outstanding failure streak.

If part of the last seven days was discarded, **Stable only** requires all ten definite results to remain available. Five retained passes could otherwise hide five earlier failures. You can still see the score for the retained sample. The filter and export use the same rule and send no new checks.

Three confirmed proxy failures in succession set the **quarantine** flag. An excluded observation leaves the streak unchanged. A successful check clears it. Quarantine applies only to the affected access revision.

You can retry a selected access manually. If you have already included it in a [confirmed schedule](personal-schedule.md#quarantine), a recovery check after connection failures waits at least four plan intervals. A login rejection pauses the plan. Without a plan, no automatic check runs.

## When a manual check stops on this device

**Network down** (`progress.error` = `network_down`) also covers a device
that cannot allocate a socket, local address, file descriptor or resolver
memory. This can happen even while other apps still have a connection.
Workbench stops starting requests on the first such error. It keeps earlier
results for the affected rows, including any timeouts still pending review.
They receive no new failure or quarantine. Independent checks already in
flight can still finish and leave the queue.

The progress response keeps `error=network_down` for older clients. When
a resource shortage is known, `local_resource` distinguishes `handles`,
`memory` and `address`. My proxies displays a corresponding recovery step.
This includes [Winsock errors](https://learn.microsoft.com/en-us/windows/win32/winsock/windows-sockets-error-codes-2)
10024, 10055 and 10049. An interface-down error carries no resource hint.

Check connectivity and free up local resources. In **My proxies**, resume
the unfinished checks with the original profile. Only pending rows are
eligible. Workbench sends no automatic retry for this manual run. If a
service has also requested a delay, wait until it expires. An ordinary
unknown hostname still records a DNS error for that row.

## Private gateway

The private gateway requires one authenticated access with a passed check and no quarantine. After a successful recovery you can confirm a new connection, even if the score is still too low for **Stable only**. Stop the gateway before checking that access again.

A running private gateway tracks TCP connection faults separately from
saved checks. Three confirmed proxy faults pause new requests for 30 seconds.
The next request after the pause can use the same access. There is no
alternate access or automatic retry.

In [Gateway traffic](../gateway/gateway-stats.md#recent-quality), the private listener
reports each request once, even when several handshakes finish together.

| What the private listener observed | Quality counter | Effect on the pause |
| --- | --- | --- |
| TCP connection refused at the proxy, HTTP 407 from the proxy on CONNECT or plain HTTP, or explicit SOCKS5 authentication rejection | `connection` | Adds one fault |
| SOCKS5 reports that the destination refused the connection, or a forwarded HTTP request returns a site error, including a 407 after SOCKS5 authentication | `destination` | Keeps the prior streak |
| A CONNECT refusal other than 407, DNS or route loss, an ambiguous timeout, or a tunnel that sent data and received nothing | `unknown` | Keeps the prior streak |
| Client leaves the queue, local admission fails or the listener cancels setup | `stopped` | Keeps the prior streak |
| Successful HTTP response or data received through a tunnel | `ok` | Clears the streak |

A successful handshake alone does not clear a streak. An empty tunnel
adds no fault. For example, two rejected logins followed by a CONNECT 503
leave two faults. A third rejected login then starts the pause.

The `failed_attempts` counter covers confirmed proxy faults during setup.
A plain HTTP 407 arrives after setup, so it increases `connection` only.
A failed transfer still counts toward the byte limit. A request that leaves
the queue before connecting transfers no bytes. These outcomes never edit
the saved score, failure streak or quarantine of the access.

## Check frequency and failure periods

Use the seven-day history to judge how much evidence supports a score. A
score of 100 based on two checks a week apart tells you little about the
time between them. The history cannot establish continuous uptime or the
exact duration of an outage.

The local `POST /api/personal/list` response includes
`items[].history.stability_7d` for each current access with a history
summary. It covers retained observations from the last seven days, including
the exact start of the window. All timestamps are Unix seconds. A missing
timestamp or interval is `null`.

| Field | Meaning |
| --- | --- |
| `observations` | All saved attempts in the window, including inconclusive ones |
| `access_failures` | Confirmed proxy connection or authentication failures |
| `site_failures` | Site refusals, service errors, challenges and response mismatches |
| `inconclusive` | Other attempts without a definite access outcome |
| `last_check_at` | Latest attempt, including site failures or inconclusive results |
| `last_definite_at` | Latest success or confirmed access failure |
| `median_interval_s`, `max_gap_s` | Median and longest interval between distinct check times, in seconds |
| `gaps_over_1h` | Count of intervals strictly longer than one hour |
| `failure_period_count`, `failure_periods` | Number of observed failure series and the five most recent, newest first |

The existing `passed_7d` plus the three failure and inconclusive counts
equals `observations`. Checks against different profiles at the same instant
count separately but contribute only one point to the interval calculation.
Intervals require two distinct timestamps. They exclude the time before
the first sample and the time since the last one.

A series joins consecutive confirmed access failures at most one hour apart.
A longer gap, success, site failure or inconclusive result separates series.
If different outcomes share a timestamp, failures at that instant form a
separate series. This grouping leaves the quarantine streak unchanged.

Each series gives the first and last observed failures (`first_at`, `last_at`),
the number of failed checks (`failures`) and the first strictly later success
in the window (`next_success_at`). For example, failures at 09:00 and 09:15
followed by a success at 11:00 show two failed attempts fifteen minutes apart.
The time of recovery is unknown. A single failure has equal first and last
timestamps. A missing later success does not prove the outage is ongoing.
Check the existing `history.truncated` flag before interpreting a partial
sample.

## Site results and providers

A site entry shows the origin, the latest observed outcome and the most recent success for that profile within seven days. A change to the path, query, method, accepted HTTP statuses, required text or expected SHA-256 creates a different profile ID. The history stores an origin and a 24-character hash identifier. Paths, queries, response text, credentials and exit IPs are omitted. Treat the origin and identifier as private metadata.

Provider comparisons group current access revisions by the current provider label and profile across open storage modes. Changing a label regroups its saved checks. Two logins still count as two accesses. Success rates use pooled counts. Latency uses the individual successful samples, so a provider with many checks contributes proportionally. An entry with only unknown outcomes has zero definite checks and no rate.

Traffic is the recorded number of response-body bytes from checks, excluding protocol overhead and ordinary gateway traffic. A zero can also mean that the check supplied no byte count. Country codes reflect available local observations. These records cannot establish a unique exit-IP count, a provider price or a network reputation.

## IPv6 for a selected target

In **My proxies**, select a check profile. Choose one or both filters.

* **IPv6 exit for this profile** requires a successful HTTPS check with exit
  lookup enabled. The service must have returned a single public IPv6 address.
* **Confirmed IPv6 target** requires a successful HTTPS check to a public
  IPv6 address in the URL or one explicitly bound to a domain as described below.

Under **Required IPv6 checks**, choose the latest attempt or the last two
attempts in 24 hours or seven days. The default is the latest attempt in
seven days. With both filters on, every required attempt must confirm both
conditions. A failed or inconclusive attempt breaks the sequence. A newer
check of a different path, rule or service leaves this profile unchanged.
Changing the profile clears these filters.

Expand the score to see how many retained checks confirmed each condition
in 24 hours and seven days. For example, two IPv6 exits with an IPv4 exit
between them contribute two confirmations but fail the last-two filter.
The counts appear for profiles with at least one IPv6 confirmation.
These results describe past checks and cannot establish continuous service.

The certificate must be valid for the URL's host. An unpinned hostname,
an HTTP check or a successful proxy handshake alone leaves the destination
family unknown. IPv4-mapped IPv6 addresses count as IPv4. Reading history and
filtering use existing results without DNS lookups or additional requests.

**Last exit** shows the family returned by the latest check across profiles
when it supplied a valid HTTPS echo. If several profiles share the latest
timestamp, the last exit is unknown. You can combine this filter with the
target filter. For example, an IPv6 echo from another service can establish
the last exit family while the selected target remains unverified.
To test both now on distinct URLs, use [the site and echo command](#check-a-site-and-a-separate-ipv6-echo).
To compare checks already saved under two profiles, use [site and exit history](#compare-saved-site-and-exit-checks).

The local list returns `history.sites[].target_family` as `4`, `6` or `null`.
The corresponding `exit_family` belongs to that attempt. The optional
`ipv6` object contains `exit_24h`, `exit_7d`, `target_24h` and `target_7d`
counts. The fields `previous_exit_at` and `previous_target_at` give the
preceding attempt's Unix timestamp if it confirmed that condition, otherwise
`null`. Ambiguous attempts and observations at a split retention boundary
cannot confirm either condition.

For `POST /api/personal/export`, send the exact `profile_id` and
`profile_exit_family: 6`, `target_family: 6` or both. The optional
`ipv6_window` accepts `last_7d` (default), `last_24h`, `two_7d` or `two_24h`.
Export checks the current history again. The separate `exit_family` filter
uses the latest check across profiles.

New history events replace literal target addresses with a family marker
and retain the IPv4 prefix used in provider reports. The profile identifier
still distinguishes different targets. Older events are masked on read.
Saving a named profile separately keeps the URL required to repeat the check.

### Select rows by exit history for another check

In **My proxies**, choose the exact profile under the site filter. Leave
**IPv6 exit for this profile** off to include rows whose latest exit was
IPv4. When a visible row has a confirmed IPv6 exit, expand **Select by
exit history**. Choose **7 days** or **24 hours** and review the counts.

* **Select IPv4 and IPv6 exits** requires at least one successful HTTPS
  echo of each family in the period. For example, IPv4 followed by two
  IPv6 echoes qualifies even though the last two checks agree. A gap
  between echoes does not erase the two measurements.
* **Select only IPv6 exits** requires two or more attempts in the period.
  Every attempt in this profile must confirm an IPv6 exit. A failure, an
  ambiguous result, a missing echo or discarded history in the period
  rules out this selection. Two successes cannot establish future routing.

Each button replaces the checked rows among visible entries available for
checking. Other filters still apply. The period applies only to these
selection buttons. Changing it updates the counts. Press a button to
change the selection. If the matching rows changed while the tab was open,
Workbench clears the selection and updates the counts. Review them and
choose again. Selecting rows starts no requests and adds no export condition.

Review the marked rows. Load the same saved profile or enter the same
authorized HTTPS URL and rules, enable exit lookup, then choose **Check
selected**. The site filter alone does not set the request URL. Use
**Confirmed IPv6 target** separately to require a verified destination.

For a profile with an IPv6 exit in the retained week, the local list
includes `history.sites[].exit_history`. It gives the latest IPv4 and
IPv6 echo times (`last_ipv4_at`, `last_ipv6_at`), the second most recent
IPv6 echo time (`penultimate_ipv6_at`) and the latest attempt without a
confirmed exit family (`last_unknown_at`). Times are Unix seconds or
`null` when absent. The selection uses these timestamps and the access’s
`trimmed_at` to check the window again when you press the button.

### Use a fixed IPv6 address for your HTTPS domain

1. In **My proxies**, enter the HTTPS URL of a service you control. Use a
   fully qualified domain name in ASCII (Punycode for international names).
2. Select **Use a fixed IPv6 address for my HTTPS service**. Enter the
   service's public unicast IPv6 address without brackets, port or zone ID.
   Use one URL. Paired file checks require separate requests and cannot use
   this mode.
3. Choose the private accesses to check. Review the exact URL and address
   when you start the check or save the profile. Editing the URL clears the
   address. Loading a profile restores its address and asks for confirmation
   again at the next manual check. Review both values when creating a schedule.

The proxy receives a numeric CONNECT destination or a SOCKS5 IPv6 address.
The URL supplies the port, TLS server name (SNI), name for certificate
verification and HTTP Host. Workbench never resolves the target name,
tries another address, follows redirects or retries directly. A proxy
specified by name still needs its usual DNS lookup.
The result describes the requested tunnel and the verified HTTPS response.
It cannot reveal how a proxy routes traffic internally or prove an IPv6 exit.

The fixed address participates in the profile ID. Another address or an
ordinary domain check gets separate history. Events retain the service origin
and a family marker. A named profile keeps the address for reuse in the
session or unlocked encrypted file. The latest failing attempt removes the
profile from **Confirmed IPv6 target** until it passes again.

For `/api/personal/check`, `/api/personal/check-resume` and
`/api/personal/profile-save`, add `ipv6_pin` with `address` and
`confirm_owned`. The latter must contain exactly `target` and
`address`, repeating the full target URL and the IPv6 address being approved.
Do not submit an earlier confirmation after changing either value.

### Compare saved site and exit checks

In **My proxies**, use **IPv6 site and exit history** to see which of your
proxies reached a particular service over IPv6 and which showed an IPv6
exit. The comparison reads ordinary saved checks. Opening the report,
changing filters and selecting matches send no requests to your services.

1. Save a named HTTPS profile for the site and one for the echo. Use a
   public IPv6 address in each URL or [pin it to the domain](#use-a-fixed-ipv6-address-for-your-https-domain).
   When checking your echo, enable exit lookup. Unlock the encrypted file
   first if you saved profiles or proxies there.
2. Select rows in **My proxies** and choose **IPv6 site and exit history**.
   Clear the ordinary site filter first if you also want rows with failed
   or missing checks. Choose the saved profiles by name. When the site
   itself reports the caller's IP, leave **Same attempt as the site**
   selected. The same profile saved in both places appears once.
3. Choose **24 hours** or **7 days** and **Compare saved checks**.
   The list row numbers refer to the current table. Each side shows its
   own latest attempt and age at report time. A successful site check and
   an IPv4 exit can appear together. A response without a usable echo
   leaves the exit unknown. A check outside the period shows its time
   but supplies no current evidence.
4. Choose **Filter results**. The counts overlap. For example, two IPv6
   successes 70 minutes apart count for each side and **More than an hour
   apart**. **Both IPv6 checks passed** requires at most one hour between
   the observations. Separate checks may use different exits.
5. To narrow the checked rows in the main table, choose **Keep only matching
   rows selected**. To save the filtered report, choose **Refresh and download
   JSON**. The download includes the current `list_row` numbers and the
   counts before filtering. Keep it private because it contains check times.
   Both actions read the history again. If the matching observations changed,
   the original selection remains in place and no file is saved. Choose
   **Refresh table**, select your rows again and compare. Changing a
   profile, the period or the checked rows clears the old results.
   No export filter or check is added.

The local `POST /api/personal/list` response marks eligible profiles with
`ipv6_history: true`. Send `ids`, corresponding `expected_accesses` pairs
of storage and revision, full `site_profile` and `echo_profile` IDs,
`window` and `require` to `POST /api/personal/ipv6-history`. Repeat the
site ID to use one attempt. The filters and evidence below also apply to
Desktop. Its response uses one-based `position` in the submitted selection
in place of `file_row`. Skipping unavailable or pending entries leaves
the other positions unchanged. The response omits URLs, credentials,
access IDs, profile names and profile IDs.

#### Compare the encrypted file from the command line

Use `ipv6-pair history` to find which private accesses reached your service
over IPv6 and which showed an IPv6 exit. The command reads ordinary saved
profile checks from the encrypted file. It makes no requests or DNS lookups
and prints no proxy URLs, credentials or export tokens.

1. In **My proxies**, note the eight-character code beside each saved
   profile name. Both profiles must use HTTPS and a fixed public IPv6
   address, either in the URL or pinned to the domain. For an exit
   observation, the check must have read a valid IP from your echo.
2. Close Workbench. Substitute the codes below and enter your vault password
   at the prompt. For automation, `--passphrase-stdin` reads one line from
   a private pipe. If a short code is ambiguous, use the full 24-character
   profile ID from the local list.

```sh
proxy-workbench ipv6-pair history --data ./workbench-data \
  --site-profile 1234abcd --echo-profile abcd1234 --window 24h --require both
```

Omit `--echo-profile` when the service itself returns the caller's IP.
In that case both measurements must come from the same attempt. With
separate profiles, each side uses its own latest attempt on the same
access revision. Even two successes close together cannot establish that
the site saw the same exit as the echo or that the network stayed the same.
For measurements together on a verified network, use [a paired run](#check-a-site-and-a-separate-ipv6-echo).

| `--require` | Rows shown |
| --- | --- |
| `all` (default) | Every current file row except unavailable accesses and pending deletions |
| `site` | The site passed over IPv6, regardless of the exit |
| `exit` or `ipv4` | The echo measured IPv6 or IPv4, respectively, regardless of the site |
| `both` | Both IPv6 conditions hold and the observations are at most one hour apart |
| `apart` | Both attempts are in the window, more than one hour apart |
| `missing` | At least one profile has no retained attempt in the last seven days |
| `exit-unknown` | No current echo family, including a successful response without a usable IP |
| `site-unknown` | No current definite site check outcome, including a timeout or conflicting observations |

Choose `24h` (default) or `7d`. An attempt exactly at the start counts.
An older retained attempt is `stale` and keeps its timestamp alone as
evidence of when the check ran. A missing attempt has a null time.
Neither establishes a family. A newer failure or inconclusive result
always supersedes an earlier pass. Check `truncated` for discarded history.

Read `rows` by one-based `file_row`. Each row shows `site` and `echo`
results, their `checked_at` times in Unix seconds, freshness and matching
filters. A successful echo can still have `exit_family: null`.
`gap_s` is available only for two fresh observations. The `counts`
cover all rows before filtering and can overlap. Code 0 means at least
one row matched, 3 means no rows matched, and 2 signals an error.
This report includes historical observations even for expired accesses.
It does not establish eligibility for export.

### Export IPv6 matches for your program

Use `ipv6-pair export` to build a local list of proxy URLs from previous
**My proxies** checks. By default the command reads a saved profile in
the encrypted file. For two runs against fixed IPv4 and IPv6 destinations,
[add `--ipv4`](#export-two-dual-family-runs-from-the-cli-or-python). For a
separate site and echo, [export from a saved CLI checkpoint](#export-completed-site-and-echo-matches).
Each mode reads its own history without requests, DNS lookups or changes
to your network settings.

1. In **My proxies**, use the encrypted file for both the accesses and a
   saved HTTPS domain profile with a fixed IPv6 address. Check the profile
   with exit lookup enabled against your own IP echo. Each required attempt
   must have confirmed both an IPv6 destination and a public IPv6 exit.
2. Close Workbench. Replace the example URL and documentation address with
   your exact saved URL and pin. Run the preview and enter the vault password
   at the prompt. For automation, `--passphrase-stdin` reads one line from
   a private pipe.
3. Pick one to twenty `token` values from the same `profile_id`. Each
   `file_row` counts from one within the encrypted file. The report shows
   the required check times in Unix seconds and whether the row needs
   credentials (`auth`). A different response rule produces a separate
   profile even with the same URL and address.
4. Repeat the command with those tokens in the order your program needs.
   Supply `--confirm-credentials` if any chosen proxy requires a login.
   Choose a new `.txt` file in a directory you control outside the data
   folder. Protect this file as a secret. It contains one plaintext proxy
   URL per line, including any confirmed credentials.

```sh
proxy-workbench ipv6-pair export --data ./workbench-data \
  --target https://status.example.org/ip --ipv6 2001:db8::10 --window two_24h

proxy-workbench ipv6-pair export --data ./workbench-data \
  --target https://status.example.org/ip --ipv6 2001:db8::10 --window two_24h \
  --select TOKEN1 TOKEN2 --output ./client.txt --confirm-credentials
```

Choose `last_24h` (default), `two_24h`, `last_7d` or `two_7d`. A repeat
requires two consecutive qualifying attempts. Expired accesses, pending
deletions, outstanding proxy failures, exhausted budgets and proxies on the
local denylist are excluded. The command checks the selection again before
publishing the file. A changed vault, window or invalidated row cancels
the entire export. Preview again after `selection_changed`. Existing files
are preserved.

Exit code 0 means the preview found matches or the export succeeded. Code
3 means the preview was empty. Code 2 indicates an error. For
`profile_not_found`, check the saved URL, path, port and pin. The exported
URLs configure proxy access only. Your program controls its own destination
and address selection. The checks cannot guarantee which family it will use.

## Compare IPv4 and IPv6

In **My proxies**, mark the rows to compare. Choose **Compare IPv4 and IPv6**
and pick two saved profiles by the short codes shown beside their names.
Choose **Latest check in 24 hours** or **Latest check in 7 days**, then
**Compare saved checks**. The report uses only local history. You can save
profiles for checks you already ran with the same URLs and rules.

Choose two public HTTPS addresses for the same service, first IPv4 and
then IPv6. Their effective ports, paths and response rules must match.
You decide whether the addresses serve equivalent content. The IPv6
profile can also use a domain with the fixed address described above.
A hostname alone cannot establish the target family. An IPv4-mapped IPv6
address counts as IPv4.

Each column shows the latest retained attempt for that profile and access
revision. A pass confirms the target family. The exit family comes only
from that attempt’s HTTPS echo and may differ or be unknown. A proxy
connection or login failure and a site refusal or response mismatch both
fail the check. Neither proves a general lack of IPv6 or IPv4 support.

* A paired verdict requires definite results at most one hour apart.
  Attempts farther apart remain visible with their times.
* **Only IPv4 checked** or **Only IPv6 checked** means only one profile
  has an attempt in the retained window. Read its column to see the result.
* An inconclusive, conflicting or partially discarded latest attempt
  cannot establish a pass or failure. An earlier success cannot replace it.
  Incomplete history can hide older attempts.

**Refresh and download JSON** reads the selected rows again. Reopen the
list and select again if an access was replaced or its store closed.
The file contains row numbers, outcomes, times and measured exit families.
It omits proxy and target addresses, profile names, identifiers and
credentials. The row numbers refer to the displayed list at download time.

The local `POST /api/personal/family-report` accepts `ids`, matching
`expected_accesses` pairs of storage and revision in the same order,
`ipv4_profile` and `ipv6_profile` (full saved profile IDs) and `window`
(`24h` or `7d`). It returns `counts` by verdict and `rows` in selection
order. Each `position` starts at one. The desktop adds `list_row` to
the download. Times are Unix seconds.

### Check both families in Desktop

1. Open **My proxies**, mark 1–20 trusted accesses, then choose **Check both
   families**. Exclude the active gateway, expired entries and entries pending
   deletion.
2. Enter one HTTPS URL on a domain you operate and its two public addresses.
   Use an ASCII domain, a path without a query or fragment and literal IPs
   without brackets or ports. If the service [returns the connecting
   client's address](#compare-exit-and-target-families-in-one-run), you can
   select **My HTTPS service returns the caller’s IP** to compare exit
   and destination families. Choose **Preview both checks**. This step
   validates locally and sends no probes.
3. Review the list rows, URL, fixed IPv4 and IPv6 destinations and maximum
   request count. Confirm that you control the domain and both addresses,
   trust the selected proxies and have permission for both requests. Choose
   **Start both checks**. Editing a value clears the confirmation. A preview
   expires in two minutes and can start one run.
4. Read the IPv4 and IPv6 columns. To revisit an earlier run, mark the rows,
   open **Check both families** and choose **Paired check history**. Select
   a time and short code. The same URL and address pair produces the same
   code. You can preview the values again to check that code locally.

Desktop uses one provider slot at a time. Each access uses the same proxy
address and credentials for the two successive GETs. The proxy receives the
numeric tunnel destination. Host, SNI and certificate verification use the
original domain. Both checks require an uncompressed HTTP 200 response.
There is no target DNS lookup, redirect, retry or direct fallback. By
default only reachability is checked. In echo mode, filter by the observed
destination and exit families in **Compare IPv4 and IPv6**. The four counts
use the same two responses. A mixed pair can occur when the proxy translates
between families. Unverified results stay visible in the unfiltered table.
No content comparison is performed.

The limits are four request starts per second, eight seconds per request,
64 KiB of content and 128 KiB of HTTP response per side, and 120 seconds
for the run. **Stop check** keeps completed measurements. A cancelled
request in flight is inconclusive. An unstarted side stays empty even
when an earlier run passed. A rate limit, service pause, access denial
by the site, verification page or local network outage stops new probes.
Honor any requested delay before checking that service again.

Each access revision has a separate paired history in its own store. The
panel shows up to eight runs per access in the past seven days. It groups
measurements by run and uses the same verdicts as the saved profile report.
It stores the short code, run identifier, times, status, duration and byte
count without target addresses, URL, credentials or response content.
These diagnostics leave the normal access score, gateway eligibility,
profiles and unfinished check queues unchanged. Session history ends when
the application closes. Unlock the encrypted file to see its results.

The local `POST /api/personal/family-check` accepts `action: "preview"`,
`ids`, `expected_accesses` as above, `target`, `ipv4` and `ipv6`. To start,
repeat the same fields with `action: "start"`, the preview's `ticket`,
`confirm_owned` containing the exact URL, IPv4 and IPv6 strings in that
order, and `trust_proxies: true`. Use the usual `check-progress` and
`stop` actions. `POST /api/personal/family-history` takes only `ids` and
`expected_accesses` and reads the selected revisions without network I/O.

#### Download proxies that reached the same site twice over both families

1. In **My proxies**, mark the rows to review. Open **Check both families**
   and choose **Paired check history**. Choose the latest run for those
   rows by time and target code.
2. Under **Compare IPv4 and IPv6**, choose **Last two runs · Site passed
   over IPv4 and IPv6**. Review the previous start time beside each match.
3. Mark the rows to include or choose **Select all eligible rows**. Choose
   **Download selected IPv4 and IPv6 matches (.txt)**. Confirm if the file
   will include logins and passwords. Protect the file as a secret. It
   contains one plaintext proxy URL per line.

Desktop checks the two latest **Check both families** starts for each
access revision. Both must have started within the past hour using the
same HTTPS URL, IPv4 address, IPv6 address and echo setting. All four
requests must have passed. A failed, interrupted or skipped row in a newer
run blocks the match, even when the queue stopped before reaching that row.
Checks of separate saved profiles and separate site and echo runs cannot
supply either result. The filter makes no requests and leaves the stability
score unchanged. Two successful runs cannot establish continuous uptime.

In the default mode, a match confirms the two destinations. It says
nothing about the exit address. Persistent stores retain these results
across restarts until the older run reaches the one-hour limit. With echo
enabled, each reply must also confirm the matching exit family on the
verified network in the current Desktop session.

Desktop stores a SHA-256 fingerprint of the target and pins, the echo
setting and up to three recent start markers per access to detect skipped
rows and timestamp ties. Older records with only a short code remain
visible for review. They cannot confirm the full target identity.

In the local `family-history` response, `repeated_positions.dual` lists
matches. Eligible rows contain `export_tokens.two_dual`. For
`family-export`, repeat the reviewed `ids`, `expected_accesses` and
`run`, set `require` to `two_dual`, and pass the tokens in `select`.
Set `confirm_credentials` to `true` for authenticated rows. Desktop
checks the runs, time limit, access status, traffic limits and local
denylist again before releasing the file.

#### Export two dual-family runs from the CLI or Python

Use `ipv6-pair export --ipv4` after two **Check both families** runs in
Desktop with echo disabled and the accesses in the encrypted file.
Close Desktop first. Replace the documentation addresses and URL below
with your two pins and the exact HTTPS URL you checked. Enter the file
password at the prompt or use `--passphrase-stdin` with a private pipe.

```sh
proxy-workbench ipv6-pair export --data ./workbench-data \
  --target https://status.example.org/health --ipv4 192.0.2.10 --ipv6 2001:db8::10

proxy-workbench ipv6-pair export --data ./workbench-data \
  --target https://status.example.org/health --ipv4 192.0.2.10 --ipv6 2001:db8::10 \
  --select TOKEN1 TOKEN2 --output ./client.txt --confirm-credentials
```

The preview shows `require` set to `two_dual`. Review the one-based
`file_row`, the latest `run` and both start times (`started` and
`previous_started`, in Unix seconds). Choose 1–20 tokens from the same
latest run in the desired output order. Include `--confirm-credentials`
only if you intend to write logins and passwords for rows marked `auth`.
Protect the new plaintext `.txt` file outside the data folder.

The full target fingerprint and the last two starts for each access
revision must meet the Desktop rules above. A newer skipped row breaks
the sequence. Both starts must still be within one hour when the file
is published. A changed vault, denial or expired result cancels the
whole export. Preview again after `selection_changed`. An empty preview
returns exit code 3. Do not combine `--ipv4` with `--window`, `--checkpoint`
or `--require`.

This confirms that the site responded over both destinations through
each selected proxy. To review exit families, use the original Desktop
session. The route evidence for echo runs stays bound to that session,
so the file reader excludes those runs.

Python uses the same preview and export checks. The example writes one
reviewed token. It requires separate confirmation for authenticated rows.

```python
from getpass import getpass
from proxy_workbench.ipv6_pair_export import export_dual

options = dict(data="./workbench-data", password=getpass("Vault password "),
               target="https://status.example.org/health", ipv4="192.0.2.10",
               ipv6="2001:db8::10")
rows = export_dual(**options)["rows"]
for row in rows:
    print(row["file_row"], row["started"], row["auth"], row["token"])
if rows:
    token = input("Choose one token ")
    confirm = input("Write any required credentials in plaintext? [y/N] ") == "y"
    export_dual(**options, select=[token], output="./client.txt",
                confirm_credentials=confirm)
```

The Python function returns a dictionary with `rows` on preview or
`exported` on success. It raises `ReferenceError` on failure. Reports
omit proxy URLs and passwords.

### Run both checks now from the CLI

Use `ipv6-pair` for one HTTPS endpoint you operate. Choose a small page
that serves an uncompressed HTTP 200 on both addresses. Put 1–20 trusted
accesses in a local UTF-8 file, one private proxy URL per line. HTTP, HTTPS,
SOCKS5 and SOCKS5h are supported. Keep credentials in that file and restrict
its permissions. The same endpoint may occur with different logins. Duplicate
endpoint and login pairs are rejected.

On Windows, save the file as UTF-8 with or without a BOM. Both CRLF and LF
line endings work. Use local paths without `..` for the input, data folder
and optional denylist. The Windows check and export commands reject junctions
and other reparse points, including in parent folders. In PowerShell, enter
the examples on one line, removing the trailing backslashes.

Replace the example URL and both documentation addresses below **in both
places**. Only public IPv4 and global unicast IPv6 addresses are accepted.
Use an ASCII domain and a path without a query, fragment or secrets.

```sh
proxy-workbench ipv6-pair --data ./workbench-data --input ./private.txt \
  --target https://status.example.org/health --ipv4 192.0.2.10 --ipv6 2001:db8::10 \
  --confirm-owned https://status.example.org/health 192.0.2.10 2001:db8::10 \
  --trust-proxies
```

`--confirm-owned` repeats the exact URL, IPv4 and IPv6 values you control.
`--trust-proxies` confirms you trust every listed access and have permission
to make two requests through each. Use the existing data directory containing
your optional `denylist.txt`. A malformed list stops the run. The command keeps
the accesses in memory and leaves desktop profiles and history untouched.

The two GETs for one line can overlap. They share the login and proxy
lookup. Each tunnel uses the specified numeric destination. The original
domain supplies Host, SNI and certificate verification. There is no target
DNS lookup, direct fallback, redirect, retry or exit-address lookup.
`both_passed` means the same endpoint answered the check through both
tunnels. It establishes neither identical response content nor the proxy's
exit family.

* Lines run in order, at most four request starts per second and two GETs
  per line. The run has a 120-second deadline. Each request allows eight
  seconds, with a four-second connect timeout.
* Each GET allows 64 KiB of body and 128 KiB of HTTP response including
  headers and framing inside the tunnel. These limits exclude proxy and TLS
  negotiation and network overhead. Compressed or oversized replies cannot
  establish a pass.
* A rate limit, service pause or local network outage stops new requests.
  Press Ctrl+C once to interrupt the run and print partial JSON.

Read `rows` by input `line`. Each `ipv4` and `ipv6` column gives an independent
result. Check `status` for the cause, `ms` for measured time and `body_bytes`
for bytes counted by the reader when available. `missing` means no result was
obtained for that side. An interrupted request stays inconclusive. The
`verdict` and `counts` follow the saved comparison above. The report omits
addresses, credentials and response bodies.

The exit code is 0 for all pairs passed, 1 for a complete run with definite
failures, 2 for invalid input or setup, 3 for incomplete or uncertain results,
and 130 for Ctrl+C.

### Check a site and a separate IPv6 echo

If your HTTPS page does not report the caller's address, pair it with
[your own echo](#compare-exit-and-target-families-in-one-run). Both can
run on IPv6-only services. Use distinct HTTPS URLs without queries.
Two paths on the same host also work. Choose a small page returning an
uncompressed HTTP 200.

#### Desktop

1. In **My proxies**, select 1–20 trusted rows and choose **Check site and
   IPv6 exit**. Enter the site URL and its public IPv6 address, then the
   echo URL and its public IPv6 address. Omit brackets and ports from the
   IP fields.
2. Choose **Preview both checks**. Check the list rows, both URLs and
   addresses, then confirm ownership and permission. **Start both checks**
   sends one GET to the echo followed by one to the site through each
   selected proxy. TLS checks the domain of each destination. Follow the
   progress counter or choose **Stop check** to keep partial results.
3. In **Filter results**, choose **Echo saw IPv6**, **Site passed over
   IPv6** or **Both IPv6 checks passed**. An IPv4 echo has a separate
   filter. The site may see a different exit. A successful page never
   supplies the echo result. The numbers refer to the current list rows.
4. With an IPv6 filter active, mark individual rows in the results or
   choose **Select all eligible rows**. Choose **Download selected IPv6
   matches (.txt)**. The file contains one proxy URL per line in list
   order. If any chosen proxy uses a login, review the row numbers and
   confirm the plaintext password warning. Cancel to keep the file from
   being created. Treat the downloaded file as private.
5. To read results again, mark the rows and open **Check site and IPv6
   exit** → **Paired check history**. Choose the run by time and short
   code. Reading, filtering and exporting send no probes.

##### Resume an unfinished site and echo check

Desktop saves the ordered selection before the first request. For one hour
from the original start, **My proxies** shows the run time, short code and
missing requests. For example, after the first echo finishes in a two-row
run, only three requests remain. Nothing starts automatically.

1. Reopen **My proxies**. Unlock the encrypted file if used. Clear any
   filters hiding the original rows. Choose **Restore site and echo rows**
   to select those rows and review the saved results. If no request started,
   Desktop opens the form directly.
2. Choose **Review missing requests** in the report. Enter the original
   URLs and fixed IPv6 addresses if the form is empty. Choose **Preview
   selected checks**. Check the row and service for each remaining GET.
3. Confirm ownership, trust and permission again. Choose **Start missing
   checks**. A refusal or HTTP 429 stops further starts. Honor any displayed
   service pause. A saved refusal, failure or IPv4 echo stays in the same run
   with its original timestamp.

Desktop records a reservation before dispatch. If the application exits
without saving a reply, the request stays interrupted and resume skips it.
Only [an explicit recheck](#recheck-individual-measurements) can repeat a
request with an uncertain outcome, with separate permission for a possible
duplicate. A run with no missing requests has no resume button.

After an application restart, every access must still be available in its
original persistent store. A session-only selection ends when Desktop closes.
Desktop compares run-specific fingerprints of the inputs, access revisions,
local route and, for a partial pair, the resolved proxy and observed socket
addresses. It saves no raw URL, pins, socket addresses or credentials in the
remainder. An unavailable route at the first start prevents recovery across
processes. A changed input, route, expired access, exhausted allowance or
local denial prevents reuse. Networks using identical addresses may look
the same. Keep the data directory private.

The local `list` response includes `family_pending` when idle. Each entry
contains `selection`, `run`, `started`, `code`, an opaque `token`, optional
`retry_at` and `missing` entries with one-based `position` and `side`
(`echo` or `site`). Send the exact selection fields, original four target
strings, `run` and `resume` set to this token in both `family-check` actions.
Review `missing` and `requests` in the preview. Start with the one-use ticket
and both usual confirmations. Read the list again after any progress.
A resume token cannot select rechecks or exports.

##### Compare the last two site and echo runs in Desktop

Select the rows in **My proxies** and choose **Check site and IPv6 exit**
→ **Paired check history** → **Compare last two runs**. The comparison
reads saved checks only. The two start times belong to each list row.
Rows checked at different times can therefore show different pairs.

Read the totals for **Site over IPv6** and **Exit seen by echo** separately.
Use **Filter results** to find rows with a particular change on one side.
The table keeps both sides visible. Choose a dated entry in **Paired check
history** to return to individual checks.

| Result | Site over IPv6 | Exit seen by echo |
| --- | --- | --- |
| Lost | Passed, then failed the HTTPS check | IPv6 → IPv4 |
| Restored | Failed the HTTPS check, then passed | IPv4 → IPv6 |
| Unchanged | Passed twice or failed twice | Same confirmed family twice |
| Comparison inconclusive | A result is missing, interrupted or inconclusive | At least one family is unknown |

A proxy error or timeout cannot prove that the site failed. An echo error
cannot prove loss of IPv6. For example, an unreadable echo can accompany
a restored HTTPS check. The site may see a different exit from the echo.

Each row uses the last two starts for its current access revision within
the past hour. Resuming or rechecking keeps the original start. A stopped
queue counts even when it never reached the row. Desktop never skips a gap
to find two successes. The earlier measurements must precede the later
start. Both runs must match the same URLs, IPv6 pins, proxy address and
connection path in this Desktop session. A missing socket observation can
leave just one side unverifiable. A changed route, expired access, local
denial, conflicting service pause or unverifiable pair prevents comparison.
Reopen history to refresh the snapshot.

For site and echo history the local `family-history` response includes
`changes.rows` in selection order, with one-based `position`, `previous_started`
and `started` in Unix seconds when recorded. Each of `site` and `exit` has
`previous`, `current`, `change` and a `reason` for `not_comparable`.
`changes.counts` uses the same [change labels as the CLI comparison](#compare-two-site-and-echo-checkpoints).
The comparison contains no addresses, passwords or export tokens.

##### Download rows confirmed in the last two runs

In **Paired check history**, open the most recent site and echo run for
the rows you want. In **Filter results**, choose one of these filters.

| Filter | What must have succeeded in each run |
| --- | --- |
| **Last two runs · Echo saw IPv6** | The echo reported an IPv6 peer. |
| **Last two runs · Site passed over IPv6** | The pinned HTTPS page passed, even if the echo saw IPv4. |
| **Last two runs · Both IPv6 checks passed** | Both observations succeeded for that row in each run. |

Check the previous start time beside each match. Mark the rows to include
and choose **Download selected IPv6 matches (.txt)**. The same plaintext
credential warning applies. Desktop checks both saved results again before
releasing the file. Viewing and downloading make no new requests.

Desktop compares the latest two recorded site and echo runs for each
access revision. Both must have started within the past hour in this
Desktop session, with the same URLs, pinned addresses, verified network
and proxy connection path. The earlier observations must precede the
second start. A recheck updates its own run and never supplies a second
confirmation. A newer missing or failed required result blocks the row
even if two older runs passed. Records without a verified link between runs
remain available in the single-run view.

##### Recheck individual measurements

To repeat a failed or uncertain check, open the results or **Paired check
history** within one hour of starting the run, in the same Desktop session.

1. Mark **Recheck site** or **Recheck echo** in the relevant cells. Each
   checkbox selects one measurement for one list row. Missing attempts,
   verified page successes and verified echoes (including IPv4) have no checkbox.
   An unreadable echo or a response without verified connection evidence
   can be selected again.
2. Choose **Review selected checks**. Verify the original URLs and IPv6
   addresses. Enter them again if you reopened history. Choose **Preview
   selected checks** to review the rows, services and maximum number of GETs.
3. Confirm ownership, proxy trust and permission. If a selected check was
   interrupted, separately approve the possible duplicate GET only if you
   accept that the service may already have received it. Choose **Start
   selected checks**.
4. Review **Rechecked** and **Previous result retained** in the same run.
   Only selected measurements are replaced. The other results keep their
   timestamps, so an echo can now be newer than the page.
   The original one-hour window, local restrictions and service pauses still
   apply. A changed proxy address or network stops the repeat. Older runs
   without connection records cannot be rechecked.

Changing the run or filter clears the recheck and download selections.
The main list selection stays unchanged. The IPv4 filter is for review only. An IPv6
echo alone can qualify even if the page failed or was interrupted. A
successful page alone can qualify with an IPv4 or unknown exit. **Both
IPv6 checks passed** requires both observations for the same access in
the same run.

Expired, unavailable, pending deletion, over-limit and locally denied
proxies are excluded from the download. If evidence expires, the route
changes, an access is replaced or local rules change during export,
Desktop cancels the download. Reopen the history to review eligible rows.

The [Desktop limits and retention rules](#check-both-families-in-desktop)
apply. The short code covers both URL and address pairs. Only observations
within the last hour on the same verified network enter the filters when
history is read. After an application restart, unlock the encrypted store
to review its saved observations. Earlier observations remain unverified
unless a resumed site request verifies the same socket path as the retained
echo. A completed pair from an earlier process stays in the unfiltered table.

For this mode, the local `family-check` action takes `target`, `ipv6`,
`echo` and `echo_ipv6` in place of the dual-family fields. Repeat those
four exact strings in that order in `confirm_owned` on start. In
`family-history`, runs with `site_echo: true` contain `rows[].echo` and
`rows[].ipv6`. The four filters in `matching_positions` use the keys below
and one-based positions in the requested selection.

For a selective retry, use the original four strings and the ordered
`ids` and `expected_accesses` from the history request. Include the same
`run` and a nonempty `select` array of distinct `rows[].recheck.site.token`
or `rows[].recheck.echo.token` values in both `family-check` actions
(`preview`, then `start`). Each offer includes a `status`. If the preview
returns `unconfirmed: true`, the start action also requires explicit
`confirm_unconfirmed: true` in addition to the ticket, `confirm_owned`
and `trust_proxies`. Reopen history for new tokens after a change. Export
tokens and recheck tokens are separate.

For a local export, send the same ordered `ids` and `expected_accesses`
from the history request to `POST /api/personal/family-export`. Include
the chosen `run`, a `require` value of `exit`, `site` or `both` and a
nonempty `select` array of distinct `rows[].export_tokens[require]`
values in output order. Only eligible rows provide a token for that
requirement. Set `confirm_credentials: true` only after approving export
of any selected logins. The response contains `filename`, `content` and
`skipped: 0`. A stale selection fails as a whole.

#### CLI

Use the [private file format and limits above](#run-both-checks-now-from-the-cli).
Replace both URLs and documentation addresses throughout. Confirm that you
control both endpoints and authorize two GETs through each of the 1–20 accesses.

```sh
proxy-workbench ipv6-pair site --data ./workbench-data --input ./private.txt \
  --target https://status.example.org/health --ipv6 2001:db8::10 \
  --echo https://echo.example.org/peer-family --echo-ipv6 2001:db8::20 \
  --confirm-owned https://status.example.org/health 2001:db8::10 \
                  https://echo.example.org/peer-family 2001:db8::20 --trust-proxies
```

The two GETs on a line can overlap. Each uses its own fixed IPv6 destination,
Host, TLS SNI and certificate check. Neither destination requires a DNS lookup.
The local denylist applies to both destinations and the proxy. The command
leaves saved checks and profiles untouched.

Read `matching_lines` by one-based input line.

* `exit_ipv6` and `exit_ipv4` use only the family reported by the echo.
* `target_ipv6` requires a successful HTTPS check of the actual page. Its
  body never supplies exit evidence.
* `both_ipv6` selects lines with both confirmations. The echo measures its
  own connection. A proxy may use a different exit for the page.

For example, if the echo saw IPv6 twice and the site returned 200 then 404,
`exit_ipv6` contains both lines and `both_ipv6` contains only line 1.
Inspect `rows[].echo` and `rows[].ipv6` for the individual results and
`http_status` when available. A missing echo leaves the exit unknown. A
changed or unverified connection to the proxy or inconsistent timestamps
exclude the row from the filters. An access refusal, verification page or
service pause stops new requests.

Exit code 0 means every line matched both conditions. Code 1 means a complete
check saw an IPv4 peer or a site failure. Incomplete results take precedence
with code 3. Setup errors give 2 and Ctrl+C gives 130.

##### Resume a site and echo check

1. Add `--checkpoint morning` to the command above. Pick a new name
   starting with a lowercase ASCII letter, followed by up to 31 lowercase
   letters, digits, underscores or hyphens. Each line runs the echo
   first and saves its result before starting the site GET.
2. Press Ctrl+C once to pause, or let the command stop at its deadline
   or a service refusal. Check `progress.remaining` for the number of
   unfinished GETs. Honor any service pause. If `progress.retry_at` is
   present and non-null, it gives the earliest restart time in Unix seconds.
3. Within one hour of the first start, repeat the whole command, replacing
   `--checkpoint morning` with `--resume morning`. Repeat both ownership
   and trust confirmations. Keep the same data directory, URLs, pins,
   order, proxy addresses, logins and passwords. The command checks the
   local denylist again. It also works in a new terminal process.

By default, only missing and interrupted sides run again. A recorded HTTP failure
(including a refusal) remains a result. For example, after the first echo
finishes in a three-line batch, five GETs remain. The report keeps all three
lines in order and shows `progress.reused` as 1. Resuming a completed batch
reads the report without sending requests. Use a new name for a fresh run.
Without either option the command keeps no checkpoint.

A checkpoint needs a verifiable local route. Changed input, route addresses
or damaged state prevent reuse. If a proxy hostname resolves to another
address for a partial line, the command stops before connecting. It also
compares the actual local and proxy socket addresses across the two GETs.
A mismatch stops the run and excludes mixed observations from the filters.
These checks cannot distinguish networks that reuse all the same addresses.

Keep the data directory private. The command stores sealed progress in
`ipv6-site-morning.json` beside a writer lock. It derives the key from
the original inputs and local route information. Anyone able to reproduce
those values could read the checkpoint. The file contains no raw addresses,
credentials, URLs or response bodies. Remove the JSON file when you no
longer need it and the command has exited.

Each new checkpoint also records its place in the sequence for this
data directory. Keep `ipv6-site.latest.json` and its lock alongside the
files for [two-run export](#confirm-the-same-lines-in-two-checkpoints).
The marker holds only a random identifier. The link to the preceding
start is inside the sealed checkpoint. A resume keeps the original place.

##### Recheck selected site or echo results

Use this when one measurement failed or gave no reliable answer and you
still have permission to repeat it. For example, after a successful page
check and an unreadable echo response, repeat only the echo.

1. Repeat the full site command above with `--resume morning --preview-recheck`.
   Keep both confirmations and the original input. This reads local progress
   without resolving proxies, sending GETs or changing the saved results.
   Exit code 0 means there are choices and 3 means there are none.
2. Review each `rows[]` entry by input `line`, `side` (`site` or `echo`) and
   `status`. Copy the `token` for each measurement you intend to repeat.
   `exit_unknown` means the echo did not identify the peer family. A confirmed
   IPv4 answer is a valid observation and stays in the report.
   `network_unverified` means the connection could not be verified. Older
   checkpoints can flag both sides if they lack per-side evidence.
3. Replace `--preview-recheck` with `--recheck TOKEN1 TOKEN2` using one or
   more distinct tokens. Keep `--resume morning`. If any selected status
   is `unconfirmed`, add `--confirm-unconfirmed` only if you authorize a
   possible duplicate GET. The service may already have received it.

Only the selected sides run, in input order within the saved worker limit.
Missing checks stay pending for ordinary `--resume`. The report still covers
all lines. `limits.requests` counts the selected sides and `progress.remaining`
counts checks eligible for ordinary resume. A new echo may now have a later
timestamp than the retained page. The checkpoint records that order so both
observations can qualify for export if their connection evidence agrees.

The original one-hour window, denylist, route checks, pacing and
`retry_at` still apply. Each recheck saves a reservation even with one
worker. A lost reply stays `unconfirmed` until explicitly selected again.
Any save invalidates prior recheck and export tokens. Preview again after
`selection_changed`. Recheck tokens and export tokens are separate.

##### Check several lines in parallel

Add `--checkpoint morning --workers 2` to the site command above when
both services allow two simultaneous requests. Choose 1–4 workers. The
default is one. Each worker checks one line at a time. A slow echo on
line 1 can overlap a complete check on line 2. Results stay in input
order and each line uses its own proxy login and socket observations.
All workers share four request starts per second and one 120-second
deadline per invocation. There are still at most two GETs per line.

A refusal or service pause stops new starts across all workers. Requests
already in flight can finish. If several services specify a wait, the
latest `progress.retry_at` applies. Resume with `--resume morning` and
the same input and confirmations. Omit `--workers` or repeat the original
value shown in `limits.workers`.

With two or more workers the command saves a reservation before each
request. If the command stops before it saves the reply, that side stays
`unconfirmed`, even if the request never reached the service. Resume
skips reserved sides to avoid sending a duplicate. `progress.remaining`
counts only sides still eligible to run. `progress.reused` includes
prior reservations. Check `progress.unconfirmed` for the number without
a confirmed outcome. Even when nothing remains to send, such a run exits
with code 3 and those sides supply no match.

##### Export completed site and echo matches

Use `ipv6-pair export --checkpoint` to select from a saved run, even if
you stopped it partway through. This leaves unfinished checks pending.
It reads the checkpoint and your original proxy file without opening the
desktop vault. Keep the same local route, both URLs and pins, and every
access in its original order. The one-hour limit runs from the first start.

1. Preview with the values you used for `ipv6-pair site --checkpoint`.
   Replace both example URLs and addresses below. Skip `--window` and
   `--passphrase-stdin`, which apply only to desktop history.

   ```sh
   proxy-workbench ipv6-pair export --checkpoint morning \
     --data ./workbench-data --input ./private.txt \
     --target https://status.example.org/health --ipv6 2001:db8::10 \
     --echo https://echo.example.org/peer-family --echo-ipv6 2001:db8::20
   ```

2. Choose what the saved checks must confirm. By default (`--require both`),
   the pinned HTTPS page must have passed and the separate echo must have
   reported an IPv6 peer on the same input line. Add `--require exit` for
   the IPv6 echo alone, or `--require site` for the pinned page alone.
   Keep the original inputs for both services in all three modes.
   The two checks use separate connections. The page may see a different
   exit from the echo.
3. Review `require` and the matching input `line` numbers in `rows`, starting
   at 1. Copy the desired tokens. Repeat the command with the same mode and
   `--select TOKEN1 TOKEN2 --output ./client.txt`. Add
   `--confirm-credentials` if any selected row has `auth` set to true.
   Choose a new file outside the data folder and keep it private. It
   contains one plaintext proxy URL per line in token order.

For example, after a successful IPv6 echo and an interrupted page check,
`--require exit` offers the line with `exit_family` 6, `target_family` null
and `site_incomplete` in `warnings`. Conversely, `--require site` can offer a
page that passed over IPv6 even when `exit_family` is 4 or null.
`checked_at` and `echo_at` give successful page and echo times in Unix
seconds. Missing or unsuccessful checks have null times and families.

Check `rows[].warnings` for issues with the optional side and
`excluded[].reasons` for skipped lines. A missing or interrupted side
gives `echo_incomplete` or `site_incomplete`. A reservation without a
confirmed outcome gives `echo_unconfirmed` or `site_unconfirmed`. Neither
can satisfy a required check. Other failures give `echo_failed` or
`site_failed`. A successful echo can still give `exit_ipv4` or
`exit_unknown`. All modes exclude lines with missing
connection evidence (`network_unverified`), observation times that contradict
the recorded order (`inconsistent_times`) and a current proxy denylist
match (`local_denied`).
An IPv6 echo on one line cannot qualify a site pass on another.

The preview returns code 0 with matches and 3 if none qualify. A successful
export returns 0. Errors return 2. Changing the requirement or saving
new progress with `--resume` invalidates the old tokens. Preview again
after `selection_changed`.
A changed input, login, password or network can cause `checkpoint_changed`.
The command checks the whole selection again before publishing the file.
It never repeats a GET or replaces an existing file.

##### Compare two site and echo checkpoints

Use `ipv6-pair compare` to see what changed on **every** input line,
including those that failed or stopped partway through. Use the latest
two new `ipv6-pair site --checkpoint` starts in the same data directory.
Give the earlier name to `--previous` and the latest to `--checkpoint`.
Keep the original ordered private file, credentials, URLs, IPv6 pins,
checkpoint files, sequence marker and locks. Replace the example values
with the exact values from both runs.

```sh
proxy-workbench ipv6-pair compare --checkpoint second --previous morning \
  --data ./workbench-data --input ./private.txt \
  --target https://status.example.org/health --ipv6 2001:db8::10 \
  --echo https://echo.example.org/peer-family --echo-ipv6 2001:db8::20
```

The command checks the local route with the operating system to open
the sealed records. It sends no packets, makes no DNS lookups and leaves
both runs untouched. The report contains no addresses, logins, passwords
or selection tokens. To write a file, use a separate
[two-run export preview](#confirm-the-same-lines-in-two-checkpoints).

Read `rows[].line` as the one-based input position. Each line shows
`previous`, `current`, `change` and `reasons` separately under `exit` and
`site`. Each change contributes once to `counts.exit` or `counts.site`.
Zero counts are omitted.

| Change | `exit` at the echo | `site` at the pinned HTTPS page |
| --- | --- | --- |
| Stable | `stable_ipv6` or `stable_ipv4` | `stable_passed` or `stable_failed` |
| `lost` | IPv6 then IPv4 | Passed then a site check failure |
| `restored` | IPv4 then IPv6 | Site check failure then passed |
| `unknown` | At least one peer family is unknown | At least one page result is inconclusive |
| `not_comparable` | Evidence cannot be compared | Evidence cannot be compared |

For example, `echo_failed` after `ipv6` leaves the exit change `unknown`.
Only an explicit `ipv4` observation can show loss of IPv6. A successful
echo without a recognized family gives `family_unknown`. The page can
still show `restored` on that line. A page failure means the HTTPS check
failed its requirements, including a refusal or unexpected response.
Neither `proxy_failure` nor `inconclusive` establishes a page failure.
The labels `missing`, `interrupted` and `unconfirmed` distinguish unfinished
attempts. Two checks cannot prove continuous availability or which exit
the page saw.

Check `reasons` for the [same time, path and pause codes as two-run
export](#confirm-the-same-lines-in-two-checkpoints). An active
`retry_after` blocks comparison until `retry_at` in Unix seconds.
A `previous_retry_after` conflict, overlapping observations, inconsistent
times, changed proxy address or path, or a local denial blocks both
comparisons on the affected line. With per-side evidence,
`network_unverified` can affect only one comparison. Export still requires
the entire line’s connection evidence. A `previous_` prefix points to the
earlier run. A changed input or local route, reversed or nonconsecutive
starts, or a start outside the last hour prevents the whole comparison.

Exit code 0 means every comparison was stable, even if a page failed
twice. Code 1 means at least one loss or recovery. Code 3 takes precedence
if any comparison was unknown or impossible. Code 2 means the pair or
arguments could not be validated.

##### Confirm the same lines in two checkpoints

Add `--previous FIRST` to an offline export of `--checkpoint SECOND`.
Use the last two **new** `ipv6-pair site --checkpoint` starts in one
private `--data` directory. For example, use the saved runs named
`morning` and then `second`. Both runs must have started within the
last hour. Their URLs, IPv6 pins, local routes and entire ordered proxy
list including passwords must match. Wait for any service pause to end
before starting another check.

1. Preview the pair. Replace both example URLs and documentation addresses
   with the exact values from your two runs.

   ```sh
   proxy-workbench ipv6-pair export --checkpoint second --previous morning \
     --data ./workbench-data --input ./private.txt --require both \
     --target https://status.example.org/health --ipv6 2001:db8::10 \
     --echo https://echo.example.org/peer-family --echo-ipv6 2001:db8::20
   ```

2. Check `previous_started` and `started`. For each offered `line`,
   compare `previous_checked_at` and `previous_echo_at` with `checked_at`
   and `echo_at`. Each required result must succeed twice on that line.
   Use `--require site` for two successful page checks, `--require exit`
   for two IPv6 echo results, or `--require both` for all four.
   A missing, interrupted or unconfirmed attempt cannot fill a required
   slot. An optional failure appears in `warnings`.
3. Repeat the preview command with the same requirement. Append
   `--select TOKEN1 TOKEN2 --output ./confirmed.txt` using tokens from
   this preview. Add `--confirm-credentials` only if you intend to write
   plaintext credentials for selected rows with `auth: true`. The output
   must be a new file outside the data directory. Both commands work
   offline and leave pending attempts untouched.

Read `excluded[].reasons` using the single-run codes above. A
`previous_` prefix identifies the first run in reasons, warnings and
result fields. For example, `previous_exit_ipv4` means the first echo
saw IPv4. These additional codes explain why the pair cannot qualify.

| Code | Meaning |
| --- | --- |
| `echo_invalid_time`, `site_invalid_time` | The observation predates its start or lies in the future. |
| `runs_overlap` | An earlier observation for this line falls at or after the second start. This includes later rechecks. |
| `proxy_address_changed`, `connection_path_changed` | The resolved proxy address or observed socket path differed. No fresh lookup is made. |
| `previous_retry_after` | The second start preceded the first run’s recorded pause deadline. Waiting now cannot fix this pair. |
| `retry_after` | A pause on the latest run is active. Preview again after `retry_at` (Unix seconds). |

The sequence includes a stopped queue even if it sent no requests.
Another checkpoint start in the directory, even for a different list,
displaces the oldest one. A resumed run or selected recheck never counts
as another start. `not_consecutive` means the two starts cannot be linked
as the latest pair. This includes older files without a link or a missing
sequence marker. You can still preview each separately. `checkpoint_order`
means the two start times are reversed or equal. A start outside the
one-hour window gives `checkpoint_expired`.

Both files and the current local denylist are checked again before
publication. A save to either file or a change to the rules invalidates
the pair tokens. Preview again after `selection_changed`. Two successes
confirm only those observations. They cannot establish continuous uptime
or identify the exit seen by the page.

### Check one IPv6 destination by domain

Use `ipv6-pair domain` in a terminal when you operate an HTTPS site and
want to choose from its current IPv6 addresses. An IPv6-only site works
too. Use the same private file format and response limits as above.
Replace the URL in both places with your own small HTTP 200 endpoint.

```sh
proxy-workbench ipv6-pair domain --data ./workbench-data --input ./private.txt \
  --target https://status.example.org/health \
  --confirm-owned https://status.example.org/health --trust-proxies
```

1. Repeating the URL authorizes one **local system resolver** lookup of
   the absolute domain, even for SOCKS5h. This can disclose the name to
   your DNS provider. Use the fixed-address command above to avoid this
   lookup. Give the proxy and service different hostnames.
2. Review the numbered IPv6 addresses on the terminal. Enter the number
   of one address you control within 120 seconds, or press Enter to cancel.
   The prompt requires terminal input and stderr. You can redirect stdout
   to a JSON file. No proxy connection starts before your choice.
3. Each input line gets at most one GET to the **same chosen address**.
   The tunnel uses the literal IPv6 address. Host, TLS SNI and certificate
   verification use the original domain. There is no second target lookup,
   retry on another address or direct fallback. The choice lasts for this
   run only and does not change saved profiles or history.

The resolver has four seconds. The command checks every IPv4 and IPv6
address returned, including those you will never select. A non-public,
scoped, mapped or unsupported address, more than 32 distinct IPv6 choices,
or a matching local IP, CIDR or exact HTTPS host or address and port rule
stops the run. A change to the denylist rules during review also cancels
the run. `no_aaaa` means the resolver returned only IPv4. A DNS failure
gives `target_dns_error`. Neither result tests a proxy.

Read `rows[].ipv6.target_family` and `matching_lines.target_ipv6` for
successful checks to the chosen destination. An AAAA answer alone cannot
establish reachability. Add `--target-echo` only for your own peer echo
as described below. Then `exit_family` and `matching_lines.exit_ipv4` or
`matching_lines.exit_ipv6` report the peer seen on that same GET. A null
family means unknown. The JSON omits hostnames, addresses and logins.

Exit code 0 means every check passed, including an IPv6 peer when requested.
Code 1 indicates a site failure or an observed IPv4 peer. Code 3 takes
precedence for incomplete checks, including a missing requested echo on a
successful GET. Code 2 covers setup, DNS or selection errors. Ctrl+C gives 130.

### Compare exit and target families in one run

Add `--target-echo` to the fixed-address `ipv6-pair` command **only if your
own endpoint reports the TCP peer address or its family**. Use the same path
on both addresses. The two existing HTTPS requests supply all evidence.
Built-in static integrity files cannot serve as echoes.

If you already operate an IP echo, return one public IP as plain text or
a JSON object with one `ip` or `origin` string, at most 4 KiB in total.
Use the socket peer and disable caching. Ignore forwarded client headers.
Private and loopback IPs remain invalid in these formats.

#### Run the temporary family echo on your server

Use a machine with both addresses already assigned, Proxy Workbench installed
and a free TCP port on both interfaces. Choose a domain with a certificate
trusted by the checking machine. Use local, regular PEM files with no links.
The unencrypted private key must belong to the server user with owner-only
permissions on Unix (e.g. `0600`). Keep access to this unauthenticated
diagnostic port limited to your trusted exits. It runs in a separate process
and exposes no Workbench controls. Connect directly to the listener. Behind
a reverse proxy or CDN you would measure that intermediary's connection.

Replace the domain, file paths and example addresses throughout. On the server,
start the HTTPS endpoint and leave this terminal open.

```sh
proxy-workbench ipv6-pair serve-echo --port 8443 --seconds 300 \
  --ipv4 192.0.2.10 --ipv6 2001:db8::10 \
  --confirm-owned 192.0.2.10 2001:db8::10 \
  --cert ./fullchain.pem --key ./privkey.pem
```

Wait for the JSON status `listening` with `scheme` set to `https`. Then
run the paired check on the client with the same port and both public IPs.

```sh
proxy-workbench ipv6-pair --data ./workbench-data --input ./private.txt \
  --target https://status.example.org:8443/peer-family \
  --ipv4 192.0.2.10 --ipv6 2001:db8::10 \
  --confirm-owned https://status.example.org:8443/peer-family 192.0.2.10 2001:db8::10 \
  --trust-proxies --target-echo
```

Only `GET /peer-family` returns the family of the socket peer. The response
is one exact ASCII line, `proxy-workbench/peer-family/1 ipv4` or
`proxy-workbench/peer-family/1 ipv6`, ending in a single LF. Only the paired
echo check accepts this format. The process ignores forwarding headers,
sends `Cache-Control: no-store` and neither returns nor logs peer addresses.
This identifies the family on the final connection. It cannot establish
a particular public exit IP, its country or the absence of translation.

* Press Ctrl+C to stop early. The server stops accepting connections after
  64 accepts or `--seconds` (1–900, default 300), whichever comes first.
  It allows four concurrent clients and up to five seconds per connection.
* If either bind fails, both listeners close. Check both local addresses
  and the shared port for `listener_unavailable`. For `invalid_tls_files`,
  check the key permissions, chain and key match. Non-loopback listeners
  require both `--confirm-owned` and TLS. Wildcards are rejected.
* To check the server locally, run `proxy-workbench ipv6-pair serve-echo`
  without options. In another terminal, run
  `curl --noproxy '*' http://127.0.0.1:8443/peer-family` and
  `curl --noproxy '*' 'http://[::1]:8443/peer-family'`. Expect `ipv4`
  then `ipv6`. Use `--port 0` to have the OS select a shared port and
  substitute the printed port. Plain HTTP is loopback-only. The paired
  client still requires public destinations and verified HTTPS.

#### Interpret the comparison

Read `rows[].comparison.matrix` by requested target and observed exit.
For example, if both requests pass and both replies report IPv4, the result is

| Requested destination | `exit_ipv4` | `exit_ipv6` |
| --- | --- | --- |
| `target_ipv4` | true | false |
| `target_ipv6` | true | false |

Here `targets` is `both`, `exits` is `ipv4_only` and `mismatches` is
`[6]`. The list gives target families with a different exit family in the
same reply. A false cell means the other family was reported on that request.
A missing, ambiguous, private or oversized echo leaves both cells null for
that side, even when the target passed. To find the lines that confirmed
both IPv6 conditions together, read `matching_lines.target_ipv6.exit_ipv6`.
The other three combinations work the same way.

* `targets` describes which HTTPS checks passed. It reports `ipv4_only`
  or `ipv6_only` when the other site check definitively failed, and
  `neither` for two site failures. `exits` summarizes only successful
  replies and stays `unknown` when any pass lacks a usable echo. No
  result proves general support or lack of support for an address family.
* A skipped request, proxy failure or timeout leaves both summaries
  `unknown`. Inspect the individual results for the cause. The original
  `verdict` and `counts` still refer to the target checks. Echo mode also
  returns code 1 for a family mismatch and 3 for missing evidence on a
  pass or an unverified comparison.
* Only the current access revision and a single run up to an hour old
  qualify. The two proxy connections must use the same local source and
  proxy address. Workbench also compares the local route addresses during
  the pair. A detected change stops further pairs. The matrix and match
  lists exclude stale and unverified comparisons. These checks cannot
  detect a network change that preserves all observed addresses.

The local `family-check` API supports this mode with `target_echo: true`
on **both** preview and start. Changing the checkbox invalidates the preview.
The Desktop form defaults to a target-only check. In `family-history`, echo runs include `matching_positions` by selection
position. History stores the family and a run-specific local route tag,
never the peer IP or response body. A different route or application
restart prevents verification of that tag. The historical results remain
visible with `comparison.network` set to `unverified`. Separate saved
profile checks cannot supply missing sides.

## Local labels for the last measured exit

Enable exit lookup on an authorized HTTPS target that returns one public
address. Set at least one of these environment variables to an absolute path
before starting Workbench.

* `PROXY_WORKBENCH_NETWORK_FACTS` selects the [local network index](../vpn/network-facts.md).
* `PROXY_WORKBENCH_EXIT_DENYLIST` selects a separate local IP/CIDR list for
  measured exits. Entry and purchase denylists do not supply this result.

The check uses its existing HTTPS response. For a provider trial it uses
the same local snapshot as the trial. A source unavailable or changed by
the time the result is recorded contributes `unknown`. The two categories in
`item.history.exit_quality` are saved at check time.

| Field | Values |
| --- | --- |
| `network` | `mobile`, `hosting`, `residential`, `isp` or `unknown` |
| `denylist` | `listed`, `not_listed` or `unknown` |

`not_listed` means the address had no match in that particular file. It
does not establish the address’s reputation. The history omits the exit
address, its hash, database paths and network organization. Reading an
older check does not query today's files.

The field describes only an unambiguous latest check in the seven-day
window. It is absent after a failure, an invalid echo or a check without
these sources, and when multiple profiles share the latest timestamp.
Old records retain their original fields.

## Limits

The private index keeps at most 128 observations and 16 KiB of event data per access. When older entries are discarded, it retains the last success and failure streak from that prefix. A truncated seven-day window describes only the retained sample. The `trimmed_at` timestamp identifies the most recent discarded observation in that window. It is empty once the discarded history is older than seven days.

A profile whose observations have all aged out or been discarded has no site entry. Older installations can contribute their last saved result to the access statistics but lack enough information to assign it to a site.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
