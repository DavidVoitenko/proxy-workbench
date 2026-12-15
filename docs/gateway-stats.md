# Gateway traffic

The pool gateway and the [private gateway](personal.md) keep separate
counters in memory. Restarting a listener resets its totals. Stopping it
clears the recent activity log.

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

## Prometheus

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
