# Gateway traffic

The pool gateway and the [private gateway](../proxies/personal.md) keep separate
counters in memory. Restarting a listener resets its totals. Stopping it
clears the recent activity log.

## Inspect or close a live connection

Open **Rotating Gateway → Active connections → Show connections**.
Select the pool gateway, private gateway or an active group port. Refresh
manually or enable five-second updates. Updates wait while a connection
action has keyboard focus. Close a row and confirm to stop just that relay.
Hiding the tab clears the list and stops refreshes.

The local desktop route is `POST /api/gateway/connections` with the GUI
session token. Request `{"action":"groups"}` for the active group menu.
Use `{"action":"list","gateway":"pool"}` for the shared listener, or set
`gateway` to `private` or `group`. For a group, also send its `group_id`.
To close a row, keep the same listener selection and send `action` set to
`close`, the row’s `id` and `confirm` set to true. A stale selection returns
`closed: false`. Refresh after a timeout before deciding whether to try again.

The local GUI can request a snapshot of open relays from a listener. Each
row shows the client protocol (`http`, `connect` or `socks5`), destination
host and port, elapsed milliseconds and bytes transferred in each direction.
The host comes from the proxy request. Ambiguous names are withheld.
The gateway does not inspect TLS contents.

Enable **Show local client apps** to add an application column. The desktop
checks the client side of each active loopback TCP pair for the current
OS user. The lookup is off by default. It runs only on a requested refresh
while that option is selected. Closing or hiding the panel resets the option.
A dash indicates no unambiguous name was available. The name is a display
hint. It does not authenticate the client or affect access decisions.

On macOS this uses a bounded query to the system `lsof` tool. On Linux
the lookup uses the kernel TCP tables and socket descriptors of the current
user in `/proc`. Other platforms still show the ordinary connection details.
Only a short application name is returned. The local GUI uses the same
authenticated endpoint with `action` set to `applications`. The usual
`list` action omits this field and performs no process lookup. A relay
closed during lookup is removed before the response is sent.

When a group policy matched, `rule` describes an exact name or address,
a domain suffix or a CIDR range. Otherwise the field is empty. The pool
listener can show the selected upstream endpoint without credentials.
Private listeners always hide the upstream. The endpoint does not establish
which public IP the destination sees.

Each relay gets a random ID that expires with the connection. Closing one
ID ends that relay and releases its slot. Transferred bytes remain charged.
If one side of a CONNECT or SOCKS5 tunnel finishes sending, the other
can still send data. The tunnel keeps its slot until both directions
finish, an error interrupts the transfer or the gateway closes it.
An application can reconnect and receive a new ID. Refresh the list if a
connection disappears or the two-second control deadline expires.

The live list exists only in listener memory. Finished relays leave no
destination or connection ID in the activity log. The regular traffic
snapshot, public status, Prometheus metrics and exports omit the live list.

### Preview a destination on a running group

Select a running group in **Active connections**. Enter a domain or IP
address and choose **Preview decision** or press Enter. Press Escape to
clear the input and result. The preview evaluates the [access rules](route-policy.md)
already installed on that port. The pool and private gateways have no
group rules to preview.

The answer names the selected group and port. It shows the first matching
rule's number and type, or explains why the default applies. An installed
policy blocks unmatched destinations. A group without an operator policy allows
destinations except [protected names](route-policy.md#sensitive-sites-on-shared-pools).
A protected destination reports `personal_only` without recording the name.
The operator's local listener state counts these refusals under
`personal_only_refusals`. An allow decision does not guarantee a free
upstream or remaining traffic budget. The preview does no DNS lookup,
does not contact the destination and never picks a proxy.

The local GUI sends the address in a session-authenticated POST to
`/api/gateway/connections` with `action` set to `preview`, `gateway` set to
`group`, the selected `group_id`, its temporary `binding` and the `target`.
The response contains the decision only. A stopped or restarted listener
invalidates the binding, even on the same port. Refresh the menu before
trying again. The form clears the address on submission and discards late
answers after edits, group changes or leaving the panel.

## Public proxy quarantine

The public gateway and [group ports](group-ports.md) check recent local
measurements when refreshing the active publication. Three consecutive
confirmed proxy failures pause new use of that address for 15 minutes
from the latest failure. Further confirmed failures double the pause up
to six hours. The history covers seven days. Only comparable anonymous
checks from the same collection, profile revision and network count.
Target errors, ambiguous failures and interrupted checks without a
decisive proxy refusal cannot establish a failure streak.

The pause ends on refresh after its deadline or when the next history
read finds a confirmed success. A strict session waits for its original
address. Failover can choose another eligible address. The fallback that
can reuse a resting proxy cannot bypass quarantine. Existing relays may
finish. Removing a pause leaves the denylist, publication freshness and
group restrictions in force. The private gateway has separate rules.

The gateway's `/status` and the desktop group list expose three fields.

| Field | Meaning |
| --- | --- |
| `quarantined` | Number of otherwise matching published rows withheld by a history pause after denylist exclusions. Zero by itself makes no claim about history coverage. |
| `quarantine_state` | `checked` after a comparable read, `unavailable` without a usable snapshot, or `not_applicable` for a listener outside the public check. |
| `quarantine_checked_at` | Unix seconds of the last successful history read for this publication, or `null` if there was none. |

Listeners sharing a data folder reuse a read-only history snapshot for
two seconds. A new publication or scope triggers a fresh lookup. Selection
uses memory only, so a client can still see the previous decision while
a refresh is pending. An unavailable database leaves known pauses in place
until their deadlines for the same publication. A standalone export can
still be used without creating a database. The gateway makes no new test
requests and never includes observation details in the quarantine fields.

## What the counters measure

| Field | Meaning |
| --- | --- |
| `requests` | One accepted HTTP forwarding request, CONNECT tunnel or SOCKS5 tunnel, including a request that could not get an upstream. |
| `errors` | Failed requests, including unavailable upstreams, missing responses and HTTP 4xx or 5xx responses. A target error can count here without reducing the proxy's health score. |
| `bytes_up` | Bytes written to the selected upstream after its handshake. |
| `bytes_down` | Bytes received from the upstream and written to the client. |

Traffic updates during a transfer. HTTP counts include the forwarded headers,
body, chunk framing and any interim responses. A tunnel counts all relayed
bytes in both directions. The gateway cannot count individual HTTPS requests
inside it. Local control replies, proxy negotiation, TCP overhead and
retransmissions are excluded. Your provider may meter traffic differently.

The GUI reads `GET /api/gateway/traffic` using its session token. The
`pool` and `private` entries are null for inactive listeners. Each running
listener reports the following fields.

- `total` covers the lifetime of the listener.
- `dns_diagnostics` counts client targets by `hostname`, `ipv4` and `ipv6`.
  The `by_protocol` breakdown separates `http`, `connect` and `socks5`.
  Each completed successful relay counts once, including a granted tunnel
  closed without sending data. Active relays, ambiguous targets, errors,
  stopped transfers, local cache hits and control requests are excluded.
  The gateway keeps only aggregate counts for this diagnostic. It performs
  no DNS probe and adds no targets or credentials to traffic history.
  A client can request an IP directly. Seeing an IP alone cannot establish
  a DNS leak, and seeing only names cannot rule one out. If you expected
  the gateway to receive names, check your client's DNS settings. For
  clients that support it, use `socks5h://` to send names over SOCKS5.
- `filtered_http_requests` counts plain HTTP requests where the gateway
  removed a Cookie or Authorization field because the upstream had no
  authenticated credentials. A request counts once, even when several
  fields occur in both the headers and chunked trailers. The gateway logs
  one warning when it removes the first field. This count records filtering
  even if delivery later fails. It resets when the listener restarts.
  Open the Gateway traffic panel or refresh it to see the count and reason
  when it is positive. Only the authenticated GUI traffic endpoint includes
  this listener-wide count. It adds no field names, values, destinations or
  per-request markers to the traffic history or Prometheus metrics.
  CONNECT tunnels stay opaque. Use HTTPS for sign-in, since plain HTTP
  can also expose data in the URL or body.
- `hour` contains 60 one-minute buckets and `day` contains 24 one-hour
  buckets. The last bucket is still open. Each `at` is the bucket's start
  in Unix seconds. Requests count when they start, bytes as they flow and
  errors when requests end.
- `proxies` gives per-address counters for the pool. A failed connection
  followed by a successful retry counts against both addresses and only
  once in `total.requests`. After 2,048 addresses, new ones share an
  `other` row. For a private listener, use `total` for the selected account.
  Its proxy table is empty.
- `recent` holds up to 200 finished requests, newest first. Each entry
  contains a timestamp, kind, outcome and byte counts. The log stores
  no page URLs, addresses, headers, credentials or body content.

- `quality` judges recent finished requests. See the next section.

## Destination formats on group ports

In **Rotating Gateway → Group ports**, the **Traffic** column shows each
running port’s hostname, IPv4 and IPv6 totals since its latest start.
The authenticated desktop route `/api/group-ports` returns just these three
counts in each running group’s `dns_diagnostics`. It uses the same completed
relay criteria as the pool gateway. Stopping a port removes its summary.
Restarting it resets its counts, even when the group ID and port are reused.
The counts stay in memory and do not change saved traffic budgets or exports.

## Recent quality

`quality.last_5m` and `quality.last_60m` count the requests that finished in
the last 5 and 60 minutes, to 10-second resolution. Memory is a fixed ring of
360 buckets. The table describes the shared pool. The
[private TCP listener](../proxies/personal-history.md#private-gateway) uses the same
fields but counts only confirmed proxy refusals in `connection` and only
those during setup in `failed_attempts`. A lost route or a silent tunnel
with outgoing data goes into `unknown`. A client leaving the queue goes
into `stopped`. A 407 received through an established SOCKS5 tunnel or a
SOCKS5 destination connection refusal goes into `destination`.

| Field | Meaning |
| --- | --- |
| `ok` | Requests that succeeded. |
| `destination` | The exit worked and relayed an HTTP 4xx or 5xx response, except 407. This also covers a 5xx that the upstream proxy generated because it could not reach the target. |
| `connection` | No exit produced a tunnel, the upstream proxy answered 407, or a tunnel client sent data and received nothing. |
| `unknown` | Failures that the recorded facts cannot attribute. Examples include a forwarded request that timed out or got no answer, a 502 or 504 that the gateway generated itself, a reset after data flowed, and every failed HTTPS tunnel that received data. |
| `empty`, `stopped` | Requests without data and requests stopped by the traffic budget or shutdown. These counts do not affect the verdict. |
| `failed_attempts` | Failed upstream dials, including ones hidden by a successful retry. |

`judged` is `ok + destination + connection + unknown`. `success_rate` is
`ok / judged`. `path_rate` is `(ok + destination) / judged`, because a target's
own refusal shows that the path worked. Unknown failures count against the
path. Both rates are null when nothing was judged.

`status` is derived from `path_rate`.

- `no_data` means no judged requests. `insufficient` means fewer than 5.
- `good` means at least 95% and complete coverage of the window.
  `partial` means the same rate with incomplete coverage.
- `degraded` means at least 80%. `poor` means less than 80%.

`complete` is true when the window has been observed for its full length.
`since` is the Unix time at which observation began. It is the listener start
or the last clock reset. If the wall clock moves by more than 10 seconds
against the monotonic clock, both windows are cleared and `clock_resets` is
incremented. Sleep and manual clock changes are examples. A wall clock moving
back by more than 10 seconds is treated in the same way. A restart, a clock
change or a gap can therefore lose evidence. These events cannot make an
unobserved period look healthy. The windows store only counts, without
addresses, host names, status codes or request identifiers.

## Prometheus

For several running group ports, use the [live group ports Prometheus example](group-metrics.md#live-group-ports). It shows how to scrape each port individually.

Scrape `GET /metrics` directly on the gateway port. The default pool address
is `http://127.0.0.1:8899/metrics`. For a private listener use its temporary
loopback port. The gateway applies the same authentication policy as
`/status`. For a password-protected listener, configure HTTP Basic with
username `metrics` and the gateway password. Keep the password in a protected
file. For example, on a machine where Prometheus and the gateway share
loopback, add this job to your Prometheus configuration.

```yaml
scrape_configs:
  - job_name: proxy_workbench
    metrics_path: /metrics
    basic_auth:
      username: metrics
      password_file: /etc/prometheus/secrets/gateway-password
    static_configs:
      - targets: ["127.0.0.1:8899"]
```

Metrics use the prefix `proxy_workbench_gateway_`. The counters are
`requests_total`, `errors_total`, `bytes_up_total`, `bytes_down_total`,
`connections_total`, `retries_total` and `rejected_total`. The `active`
gauge counts reserved upstream slots. Monitoring connections contribute
to `connections_total` only. Metrics have no address labels or log entries.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
