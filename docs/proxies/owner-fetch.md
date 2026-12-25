# One signed HTTPS request through a running group

Use this desktop feature for a fixed read-only page on a service you operate
or have permission to test. The page must accept your [Web Bot Auth agent](../automation/web-bot-auth.md). The service must verify the signature against the
public directory it trusts. The desktop opens the tunnel and verifies the
site's TLS certificate before sending a signed GET. The private key stays
on the desktop.

## Configure the desktop

1. Save a [group](../gateway/group-ports.md) and note its 16-character lowercase
   hexadecimal ID from the matching entry in the data folder's
   `group-ports.json`. Quit the desktop before starting it with new settings.
2. [Create a signing key](../automation/web-bot-auth.md#create-and-rotate-a-key) on POSIX.
   Keep the private file outside the data folder. Publish only the public
   directory to the authorized service.
3. Set the following variables in the shell that will launch the GUI.
   Replace the example addresses, group and key file. The URL must be a
   canonical HTTPS URL with a DNS name and explicit path. Omit the port,
   credentials, query and fragment. Keep secrets out of the path. Only this
   exact page and this group will work unless you separately approve a
   second group for [comparison](#compare-two-approved-groups) or
   [connection failover](#allow-a-second-listener-before-connect).

~~~sh
export PROXY_WORKBENCH_FETCH_URL='https://owner.example.test/status'
export PROXY_WORKBENCH_FETCH_GROUP='0123456789abcdef'
export PROXY_WORKBENCH_FETCH_AGENT='https://agent.example.test/.well-known/http-message-signatures-directory'
export PROXY_WORKBENCH_FETCH_KEY="$HOME/wba-private/agent.pem"
~~~

The route is off when any of these settings is absent. An authenticated
desktop session can use it without a separate token. For a local script,
optionally create a distinct capability in a private folder. This example
writes a new HTTP header file without displaying the token. Only the hash
goes into the GUI environment. Anyone holding the file can trigger the
configured GET and read its response.

~~~sh
export HEADER_FILE="$HOME/wba-private/fetch.header"
digest=$(python3 - <<'PY'
import hashlib, os, secrets
secret = 'pwb_fetch_' + secrets.token_hex(32)
fd = os.open(os.environ['HEADER_FILE'], os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, 'w', encoding='ascii') as f:
    f.write('X-Workbench-Fetch-Token: ' + secret + '\n')
print(hashlib.sha256(secret.encode('ascii')).hexdigest())
PY
) && export PROXY_WORKBENCH_FETCH_TOKEN_SHA256="$digest"
~~~

If creation failed, stop here. Use a fresh file for rotation. Start the
desktop with the same data folder as the saved group. The example uses
port 8765 for the GUI. Substitute your actual GUI port in the request.

~~~sh
python3 -m proxy_workbench gui --data ./data --port 8765
~~~

Open **Rotating Gateway → Group ports** and start that group. A restart
leaves ports off. The request will never start a group on your behalf.
To revoke the script's access, quit the GUI and start it without
`PROXY_WORKBENCH_FETCH_TOKEN_SHA256` or with a replacement digest.

## Call from another local shell

Use the loopback **GUI** listener. The group port, subscription token and
versioned results API are separate. A script token is accepted only for
this POST, without a browser Origin, desktop token or session header.

~~~sh
curl -q --include --noproxy '*' --header "@$HOME/wba-private/fetch.header" \
  --header 'Content-Type: application/json' \
  --data '{"url":"https://owner.example.test/status","group":"0123456789abcdef","country":"DE","retries":0}' \
  http://127.0.0.1:8765/api/fetch
~~~

`country` is optional. When supplied it must exactly match the two-letter
endpoint filter of the running group. It provides no evidence of the exit
IP or country seen by the site. Omit it for an unfiltered group. There is
one in-flight request per desktop.

## Named request presets

Presets are independent of the optional [client report](#report-an-incomplete-response). The report has no preset fields or content.

To test the language or representation returned by your page, define
named presets in the shell that starts the desktop. For example,

~~~sh
export PROXY_WORKBENCH_FETCH_PRESETS='{"health":{"language":"en","accept":"application/json","marker":"probe-a"},"page":{"language":"uk","accept":"text/html"}}'
~~~

Add `"preset":"health"` to the POST to send `Accept-Language: en`,
`Accept: application/json` and `X-Workbench-Marker: probe-a` inside the
signed HTTPS request. Use `"preset":"page"` for Ukrainian HTML without
a marker. Omitting `preset` keeps the standard GET. Both authenticated
desktop and scoped script clients can select any configured preset.
Each request still requires the exact URL and group. The caller cannot
supply headers or override preset fields.

- Each preset requires `language` (one of `de`, `en`, `es`, `fr`, `it`,
  `pl`, `pt`, `ru`, `uk`) and `accept` (`application/json`, `text/html`
  or `text/plain`). The optional fields are `marker` and
  [`user_agent`](#check-the-headers-on-your-test-service).
- Names and markers must start with a lowercase ASCII letter and contain
  at most 24 lowercase ASCII letters, digits or hyphens. Use public test
  labels only. The site may log or echo the marker. The Web Bot Auth
  signature still covers the method, target URI and agent. Never use
  the diagnostic headers for authorization.
- The setting accepts a JSON object of up to 16 presets and 4096 characters.
  An invalid entry, extra field or duplicate key disables all named presets.
  A malformed name in a POST returns 400. An unavailable name returns 403.
  Restart after changing or unsetting the setting. Switching presets does
  not reset the service pause.

### Check the headers on your test service

To test a client version on the approved page, choose exactly
`ProxyWorkbench-Diagnostic/1.0` or `ProxyWorkbench-Diagnostic/2.0` in a
Desktop preset. Omit `user_agent` to keep the HTTP library default.
Arbitrary values disable all presets. Start Desktop with the usual settings
and this example preset, then start the approved group.

~~~sh
export PROXY_WORKBENCH_FETCH_PRESETS='{"health":{"language":"en","accept":"application/json","user_agent":"ProxyWorkbench-Diagnostic/1.0"}}'
export PROXY_WORKBENCH_FETCH_HAR=1
~~~

1. Have the test service verify Web Bot Auth first. At the TLS endpoint,
   check for exactly one `User-Agent: ProxyWorkbench-Diagnostic/1.0` and
   no `Via` or `X-Forwarded-For` fields, ignoring case in field names.
   For example, return 204 on a match and 400 on a mismatch. Set
   `Cache-Control: no-store` and avoid echoing or logging original headers.
   User-Agent is outside the signature and cannot establish identity.
2. Add `"preset":"health"` to the [local POST](#call-from-another-local-shell)
   and check the site `status` in the reply. Alternatively,
   [record one HAR](#record-and-compare-with-the-local-client) and check
   the same status in the summary. With this service check, 204 confirms
   the expected fields reached that endpoint.
3. For a [repeat](#repeat-one-recorded-get), keep the same rule. Changing
   or removing it causes HTTP 403 before another tunnel opens. To test
   the other version, update the service check and preset, restart Desktop
   and the group, and record a new baseline. The HAR scope includes the
   selection without storing the User-Agent value. Existing recordings
   without a rule keep their original scope.

Desktop removes both forwarding fields from its own GET before signing
and checks the headers again before sending. A late change to a selected
User-Agent or the presence of either forwarding field stops the GET with
`fetch_failed`. The rule leaves CONNECT and other group traffic alone.
A reverse proxy at the site may add fields after TLS termination.

## Optional connection retries

By default, omit `retries` or send `"retries":0`. To allow one additional
connection attempt, set `PROXY_WORKBENCH_FETCH_MAX_RETRIES=1` before
starting the desktop and use `"retries":1` in the POST above. Setting the
startup limit to `2` allows callers to request either one or two retries.
Any other startup value disables retries. The request must use a JSON
integer from zero through the configured limit. Invalid values return 400.
Unset the variable and restart the desktop to revoke this permission.

The desktop checks local readiness once per requested listener. By default
it retries only a confirmed TCP connection failure to that same loopback
listener **before CONNECT**.
Before retrying, it rechecks the approved URL, group, country filter,
listener identity, signing key and permissions. All attempts and the
short waits between them share one eight-second transfer deadline.
At most one tunnel request and one signed GET can be sent. The group
traffic budget and response size limit still apply.

A failed readiness check, a changed group, a signing or TLS failure,
a proxy or site response, a partial transfer or an uncertain connection
state ends the operation. No response triggers a retry.

With a positive retry budget, the transfer result includes `attempts`.
It counts attempts handed to the HTTP transport, including the first one.
The local readiness check is separate. For example, after a failed TCP
connection followed by success, the site gets one GET and the caller sees

~~~json
{"status":200,"headers":{"content-type":"text/plain"},"bytes":2,"body_base64":"T0s=","attempts":2}
~~~

A transfer error can return `{"code":"fetch_failed","attempts":2}`.
A zero count means the transfer stopped before the first attempt.
Requests refused before the transfer starts and requests with retries
off retain the original response format.

### Allow a second listener before CONNECT

For a fixed test page you operate, you can authorize a second running
group if the first local TCP connection fails. Save both groups before
starting either listener. Keep the usual URL, primary group, signing key,
agent and authentication. Set the following in the Desktop shell before
launch, replacing the second ID with your approved group.

~~~sh
export PROXY_WORKBENCH_FETCH_COMPARE_GROUP=fedcba9876543210
export PROXY_WORKBENCH_FETCH_FAILOVER=1
export PROXY_WORKBENCH_FETCH_MAX_RETRIES=1
~~~

Create two [manual groups](../gateway/group-ports.md) from separate sets of checked
addresses in Results. Start them on separate ports. Workbench rejects
unrestricted groups and overlapping selections before contacting the page.
Different proxy endpoints could still use the same Internet connection.
The same optional country filter
must match both. In the client shell, use your existing private header
file and the GUI port. Each call must name the second group explicitly.

~~~sh
curl -q --include --noproxy '*' --header "@$HOME/wba-private/fetch.header" \
  --header 'Content-Type: application/json' \
  --data '{"url":"https://owner.example.test/status","group":"0123456789abcdef","country":"DE","retries":1,"failover_group":"fedcba9876543210"}' \
  http://127.0.0.1:8765/api/fetch
~~~

Desktop checks both local listeners for readiness. It tries the primary
first. Only a confirmed failure to open that TCP connection before CONNECT
allows the first retry through the second listener. If you authorize two
retries, the last retry stays on the second listener under the same rule.
The retries share the eight-second transfer deadline. Desktop rechecks
permissions, both listener identities, country, key and pauses before
retrying. A stopped or replaced listener, a failed readiness check, a
tunnel refusal, TLS failure, site response or ambiguous transfer ends
the operation. At most one CONNECT and one signed GET can go out.

With this option, a transfer result or error with `attempts` also includes
`failover_used`. A value of `true` means the transport attempted the
second listener. It does not prove delivery or a different exit IP.
For example, a successful retry can return

~~~json
{"status":200,"headers":{"content-type":"text/plain"},"bytes":2,"body_base64":"T0s=","attempts":2,"failover_used":true}
~~~

- Follow the full `Retry-After`. A pause on either listener blocks the
  two-group request. A service pause applies across groups. This mode
  also honors a retry delay on a successful site response.
- Optional [receipts](#report-an-incomplete-response), exit tags and
  interrupted reads follow the listener that handled the GET. A report
  uses the usual receipt alone without group fields.
- A missing retry budget or combination with recording, comparison,
  repeat or session options returns 400. A well-formed but unapproved
  second group returns 403. Both Desktop and scoped script clients can
  use the option. Omit `failover_group` to keep retries on the primary.
  Unset `PROXY_WORKBENCH_FETCH_FAILOVER` and restart Desktop to revoke
  failover while retaining the separate comparison setting.

## Optional exit IP reported by your service

If you operate the fixed HTTPS page, you can have it report the client IP
it observed on this request. Return one `X-Workbench-Client-IP` response
header containing a bare IPv4 or IPv6 address. Use the connection peer,
avoid copying client-supplied forwarding headers, and disable caching for
the page. Keep the address out of the body if it should require opt-in.
The desktop returns the original successful body to authorized callers
even when the IP option is off.

Set `PROXY_WORKBENCH_FETCH_EXIT_IP=1` before starting the desktop to
authorize both desktop and scoped script callers to request this field.
Add `"include_exit_ip":true` to the JSON in the POST above for each request
that needs it. A successful response can then look like this.

~~~json
{"status":200,"headers":{"content-type":"text/plain"},"bytes":2,"body_base64":"T0s=","exit_ip":"2001:db8::2","exit_ip_source":"response_header:x-workbench-client-ip"}
~~~

The address is the site's report for this GET. A reverse proxy or shared
gateway may affect what the site sees. The desktop normalizes the address
without verifying it independently, inferring a country, making another
request or saving the address. It omits both extra fields for missing,
duplicate or malformed headers, lists of addresses, ports, brackets,
IPv6 zone IDs and non-2xx replies. The raw header stays out of `headers`.

Omitting `include_exit_ip` or setting it to `false` preserves the usual
response. A non-boolean value returns 400. Requesting the address without
the startup setting returns 403 before contacting the site. Unset the
variable and restart the desktop to revoke this permission.

## Record and compare with the local client

Use `owner-har` on POSIX with the same version of the client and Desktop.
On Windows the CLI supports [saving and replaying a private manifest](#save-and-replay-a-private-manifest)
offline from existing recordings.
[Configure Desktop](#configure-the-desktop) with the script capability,
the [health preset](#named-request-presets) and
`PROXY_WORKBENCH_FETCH_HAR=1` before launch. Start the approved group.
Confirm the port belongs to your trusted Desktop GUI. The client sends
the capability to that loopback listener.

In the client shell set only the same page and group as on Desktop.
Use a directory you own for the recordings. Keep the header file in
its original private directory. Omit `--country DE` in both commands
if the group has no country filter.

~~~sh
export PROXY_WORKBENCH_FETCH_URL='https://owner.example.test/status'
export PROXY_WORKBENCH_FETCH_GROUP='0123456789abcdef'
proxy-workbench owner-har --port 8765 --header-file "$HOME/wba-private/fetch.header" \
  --preset health --country DE --confirm-get --output before.har
~~~

Check the JSON summary and any `Retry-After` on standard error. Wait at
least that many seconds before another request. When ready, authorize
one more signed GET to save a second sample and print the comparison.

~~~sh
proxy-workbench owner-har --port 8765 --header-file "$HOME/wba-private/fetch.header" \
  --preset health --country DE --confirm-get --before before.har --output after.har
~~~

Each `--confirm-get` permits one POST to `127.0.0.1` and at most one
signed GET. The client never retries, follows redirects or reads your
signing key. To compare existing recordings without contacting Desktop,
use [har-compare](#record-one-private-har).

- Exit 0 means the recording succeeded and any comparison is clean.
  Exit 1 saves the HAR for review, including a site refusal, an incomplete
  response or a timing change. The comparison uses the same JSON format
  as `har-compare`.
- Exit 2 means the command failed. Check the message on standard error.
  A connection or file error can happen after the site receives the GET.
  With `--before`, the client checks the earlier file before contact and
  compares scope after the GET. On mismatch it discards the new sample.
  Use [`--repeat`](#repeat-one-recorded-get) to check scope before the GET.
- Use new filenames. The client publishes complete files with mode
  `0600` without overwriting existing entries. Input files must have mode
  `0600` and a single link. Use local paths without symlinks or `..` in
  directories you own that others cannot write to.

## Review HTTP failures offline

To distinguish a refused tunnel from an HTTP failure on your signed
page, use the [local recording setup](#record-and-compare-with-the-local-client)
and add `--diagnostics` for each separately authorized recording. Use a new
filename each time. Stop on refusal and honor the entire `Retry-After`.

~~~sh
proxy-workbench owner-har --port 8765 --header-file "$HOME/wba-private/fetch.header" \
  --preset health --country DE --confirm-get --diagnostics --output first.har
~~~

For a local script, add `"record_har":true,"har_diagnostics":true,"preset":"health"`
to the usual [POST](#call-from-another-local-shell). The mode requires a
named preset, zero retries and the existing HAR permission. Use it alone
without a timeline, repeat, comparison, session, fixture, receipt or IP lookup.
Desktop returns HTTP 200 for a recording, including a confirmed CONNECT
refusal. The client saves a private HAR and exits 1 for a failed recording.

- `source: "proxy"` means the group listener refused CONNECT. No signed
  GET went through. The status is the one the listener returned, which
  can differ from an upstream status. The HAR shows CONNECT with unknown
  header sizes and no TLS phase.
- `source: "service"` means the status arrived inside the verified TLS
  tunnel in response to the GET. Even a 407 or 502 here came through
  that tunnel. Check `diagnosis` and `result` together. A 200 can still
  have a transfer error. Status 0 gives `source: "unknown"` when the GET
  was sent but no final response was available.
- A local Desktop refusal such as HTTP 429 `service_pause`, a changed
  listener or a failed TLS handshake produces no recording. Check standard
  error for the wait. The client makes no automatic retry.

For 429 and 503 the HAR response contains one normalized `Retry-After`
in whole seconds, matching Desktop's HTTP header. It includes a minimum
of 60 seconds and the longest valid wait. The original header values are
discarded. The usual [persistent pause](#wait-after-a-service-refusal)
applies to the service. A CONNECT wait is advisory for the group and does
not change the service's stored deadline. Honor both. The HAR records
`_observedAt` as Desktop's recording time in Unix seconds rounded up.
The start date and URL remain placeholders. No address, password,
session data, signature, cookie, body or other header is saved.

Review one to 100 existing diagnostic HARs in order with Desktop stopped
or running. This command uses only the files and local clock.

~~~sh
proxy-workbench owner-har --review-failures first.har second.har
~~~

`recordings` and `failures` use numbers starting at 1. `changes` lists
differences from the preceding recording in source, status, result and
wait. `remaining_seconds` estimates each source's longest outstanding
wait across **all** recordings. Follow the larger value in `retry_after`.
For example, 90 seconds remaining for the group and 45 for the service
means wait at least 90 seconds. `recorded_pause` is `active`, `elapsed` or
`unobserved`. Later extensions and missing files can change the required
wait. Always follow any longer current instruction. Review never changes
a pause, opens a connection or schedules a request.

Exit 0 means no failures or changes. Exit 1 flags a failure or change,
including a past refusal. Exit 2 means invalid input. Use distinct
original 0600 files with the same page, group, country selection, agent,
key, preset and Desktop comparison key. The diagnostic scope tag checks
compatibility and cannot authenticate edited files. For timing details,
use [har-compare](#record-one-private-har) with two diagnostic HARs.
It treats a switch between CONNECT and GET as a removed and an added request.
For two periods, [compare stability and speed offline](#compare-stability-and-speed-offline).

## Keep a diagnostic journal in Desktop

To collect separate checks in one file, follow the [private client setup](#record-and-compare-with-the-local-client).
Before starting Desktop, enable both permissions in its shell.

~~~sh
export PROXY_WORKBENCH_FETCH_HAR=1
export PROXY_WORKBENCH_FETCH_HAR_MONITOR=1
~~~

In the client shell, start with the same page and group settings as
Desktop. Run the following command once for each check you authorize.
Read the response before deciding whether to make another request.

~~~sh
header="$HOME/wba-private/fetch.header"
proxy-workbench owner-har --port 8765 --header-file "$header" \
  --preset health --country DE --monitor --confirm-get
~~~

By default `--monitor` includes [diagnostics](#review-http-failures-offline).
For approved test JSON, see [Keep verified JSON in Desktop](#keep-verified-json-in-desktop).
The diagnostic option adds one row to Desktop memory and prints the current `monitor_entries`
count. An optional `--output single.har` saves just the new row separately.
Exit 0 means success. Exit 1 includes recorded failures such as an
interrupted response or a refused CONNECT. Honor the full `Retry-After`
even if a file could not be saved. On exit 2, check the journal before
sending anything else. The request may already have reached your service.

Export the current series to a new private 0600 file. You can do this
during a service pause or with the group stopped. Export leaves the
journal intact. Check the saved file before clearing Desktop memory.

~~~sh
proxy-workbench owner-har --port 8765 --header-file "$header" --export-monitor --output morning.har
proxy-workbench owner-har --review-failures morning.har
~~~

Once you have saved all the observations you want to keep, clear the
journal to start a separate series. Coordinate with other authorized
clients because they share this Desktop journal.

~~~sh
proxy-workbench owner-har --port 8765 --header-file "$header" --clear-monitor
~~~

After the last recorded second and any required wait, collect and export
the next series as `evening.har`. [Compare the two files offline](#compare-stability-and-speed-offline).

~~~sh
proxy-workbench owner-har --series-before morning.har --series-after evening.har
~~~

- Only explicit journal requests contribute. Ordinary GETs, standalone
  `--diagnostics`, browser traffic, TLS handshake failures and local
  refusals stay out. No background requests run. The journal keeps the
  same redacted HAR fields as a single diagnostic, including the
  observation second, opaque scope tag and any normalized wait. It
  stores no addresses, bodies, cookies, credentials or signatures.
- Each journal holds up to 100 observations for one page, group, country
  selection, signer and preset. A full journal or a scope mismatch blocks
  a new addition before the GET. Empty exports are refused. Clearing or
  restarting Desktop drops all rows. Neither changes a service pause.
  To disable the feature, unset `PROXY_WORKBENCH_FETCH_HAR_MONITOR`
  and restart Desktop.
- Scripts use the same authenticated `POST /api/fetch`. For one check
  add `"har_monitor":"append"` to a diagnostic request with
  `"record_har":true`, `"har_diagnostics":true` and a named preset. The
  response contains `recording` and `monitor_entries`. For export or
  clear send only `group`, `"record_har":true` and `"har_monitor":"export"`
  or `"har_monitor":"clear"`. These operations return the HAR or the
  `cleared` count without a GET.

## Look up the latest delivery in a private session

Use a session to check which running group listener delivered your last
signed GET to the configured test page. Follow the [local recording setup](#record-and-compare-with-the-local-client)
and export `PROXY_WORKBENCH_FETCH_FEEDBACK=1` before starting Desktop.
Optionally enable [exit tags](#match-an-exit-to-a-receipt) if the service
reports its connection peer. No raw address permission is needed.

Record one GET and keep the session file private. The second command
reads the card on Desktop without contacting the site.

~~~sh
proxy-workbench owner-har --port 8765 --header-file "$HOME/wba-private/fetch.header" \
  --preset health --country DE --confirm-get --output first.har --save-session first.session

proxy-workbench owner-har --port 8765 --header-file "$HOME/wba-private/fetch.header" \
  --session-file first.session
~~~

Check `status`, `bytes` and `expires_in` (remaining seconds). The
`listener_tag` identifies the same listener run within this session.
An optional `exit_tag` describes the address the service reported for
this specific response. A missing, invalid or duplicate header gives
no exit tag. Neither tag identifies an individual upstream proxy or
guarantees that the next request will use the same exit. To identify
the proxy for a specific delivery, enable the separate
[upstream lookup](#identify-the-proxy-for-one-delivery) before recording.

Only if you want another authorized GET, continue with the latest file
and two new filenames. Keep the same page, group, running listener,
country selection, signing configuration and preset.

~~~sh
proxy-workbench owner-har --port 8765 --header-file "$HOME/wba-private/fetch.header" \
  --preset health --country DE --confirm-get --output second.har \
  --session-file first.session --save-session second.session
~~~

- A complete 2xx without a pause creates a card for 120 seconds. Each
  continuation replaces the previous card and starts a fresh interval.
  An older file can still read the latest card with `current:false`
  and exit 1. Only the current file can continue or report.
- Desktop retires the prior card before trying the transfer. A failure,
  refusal or pause leaves no replacement. An available HAR is still saved
  for review with `session_saved:false` and exit 1. On exit 2 check the
  error and pause before proceeding. A file error can leave a HAR alone.
- The new session file contains only a random session key and the delivery
  ID. Both stay out of the HAR, console summary and signed GET. The same
  private file rules apply as for HAR. Keep earlier files private as well.
  Sessions share the 32 most recent live slots with receipts. Eviction,
  Desktop restart or an accepted report invalidates the affected files.
  Use single recordings without timeline, comparison, fixture or repeat flags.

If the latest completed response indicates an availability problem, report
it once using the matching file. This command makes no GET.

~~~sh
proxy-workbench owner-har --port 8765 --header-file "$HOME/wba-private/fetch.header" \
  --session-file second.session --report-unavailable
~~~

Honor the full HTTP `Retry-After`. The [existing pause](#report-an-incomplete-response)
applies to the configured HTTPS origin for at least 300 seconds, including
other pages and groups for that origin in this data folder. Longer service
deadlines remain in effect. Reporting never rotates, replaces or bans a proxy.

### Review a session offline

To find the first failure or a change in the exit seen by your service,
add `--save-receipt FILE` to **each** authorized recording above, starting
with the first one. Use a new private filename each time. For example,
use `--save-receipt first.receipt` with `--save-session first.session`,
then `--save-receipt second.receipt` with the continuation. Enable
[exit tags](#match-an-exit-to-a-receipt) before recording to compare
reported exits. This adds no requests. Existing HARs and session keys
alone cannot reconstruct these receipts.

Read up to 100 receipts in order, even after Desktop has stopped.

~~~sh
proxy-workbench owner-har --review-session first.receipt second.receipt
~~~

If you already reported a problem with `--report-unavailable` and saved
its receipt using `--save-receipt problem.receipt`, append that filename
to the review command. Reporting starts a pause. Reviewing never sends
feedback, reads a capability, contacts Desktop or changes a pause.

- `requests` numbers GETs from 1. `exit_changes` lists the requests where
  the page reported a different normalized address from the preceding
  request. `exit_comparison` is `same`, `changed` or `unknown`. The first
  request, a missing tag, a new 120-second tag window or an unsuccessful
  delivery gives `unknown`. The listener must stay the same throughout.
  This cannot identify an upstream proxy or prove why a request failed.
- `failures` includes non-2xx replies, transfer errors even with status
  200, and the GET you marked unavailable. An accepted report adds
  `feedback` to that row. A failed transfer with a saved HAR, a refusal,
  a pause or feedback ends the series. A Desktop error without a recording
  produces no GET receipt. Always check standard error for `Retry-After`.
- `recorded_pause` is `active`, `elapsed` or `unobserved`. For an active
  wait, `retry_after` estimates seconds left, rounded up using the local
  clock. The files cannot show later pauses or extensions. Always follow
  the longest applicable wait, even if the review shows zero seconds.
- Exit 1 flags an exit change, failure or recorded wait, including one
  that has elapsed. Exit 0 means none of those were recorded. Exit 2
  indicates invalid arguments, unsafe files or an inconsistent sequence.

Use your own originals. Each private 0600 receipt contains the recording
time, result, status, comparison, wait and opaque links between deliveries.
No key, address, URL, tag or body is copied. The links help detect missing
intermediate records, duplicates, reordering and mixed sessions. They cannot
authenticate edited files or detect a missing tail. These files are local
summaries and cannot be submitted as API credentials or feedback receipts.

### Session requests from local scripts

Use the same authenticated loopback `POST /api/fetch` for every operation.
Keep secrets in private request bodies and responses. A session key alone
cannot authorize a POST.

1. Add `"save_session":true` to a `record_har:true` request with a named
   preset. Success wraps the private HAR under `recording`, alongside
   `client_session` and `delivery`. Save the key and `delivery.delivery_id`
   together. A recording without a card retains the usual top-level `log`.
2. Send only `{"client_session":"<key>"}` to read the latest card. Compare
   its `delivery_id` with the one from your recording before acting.
3. To continue, add both `client_session` and `delivery_id` to the request
   from step 1. To report instead, send only
   `{"client_session":"<key>","delivery_id":"<id>","feedback":"unavailable"}`.
   An expired key, mismatched delivery or stale report returns HTTP 403.
   The server accepts neither a caller-supplied route nor a feedback target URL.

For a continuation in step 3 only, optional `"compare_exit":true` requests
`exit_comparison` alongside a successful delivery, using the
[offline review](#review-a-session-offline) rules. It does not enable
exit tagging. The client uses this field when saving a continuation receipt.

### Identify the proxy for one delivery

To let authenticated Desktop and scoped script callers see the exact
upstream address for a private session delivery, also export
`PROXY_WORKBENCH_FETCH_UPSTREAM=1` before starting Desktop. Enable this
only for callers you trust with proxy addresses. Record a session as
[above](#session-requests-from-local-scripts). Within 120 seconds, send
the following JSON to the same authenticated loopback `POST /api/fetch`.
Use both values from that recording or its private `.session` file.

~~~json
{"client_session":"<key>","delivery_id":"<id>","include_upstream":true}
~~~

On POSIX, you can also use the session you saved with `owner-har`.

~~~sh
proxy-workbench owner-har --port 8765 --header-file "$HOME/wba-private/fetch.header" \
  --session-file first.session --include-upstream
~~~

This reads the exact delivery locally without repeating the GET or
reporting a failure. It prints the proxy address to the terminal. Keep
the output private. A superseded or expired file gives exit 2, as does
a missing or ambiguous mapping. Without the flag, the ordinary lookup
still reports whether the file is current and omits the proxy address.

The reply adds an `upstream` field to the delivery card. For example,

~~~json
{"endpoint_id":"cf8535881b9ba264","protocol":"http","host":"192.0.2.24","port":8080}
~~~

`endpoint_id` matches the Workbench endpoint for that protocol, host and
port. After TLS setup, Desktop matches both ends of the open local TCP
connection to the group's CONNECT tunnel for your site. This identifies
the proxy selected by the gateway even with simultaneous connections to
the same page. A service can observe a different exit IP. No service
header or exit IP permission is needed.

The lookup makes no GET and leaves the delivery and service pause unchanged.
Desktop keeps the match in memory with the successful card only. No proxy
credentials, request URL or route details are added to the HAR, session
file, offline receipt or logs. Keep the reply private. A missing permission,
expired session or stale delivery ID returns 403. Missing or ambiguous
tunnel evidence returns 409. A continuation retires the old match. To
disable the lookup, unset the variable and restart Desktop.

### Request route headers on the local HTTP response

Use this with a fixed, approved [signed GET](#configure-the-desktop).
Enable `PROXY_WORKBENCH_FETCH_FEEDBACK=1` and
`PROXY_WORKBENCH_FETCH_UPSTREAM=1` before starting Desktop. To also read
the address reported by the site, enable `PROXY_WORKBENCH_FETCH_EXIT_IP=1`.
Add the following fields to the authenticated HTTP POST to `/api/fetch`.

~~~json
{"request_receipt":true, "route_headers":true, "include_exit_ip":true}
~~~

The desktop response can contain the following private HTTP headers.

| Header | Meaning |
| --- | --- |
| `X-Workbench-Upstream` | Scheme, host and port of the proxy bound to this connection. No credentials. |
| `X-Workbench-Exit-IP` | The single normalized address from the HTTPS service, if available and requested. |

These are local API headers. Workbench never sends them to the site or
adds them to arbitrary browser traffic. Disable header logging and keep
the entire response private. A successful GET and an unambiguous tunnel
match are required. The service may see a different IP from the proxy
endpoint. A missing address cannot be inferred from the other field.
An ambiguous service header, an expired receipt or a missing tunnel match
does not authorize another GET. Use this mode without HAR capture or group
failover. The desktop response body contains the usual receipt, status,
selected content headers and Base64 body.

When a successful response contains your service's known refusal page,
the authenticated client can send a second POST containing only

~~~json
{"receipt":"<receipt from the response>", "feedback":"refused", "pause_upstream":true}
~~~

Enable `PROXY_WORKBENCH_FETCH_ROUTE_FEEDBACK=1` at startup first. The same
[limits and pause](#pause-a-reported-proxy-for-your-own-service) apply to
this report and one from a session. The receipt is single-use and valid
for 120 seconds. No caller-supplied host, port or address is accepted.
For automatic reporting on an exact test fixture match, see
[Playwright and Scrapy](../automation/clients.md#report-a-signed-service-refusal) and
[Crawlee](../automation/crawlee.md#report-a-refusal-for-one-signed-delivery).

### Report from Playwright or Scrapy

For [these refusal reports](../automation/clients.md#report-a-signed-service-refusal),
`known_refusal_digest` is the SHA-256 of an approved nonempty refusal
fixture, expressed as 64 lowercase hexadecimal characters. Use the
response from the [local HTTP request](#request-route-headers-on-the-local-http-response).

In a synchronous Playwright request handler, give the **local Desktop
API response** to the helper. Keep the capability and response out of
traces, caches, queue metadata and shared logs. Use your actual loopback
GUI port and private header file.

```python
from pathlib import Path
from proxy_workbench import clients

options = dict(port=8765, header_file=Path.home() / "wba-private/fetch.header",
               refusal_sha256=known_refusal_digest)
result = clients.report_playwright_refusal(response, **options)
```

In an async Scrapy callback for the same local request, use

```python
async def review(response):
    return await clients.report_scrapy_refusal(response, **options)
```

### Read the service IP alongside the proxy

The gateway can identify the proxy it used. The HTTPS service can
independently report the IP it saw. These addresses can differ. To retain
the service report for one delivery, set `PROXY_WORKBENCH_FETCH_EXIT_IP=1`
in the Desktop shell in addition to the [upstream lookup settings](#identify-the-proxy-for-one-delivery).
Use a service you operate that returns exactly one
[`X-Workbench-Client-IP` header](#optional-exit-ip-reported-by-your-service).

~~~sh
proxy-workbench owner-har --port 8765 --header-file "$HOME/wba-private/fetch.header" \
  --preset health --country DE --confirm-get --output one.har \
  --save-session one.session --remember-exit-ip

proxy-workbench owner-har --port 8765 --header-file "$HOME/wba-private/fetch.header" \
  --session-file one.session --include-upstream --include-exit-ip
~~~

The lookup prints private addresses. You can request just one. Only the
first command sends a signed GET. Use the same owner session and current
delivery ID for lookup within 120 seconds. Omit `--remember-exit-ip` on
any new recording to leave that delivery without a stored address.
Neither the HAR nor the session file contains the IP. No comparison key,
tag or other lookup can recover an address that was never recorded.

For `POST /api/fetch`, set `remember_exit_ip:true` on the session recording
and include the delivery ID when requesting either address.

~~~json
{"client_session":"<key>","delivery_id":"<id>","include_upstream":true,"include_exit_ip":true}
~~~

The response includes the usual delivery card and the fields requested.
An ambiguous, missing or invalid header leaves no address for lookup.
A request for both fields returns no partial answer if either is
unavailable. HTTP 409 indicates missing evidence and HTTP 403 indicates
a stale delivery, expired session or missing permission.

### Pause a reported proxy for your own service

If your approved HTTPS page returned a successful response whose content
indicates refusal, you can stop new attempts through that observed proxy
for the same destination. This requires a session and upstream lookup as
above. Also set `PROXY_WORKBENCH_FETCH_ROUTE_FEEDBACK=1` in the Desktop shell
before startup. Storing or requesting an exit IP is optional.

~~~sh
proxy-workbench owner-har --port 8765 --header-file "$HOME/wba-private/fetch.header" \
  --session-file one.session --report-refused
~~~

For the same local API, submit only the following fields.

~~~json
{"client_session":"<key>","delivery_id":"<id>","feedback":"refused","pause_upstream":true}
~~~

The owner service checks that the recorded listener still exists with
the same identity. It derives the proxy and target from the delivery.
The caller cannot specify a different proxy, URL or duration. A successful
report consumes the receipt and returns `scope: "endpoint_service"`.
Wait for the entire `Retry-After` before trying the page again.

- For 15 minutes the group ports in this Desktop process refuse a new
  connection when the selected proxy and the destination hostname on
  port 443 match the report. HTTP CONNECT returns 403 and SOCKS5 returns
  rule rejection. The gateway does not retry or select a replacement
  on a match. The proxy can still serve other sites.
- Stopping and reopening the group keeps the pause. Existing connections
  remain open. The match covers the observed name, not DNS aliases or an
  IP address used in place of that name. It ends when Desktop exits.
- The [origin pause](#report-an-incomplete-response) on signed reads also
  applies for at least five minutes. A longer service delay still applies.
  An HTTP or TLS error does not by itself produce a successful session
  delivery or authorize a report.

## Repeat one recorded GET

To check the same page again, choose a private HAR made by
[`owner-har`](#record-and-compare-with-the-local-client). Use the same
page and group settings, preset, country selection and trusted Desktop.
Check the service pause first. Authorize one new recording and give it a
new filename.

~~~sh
proxy-workbench owner-har --port 8765 --header-file "$HOME/wba-private/fetch.header" \
  --preset health --country DE --confirm-get --repeat before.har --output repeated.har
~~~

For a [timeline](#save-several-checks-in-one-har), select exactly one row
with `--entry`, counting from 1. For example, to compare the second
measurement of a series with a new one, run

~~~sh
proxy-workbench owner-har --port 8765 --header-file "$HOME/wba-private/fetch.header" \
  --preset health --country DE --confirm-get --repeat run-03.har --entry 2 --output repeated-02.har
~~~

The client validates the full file locally. It accepts only the private
Workbench format and rejects browser HARs, extra fields, headers and
cookies. Omit `--entry` for a single recording. Use `--repeat` on its own
without `--before` or `--timeline`. The output contains one new sample.
The original file stays unchanged.

Only the [scope tag](#record-one-private-har) from the HAR goes into the
authenticated POST, as `repeat_scope`. This field requires `record_har:true`
and 64 lowercase hexadecimal characters. Desktop checks the tag against
its current page, group, requested country, agent, signing key and preset
before opening the tunnel. A mismatch returns HTTP 403 without a GET.
Keep the same Desktop data folder. The tag binds the request settings
but cannot authenticate the recorded measurements. Use your own trusted
originals.

The usual HAR permission, running group and service pauses still apply.
Desktop signs a fresh GET using the configured URL and preset. It never
sends the placeholder URL, imports credentials from the HAR, follows a
redirect or retries. `--port` selects the local GUI. A matching group
does not guarantee the same exit.

Check the JSON comparison for status, transfer result, sizes and timing
changes. It compares two single samples, so each side starts at entry 1.
For a timeline, `repeat_entry` also gives the original row number. The
recordings omit content, so equal sizes cannot establish identical bodies.
The [exit codes](#record-and-compare-with-the-local-client) still apply.

## Compare two approved groups

Use this check for a read-only HTTPS page you operate. Each invocation
authorizes one signed GET. The first uses the primary group. The second
requires the successful first recording and uses the other group once.
Different groups can share an exit.

1. Save both groups before starting either listener. Follow the
   [local recording setup](#record-and-compare-with-the-local-client).
   Keep `PROXY_WORKBENCH_FETCH_GROUP` set to the primary ID in both shells.
   Before starting Desktop, additionally set
   `PROXY_WORKBENCH_FETCH_COMPARE_GROUP=fedcba9876543210` with `export`,
   replacing the example with the second group's distinct ID. This
   authorizes authenticated Desktop users and script clients to compare
   this pair. Ordinary fetches remain limited to the primary group unless
   [failover](#allow-a-second-listener-before-connect) is also authorized
   and requested.
2. Start both groups. Keep them running and leave the configuration
   unchanged until the comparison ends. Supply the same named preset
   and optional country in both commands. If supplied, the country must
   match both group filters. Record the primary sample.

~~~sh
proxy-workbench owner-har --port 8765 --header-file "$HOME/wba-private/fetch.header" \
  --preset health --country DE --compare-group fedcba9876543210 \
  --confirm-get --output primary.har
~~~

3. **Stop** on any refusal, limit, incomplete transfer, error or
   `Retry-After`. Only if the summary shows `"comparison_ready":true`
   and you still have permission, run this second command within 120
   seconds. Use a new output file.

~~~sh
proxy-workbench owner-har --port 8765 --header-file "$HOME/wba-private/fetch.header" \
  --preset health --country DE --compare-group fedcba9876543210 \
  --confirm-get --repeat primary.har --output comparison.har
~~~

Read `group_comparison.primary` and `group_comparison.comparison` for
status, transfer result, received bytes, total milliseconds and wait
until the response headers or failure. `delta_ms` and `wait_delta_ms`
subtract the primary measurement from the second. Positive means slower.
A short failure time does not imply better service. Equal sizes cannot
prove identical content. The [exit codes](#record-and-compare-with-the-local-client)
still apply. Honor all pauses. No further GET runs automatically.

Both private files share a unique [scope tag](#record-one-private-har)
for this pair only. You can compare them again offline with
`proxy-workbench har-compare --domain owner.invalid --before primary.har --after comparison.har`.
This shows the usual changes and phase timings. Keep track of file order
because the files contain no group names or IDs.

Both POSTs use `group` for the primary ID and `compare_group` for the
approved second ID. Only the second POST adds `repeat_scope` and
`repeat_digest` (SHA-256 of the canonical redacted HAR). Desktop keeps
only the first recording's digest, a random nonce and an expiry in memory.
It checks the exact URL, agent, key, preset, country and both running
listeners before sending another freshly signed GET. The client never
executes a HAR or sends its contents to Desktop. Use a single private
recording, without `--timeline`, `--entry` or `--before`.

The next transfer consumes the pending comparison even on connection
failure. A service pause, listener or Desktop restart, or changed
recording also prevents completion. Paired checks honor a retry delay
even on a 2xx response. Unset `PROXY_WORKBENCH_FETCH_COMPARE_GROUP` and
restart Desktop to revoke the additional permission.

### Inspect a signed text response in Chrome DevTools

To see the exact body in **Network → Response**, use a dedicated test
page on your service. Follow [Compare two approved groups](#compare-two-approved-groups)
through setup, including the private script header and HAR permission.
The Desktop client reads only its own signed GET. No browser proxy,
certificate installation or inspection of other programs is involved.

1. After verifying the signature, have your test page return HTTP 200
   with these fields and exactly three ASCII lines, each ending in LF.
   This example has 32 body bytes.

~~~http
Content-Type: text/plain
Content-Length: 32
Cache-Control: no-store
X-Workbench-HAR: text-v1

status=ok
cache=hit
database=up
~~~

Only `Date`, `Server` and `Connection` may accompany these headers.
The three values in order must be `ok` or `degraded`, `hit` or `miss`,
and `up` or `down`. Extra lines, arbitrary text, cookies, compression
and redirects fail the recording. The same approved bytes must match
on both ports. Compute the pin locally from your planned test data.

2. In the Desktop shell, set a plain preset without a marker or User-Agent
   rule. Grant text access for this launch only. Use your own data folder,
   GUI port and previously approved second group ID.

~~~sh
printf 'status=ok\ncache=hit\ndatabase=up\n' | shasum -a 256
export PROXY_WORKBENCH_FETCH_PRESETS='{"status":{"language":"en","accept":"text/plain"}}'
export PROXY_WORKBENCH_FETCH_COMPARE_GROUP=fedcba9876543210
PROXY_WORKBENCH_FETCH_HAR_TEXT_SHA256=ef0e2d4d397864443159de484919a701a7739c4c2d73becca1f5ff561a7b2225 \
  python3 -m proxy_workbench gui --data ./data --port 8765
~~~

3. Start both groups. In the client shell approve one signed GET with
   the same pin. Keep the primary group set as above.

~~~sh
pin=ef0e2d4d397864443159de484919a701a7739c4c2d73becca1f5ff561a7b2225
proxy-workbench owner-har --port 8765 --header-file "$HOME/wba-private/fetch.header" \
  --preset status --compare-group fedcba9876543210 --text-sha256 "$pin" \
  --confirm-get --output primary.har
~~~

4. Only when `comparison_ready` is true and you authorize another GET,
   repeat once through the other group within 120 seconds. Use the
   original private HAR. Desktop checks the digest and both running
   listeners, then signs the request again. Stop on any refusal or
   error and honor the entire `Retry-After`.

~~~sh
proxy-workbench owner-har --port 8765 --header-file "$HOME/wba-private/fetch.header" \
  --preset status --compare-group fedcba9876543210 --text-sha256 "$pin" \
  --confirm-get --repeat primary.har --output comparison.har
~~~

5. Open Chrome on `about:blank`, open DevTools and select **Network →
   Import HAR file**. Choose either file, click **owner.invalid** and
   select **Response**. Verify the three lines above. **Headers** shows
   only selected fields. The Network footer shows **32 B resources**
   for this example. Compare **transferred** with the CLI's
   `transfer_bytes`, which includes even the HTTP fields omitted from
   the file. The URL and start date are placeholders. The file's
   `log.comment` names the group role without revealing the group ID.
   Loading a HAR sends no signed GET. Keep both files private and use
   the originals for offline comparison.

Desktop allows one text pair or [one text exchange](#record-and-review-one-exchange)
per launch across all authorized callers.
The first attempt spends the permission even if the transfer fails.
The next transfer consumes the repeat opportunity. The client sends
`text_sha256` on each authenticated POST. Both sides check the pin and
format. A failed check exits 2 without publishing that sample. A timing
change can produce exit 1 with a valid second file. Ordinary recordings
remain redacted. Text recordings cannot be combined with JSON fixtures,
timelines or delivery sessions.

## Save several checks in one HAR

Use `--timeline` with the [local client](#record-and-compare-with-the-local-client)
to store the UTC time of each check. This reveals when you ran the checks.
Keep the HAR private and use a local viewer. The normal single recording
keeps its placeholder date.

Start a new timeline with one authorized check.

~~~sh
proxy-workbench owner-har --port 8765 --header-file "$HOME/wba-private/fetch.header" \
  --preset health --country DE --confirm-get --timeline --output run-01.har
~~~

Read the result and honor any `Retry-After` before proceeding. When ready
for one more GET, supply the last timeline and a new filename.

~~~sh
proxy-workbench owner-har --port 8765 --header-file "$HOME/wba-private/fetch.header" \
  --preset health --country DE --confirm-get --timeline --before run-01.har --output run-02.har
~~~

`run-02.har` contains both entries in time order. The first file stays
unchanged. To add a third, use `--before run-02.har --output run-03.har`
with the same options. Each invocation authorizes at most one signed
GET. There is no background recording. Start a new series after 100
entries. The client rejects a full timeline, a non-increasing start time
or a single recording made without `--timeline` before sending the POST.

- The JSON summary includes `timeline_entries` and the latest result.
  With `--before`, `comparison_to_previous` compares the last two checks.
  Exit 1 still saves the new timeline. The [scope tag](#record-one-private-har)
  must match the page, group, filter, signing configuration and preset.
  A mismatch can only be detected after the GET and leaves no new file.
  A matching group does not identify a particular exit.
- In your browser's developer tools, open **Network** and import the
  latest HAR 1.2 file. Look for one GET to `https://owner.invalid/` per
  check. Compare status and duration in the waterfall. Each
  `startedDateTime` marks the client's local POST in UTC, to milliseconds.
  The duration and [phase timings](#record-one-private-har) cover only the
  signed transfer. The gap between rows includes your own waiting time.
  The viewer may hide `_result` and `response._receivedBytes`. Check these
  in the file for interrupted 2xx responses. URLs, group IDs, headers,
  cookies and content remain hidden.
- To compare two separate series offline, start each one without
  `--before`, then pass the final files to the following command.

~~~sh
proxy-workbench har-compare --domain owner.invalid --before morning.har --after evening.har
~~~

It matches the first check with the first, the second with the second,
and so on. Extra checks count as added or removed. The report lists
changed rows by entry number and includes phase differences, status,
transfer result and byte counts. Start times and scope tags stay in
the files. Use the original private HARs, since a viewer may drop
custom fields when exporting again.

## Review saved journals in Desktop

Open **Results → Owner HAR journals** on the computer holding your
original, redacted `owner-har` files. Review works with the group stopped,
without a signing key or a configured fetch service.

1. Click **Choose first series**. Select one [exported diagnostic journal](#keep-a-diagnostic-journal-in-desktop),
   one [timeline](#save-several-checks-in-one-har) or an ordered selection of
   [diagnostic recordings](#review-http-failures-offline). Click **View journal**
   to see totals and numbered entries. Check the HTTP status alongside the
   outcome. An interrupted HTTP 200 still counts as a failure.
2. To compare, keep the first selection and click **Choose later series (optional)**.
   Use the same request and recording mode. The second series must start
   after the first ends. Click **Compare series**. The change column shows
   the later value minus the earlier one. A rise from 60% to 75% is +15
   percentage points. Median and P95 use successful transfers only.
   A dash means a measurement is unavailable.
3. In **Failures by source**, compare the entry numbers and the share
   of all checks for each failure. **Proxy (CONNECT)** means the group
   listener refused the tunnel. **Service** means a site response was
   observed. **Unknown** means there was no HTTP status. Open **Earlier
   entries** or **Later entries** for individual outcomes and durations.
4. Click **Clear** to release both selections and the report. Leaving
   Results or changing language also clears the panel.

Each series accepts 1–100 observations, up to 400 KiB for one journal
or timeline and 4 KiB per standalone diagnostic file. Use original files
from a compatible Desktop version. Keep the files private. A browser
selection cannot verify file permissions, provenance or the identity of
the exit. If the picker changes file order, use the ordered CLI lists below.

Desktop sends the selected UTF-8 contents to its authenticated loopback
handler in memory. It sends no filenames or paths, saves no copies and
makes no site requests. Reports omit addresses, timestamps, scope tags,
headers and bodies. Only select redacted recordings of your own service.
For pinned JSON recordings use [Compare verified JSON fields](#compare-verified-json-fields-in-desktop).

## Compare stability and speed offline

To check for a regression, use the final file from each of two
[separate timelines](#save-several-checks-in-one-har). This example allows
a drop of 5 percentage points in success rate and a 20 ms increase in
median duration. A change from 95% to 90% meets the first limit.

~~~sh
proxy-workbench owner-har --series-before morning.har --series-after evening.har \
  --max-success-drop-pp 5 --max-median-rise-ms 20
~~~

To distinguish a refused CONNECT from a service response, supply two
ordered lists of [diagnostic recordings](#review-http-failures-offline).
Either list can be replaced by one [exported Desktop journal](#keep-a-diagnostic-journal-in-desktop).

~~~sh
proxy-workbench owner-har --series-before a1.har a2.har --series-after b1.har b2.har b3.har
~~~

Use 1–100 observations per side. Keep one recording mode and the same
page, group, country selection, agent, signer, preset and Desktop
comparison key throughout. Use original private 0600 files. The last
baseline timestamp must precede the first later timestamp, even with
second-resolution diagnostic times. A timeline and its continuation
overlap. Ordinary single HARs have placeholder dates and cannot establish
order. Scope tags cannot authenticate edited files or identify the exit.

The command reads local files only. It prints JSON without paths, URLs,
timestamps or scope tags. It never contacts Desktop, sends a GET or
changes a pause. For outstanding waits, use `--review-failures` separately.

- `before` and `after` show sample counts, successes, failures and
  `success_pct`. Each recording counts once. A refused CONNECT, redirect
  or interrupted 200 counts as a failure. `success_delta_pp` is the later
  rate minus the baseline in percentage points.
- `failure_types` groups failures by source, HTTP status, transfer result
  and diagnosis. Each group lists entry numbers starting at 1 within each
  series and the change in its share of all checks (`delta_pp`).
- `median_ms` and nearest-rank `p95_ms` use only successful transfers.
  A positive `median_delta_ms` means the later median was slower. Check
  how many successes support each figure, especially in small samples.

Both limits default to zero. Use nonnegative numbers with up to three
decimal places and at most 100 percentage points. The command applies
limits before rounding percentages for display.

| Exit | Meaning |
| --- | --- |
| 0 | Both changes are within limits, including equality. Failures, their types and p95 can still change. |
| 1 | A limit was exceeded, or at least one series had no successful transfers. Check `review_reasons`. Missing timings and their delta are `null`. |
| 2 | Invalid, repeated, unordered or incompatible input. No report was produced. |

## Record one private HAR

Before starting the desktop, set `PROXY_WORKBENCH_FETCH_HAR=1` to allow
a recording for the configured page and running group. This applies to
authenticated desktop and scoped script clients. Each recording requires
a new POST with `"record_har":true`. That POST sends **one signed GET**.
The desktop returns a HAR 1.2 document directly and keeps no HAR history.
The steps below produce the default redacted file. For a synthetic page
you can separately [record a verified test response](#record-a-verified-test-response).
It observes only its own transfer. There is no interception, additional
TLS inspection, redirect following, automatic repeat or exit change.

Use the same URL, group, optional country and local header file as above.
For a [named preset](#named-request-presets), include the same
`"preset":"health"` field in both recording requests.
Run this in a private directory with a new filename. The shell sets
owner-only permissions and refuses to overwrite a regular file.

~~~sh
(
  umask 077
  set -C
  curl -q --noproxy '*' --fail --silent --show-error \
    --header "@$HOME/wba-private/fetch.header" \
    --header 'Content-Type: application/json' \
    --data '{"url":"https://owner.example.test/status","group":"0123456789abcdef","country":"DE","record_har":true}' \
    http://127.0.0.1:8765/api/fetch > before.har
)
~~~

Check that curl succeeded before opening the file. A failed command can
leave an empty or partial file. A recording has one entry and at most
4096 bytes. Omitting `record_har` or setting it to `false` keeps the
usual response with the body. A non-boolean value, positive retries or
`include_exit_ip: true` with recording returns 400. Recording without the
startup permission returns 403. Unset the variable and restart to revoke it.

- HTTP 200 from the desktop means it recorded the transfer. Read
  `log.entries[0]._result` and `response.status` together. Results include
  `success`, `redirect`, `http_error`, `other_status` and transfer errors
  such as `timeout` or `too_large`. A 2xx response can still have an
  incomplete body. Status 0 means the client did not receive a valid
  final header block after sending the GET. A failure before sending the
  GET or a changed group returns the usual error without a recording.
  The separate [diagnostic mode](#review-http-failures-offline) can also
  record an explicit HTTP refusal of CONNECT.
  Service pauses still apply.
- Timings are in milliseconds. `connect` includes the connection to the
  group, tunnel setup and TLS handshake. `ssl` measures that handshake
  separately within `connect`. `send` measures the signed GET write,
  `wait` ends at complete response headers or failure and `receive`
  covers body processing until completion or stop. DNS and queue time
  are unavailable. The readiness check and signing are outside the sample.
- The request header size includes its request line. For the response,
  `headersSize` counts HTTP/1.x bytes through the final blank line,
  including status lines, original whitespace and any interim responses.
  `_transferSize` counts all bytes the client read for that response,
  including the headers, chunk framing and trailers. Both measurements
  come from this GET's own stream after TLS. They exclude the tunnel
  handshake, TLS records and network overhead.
- `response._receivedBytes` counts payload bytes processed, including
  partial data before an interruption. Only a successful transfer has a
  known `bodySize`. The client skips refusal bodies. Bytes already
  buffered with the headers still count toward `_transferSize`. On an
  error this is the amount read before stopping, even if the server
  advertised more. Check `_result` before using any count as a full size.
- In `owner-har` summaries and changed rows from `har-compare`, compare
  `response_header_bytes`, `transfer_bytes` and `received_bytes` separately.
  Unknown sizes are −1. Older recordings or transports without counters
  omit `_transferSize` and report both new metrics as −1. Record again
  before relying on the Chrome transfer total for those files.
- The URL and start date are fixed placeholders. No original addresses,
  paths, credentials, IDs, headers, cookies, signatures or bodies appear.
  Keep files private because status, sizes and durations remain visible.

To compare two separately authorized recordings of the same page, save
the later one as `after.har` and run the [offline comparison](redirect-report.md#before-and-after-a-network-change).

~~~sh
proxy-workbench har-compare --domain owner.invalid --before before.har --after after.har
~~~

The command needs only the two files and the placeholder domain. It checks
`log._workbenchOwnerScope`, an opaque HMAC tag shared by recordings with
the same page, group ID, requested country (including omission), agent,
signing key and preset name and values. It reveals whether these match.
No preset values or names are copied to the HAR. The tag is excluded from
the comparison report. It cannot verify file integrity or the actual exit.

The desktop creates a random comparison key at `.owner-fetch/har-key`
in the data folder on the first recording attempt. Keep this file private
(mode `0600`) and in place across restarts. Unsafe storage returns 502
`har_unavailable` before connecting. Changing the key or data folder
prevents matching earlier recordings. Older recordings without the tag
must be made again. Mismatches return exit 2 without a report.

Check status, timings, transfer result and byte counts together. An
interrupted 200 response counts as a failure. Redirect destinations are
omitted, so a recorded redirect appears as `missing_location`. A timing
change alone can produce exit 1.

## Record and review one exchange

Use this mode on your own fixed test page to see one bodyless GET, the
exact approved response, the selected tunnel and the fields removed
from the recording. It observes only the GET that Desktop signs and
sends. Other applications and their TLS connections are unaffected.

1. Follow the [local client setup](#record-and-compare-with-the-local-client)
   and configure the [verified JSON response](#record-a-verified-test-response).
   Compute the body SHA-256 from the intended test bytes before launch.
   Have the page verify the signature and explicitly allow recording with
   `X-Workbench-HAR: fixture-v1` and `Cache-Control: no-store`. For the
   42-byte JSON example below, set these variables in the Desktop shell.

~~~sh
export PROXY_WORKBENCH_FETCH_HAR=1
export PROXY_WORKBENCH_FETCH_HAR_EXCHANGE=1
export PROXY_WORKBENCH_FETCH_HAR_FIXTURE_SHA256=828d2cfe4381b6da3978da5d7fa07ce1468563861111afa05a4a70dec1327efc
~~~

2. Launch Desktop and start the primary group. In the client shell use
   the same approved page and group and a new filename in a private
   directory. Omit `--country DE` for an unfiltered group.

~~~sh
pin=828d2cfe4381b6da3978da5d7fa07ce1468563861111afa05a4a70dec1327efc
proxy-workbench owner-har --port 8765 --header-file "$HOME/wba-private/fetch.header" \
  --preset health --country DE --confirm-get --exchange --fixture-sha256 "$pin" \
  --output exchange.har
~~~

3. Save the **har_sha256** from the successful summary separately in a
   trusted place. It covers every byte of the new private HAR. For later
   review, supply that original value and the independently approved
   body pin. Desktop can be stopped. No key, token or network is needed.

~~~sh
file_digest='REPLACE_WITH_THE_ORIGINAL_har_sha256'
proxy-workbench owner-har --review-exchange exchange.har "$file_digest" --fixture-sha256 "$pin"
~~~

The offline report shows the request, response including test data,
transfer sizes and timings. The request keeps only Accept, Accept-Language
and Accept-Encoding. The response keeps Content-Type, Content-Length,
X-Workbench-HAR and Cache-Control. `redaction` lists the excluded categories,
the URL and time placeholders and counts of omitted request and final
response headers. Keep the report private along with the 0600 file.

The `route` shows the primary group role, protocol and a private tag for
the upstream observed on this exact live tunnel after TLS. Equal tags
identify the same endpoint within one listener run and request scope.
Restarting the group changes the tag. It cannot establish a public exit IP.
Raw addresses, signing fields, marker and credentials stay out of the HAR.
The file digest detects edits only if you keep the original digest safe.
It does not authenticate the service or the recorder.

For plain text use the [three-line test response](#inspect-a-signed-text-response-in-chrome-devtools),
its `text/plain` preset, `X-Workbench-HAR: text-v1` and
`PROXY_WORKBENCH_FETCH_HAR_TEXT_SHA256`. Use `--text-sha256` with that
body pin in both commands. Only the primary group is needed. Starting
one text exchange uses the text permission for this launch, even on failure.

Each live command authorizes a single GET. The authenticated POST requires
`record_har`, `har_exchange` and `confirm_get` all true and exactly one
approved body pin. Retries, comparisons, journals and sessions cannot be
combined with this mode. Missing tunnel evidence, unexpected headers,
consent or content errors, unsafe files and failed integrity checks exit 2.
Honor any `Retry-After` in full. Unset `PROXY_WORKBENCH_FETCH_HAR_EXCHANGE`
and restart Desktop to revoke the feature.

### Replay one exchange offline

To test your application's response handling, use a private POSIX
`owner-har --exchange` file and the two values saved above. Use the original
`har_sha256` from the recording summary and the SHA-256 of the intended
test body approved before recording. Never derive either from the file
being tested. Each replay repeats the strict exchange checks in memory.
You can stop Desktop and all groups. Replay needs no listener, network,
proxy, signing key or fetch token.

For a test runner that reads files, write the verified body to a **new**
file in a directory you own. Use the same `file_digest` and `pin` as for
`--review-exchange`.

~~~sh
proxy-workbench owner-har --replay-exchange exchange.har "$file_digest" \
  --fixture-sha256 "$pin" --confirm-replay --output response.json
~~~

Exit 0 writes only the original body bytes, including any final newline,
with mode 0600. Standard output reports `kind` (`offline_replay`), `status`,
`content_type`, `bytes` and `body_sha256`. Check the last value against
the approved pin. Exit 2 indicates a rejected operation or file error.
Existing files stay intact. For the three-line text fixture, use
`--text-sha256 "$pin"` and a new file such as `response.txt`.

For Python, pass an HTTPX mock transport to a dedicated test client. Use
the fixed `REPLAY_URL` as your application's test endpoint. This example
uses the shell variables from the CLI example.

~~~sh
HAR_DIGEST="$file_digest" BODY_PIN="$pin" python3 - <<'PY'
import hashlib, os
import httpx
from proxy_workbench.owner_fetch_cli import REPLAY_URL, replay_transport

transport = replay_transport("exchange.har", os.environ["HAR_DIGEST"],
                             fixture_sha256=os.environ["BODY_PIN"], confirm_replay=True)
with httpx.Client(transport=transport, trust_env=False) as client:
    response = client.get(REPLAY_URL)
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    assert hashlib.sha256(response.content).hexdigest() == os.environ["BODY_PIN"]
    print(response.json()["ok"])
PY
~~~

`httpx.AsyncClient` accepts the same transport. For text, supply
`text_sha256`, expect `text/plain` and use `response.content` for exact
bytes. The first attempt consumes the permission, including a rejected
request. Create a fresh transport and confirm again for each test.
Only a bodyless GET to `https://replay.invalid/` is accepted. Use default
client headers or the recorded Accept and Accept-Language. Omit credentials,
cookies, custom headers, query parameters and fragments. Invalid inputs,
request mismatches and reuse raise `ValueError`. Keep the mock as the
client's only transport, without proxy or mount overrides.

The transport never contacts a URL or falls back to a live request.
It returns the verified status, content type and bytes with Content-Length
and Cache-Control. It does not reproduce tunnel timings, verify current
service availability or repeat the signed GET. For a new live measurement,
[record a fresh exchange](#record-and-review-one-exchange) with separate
authorization.

### Inspect saved exchanges in Desktop

1. Open **Results → Inspect saved exchanges**. Choose one original
   `owner-har --exchange` file (up to 4 KiB). Keep the private file
   permissions in place. The browser cannot verify them.
2. Enter the **HAR SHA-256** saved separately from the recording summary.
   Select **JSON** or **text/plain** and enter the **Body SHA-256** from
   the approved test data. Each value needs 64 lowercase hex digits.
   Deriving either value from the file under review defeats that check.
3. Click **Verify and inspect**. Review the placeholder request, status,
   retained headers, exact test body and final line break, byte counts,
   timings, tunnel tag and redactions. TLS is part of connection time.
   The wait ends when the response headers arrive.
4. For a side-by-side comparison, select **Compare with a second exchange**,
   choose the second file, provide its format and both independent digests,
   then click **Verify and compare**. The report marks changed headers and
   compares body bytes. For matching formats it also lists changed fields.
   Before and After follow selection order. Start times are placeholders.
   A different approved body, preset or listener run changes the recording
   scope. Across scopes the route tags cannot establish a change of proxy.
5. Click **Clear** to discard selections, digests and results. Changing
   languages, leaving Results or leaving the page also clears the panel.

The browser checks both SHA-256 values before submitting the contents
and both digests to the authenticated local Desktop handler. Desktop
rechecks each file in memory using the same checks as `--review-exchange`.
If either file fails, neither report appears. No filename or path is sent,
no copy is saved and no GET is repeated. This works with signed GET disabled
and requires no running group, fetch token or signing key.

### Replay and download in Desktop

1. [Verify and inspect one exchange](#inspect-saved-exchanges-in-desktop)
   with the two independently saved SHA-256 values. Review the body and
   make sure your browser will save downloads in a private folder.
2. Choose **Replay offline and download**. Check the content type and byte
   count in the confirmation prompt. Cancel to leave the report open
   without running a replay. Each replay requires fresh confirmation.
3. After confirmation, check the status and your browser downloads.
   Save **response.json** or **response.txt** as a new file. The download
   contains only the verified test body, including any final newline.
   The browser controls file permissions and name conflicts. For enforced
   POSIX 0600 permissions and refusal to replace an existing file, use
   [the CLI](#replay-one-exchange-offline).

Desktop receives the same checked snapshot again over the authenticated
local connection and revalidates both digests and the full HAR. It runs
one GET in memory through the same HTTPX mock as the CLI. No request
goes to the original site, a proxy or a signing service. The browser
checks the returned type, size and SHA-256 before starting a download.
Changing a selection or pin, switching to comparison or clearing the
panel discards the replay option and any pending result. Verify a single
exchange again to restore it.

### Replay one entry from a series

Use 2–32 distinct [saved exchanges](#record-and-review-one-exchange)
from your own service. Each file holds one GET and is at most 4 KiB.
Numbering starts at 1 in the order you add the files. The placeholder
times cannot establish recording order. JSON and text may be mixed.
Keep the original HAR digest and independently approved body digest
for **each** file. A duplicate recording or a failed check anywhere in
the series blocks the replay.

1. In **Results → Inspect saved exchanges**, choose the first HAR and
   fill in its two digests and body format. Leave comparison off.
2. Click **Add exchange to series** for each additional HAR and supply its
   details. **Remove last exchange** undoes the last addition.
3. Click **Verify series**. Check the numbered table, choose **Entry to
   replay** and inspect that response. Click **Replay offline and download**
   and confirm the entry number, format and size. Cancellation keeps the
   series available. Entry 2 downloads as **response-2.json** or **response-2.txt**.
4. Check the entry number, HTTP status and SHA-256 verification in the
   result. Changing the entry discards a pending download. Changing a file
   or digest requires verifying the series again. **Clear** releases the series.

Desktop rechecks the ordered set and selected number on each confirmed
replay. The [single-download privacy and browser file rules](#replay-and-download-in-desktop)
apply. One replay returns only the selected body, with its original line endings.

For the CLI, repeat `--replay-series HAR HAR_SHA256 FORMAT BODY_SHA256`
once per private file. Use `json` or `text` as the format. For example,
with the four trusted values in shell variables, save the second response
to a new private file with Desktop stopped.

~~~sh
proxy-workbench owner-har \
  --replay-series first.har "$first_digest" json "$first_pin" \
  --replay-series second.har "$second_digest" text "$second_pin" \
  --entry 2 --confirm-replay --output response-2.txt
~~~

Exit 0 writes the exact bytes with mode 0600 and adds `entry` (2),
`entries` (2) and `result` (`success`) to the
[offline replay report](#replay-one-exchange-offline). Exit 2 indicates
an invalid selection, missing confirmation, failed verification or file
error. Existing files remain intact. Both interfaces use one in-memory
GET and never contact the recorded service.

### Replay a whole series offline

To test how your application handles a change, outage or recovery, use
the same 2–32 private files and checksums as for [one entry](#replay-one-entry-from-a-series).

#### Desktop

1. Open **Results → Inspect saved exchanges**. Leave comparison off.
   Choose the first HAR, then use **Add exchange to series** for the
   others in playback order. Each file must hold one recording of your
   own service, up to 4 KiB. Check the order and count against your own
   list. Desktop cannot detect a file you never selected.
2. Enter each original **HAR SHA-256**. For **JSON** and **text/plain**,
   also enter the independently approved **Body SHA-256**. Once you have
   added a second entry, you can select **Diagnostic (no body)** for any
   single diagnostic HAR. Its body digest stays disabled. Keep diagnostics
   for the same request in chronological order, even across intervening
   exchanges. Duplicate recordings and journals are rejected.
3. To keep the series for another session, you can now
   [save a manifest](#desktop-manifests) without replaying it.
   To run it now, choose **Replay entire series offline** and confirm the count. Cancel
   to keep the selection without submitting it. The browser checks the
   original bytes, then sends the selected contents and digests to the
   authenticated local Desktop handler. Desktop verifies the entire
   ordered set before running the same in-memory replay as the CLI.
   No site, proxy, signing service or live fetch listener is needed.
4. Read the numbered rows from top to bottom. **Change** compares each
   step with the preceding one. The field column identifies exactly what
   changed, including different bytes of the same length. **Delivered**
   means the mock returned an HTTP response, even for a service error.
   **No response** means a recorded transfer or tunnel failure. See the
   [report details below](#whole-series-cli-and-report).
5. To save a verified test body, choose **Download** on its row. For
   example, **response-3.txt** contains the original text bytes, including
   the final newline if present. The browser rechecks the body SHA-256
   against the selected local copy. No further request is sent. Diagnostic
   rows have no download. Use a private folder and follow the
   [browser file rules](#replay-and-download-in-desktop).

No automatic download occurs. The report excludes contents, filenames,
headers and digests. A failed check blocks all rows and downloads.
Editing a selection, clearing the panel or leaving Results discards the
report and pending results. Confirm again to repeat the run.

#### Whole series CLI and report

On POSIX use `--replay-all --confirm-replay` without `--entry` or `--output`.
Each `--replay-series` adds one step. The entire selection is checked
before the first in-memory GET. No file is written and no URL from a HAR
is requested. To reuse an ordered selection,
[save a private manifest](#save-and-replay-a-private-manifest).

An `--exchange` file always contains a verified HTTP 200 test body. To
include a recorded failure, insert a [single diagnostic HAR](#review-http-failures-offline)
with `diagnostic -`. Use the original file SHA-256 saved separately when
you archived that diagnostic, for example with `shasum -a 256 outage.har`
at recording time. A diagnostic contains no body and accepts no body pin.
Omit that step if you only have pinned exchanges.

~~~sh
proxy-workbench owner-har \
  --replay-series first.har "$first_digest" json "$first_pin" \
  --replay-series outage.har "$outage_digest" diagnostic - \
  --replay-series second.har "$second_digest" text "$second_pin" \
  --replay-all --confirm-replay
~~~

For a service 503 between two exchanges, the `offline_series_replay`
report shows `initial`, `failed`, then `recovered`. Read `entries` in order.

- `entry` starts at 1. `source`, `status` and `result` describe the recording.
  Status 0 means no final response. A proxy status belongs to CONNECT.
- `delivered` says whether HTTPX returned a response. A recorded service
  503 returns a response. A transfer failure or refused tunnel raises an
  HTTPX exception even if a status was recorded. `bytes` is the verified
  body length or `null` for a diagnostic.
- `fields` lists differences from the preceding step. `body` includes
  changes in exact bytes or a switch to or from a diagnostic. The report
  omits contents, headers, URLs, paths, tags and hashes.
- After `initial`, `change` is `missing` if HTTPX stops delivering responses,
  `failed` if a success becomes an HTTP failure, or `recovered` on the next
  successful transfer after a failure. Other steps say `changed` or
  `unchanged`. These comparisons use transfer outcomes and exact recorded
  bytes. They do not interpret values inside a test body.

Exit 0 means the whole replay matched, including any expected failures.
Exit 2 means invalid input or a mismatch. No partial report is printed.
To save a single body separately, use [one exchange](#replay-one-exchange-offline)
with its own confirmation and a new private output file.

For Python, use the same four values per step in a list or tuple. This
example expects a recorded service 503 and checks the recovered text
without printing it.

~~~sh
python3 - "$first_digest" "$first_pin" "$outage_digest" "$second_digest" "$second_pin" <<'PY'
import hashlib, sys
import httpx
from proxy_workbench.owner_fetch_cli import REPLAY_URL, replay_series_transport

_, first_digest, first_pin, outage_digest, second_digest, second_pin = sys.argv
items = [
    ("first.har", first_digest, "json", first_pin),
    ("outage.har", outage_digest, "diagnostic", "-"),
    ("second.har", second_digest, "text", second_pin),
]
transport = replay_series_transport(items, confirm_replay=True)
with httpx.Client(transport=transport, trust_env=False) as client:
    first = client.get(REPLAY_URL)
    assert first.status_code == 200 and hashlib.sha256(first.content).hexdigest() == first_pin
    assert client.get(REPLAY_URL).status_code == 503
    recovered = client.get(REPLAY_URL)
    assert recovered.status_code == 200 and hashlib.sha256(recovered.content).hexdigest() == second_pin
PY
~~~

Use sequential bodyless GETs with default headers and the mock as the
only transport. `httpx.AsyncClient` also works. A diagnostic service
response has an empty body. Catch `httpx.ReadTimeout` for a recorded
timeout, `httpx.ReadError` for another transfer error and `httpx.ProxyError`
for a refused CONNECT. Each such exception consumes one step. A mismatched
request cancels the rest. Invalid inputs, request mismatches and attempts
past the last step raise `ValueError`.

All diagnostic entries must share a scope and follow observation order.
The selection defines playback order. Exchange timestamps are placeholders,
and scope tags cannot establish that different recording modes share an
endpoint. Use your own trusted recordings for the intended scenario.
Playback does not reproduce delays or change any live pause.

#### Save and replay a private manifest

To repeat the same test without retyping the files and pins, put your
2–32 approved original HARs in one local folder. Use regular files you
own, each with one link. Run the commands in that folder.

- **POSIX** requires mode 0700 on the folder and 0600 on each file.
- **Windows** requires a fixed local drive with persistent access control
  lists (ACLs), such as NTFS. In **Properties → Security → Advanced**,
  check the folder and each file, including a manifest copied from
  elsewhere. Your Windows account must own them. Disable inheritance on
  each and keep one explicit **Allow** entry giving your account **Full
  control**. For the folder, apply the entry to **This folder, subfolders
  and files**. The CLI leaves existing permissions unchanged. Avoid
  network or removable drives, junctions and other reparse points,
  reserved device names, short aliases and alternate data streams.

Choose simple names ending in `.har` and a new
name ending in `.json` for the manifest. Before the extension use 1–120
ASCII letters, digits, dots, underscores or hyphens, starting with a
letter or digit. Keep the exact case. Avoid links, subfolders, `..`,
patterns and URLs.

Check the **number and order** against your own approved list. A first
save cannot detect a file you never supplied. Use the original HAR
digests and the separately approved test body pins from the
[whole series example](#whole-series-cli-and-report).

On POSIX, use the following command.

~~~sh
proxy-workbench owner-har \
  --replay-series first.har "$first_digest" json "$first_pin" \
  --replay-series outage.har "$outage_digest" diagnostic - \
  --replay-series second.har "$second_digest" text "$second_pin" \
  --save-manifest scenario.json &&
  shasum -a 256 scenario.json
~~~

In PowerShell, set the same digest and body pin variables from your
approved list and run the following commands.

~~~powershell
proxy-workbench owner-har `
  --replay-series first.har $first_digest json $first_pin `
  --replay-series outage.har $outage_digest diagnostic - `
  --replay-series second.har $second_digest text $second_pin `
  --save-manifest scenario.json
if ($LASTEXITCODE -eq 0) {
    (Get-FileHash -LiteralPath .\scenario.json -Algorithm SHA256).Hash.ToLowerInvariant()
}
~~~

Saving checks every recording before creating the private manifest.
It never overwrites a file or runs a replay. On exit 0, compare the
printed `entries` count and `manifest_sha256` with your expected count
and the independent digest above. Approve the exact selection and store
that digest separately in a trusted place. A checksum detects changes
relative to that approval. It cannot prove who made the files or
authenticate a recording.

The manifest (up to 12 KiB) lists the format, the SHA-256 of each exact
filename and file, and the approved body digest or `-` for a diagnostic.
It contains no filenames, paths, URLs, credentials, headers or bodies.
Keep it private because hashes of predictable values can be guessed.
You can move the folder between POSIX and Windows. Preserve the exact
names and bytes, including line endings, and check permissions on the
destination before replay.

For each run, set `approved_sha256` to the **separately saved** 64 lowercase
hexadecimal digits. Never take this value from the copy being opened.

The same single line works in a POSIX shell and PowerShell.

~~~sh
proxy-workbench owner-har --replay-manifest scenario.json "$approved_sha256" --replay-all --confirm-replay
~~~

The CLI checks the manifest bytes before matching names in that folder.
It reads only the listed recordings and rechecks the full series,
including the 4 KiB per-file limit and diagnostic order, before playback.
Unlisted files never join the series. Exit 0 prints the same
[body-free report](#whole-series-cli-and-report) in saved order. A changed
manifest, renamed or missing recording, failed check or playback mismatch
returns exit 2 without a partial report. To change the selection, save
and approve a new manifest. Both operations work with Desktop stopped.
Windows holds the selected files open against writes and renames until
the operation finishes. If access fails, close editors using the files
and recheck ownership and permissions.

#### Desktop manifests

1. In **Results → Inspect saved exchanges**, prepare your own 2–32 test
   recordings as in [steps 1 and 2](#desktop). Use distinct simple
   `.har` names following the [CLI rules](#save-and-replay-a-private-manifest).
   Verify the count and order against your approved list.
2. Choose **Verify and save manifest**. Desktop verifies every file and
   offers **scenario.json** as a browser download without replaying.
   Check the downloaded file’s SHA-256 against the displayed value and
   keep the approved digest separately. Store the file privately alongside
   the HARs. Browser downloads may change the name or permissions. Before
   using the CLI, check both against the rules above.
3. Choose **Clear** or open the empty panel in a later session. Enter
   **Expected manifest SHA-256** from your separate record (64 lowercase
   hexadecimal digits). Choose **Open manifest and HARs**. In the same
   file picker select the one `.json` manifest (up to 12 KiB) and **all**
   its original `.har` files in any order. A CLI-created manifest works too.
4. Desktop restores the saved order, formats and digests only after checking
   the exact set. Extra files, missing or renamed HARs, duplicate entries
   or keys, changed bytes and invalid recordings block the whole import.
   Check the count. Choose **Replay entire series offline** and confirm
   separately to run it. Cancel leaves the selection ready for inspection.

Only file contents and checksums, including hashes of the exact HAR
basenames, go to the authenticated local Desktop handler. The browser
cannot verify file ownership, permissions or directory membership. It
never searches a directory. Changing the selection discards the previous
verification result. **Clear**, leaving Results and switching language
forget the selection and pending results. Save and approve a new manifest
if you change the series.

## Record a verified test response

Use this option to check the language sent to a diagnostic page and
inspect its exact test JSON alongside the transfer timings. Prepare a
fixed, credential-free test route at your approved URL. Keep the existing
[Desktop and client configuration](#record-and-compare-with-the-local-client),
including HAR permission and a preset with `accept` set to `application/json`.

1. After verifying the signed GET, have the service explicitly allow
   recording with these response headers and HTTP 200. This example body
   is 42 ASCII bytes **including one final LF**.

~~~http
Content-Type: application/json
Content-Length: 42
Cache-Control: no-store
X-Workbench-HAR: fixture-v1

{"ok":true,"database":true,"cache":false}
~~~

Only `Date`, `Server` and `Connection` may accompany these fields. Omit
cookies, redirects, encoding, chunking, and extra fields. Use compact JSON
of at most 128 bytes with a required `ok` and optional `cache`, `database`,
`queue` and `storage`. Each field may occur once and must be a boolean.
No spaces, escapes or extra lines are allowed. A single final LF is
optional and changes the length and digest.

2. Pin the SHA-256 of your **known test bytes** before launching Desktop.
   For the example above, verify it locally and set the matching value.

~~~sh
printf '%s\n' '{"ok":true,"database":true,"cache":false}' | shasum -a 256
export PROXY_WORKBENCH_FETCH_HAR_FIXTURE_SHA256=828d2cfe4381b6da3978da5d7fa07ce1468563861111afa05a4a70dec1327efc
~~~

3. In the client shell, authorize one recording with the same digest.

~~~sh
proxy-workbench owner-har --port 8765 --header-file "$HOME/wba-private/fetch.header" \
  --preset health --country DE --confirm-get --output test.har \
  --fixture-sha256 828d2cfe4381b6da3978da5d7fa07ce1468563861111afa05a4a70dec1327efc
~~~

The CLI adds `fixture_sha256` to the authenticated `record_har:true` POST.
A missing Desktop pin or a mismatch returns 403 before contacting the
site. Desktop checks the service headers and exact body. The client
rechecks the digest, test format and entire HAR layout before publishing
a new private file. A refusal, service pause, transfer error or failed
check exits 2 and saves no sample. Honor any `Retry-After` before another
request. Success means the test bytes matched, even when a flag is false.

Open the file locally. Check `request.headers` for Accept, Accept-Language
and Accept-Encoding, and `response.headers` for Content-Type,
Content-Length and X-Workbench-HAR. The JSON is in `response.content.text`.
The URL and date remain placeholders. No marker, credentials, signing
headers, cookies or addresses are copied. Keep these recordings separate
from timelines, sessions, ordinary `--before`, `--compare-group` and
`--repeat`. Omit `--fixture-sha256` for an ordinary redacted HAR. Unset the
pin and restart Desktop to revoke this extra permission.

### Keep verified JSON in Desktop

Use the [verified response setup](#record-a-verified-test-response) above,
including the exact SHA-256, the named JSON preset and the service's
`X-Workbench-HAR: fixture-v1` consent. To let Desktop retain those
checks in memory, set all three permissions before starting Desktop.

~~~sh
export PROXY_WORKBENCH_FETCH_HAR=1
export PROXY_WORKBENCH_FETCH_HAR_MONITOR=1
export PROXY_WORKBENCH_FETCH_HAR_MONITOR_FIXTURE=1
~~~

In the client shell, use your approved pin. This example uses the 42 bytes
above. Run the first `owner-har` command once per GET you authorize. Add
`--output single.har` to that command to save just the new recording.

~~~sh
header="$HOME/wba-private/fetch.header"
pin=828d2cfe4381b6da3978da5d7fa07ce1468563861111afa05a4a70dec1327efc
proxy-workbench owner-har --port 8765 --header-file "$header" \
  --preset health --country DE --confirm-get --monitor --fixture-sha256 "$pin"

proxy-workbench owner-har --port 8765 --header-file "$header" \
  --export-monitor --fixture-sha256 "$pin" --output first.har
~~~

Only complete, verified HTTP 200 responses enter this journal. A missing
consent header, an extra cookie, a different body or a failed transfer adds
no row. Honor the full `Retry-After`. Up to 32 rows can share one page,
group, country selection, signing identity, preset and pin. A different
scope or a full journal blocks the GET. Text comparisons retain their
single-pair limit and cannot enter this journal.

Export works with the group stopped or during a pause. The client checks
each row against the pin and fixture layout before writing a new 0600 file.
Inspect `log.entries` locally for the three approved headers on each side,
verified test JSON and timings. To repeat a row while the file has room,
use the [fixture log commands](#keep-and-repeat-several-verified-checks-in-one-har)
with `--repeat-fixture first.har --entry 1`. Desktop authenticates the
previous rows before opening a tunnel. A repeat writes a new file and
leaves the in-memory journal unchanged.

After reviewing the export, clear only the JSON journal with

~~~sh
proxy-workbench owner-har --port 8765 --header-file "$header" \
  --clear-monitor --fixture-sha256 "$pin"
~~~

Export and clear send no GET. Omitting the pin selects the separate
[diagnostic journal](#keep-a-diagnostic-journal-in-desktop). Both journals
are shared by authorized clients and disappear on Desktop restart.
Unset `PROXY_WORKBENCH_FETCH_HAR_MONITOR_FIXTURE` and restart to revoke
JSON retention. These actions leave service pauses in force.

Collect a separate series as `second.har`. If the planned test JSON has
changed, [approve its new pin](#compare-verified-json-fields) before
recording and use that pin as the last argument below. Compare offline with

~~~sh
proxy-workbench owner-har --fixture-before first.har "$pin" --fixture-after second.har "$pin"
~~~

Both logs must contain distinct recordings of the same configured request.
The client checks every row against its file's approved pin. The report
lists changed boolean fields and gives `samples`, `median_ms` and `p95_ms`
for each file. Exit 1 signals field changes, exit 0 means the fields agree,
and exit 2 means validation or comparison failed. Timings alone do not
change the exit code. Offline comparison cannot verify Desktop's HMACs
or establish chronology. Retain the original private files.

For scripts, use authenticated `POST /api/fetch`. Add
`"har_monitor":"append"` to a verified JSON recording request with
`"record_har":true`, `fixture_sha256` and the named preset. Omit
`har_diagnostics`. The response contains `recording` and `monitor_entries`.
For export or clear, send only `group`, `"record_har":true`, `fixture_sha256`
and `har_monitor` set to `export` or `clear`. The response is the complete
fixture HAR or a `cleared` count. An empty export is refused.

### Keep and repeat several verified checks in one HAR

To compare presets on your own test page, use the [verified test response](#record-a-verified-test-response)
setup above. Start Desktop with two JSON presets and the approved pin for
the example body. Start the group. In the client shell, use the same
approved pin and a fresh output filename for each command.

~~~sh
# Desktop shell, before launch
export PROXY_WORKBENCH_FETCH_PRESETS='{"health":{"language":"en","accept":"application/json"},"localized":{"language":"uk","accept":"application/json"}}'

# Client shell
pin=828d2cfe4381b6da3978da5d7fa07ce1468563861111afa05a4a70dec1327efc
proxy-workbench owner-har --port 8765 --header-file "$HOME/wba-private/fetch.header" \
  --country DE --preset health --confirm-get --fixture-sha256 "$pin" \
  --fixture-log --output first.har
~~~

After checking the result, authorize a second GET with the Ukrainian
preset. This command includes the first recording in the new file.

~~~sh
proxy-workbench owner-har --port 8765 --header-file "$HOME/wba-private/fetch.header" \
  --country DE --preset localized --confirm-get --fixture-sha256 "$pin" \
  --append-fixture first.har --output checks.har
~~~

Open `checks.har` locally. In `log.entries`, compare each request's
`Accept-Language`, the verified `response.content.text` and timings.
Entries follow command order. The URL and start dates remain placeholders.
To check the first preset again, choose its row number starting at 1
and explicitly select the original preset.

~~~sh
proxy-workbench owner-har --port 8765 --header-file "$HOME/wba-private/fetch.header" \
  --country DE --preset health --confirm-get --fixture-sha256 "$pin" \
  --repeat-fixture checks.har --entry 1 --output repeated.har
~~~

- Each command permits **one** new GET. Desktop signs it afresh using
  the configured page and preset. The client never loads a target or
  outgoing headers from the HAR. It sends compact proofs for earlier
  entries to Desktop without their bodies. Desktop authenticates their
  order and contents with its private HAR key before opening a tunnel.
  Keep the same data folder, page, group, country selection, agent and
  signing key. A repeat also requires the selected preset name and values.
- To test a planned change to the response, approve the new known bytes
  in both shells as in [Compare verified JSON fields](#compare-verified-json-fields)
  and restart Desktop and the group. Each GET still requires the service's
  explicit recording header. The new file includes all earlier test bodies.
- Exit 0 saves a new private HAR. On repeat, `repeat_entry` identifies the
  selected row and `changes` lists differences in the approved boolean
  fields. Exit 1 saves the HAR with changes for review. `fixture_entries`
  counts all rows, including the latest. Exit 2 saves no new log.
  Honor any `Retry-After` in full. No requests run automatically.
- Each log holds up to 32 entries. Start another with `--fixture-log`
  when full. An earlier unedited file can start a separate continuation.
  Use the private file rules above. Keep these files separate from
  single fixtures, redacted timelines, sessions and group comparisons.

### Compare verified JSON fields

Use two new, separately approved test responses to the **same** signed GET.
Start with `test.har` from the example above. For a second example, have
your service return the following 42 bytes, including the final LF, with
the same recording headers. Verify its digest locally from the intended
test data. Never take the expected pin from an untrusted recording.

~~~sh
printf '%s\n' '{"ok":true,"database":false,"queue":true}' | shasum -a 256
export PROXY_WORKBENCH_FETCH_HAR_FIXTURE_SHA256=a540c87ecfbc1bbbe40a53a7c382e4730d7e92313bf04a21d8ff35ef464b912c
~~~

Restart Desktop with the new pin, the same data folder and the original
page, group, signer and preset. Start the group again. Observe any service
pause. In the client shell, supply the two approved pins and authorize
one more GET.

~~~sh
first=828d2cfe4381b6da3978da5d7fa07ce1468563861111afa05a4a70dec1327efc
second=a540c87ecfbc1bbbe40a53a7c382e4730d7e92313bf04a21d8ff35ef464b912c
proxy-workbench owner-har --port 8765 --header-file "$HOME/wba-private/fetch.header" \
  --preset health --country DE --confirm-get --output changed.har \
  --fixture-before test.har "$first" --fixture-sha256 "$second"
~~~

The client checks the first file before contact. Only the current request
and second pin go to Desktop. The client compares scope after the GET.
On success it saves the second private HAR and prints a JSON report.
To repeat the comparison offline, even after Desktop stops, run only

~~~sh
proxy-workbench owner-har --fixture-before test.har "$first" --fixture-after changed.har "$second"
~~~

- Exit 1 means a field was added, removed or changed. For the example,
  `changes` lists `cache` from false to null, `database` from true to false
  and `queue` from null to true. A null means the field was absent. Only
  the five approved boolean fields can appear. No headers, raw body,
  pins or scope tags appear in the report.
- Exit 0 means the fields agree. `bytes_changed` can still be true when
  field order or a final LF changed. Timings do not affect this result.
- Exit 2 means the command failed. A scope mismatch after a live GET
  discards the new sample. Check both pins, private file permissions and
  scope. Use two distinct original files. The client
  rechecks the entire layout and approved body of each. A new
  `log._workbenchFixtureScope` HMAC matches the same configured request
  across different pins. The original owner scope still includes the pin.
  Older files lacking the new tag cannot be compared this way. The tags
  cannot authenticate edited files or establish which exit delivered them.

### Compare verified JSON fields in Desktop

Open **Results → Compare verified JSON fields** to compare existing
`owner-har` recordings of your own service. The group can stay stopped.
No signing key or fetch setup is needed for review.

1. Click **Choose earlier HAR** and **Choose later HAR**. Use two
   [single recordings](#record-a-verified-test-response) up to 4 KiB
   each or two [exported JSON journals](#keep-verified-json-in-desktop)
   up to 128 KiB and 32 entries each. Keep the same page, group, signer,
   country selection and preset. The two files must have no records in common.
2. Enter each approved response SHA-256 from your known test data as 64
   lowercase hexadecimal digits. Never copy a digest from an untrusted HAR.
   Desktop checks every entry against the digest for that file. Each
   journal must contain one request configuration and one approved body.
   Mixed presets and mixed bodies in a single journal are rejected.
3. For journals, select an **Entry** on each side, numbered from 1 in
   file order. Click **Compare JSON fields**. The report shows added,
   removed and changed boolean fields. **Absent** means the field was
   missing. For the example above, `database` changes from true to false,
   `cache` disappears and `queue` appears. A change only to field order
   or the final line break is reported separately. Check the selected
   transfer times and, for journals, the median and P95 across all entries.
4. Click **Clear** to release both selections, digests and the report.
   Leaving Results or changing language also clears them. Original files
   remain unchanged.

Desktop passes the contents and digests to its authenticated loopback
handler in memory. It sends no filenames or paths, writes no copies and
makes no requests to your service. The report omits raw bodies, headers,
digests and scope tags. Keep original private files. Browser selection
cannot verify permissions, and offline comparison cannot authenticate
the HMACs or establish recording order.

### Recheck one GET through the second group

Use **Results → Recheck one GET through the second group** for one live
comparison against a recent verified JSON journal from your own service.

1. Set up the [verified JSON response](#record-a-verified-test-response)
   and two [manual groups](../gateway/group-ports.md) on separate ports with disjoint
   selections of your own checked endpoints. Before starting Desktop set
   `PROXY_WORKBENCH_FETCH_GROUP` to the primary ID and export
   `PROXY_WORKBENCH_FETCH_COMPARE_GROUP` with the second ID. Start both
   groups. Any country chosen for the recording must match both filters.
2. Save an [owner-har fixture log](#keep-and-repeat-several-verified-checks-in-one-har)
   through the primary group or [export a verified monitor journal](#keep-verified-json-in-desktop).
   Keep the original private file. Leave both listeners running.
3. In Results click **Choose JSON journal**, select the saved file
   (up to 128 KiB and 32 entries) and choose **Entry**, numbered from 1.
   Click **Recheck selected GET** and confirm that single request. Cancel
   to leave the service untouched. Each entry allows one attempt within
   two minutes of its original GET. Opening a file never renews this time.
4. Compare status, body size, transfer duration and wait for response
   headers. A positive time change means the second transfer took longer.
   Success requires both responses to match the same approved JSON bytes
   and the service to allow recording. A mismatch or missing consent fails
   verification. Observe any reported pause in full.

Desktop checks the whole file and the selected entry against recent
in-memory records before connecting. It uses the configured page, signer,
original preset and country selection for a freshly signed GET through
the approved second group. No request data from the file is sent to the
service. The comparison never retries or writes a new recording. Different
groups do not establish different public exit IPs.

Only the last 32 eligible journal records are retained for this check.
Restarting Desktop or either listener, clearing the source monitor,
changing the request scope or revoking approval invalidates the affected
records. A pause on either listener or the service blocks the check.
To revoke comparisons, unset `PROXY_WORKBENCH_FETCH_COMPARE_GROUP` and
restart Desktop. **Clear**, a language change or leaving Results discards
the local selection and report. It cannot recall a GET already sent.

## Read the response

With recording off, an HTTP 200 envelope reports the **site** status separately.

~~~json
{"status":200,"headers":{"content-type":"text/plain"},"bytes":2,"body_base64":"T0s="}
~~~

Successful bodies are limited to 262144 bytes. Decode as untrusted bytes.
Only a single printable Content-Type and Content-Language can be returned.
Partial, compressed, oversized and truncated responses fail. The request
does not follow redirects, forward caller credentials, execute page code or
automatically switch addresses after a refusal. Non-2xx replies return
only the site status with empty headers and body. The signed transfer has an
eight-second deadline after a separate local readiness check.

## Wait after a service refusal

You can also [report a problem with one response](#report-an-incomplete-response). A client report can extend a pause. It cannot shorten a deadline already returned by the service.

If the site returns 429 or 503, wait at least 60 seconds. The desktop
uses the latest valid `Retry-After` deadline, accepting delays in seconds
and HTTP dates even when a proxy combines fields on one line. An interrupted
body or a malformed field cannot cancel a valid pause.

Read the desktop's **HTTP response header** `Retry-After`. It gives the
wait in whole seconds, rounded up. It accompanies the initial HTTP 200
report of the site's refusal, including a HAR, and any local HTTP 429
with `{"code":"service_pause"}` while the pause lasts. A local refusal
opens no tunnel. Nothing runs automatically when the wait ends.

The pause survives a desktop restart with the same data folder. It
applies to the HTTPS origin, so changing the page, group, key or exit
does not clear it. Other origins and data folders have independent
deadlines. The private `.owner-fetch` directory in the data folder stores
a hash of the origin as the filename and an absolute expiry time as its
contents. It stores no URL, exit IP, credentials or response headers.
Keep the system clock accurate across restarts.

Before sending a GET or accepting a report, Desktop reserves a private
file named with the same hash and a `.pending` suffix. A busy reservation
returns HTTP 409. Wait for the first operation to finish and follow its
`Retry-After`. Desktop saves a new deadline in the reservation before
updating the main file. If that update fails, the next request, even
after restart, recovers the later of the two deadlines.

### Recover from a storage error

HTTP 503 with `{"code":"pause_unavailable"}` means the pause could not
be read or saved safely. A failed reservation prevents contact. A later
failure can happen **after** the site received the GET.

1. Stop requests. Honor any `Retry-After` in full, even after restart.
   For example, if it is `195`, wait at least 195 seconds before manually
   requesting the page again. A new HTTP 429 gives the remaining wait.
2. Check free space and owner-only permissions (0700 for `.owner-fetch`,
   0600 for its files). Use the same data folder. Leave a complete
   deadline in place for automatic recovery.
3. If Desktop stopped during the request or even the reservation could
   not store a deadline, the file can contain only `?` or incomplete
   data. Desktop blocks requests with HTTP 503. A missing `Retry-After`
   gives no safe restart time. Confirm the full wait with the service
   owner and wait for it to expire. Only then, with Desktop stopped,
   move the incomplete `.pending` file for that origin aside and restart.
   Keep the main deadline file. If unsure, leave the block in place.

| Desktop response | Meaning |
| --- | --- |
| 400 / 413 | Invalid JSON, unsupported fields, retries or excessive request size |
| 403 / 404 | Authentication or scope refused, or feature disabled |
| 409 | Busy, stopped, changed or mismatched group |
| 429 | Local service pause, no request sent |
| 502 / 503 / 504 | Transfer failed, signing key or pause storage unavailable, or timeout |

## Report an incomplete response

A local script might receive a complete HTTP 200 response that does not
contain the expected data. To let that script pause further requests,
the owner must set `PROXY_WORKBENCH_FETCH_FEEDBACK=1` before starting
Desktop. Keep the existing URL, group, signing key and caller authentication.
This setting is off by default. It affects only the signed GET service.

1. Add `"request_receipt":true` to an ordinary `POST /api/fetch` for the
   authorized page. Do not combine it with HAR recording. A completed
   response without a service pause includes a private `receipt`.
2. Within 120 seconds, use the same authenticated endpoint to report one
   of `refused`, `incomplete` or `unavailable`. Send these two fields and
   optionally [request diagnostics](#check-the-reported-route).

~~~json
{"feedback":"incomplete","receipt":"REPLACE_WITH_THE_RETURNED_VALUE"}
~~~

3. Stop sending requests for at least the number of seconds in the
   response's `Retry-After` header. The JSON body contains `paused: true`
   and `retry_after`. The usual delay is 300 seconds. A longer existing
   service deadline still applies. Timed limits include other pages and
   groups for the same HTTPS origin in this working directory.

Workbench keeps up to 32 live receipt hashes in memory, each with its
expiration, scope digest, listener digest when available, site status,
the observed endpoint if you requested route headers and an [optional exit tag](#match-an-exit-to-a-receipt).
A successful report invalidates all outstanding receipts and sessions. They cannot
be used after restart. A receipt does not replace caller authentication.
A report never issues another GET, selects a different address, changes
the pool or discloses an upstream credential. The stored pause follows
the same rules as [a service refusal](#wait-after-a-service-refusal).

### Check the reported route

Add `"diagnostics":true` to the **report** sent to `POST /api/fetch`.
Use it only to report a real problem. It consumes the receipt and starts
the same pause as a report without diagnostics.

~~~json
{"feedback":"incomplete","receipt":"REPLACE_WITH_THE_RETURNED_VALUE","diagnostics":true}
~~~

For example, the third incomplete report for this route can return

~~~json
{
  "paused": true,
  "retry_after": 900,
  "diagnostics": {
    "scope": "group_listener",
    "status": 200,
    "feedback": "incomplete",
    "window_seconds": 1800,
    "reports": {"incomplete": 3, "refused": 0, "unavailable": 0},
    "interrupted_reads": 1,
    "listener_retry_after": 900
  }
}
~~~

- `status` belongs to the response that issued this receipt. `reports`
  counts accepted client reports including this one, even when earlier
  reports omitted diagnostics. `interrupted_reads` counts separately
  observed failures while reading the body of a 2xx response,
  including truncation and timeouts. Only requests with
  `request_receipt:true` contribute to the interrupted read count. A failed transfer issues no receipt.
- Counts cover the last 30 minutes for the same HTTPS origin and the
  same run of the approved group listener. Desktop keeps at most 32
  reports and 32 interrupted reads in memory across listeners. A late
  report stays with the original listener. These counts cannot establish
  the exit address or cause of a failure. With no verified listener
  identity, diagnostics contain only `scope:"unknown"`, status and feedback.
- Three or more `incomplete` reports in that window pause this listener
  for that origin for 900 seconds from the latest incomplete report.
  The rule applies with feedback enabled even if diagnostics are omitted.
  It covers ordinary GETs and recordings, regardless of preset or country
  field. Interrupted reads alone do not trigger this additional pause.
- Follow the **HTTP Retry-After** for the longer of the two waits.
  The 300-second minimum and longer service deadlines still apply to
  every listener. Only that origin-wide deadline persists on disk.
  A new listener has separate counts. Restarting Desktop clears local
  diagnostics. No URL, address, raw listener ID, receipt, credential
  or content is kept in the diagnostic history or returned in the report.

### Match an exit to a receipt

To compare the addresses your service saw on two signed requests without
revealing them to local callers, configure the page to send one
[`X-Workbench-Client-IP` header](#optional-exit-ip-reported-by-your-service)
from its connection peer. Disable caching and keep the address out of the
body and other returned headers. Before starting Desktop, set

~~~sh
export PROXY_WORKBENCH_FETCH_FEEDBACK=1
export PROXY_WORKBENCH_FETCH_EXIT_TAG=1
unset PROXY_WORKBENCH_FETCH_EXIT_IP
~~~

For either authenticated caller, add `"request_receipt":true` to the usual
POST. On a complete 2xx response with a valid address and a verified
listener, the result includes two fields alongside `receipt`.

~~~json
{
  "exit_tag": "c1b759607b3b0d7b6ac338033aafece6",
  "exit_tag_source": "response_header:x-workbench-client-ip"
}
~~~

If you report an issue, send only the receipt, feedback and
`"diagnostics":true` as [above](#check-the-reported-route). The two fields
in `diagnostics` match the original response even if another request used
a different exit or the listener restarted. The caller cannot supply a
tag. Missing, invalid or duplicate headers and non-2xx responses yield
no tag. A failed transfer or a service pause yields no receipt.

- Matching tags mean the page reported the same normalized IP within
  one listener run and comparison window. The site may see a shared
  address or reverse proxy. Desktop cannot independently verify its
  report or identify an individual proxy behind that address.
- Desktop uses an in-memory HMAC key for a 120-second window starting
  with the first tag. The next window uses a fresh key. After a window
  change or restart, even the same address gets a different tag. Each
  receipt retains its original 120-second reporting deadline.
- Tags stay out of the diagnostic history, HAR and saved pause. Counts
  and additional waits still apply to the listener as a whole. Always
  honor the full HTTP `Retry-After`. Enabling tags makes no extra requests
  and grants no permission to read raw IPs. Unset
  `PROXY_WORKBENCH_FETCH_EXIT_TAG` and restart to disable tagging.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
