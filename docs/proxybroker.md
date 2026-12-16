# Migrate a ProxyBroker queue to local Workbench results

Use this adapter with a JSON download of **your own checked endpoints**.
It supports the queue pattern used by scripts that consume `Broker.find()`
or `Broker.grab()`. Both operations read the same local results. They start
no search, checks, listeners, provider clients or background services.

## Prepare the input

In Workbench **Results → Fresh**, filter the table to the personal endpoints
you are authorized to use. Download the current results as JSON without
the optional exit-region fields. Keep this file private. The adapter accepts
the six-field array produced by `exportsvc.render_current_results(rows, "json")`.
For example, one record could look like this:

```json
[
  {
    "proxy": "https://owned.invalid:8443",
    "country": "DE",
    "checked_at": 1800000000,
    "valid_until": 1800000600,
    "latency_ms": 125,
    "min_target_reliability": 1
  }
]
```

The example is synthetic and its timestamps are illustrative. Use a current
export from a trusted source. The file format cannot prove ownership, detect
fabricated timestamps or establish that a previous check is still valid on
a different network. A plain URI list lacks the required measurements.

## Python migration

Replace the import with `from proxy_workbench.proxybroker import Broker`
and pass the explicit file when constructing the broker. Keep the queue
consumer and run it concurrently with the producer.

```python
import asyncio
from proxy_workbench.proxybroker import Broker

async def consume(queue):
    while True:
        proxy = await queue.get()
        try:
            if proxy is None:
                return
            print(proxy.host, proxy.port, proxy.geo.code, proxy.types)
        finally:
            queue.task_done()

async def main():
    queue = asyncio.Queue(maxsize=10)
    broker = Broker(queue, file="my-fresh.json")
    await asyncio.gather(
        broker.find(types=["HTTP", "HTTPS"], countries=["DE", "NL"], limit=10),
        consume(queue),
    )

asyncio.run(main())
```

Each call rereads and validates the whole file. A successful call sends
zero or more immutable `Proxy` objects followed by `None`. Invalid input
signals completion and raises `BrokerError` on the producer. Keep draining a
bounded queue through its sentinel. Use one producer per queue at a time.

`str(proxy)` is a canonical URI, including brackets for IPv6.
`proxy.avg_resp_time` is the recorded latency in seconds, or `None` if
unavailable. `proxy.types` maps the stored scheme to `None` because no
anonymity level is known. `proxy.geo.code` is the endpoint country or
`None`. It does not certify the exit country. `proxy.as_json()` returns
a dictionary with host, port, scheme, country, avg_resp_time, checked_at
and valid_until. Recheck the deadline before using an item held in a queue.

## CLI

```sh
python -m proxy_workbench.proxybroker find --file my-fresh.json --types HTTP HTTPS --countries DE NL --limit 10
python -m proxy_workbench.proxybroker grab --file my-fresh.json -p SOCKS5H -l 5 --json
```

- `-p / --types` accepts space-separated `HTTP`, `HTTPS`, `SOCKS5` and
  `SOCKS5H`. Filtering is case-insensitive and uses the endpoint scheme.
  HTTPS denotes TLS to the proxy. The adapter has no evidence of CONNECT
  support or remote DNS behavior.
- `-c / --countries` accepts space-separated two-letter endpoint country
  codes. Omit a filter to include all matching rows.
- `-l / --limit` defaults to 0 for all eligible results. The first eligible
  occurrence of each canonical URI wins, in file order.
- Output defaults to one URI per line. `--json` or `--format json` returns
  a JSON array. Empty results are successful. Invalid requests exit with
  code 2 and a fixed JSON error on stderr.

## Admission and limits

Use one regular local file, up to 2 MiB and 1,000 records. A malformed
record, duplicate JSON key, extra field, noncanonical URI or embedded
credential rejects the entire file before output. URLs and symbolic links
cannot serve as input. Results need a positive recorded reliability and
`checked_at <= now < valid_until`. Workbench also limits age to 900 seconds
from the observation. Missing or zero reliability, future observations
and expired measurements yield no queue item.

This is a migration subset. Third-party sources, public directory lookup,
network probes, anonymous-level filters, automatic retries, `serve` and
unrecognized options are unavailable. The adapter does not replace an
empty personal selection with a public collection.
