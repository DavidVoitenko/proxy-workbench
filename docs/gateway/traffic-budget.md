# Gateway traffic limits

A gateway listener can enforce one byte allowance across uploads and
downloads. Every connection spends from the same balance. A request using
300 bytes for its forwarded headers and body leaves 700 bytes for responses
and other connections in a 1,000-byte budget.

For a [personal account](../proxies/personal.md), a positive traffic limit in MB
applies to the private gateway by default. Each MB is 1,000,000 bytes.
The listener deducts the account's previously recorded usage at startup
and refuses to start if the allowance is exhausted. An account setting of
zero leaves the private gateway unlimited. This account limit is cumulative.
Group listeners can use daily, monthly or total allowances.

## What happens at the limit

- The gateway forwards at most the remaining bytes, then closes transfers
  sharing the budget, including idle tunnels. An active response can end
  abruptly. Check the outcome before repeating a request that could have
  changed data.
- While the allowance is exhausted, new HTTP and CONNECT requests receive
  HTTP 429. SOCKS5 connections receive reply code 2. The gateway makes no
  further attempt through another upstream. The normal authentication rules
  still apply to local status and metrics requests.
- Daily limits reset at 00:00 UTC. Monthly limits reset at 00:00 UTC on the
  first day of each calendar month. A total limit has no automatic reset.
  After a reset, clients can open new connections.

The limit uses the same bytes as [gateway statistics](gateway-stats.md).
It includes forwarded HTTP headers, body framing and opaque tunnel data.
It excludes proxy handshakes, transport overhead, retransmissions and bytes
already buffered from an upstream but never forwarded. Allow headroom if
your provider bills those bytes. The gateway does not decrypt HTTPS or
inspect content to classify downloads.

## Saving a group allowance

A blank limit allows unlimited traffic. Zero blocks transfers. Stop a group
before editing its settings. Changing a limit or period carries forward the
bytes already charged in the current window. For example, after spending
70 of 100 bytes, raising the limit to 120 leaves 50. Temporarily removing
the limit keeps that charge. Traffic while unlimited is unmetered.
An expired window contributes nothing to the new one.

The manager reserves the balance in `group-ports.json` before starting a
metered port. Across a UTC boundary, it reserves the next allowance just
before forwarding the first bytes, even on an existing connection. An idle
port can cross midnight without consuming the new allowance. Checking its
status does not reserve it either. If the reservation cannot be saved, the
gateway stops the affected transfer. Retry after restoring write access.

If the UTC window changes while the reservation is being saved, the gateway
refuses that write before forwarding any bytes. A new request can reserve
the current window. Viewing a new period or stopping an idle port after
midnight preserves the last actual charge.

The manager saves a UTC boundary called `spent_until` alongside the period,
usage and reservation in the same atomic file replacement. Zero means no
earlier charge is known. When a later allowance replaces a charged window,
the boundary advances to the end of that window. If the clock moves behind
the boundary, the manager and settled group metrics show zero spendable
bytes. The port refuses new transfers, including after an app restart.
Correct the clock before retrying. Once the boundary is reached, the
remaining balance becomes available again. Days or months skipped without
a charge do not grant additional allowances.

The manager reads older schema 1 files without this field. Since their
earlier history is unknown, it uses the start of the saved period as a
conservative boundary. A malformed boundary or inconsistent period blocks
the configuration. Preserve the file and restore a known good backup.
The file is local state. Replacing it with an older copy can also roll back
the recorded counters.

Stopping the port saves both directions together and releases the unused
balance. If saving fails, retry the stop while the app still has the final
counters. After a crash, the exact usage is unknown. The group treats the
old reserved amount as spent until its period expires. Changing the limit
from 100 to 120 after an interrupted session therefore leaves 20 bytes.

## Listener integration

Pass the budget when creating a dedicated listener. This Python example
limits a local listener for the published pool to one decimal gigabyte per
UTC day. Set `data` to an existing Workbench data directory.

```python
from proxy_workbench.gateway import Background
from proxy_workbench.traffic_budget import TrafficBudget

budget = TrafficBudget(1_000_000_000, period="day")
listener = Background(data, host="127.0.0.1", port=0, traffic_budget=budget)
try:
    print(listener.port, budget.snapshot())
finally:
    listener.close()
```

`Gateway`, `gateway.start` and `Background` accept `traffic_budget`.
Omitting it or passing `None` preserves unlimited operation. A budget with
zero bytes permits no transfer. To share an allowance across listeners in
one process, pass the same object to each. The relay measures contiguous
buffers in bytes, including buffers with multi-byte elements.

A custom `reserve_period(start)` callback runs synchronously under the shared
budget lock before the first nonempty write in a later window. It must save
the reservation before returning. Raise `TrafficLimit` or return `False` on
refusal. A normal return of `None` indicates success. Do not call the same
budget from inside the callback.

`budget.snapshot()` and `listener.gateway.traffic_snapshot()["budget"]`
report `limit_bytes`, `used_bytes`, `remaining_bytes`, `exhausted`, `period`,
`period_start` and `reset_at`. Dates are Unix seconds, or `None` for
`period="total"`. The budget object lives in memory. A standalone listener
needs its own persistence policy. To follow the group manager's policy,
save `budget.checkpoint(opening=True)` with a reservation before starting,
and settle with `budget.checkpoint()` only after every listener has stopped.
The checkpoint contains `used_bytes`, `period_start` and `spent_until`.
Restore these fields with the original limit and period, charging the full
reserved amount after an interrupted session. Use the two-argument
`reserve_window(start, spent_until)` callback in place of `reserve_period`
to save the next window and its boundary together before the first write.
Both callbacks follow the same locking and refusal rules.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
