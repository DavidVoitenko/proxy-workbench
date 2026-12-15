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
   python -m proxy_workbench.network_lab --gateway-port 8899 --listen-port 8900 --profile 3g
   ```

3. Point the test client's proxy setting at `127.0.0.1:8900`. Keep the same
   proxy protocol and credentials. Compare against a direct run through
   `127.0.0.1:8899`.
4. Press Ctrl+C to stop the lab and close its connections. To repeat with a
   cutoff, run the following command and use the local port printed at startup.

   ```sh
   python -m proxy_workbench.network_lab --gateway-port 8899 --delay-ms 80 --rate-kib-s 64 --disconnect-after-bytes 4096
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

## Scope

The lab accepts up to 32 simultaneous connections. It closes excess clients,
allows five seconds to connect to the gateway and closes a session after
60 seconds without forwarding bytes. A failed connection has no fallback.
The startup line reports only loopback endpoints and settings. The lab
does not log payloads, decode TLS, change system settings or offer a web
control endpoint. Other local processes can reach the lab port.

This is a TCP stream simulation for a single port. It cannot reproduce
IP packet loss, UDP behavior or a shared bandwidth budget across a group.
