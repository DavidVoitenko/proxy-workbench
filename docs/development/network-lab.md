# Local network lab

## Test an active group in the desktop app

In **Rotating Gateway → Group ports**, start a group with an available
member. Open **Unstable network test**, choose a group and profile and
start the test. Connect a test client to the new loopback port shown in
the panel. Keep other clients on their normal port. A change of profile
closes the old test port. Refresh the selection if another tab changed
the session or restarted the group.

**Stop test** closes the additional listener. Stopping the group also
stops its test session. The desktop never starts a stopped group on your
behalf. It applies delays, limits and connection-level failures in user
space. This does not model packet loss in the operating system.

Choose **3G** or **Weak Wi-Fi** for the group presets below. Before starting,
the panel previews the selected effects. **Custom settings** accepts four
whole numbers. Set any effect to zero to disable it and leave at least one
enabled.

| Effect | Range | Application |
| --- | --- | --- |
| One-way delay | 0–10,000 ms | Each direction |
| Shared speed limit | 0–1,048,576 KiB/s | All test clients and both directions combined |
| Simulated loss | 0–100% | TCP recovery pauses, plus an optional isolated UDP check |
| Disconnect after | 0–9,007,199,254,740,991 bytes | Close each connection when either direction reaches this count |

For example, set just the loss to 10% and transfer 100 KiB through the
test port. On the first connection each direction waits 200 ms before
blocks 10, 20, …, 100. A block here is a logical 1 KiB of the TCP stream.
The first byte triggers the wait, including in an incomplete block. The
schedule advances one slot per admitted connection, so repeated short
requests also encounter pauses. For other percentages the number of waits
in the first N blocks of the first connection is floor(N × percentage / 100).
Actual IP packets and retransmissions are outside the lab's control.
Even at 100% TCP resumes after each wait. Use the byte cutoff for an
interrupted transfer.

The panel distinguishes planned connection resets, stream cuts and
completed recovery pauses. The latter count only after forwarding resumes.
Their total time sums programmed waits in both directions. Editing a
setting leaves the current session intact until **Switch test**. Reconnect
your client to the displayed test port after switching.

While a session with nonzero simulated loss is running, choose **Check UDP
loss locally** to exercise that percentage with the UDP self-check below.
It sends 10–100 test markers in whole cycles with an eight-second budget.
Only the loss percentage carries over. The panel reports received replies,
deliberately skipped replies, the planned loss count and unexpected results.
The check never sends UDP to the group, whose HTTP and SOCKS5 connections
are TCP-only. Stopping or switching the session invalidates pending results.

Use a separate loopback port to test how a client handles a slow proxy or a
truncated TCP stream. Only traffic sent to this port goes through the lab.
The usual gateway port stays available for comparison.

## Compare TCP and UDP with one group profile

Run either command to check the full [integrated group profile](#integrated-group-profiles)
on temporary loopback fixtures, even when every group is stopped.

```sh
python -m proxy_workbench network-lab --compare-check --profile 3g
python -m proxy_workbench network-lab --compare-check --profile poor-wifi
```

The check uses synthetic data on `127.0.0.1`. It never opens a group,
reads its data directory or forwards to a gateway. It rejects port options,
`--group`, `--data` and other check modes. TCP runs first, then UDP, with
a separate 60-second budget each. One JSON report includes both results
even if a socket fails. Repeat the command for the same schedule. Elapsed
times and the amount echoed before a cutoff can vary.

- **TCP** sends a 64 KiB payload per attempt. Under `poor-wifi`, expect
  a cut, two complete echoes, a reset (`failed`) and a complete echo.
  `tcp.attempts` compares each finished attempt against its plan.
  `tcp.echo_bytes` sums bytes returned to the client on those attempts.
  `tcp.counters.bytes_up` and `bytes_down` measure bytes forwarded by
  the lab, including partial transfers. `tcp_recovery_pauses` counts
  completed waits and `tcp_recovery_ms` sums their programmed durations.
  TCP keeps the bytes in order. A cutoff above 64 KiB appears in
  `tcp.untested` because the payload cannot reach it.
- **UDP** uses the same base delay, jitter and loss percentage. Only
  one marker travels at a time, so the lower active speed cap applies.
  TCP connection resets, outage cycles, cutoffs and stream pauses are
  listed in `udp.unsupported` when enabled. The percentage alone determines
  withheld replies. Expect 19 replies to 20 requests for `poor-wifi` and
  49 to 50 for `3g`. `udp.request_bytes` and `udp.reply_bytes` count
  validated markers at their respective receivers. For `poor-wifi` these
  are 420 and 399 bytes. Check `udp.rtt_ms` for delivery timings.
- **Overrides** work as in group mode. With no profile or impairments,
  `3g` applies. Supplying impairments alone builds a custom profile.
  By default UDP runs whole loss cycles covering at least ten attempts.
  `--datagrams` sets an explicit count from 1 to 100. A short run can
  finish before the first planned loss. With TCP-only settings,
  `udp.verdict` is `unavailable` and no markers are sent.
- **Exit codes** are 0 when both checks pass, 1 for `partial` (only
  one passes) or `fail` (neither passes), 2 for invalid options and
  130 on interruption. A pass confirms the observed schedule for this
  run. It does not measure real network packet loss.

## UDP self-check

To reproduce missing UDP replies without starting a gateway, run

```sh
python -m proxy_workbench network-lab --self-check --udp --profile periodic-outage
```

With the default ten attempts, the fixture deliberately withholds replies
4, 5, 9 and 10. Expect six deliveries, four intentional losses and zero
unexpected failures. Repeat the command to reproduce the loss positions
and planned delays. Actual timings depend on scheduling.

For a custom pattern, try seven attempts with every third reply missing.

```sh
python -m proxy_workbench network-lab --self-check --udp --datagrams 7 \
  --outage-cycle 3:1 --delay-ms 20 --jitter-ms 10
```

- `--loss-percent 7` with `--self-check --udp` skips seven replies per
  100 attempts and defaults to 100 attempts. Use either a nonzero loss
  percentage or an outage cycle for UDP. With a shorter run the number
  of skipped replies rounds down.
- `--datagrams` accepts 1–100 attempts. `--outage-cycle N:M` drops the
  last M replies of each N attempts, starting at attempt 1. Use
  `1 <= M < N <= 100`. Set `0:0` to turn off losses while keeping another
  impairment. Only the attempts in the requested run count.
- `3g`, `poor-wifi`, `slow-response` and `periodic-outage` reuse the TCP
  timing settings. Each attempt gets a repeatable extra delay between
  zero and `--jitter-ms`. The client and fixture both wait the planned
  one-way delay before sending. With a rate limit, the wait also includes
  transfer time for a 21-byte marker.
- The lab connects two temporary IPv4 UDP sockets to each other on
  `127.0.0.1`. Each request must match the current session, direction
  and sequence. The fixture emits at most one equal-sized reply. It
  accepts no user payload, destination, gateway port or listening port.
  TCP disconnect and initial reset settings are unavailable in UDP mode.
- The JSON report gives `planned_losses`, `intentional_losses`, `delivered`
  and `unexpected_failures`. Check `attempts` for the expected and observed
  outcome, sequence number, planned one-way `delay_ms` and measured
  `rtt_ms`. The aggregate round-trip times cover successful deliveries.
  No payload, nonce, address or port appears in this report.
- An intentional loss requires a valid request at the fixture and no
  response at the client during a 50 ms observation window. A missing
  request, invalid reply, unexpected delivery or socket error fails the
  check. Attempts left after the 60-second budget also count as failures.
  Exit codes are 0 for an exact match, 1 for an unexpected result and 2
  for invalid options.

This mode models missing replies in a controlled UDP exchange. It cannot
estimate physical network loss or impair UDP traffic from other programs.

## Run a TCP test

1. Start your own isolated HTTP or SOCKS test gateway on `127.0.0.1`. Configure
   it to serve only your local fixtures. The lab passes bytes through, so the
   gateway still decides where requests go. Keep its authentication and
   destination restrictions in place.
2. If the test gateway listens on port 8899, start the lab in a terminal.

   ```sh
   python -m proxy_workbench network-lab --gateway-port 8899 --listen-port 8900 --profile 3g
   ```

3. Point the test client's proxy setting at `127.0.0.1:8900`. Keep the same
   proxy protocol and credentials. Compare against a direct run through
   `127.0.0.1:8899`.
4. Press Ctrl+C to stop the lab and close its connections. A Windows group session also accepts Ctrl+Break. To repeat with a
   cutoff, run the following command and use the local port printed at startup.

   ```sh
   python -m proxy_workbench network-lab --gateway-port 8899 --delay-ms 80 --rate-kib-s 64 --disconnect-after-bytes 4096
   ```

## Settings

| Profile | Added one-way delay | Speed per direction |
| --- | ---: | ---: |
| `3g` | 120 ms | 128 KiB/s |
| `poor-wifi` | 60 ms | 512 KiB/s |

These are repeatable examples. For instance, a short request and reply with
`3g` incur about 240 ms of added delay plus transfer time. Both profiles leave
the cutoff disabled.

- `--gateway-port` is required. It fixes the destination at startup. Use a
  different `--listen-port`, or omit it to let the OS choose a free port.
- `--delay-ms` and `--rate-kib-s` override the profile independently. A zero
  disables that effect. At least one effect must be active. Rate limits apply
  separately to each direction of each TCP connection. Buffering and timer
  resolution can reduce the observed speed.
- `--disconnect-after-bytes N` closes both sides when either direction has
  forwarded N bytes. Each direction starts counting from zero on every new
  connection. The count includes proxy negotiation, headers and TLS records.
  Zero disables the cutoff. The receiving client may observe EOF or a reset.
- `--loss-percent N` (0–100) applies the TCP recovery pauses described
  above. It works alone or with delay, rate limits, cutoffs and resets.
  The self-check compares delivered bytes, timing and pause counts.
  The self-check and group CLI print TCP recovery counters in text only
  when loss is enabled. Group JSON counters remain available at zero loss.

## Fault scenarios

`--profile` also accepts five repeatable fault scenarios. Individual options
override their values in the same way as for the speed profiles.

| Scenario | Effect |
| --- | --- |
| `slow-response` | 1000 ms one-way delay and 64 KiB/s per direction |
| `mid-stream-drop` | The first forwarded connection is cut after 16384 bytes, later ones pass |
| `recover-after-failures` | The first 3 connections are reset before the gateway is contacted, later ones pass |
| `periodic-outage` | Forward 3 connections, reset 2, then repeat. Each forwarded connection adds 40–100 ms one-way delay and limits each direction to 512 KiB/s. |
| `stream-stalls` | Keep TCP connected. Add 30 ms one-way delay, up to 45 ms jitter per 16 KiB, a 180 ms pause before every third block and a 512 KiB/s cap per direction. |

- `--fail-first-connections N` (0..100) resets the first N accepted
  connections without opening a gateway connection. The client observes a
  reset, or EOF where the OS does not support an immediate reset.
- `--disconnect-connections N` (0..100) limits `--disconnect-after-bytes` to the
  first N forwarded connections. Zero keeps the cutoff on every connection.
  Reset connections are not counted.
- `--outage-cycle N:M` resets the last M of every N admitted connections
  after `--fail-first-connections`. Use `1 <= M < N <= 100`. Set `0:0` to
  disable the cycle. With `5:2` and no initial failures, connections 4, 5,
  9 and 10 reset before the gateway is contacted. Already open connections
  are unaffected. These are connection counts, independent of elapsed time.
- `--jitter-ms J` adds a repeatable value from 0 to J milliseconds to the
  base delay. Their sum must be at most 10,000 ms. The connection index
  determines the extra delay. It stays fixed in both directions for that
  connection, independent of how TCP splits the bytes. A new connection
  can have a different delay. Scheduling can change measured timings.
- Counters start at zero with each lab start. Restart the lab to repeat a
  scenario. Connections rejected because the lab is full are not counted.

## Pauses during a single TCP transfer

Choose **Intermittent stream delays** in the desktop app to test a client
that keeps a connection open. Send a transfer larger than 32 KiB through
the test port. The panel refreshes about every five seconds. **Simulated
stalls** shows the pause count and total planned pause time. **Added jitter**
shows the total extra jitter in both directions. Switching away from this
profile hides the counters. Switching back starts them again at zero.

The following self-check needs no running gateway.

```sh
python -m proxy_workbench network-lab --self-check --profile stream-stalls
python -m proxy_workbench network-lab --self-check --profile stream-stalls --stream-jitter-ms 20 --stall-ms 300
```

In the first run, expect `65536/65536 bytes back`, `stream_stalls=2` and
`stream_stall_ms=360`. The client sends four distinct 16 KiB blocks. The
echo peer returns all four. Before block three in each direction the lab
waits 180 ms, then continues on the same connection. The self-check compares
the entire echo, both directions' accumulated delays and a minimum elapsed
time. Overlapping waits can make elapsed time shorter than their sum.

- `--stream-jitter-ms J` adds 0 through J milliseconds before the first
  byte of each 16 KiB block. The connection index, direction and byte
  offset determine the sequence. Splitting a write does not restart it.
- `--stall-ms S` pauses for S milliseconds before blocks 3, 6, 9 and so on.
  Exactly 32 KiB pass before the first pause. Short requests go through
  without waiting for the rest of a block. All wire bytes count, including
  HTTP headers and handshake data.
- Each value is an integer from 0 to 10,000. Zero disables that effect.
  The sum of base delay, connection jitter, stream jitter and stall settings
  must stay at or below 10,000 ms. Both new options are TCP-only.
- In the group summary, `stream_stalls` counts pauses followed by a resumed
  write. `stream_stall_ms` and `stream_jitter_ms` sum the programmed waits
  for forwarded blocks across both directions. They exclude cancelled waits
  and scheduler overhead. Switching profiles closes the old connections and
  starts a fresh sequence. The group's ordinary port stays available.

This models the wait a TCP application might experience during recovery.
The lab never drops IP packets, retransmits data or reconnects the client.
Use `recover-after-failures` to test the client's own reconnection logic.

## Testing a client through a recurring outage

Use an isolated, non-forwarding local HTTP test gateway that answers a
fixed request, such as `GET http://fixture.invalid/ready`, with a known
body. Start the lab with the gateway's actual loopback port. This example
assumes the test gateway owns port 8899.

```sh
python -m proxy_workbench network-lab --gateway-port 8899 --profile periodic-outage
```

1. Point your test client at the **first** loopback address printed by the
   lab. Use a short timeout per attempt. Disable automatic retries and
   connection reuse for this first run. Confirm your client cannot fall
   back to a direct connection.
2. Make 11 sequential GET requests to the fixture. Verify the entire body
   on requests 1–3, 6–8 and 11. Expect a transport error or EOF on requests
   4–5 and 9–10. Only seven requests should reach the test gateway. Opening
   a separate connection for a readiness check also consumes a slot.
3. Restart the lab to reset the sequence. Enable your client's normal
   retry policy on this idempotent GET. Count connection attempts at the
   client. With at most two retries and a fresh connection per attempt,
   the fourth request can succeed on its third attempt. A client using
   one persistent TCP connection may never encounter the outage.

The automated HTTP example in `tests/network/test_network_lab_outage.py` starts
its own non-forwarding fixture and compares all 32 KiB of each reply.

## TCP self-check

`--self-check` replaces `--gateway-port`. The lab starts its own temporary echo
peer on `127.0.0.1`, runs the selected settings and connects to itself. Each
attempt sends 64 KiB and waits for the echo. The lab prints the observed and
planned outcome for each attempt, then closes the peer and itself.

```sh
python -m proxy_workbench network-lab --self-check --profile recover-after-failures
python -m proxy_workbench network-lab --self-check --profile mid-stream-drop
python -m proxy_workbench network-lab --self-check --profile slow-response --delay-ms 200
python -m proxy_workbench network-lab --self-check --profile periodic-outage
python -m proxy_workbench network-lab --self-check --outage-cycle 4:1 --delay-ms 30 --jitter-ms 20
```

For `periodic-outage`, the self-check sends six attempts. It expects three
full echoes, two resets and a full echo on attempt six. With a custom cycle
it checks at least the first recovery and continues as needed to exercise
a finite number of byte cutoffs. The reported delay is the planned one-way
delay for that connection. The elapsed time includes the return path.

The exit code is 0 when every attempt matches the plan, including the minimum
time for delay and rate. Otherwise the exit code is 1. Invalid options return 2.
The whole check stops after 60 seconds, so very slow settings fail with a
timeout. The output contains ports, settings, byte counts and durations, but no
payload.

## TCP scope

The lab accepts up to 32 simultaneous connections. It closes excess clients,
allows five seconds to connect to the gateway and closes a session after
60 seconds without forwarding bytes. A failed gateway connection has no
fallback. Scenarios only change what happens to connections on the lab port.
The startup line reports only loopback endpoints and settings. The lab
does not log payloads, decode TLS, change system settings or offer a web
control endpoint. Other local processes can reach the lab port.

The gateway simulation works on a single TCP port. It never removes
individual bytes from a stream and does not emulate IP packet loss. By default
rate limits apply per connection; `--shared-rate-kib-s` adds a shared bandwidth
budget across active connections on the lab port. UDP self-checks run separately.

## Group port bad-network testing

Use `--group` to attach a separate `127.0.0.1` lab port directly to a
configured Workbench group port in the same process. This lets you test how
two or more local clients behave under slow, jittery, bandwidth-shared or
unstable connections without modifying the group's normal port or protocol.

```sh
python -m proxy_workbench network-lab --group "DE" --profile 3g
python -m proxy_workbench network-lab --group "DE" --group-port 8901 --profile poor-wifi --listen-port 8910
```

You can also list configured groups and inspect available profiles or run via
the dedicated module:

```sh
python -m proxy_workbench.group_network_lab groups
python -m proxy_workbench.group_network_lab profiles
python -m proxy_workbench.group_network_lab run --group "DE" --profile 3g --json
```

### Test a local UDP client

Close the desktop app and choose a configured group with an available
member. This example starts the group's usual TCP listener and a separate
UDP echo port for one local client. The echo service never uses the TCP
listener or any proxy, and the echo bytes do not consume the group's
traffic budget. While waiting for a datagram, the lab checks that the
group is still running without cancelling an in-progress receive.
A binding change or expired session still prevents a reply.

```sh
python -m proxy_workbench group-network-lab run --group "DE" --profile poor-wifi --udp-echo --datagrams 20 --udp-seconds 60 --json
```

In the first JSON line, find `session.listen_port`. Send 20 datagrams
from **one** UDP socket to `127.0.0.1` on that port. For example, run
the following in a second terminal and enter the printed port.

```python
import socket

target = ("127.0.0.1", int(input("UDP lab port? ")))
with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
    client.bind(("127.0.0.1", 0))
    client.settimeout(1)
    for number in range(1, 21):
        message = f"probe-{number}".encode()
        client.sendto(message, target)
        try:
            print(number, client.recvfrom(1200) == (message, target))
        except TimeoutError:
            print(number, "no reply")
```

Expect 19 matching echoes and silence on request 20. The UDP lab uses
the [comparison check](#compare-tcp-and-udp-with-one-group-profile)
settings for one exchange at a time. Each direction adds the profile delay,
repeatable jitter and transfer time at the lower nonzero rate cap.
`poor-wifi` omits every 20th reply and `3g` every 50th. Override these
effects with `--loss-percent`, `--delay-ms`, `--jitter-ms`, `--rate-kib-s`
or `--shared-rate-kib-s`. TCP cutoffs, resets and pauses do not apply.

- Use non-sensitive test data. The first valid sender on `127.0.0.1`
  claims the session. Other senders, empty messages and datagrams over
  1200 bytes receive no reply. Rejections count against the receive limit
  and leave the loss sequence unchanged. The service echoes bytes only
  to the sender and accepts no forwarding target.
- The lab closes after `--datagrams` receives (1–100, default 100), at
  `--udp-seconds` (1–120, default 60), on Ctrl+C or when the group binding
  changes. The CLI releases both ports and the data lock. A time limit
  before completion or a lost binding returns exit code 1.
- The final `summary.counters` separates `received`, `rejected`,
  `intentional_losses`, `delivered` and `unfinished`. Each intentional loss
  is an accepted message whose echo the lab withheld. `delivered` counts
  successful socket sends. Only the client can verify receipt. Compare
  these counters with its timeouts. `request_bytes` covers accepted messages
  and `reply_bytes` covers sent echoes. Reports omit message contents
  and client addresses.

The effect is confined to this UDP port. The command leaves system network
settings, other applications' traffic and TCP delivery unchanged.

### Integrated group profiles

When used with `--group` (or `group_network_lab`), `3g` and `poor-wifi` enable
full connection-level impairments, including shared throughput across all
active clients, a partial mid-stream cutoff, and periodic connection-level
failures with recovery:

| Profile | Delay + jitter | Per-connection / shared cap | TCP recovery waits | Partial drop | Connection outage cycle |
| --- | --- | --- | --- | --- | --- |
| `3g` | 120 ms + 0..60 ms | 128 KiB/s / 128 KiB/s | 2% | 1st stream cut at 32 KiB | Reset 1 of every 5 |
| `poor-wifi` | 60 ms + 0..80 ms | 512 KiB/s / 512 KiB/s | 5% | 1st stream cut at 64 KiB | Reset 1 of every 4 |

- Individual options (`--delay-ms`, `--jitter-ms`, `--rate-kib-s`,
  `--shared-rate-kib-s`, `--disconnect-after-bytes`, `--disconnect-connections`,
  `--fail-first-connections`, `--outage-cycle`, `--loss-percent`) override the
  selected profile. Use `--loss-percent 0` to omit the recovery pauses.
- All scenarios (`slow-response`, `mid-stream-drop`, `recover-after-failures`,
  `periodic-outage`, `stream-stalls`) are also supported. Both group CLI
  entry points accept `--stream-jitter-ms` and `--stall-ms`.
- In the default TCP mode, impairments operate at the connection and stream level. TCP mode does
  not emulate IP packet loss, does not alter HTTP or SOCKS5 protocol framing,
  and never reads or logs addresses, payloads or credentials.

### Binding, safety, switching and counters

- **Stopped or live group binding:** In CLI mode (`--group`), the lab acquires
  the Workbench data folder lock, validates `group-ports.json`, starts the
  selected group listener in the same process, and opens a separate loopback
  lab port. Pass `--data` to point at a specific stopped Workbench data folder
  and `--group-port` to confirm the expected configured port before binding.
- **No unconfirmed forwarding:** Every connection verifies that the group
  listener is still running on `127.0.0.1` with the same port, route binding,
  and saved configuration. If the group stops, is deleted, or `group-ports.json`
  changes or becomes invalid, new connections are rejected immediately without
  contacting the group port and the lab stops itself.
- **No self-loops:** The lab port is reserved inside the group manager so an
  exported row pointing to the lab's own loopback port cannot be dialed.
- **Switching and stopping:** In the app API (`start`, `switch`, `stop`), you
  can switch between groups or profiles cleanly; the previous lab port closes
  first and its final summary is preserved in `last_summary`. Pressing Ctrl+C
  in the CLI stops both the lab port and any group listener it started, saves
  metered group traffic counters, and prints a counters summary (`connections_accepted`,
  `connections_completed`, `connections_reset_planned`, `connections_cut_planned`,
  `connections_rejected_binding`, `bytes_up`, `bytes_down`, `tcp_recovery_pauses`,
  `tcp_recovery_ms`, `duration_s`).

## HTTP recovery check

To reproduce HTTP failure and recovery sequences through the local TCP lab, run

```sh
python -m proxy_workbench network-lab --recovery-check
```

The command starts a temporary non-forwarding HTTP stub gateway and TCP lab
listeners strictly on `127.0.0.1` using ephemeral ports, then drives the
project's standard HTTP client (`request_once` / `Rate`) through three fixed
stages:

1. **Stream recovery (`stream_recovery`):** `available` (200 OK, 1024 B) →
   `mid_stream_drop` (32 KiB response cut at 4096 wire bytes; partial delivery
   must fail) → `stream_reset` (TCP reset before reaching the stub) →
   `recovered` (full 32 KiB response verified by length and SHA-256).
2. **Delay and timeout (`delay_timeout`):** `timeout` (450 ms one-way delay with
   a 250 ms client timeout) → `delayed_recovered` (full response under a
   normal timeout, verifying observed delay).
3. **Temporary overload (`overload_503`):** `overloaded_503` (HTTP `503` with
   `Retry-After: 1`, triggering `TARGET_UNAVAILABLE` deferral and confirming
   immediate retry suppression without contacting the stub) →
   `overload_recovered` (full 200 OK response after waiting out `Retry-After`).

- `--recovery-check` accepts no host, URL, port, profile or UDP options and
  rejects extra flags with exit code 2 before binding any socket.
- A timeout closes the temporary listeners and their accepted connections,
  including connections waiting for a handler to start.
- Execution is bounded by a 25-second total budget and a 64 KiB response limit.
  All stub and lab listeners close deterministically on exit or error
  (`listeners_closed: true`).
- The JSON report includes `verdict` (`pass`/`fail`), `diagnosis` (`ok`,
  `false_success_on_partial`, `listener_error`, `stand_overloaded`,
  `target_still_overloaded`, `recovery_failed`), `summary`, `recovery_ms`,
  `limits`, `phases` and `listeners_closed`. It contains no IP addresses, port
  numbers, response bodies or platform error strings.
- Exit codes are 0 when all 8 phases match and recover, 1 on failure or
  overload diagnosis, 2 for invalid options and 130 on interrupt.
