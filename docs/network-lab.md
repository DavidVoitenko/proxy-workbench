# Local network lab

Use a separate loopback port to test how a client handles a slow proxy or a
truncated TCP stream. Only traffic sent to this port goes through the lab.
The usual gateway port stays available for comparison.

## Run a test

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

## Self-check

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

## Scope

The lab accepts up to 32 simultaneous connections. It closes excess clients,
allows five seconds to connect to the gateway and closes a session after
60 seconds without forwarding bytes. A failed gateway connection has no
fallback. Scenarios only change what happens to connections on the lab port.
The startup line reports only loopback endpoints and settings. The lab
does not log payloads, decode TLS, change system settings or offer a web
control endpoint. Other local processes can reach the lab port.

This is a TCP stream simulation for a single port. It cannot reproduce
IP packet loss, UDP behavior or a shared bandwidth budget across a group.
