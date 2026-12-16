# Local network lab

Use a separate loopback port to test how a client handles a slow proxy or a
truncated TCP stream. Only traffic sent to this port goes through the lab.
The usual gateway port stays available for comparison.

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
4. Press Ctrl+C to stop the lab and close its connections. To repeat with a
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

## Fault scenarios

`--profile` also accepts four repeatable fault scenarios. Individual options
override their values in the same way as for the speed profiles.

| Scenario | Effect |
| --- | --- |
| `slow-response` | 1000 ms one-way delay and 64 KiB/s per direction |
| `mid-stream-drop` | The first forwarded connection is cut after 16384 bytes, later ones pass |
| `recover-after-failures` | The first 3 connections are reset before the gateway is contacted, later ones pass |
| `periodic-outage` | Forward 3 connections, reset 2, then repeat. Each forwarded connection adds 40–100 ms one-way delay and limits each direction to 512 KiB/s. |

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

The automated HTTP example in `tests/test_network_lab_outage.py` starts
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
individual bytes from a stream. It cannot reproduce IP packet loss or a
shared bandwidth budget across a group. UDP self-checks run separately.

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
