# Test your own loopback DNS stand

`proxy_workbench.dns_lab` sends real DNS queries to an authoritative server that you run yourself on `127.0.0.1`. It measures response time and checks each answer against expectations you supply. Use it for a reproducible check of a local test stand. It is not a resolver benchmark. [vpn-leaks.md](vpn-leaks.md) covers the passive leak comparison.

```sh
python -m proxy_workbench.dns_lab self-test
python -m proxy_workbench.dns_lab run --server 127.0.0.1:5353 --cases cases.json
```

`self-test` starts a built-in authoritative fixture on a free `127.0.0.1` port inside the process, runs a short readiness suite against it and stops the fixture. The suite covers A, AAAA, NODATA, NXDOMAIN and a truncated UDP answer that is retried over TCP. Nothing is installed and no other address is contacted.

## Restrictions

- The server must be given as exactly `127.0.0.1:PORT`. Other forms are rejected, including host names, `localhost`, `::1` and other `127.x` addresses.
- Query names must end in `.test` or `.invalid`, the reserved names from RFC 6761. Labels must be ASCII letters, digits and hyphens.
- Queries are standard queries with RD (recursion desired) cleared. The tool never follows referrals or CNAMEs and never forwards queries.
- Queries are sent one at a time. Limits: at most 32 cases, 20 rounds, 200 logical queries, 50 queries per second, a timeout from 0.05 to 5 s and 60 s for the whole run. Remaining queries are reported as `budget_exhausted` when the time runs out.
- UDP answers over 512 bytes (EDNS is not used) and TCP answers over 4096 bytes count as `oversized`. The input file may be up to 64 KiB.
- The report contains codes, counts and latencies only. It never includes query names, addresses or the port.

## Cases file

```json
{
  "version": 1,
  "cases": [
    {"name": "www.lab.test", "type": "A", "addresses": ["192.0.2.10"]},
    {"name": "www.lab.test", "type": "AAAA", "addresses": []},
    {"name": "missing.lab.invalid", "type": "AAAA", "rcode": "NXDOMAIN"}
  ]
}
```

`rcode` is `NOERROR` (default) or `NXDOMAIN`. `NOERROR` requires an explicit `addresses` list, and `[]` means the name exists without records of that type. The A or AAAA records for the queried name must match the list exactly as a set. Pass `--cases -` to read the file from standard input.

## Compare the same cases over four transports

Start your own authoritative, non-recursive test servers on loopback.
Use one port for both UDP and TCP, another for DNS over TLS (DoT) and
another for DNS over HTTPS (DoH). For example, with the cases above and
the public certificate of your local test CA in `lab-ca.pem`, run

```sh
python -m proxy_workbench dns-lab compare \
  --server 127.0.0.1:5353 --dot 127.0.0.1:8853 --doh 127.0.0.1:8443 \
  --ca-file lab-ca.pem --cases cases.json --rounds 3 --timeout 1 --qps 20
```

All three endpoints must use exactly `127.0.0.1:PORT`. Supply a regular
local PEM file containing valid CA certificates, including the root.
DoT and DoH require TLS 1.2 or newer and a current server certificate
issued by that CA with **IP address 127.0.0.1** in its subject alternative
names. A DNS name such as `localhost` does not match. The client trusts
only the supplied CA file for this comparison. It neither installs
certificates nor loads client keys, passwords or proxy settings.

The client sends a separate UDP, TCP, DoT and DoH query for each case in
each round. It does not retry truncated UDP answers or fall back from TLS
to a plaintext connection. The four transports share the 60-second run
budget, the query rate and the cap of 200 queries. For example, 3 cases
over 3 rounds use 36 queries. Each timeout includes connection setup,
TLS negotiation, sending and reading.

DoT uses two-byte DNS length framing. The DoH fixture must accept an
HTTP/1.1 POST to `/dns-query` and return HTTP 200, the media type
`application/dns-message`, one explicit Content-Length and an uncompressed
DNS body. The client accepts up to 8 KiB of HTTP headers and 4 KiB of DNS
data. It does not follow redirects or support chunked bodies, HTTP/2,
authentication or cookies.

### Interpret a comparison

The cases file is the reference for all four transports. A difference
shows where to inspect the fixture and its data. It does not establish
deliberate tampering. The tool neither chooses a DNS server nor changes
any system, gateway or VPN settings.

- Start with `summary` for totals across all transports. `sent` counts
  started attempts, including failed handshakes. `matched` counts correct
  answers. `mismatched` counts unexpected DNS response codes and address
  sets. `missing` counts cases with no usable answer, including truncated
  or malformed replies, TLS errors, timeouts and unstarted queries after
  budget exhaustion. `failed` is the sum of mismatched and missing.
- Inspect `transports.udp`, `transports.tcp`, `transports.dot` and
  `transports.doh`. Each has a summary and numbered cases in input order.
  Compare `cases[i].outcomes` and `observed_rcodes` at the same zero-based
  index. For example, UDP `truncated` with three matching stream replies
  means the UDP result is missing.
- Use `summary.paired_latency_ms` within each transport to compare timing
  for the same successful queries. Only a case and round with **four**
  matching answers contributes a sample to each transport. A sample count
  of zero means no paired comparison is available. The broader
  `latency_ms` also includes received replies that failed validation.
  Each exchange uses a fresh socket, so encrypted timings include TLS.
- `certificate_error` means the chain, validity or IP identity failed
  verification. `tls_error` means another TLS failure. Check the local
  server configuration for `http_status`, `http_media_type` or
  `http_framing`. An invalid CA file yields `invalid_ca` before any
  attempt. Neither certificate details nor HTTP contents enter the report.

To exercise the comparison without configuring a server, run
`python -B -m unittest tests.test_dns_lab_encrypted` from the checkout.
The tests generate disposable certificates and start local fixtures.
They also verify rejection of an untrusted self-signed server certificate
and a trusted certificate for the wrong host.

## Single-server transport options

`--transport auto` (default) uses UDP. If a reply with a matching ID arrives with TC (truncated) set, the query is retried once over TCP with a new ID, and the reply time includes both exchanges. With `udp` a truncated reply is the outcome `truncated`. `tcp` uses TCP only.

A truncated UDP reply cannot establish that the answer is empty. In `auto` mode only the final TCP response can confirm the result. A connection refusal yields `unreachable`, silence or a stalled response yields `timeout`, and EOF before the announced TCP length yields `malformed`. None of these supplies a response code or a latency sample. A complete DNS response with `REFUSED` records that code and counts as `rcode_mismatch`.

Each exchange shares one timeout across connection, sending and reading. The 60-second run budget also limits retries and pacing. If the next TCP attempt cannot start within the budget, the outcome is `budget_exhausted` and the retry does not increase `sent` or `tcp_fallbacks`.

## Report

The tool prints one JSON object. The exit code is `0` for `pass`, `1` for `fail` and `2` for `invalid_input`.

- `summary`: `queries`, `sent` (including TCP retries), `matched`, `failed`, `timeouts`, `tcp_fallbacks`, counts per `outcomes` code, and `latency_ms` with `samples`, `median`, `p95` (nearest rank), `min` and `max`. Only replies that arrived are timed.
- `summary.warnings`: replies with RA (recursion available) set, and replies without AA (authoritative answer). These do not fail the run.
- `cases[i]` includes `observed_rcodes`, for example `{"SERVFAIL": 2}`. Its `tcp_fallback_outcomes` counts the subset of outcomes reached by an attempted TCP retry. These counts are already included in `outcomes`.

Outcome codes are checked in this order:

| Code | Meaning |
| --- | --- |
| `match` | ID, question, RCODE and address set are all as expected |
| `id_mismatch` | The reply ID differs from the query ID |
| `not_response` / `opcode_mismatch` | QR is not set, or the opcode is not QUERY |
| `truncated` | TC is set and no TCP retry was possible |
| `malformed` | The reply cannot be decoded within the limits (pointer loops, short data, wrong RDATA size) |
| `question_mismatch` | The question section does not repeat the queried name, type and class |
| `rcode_mismatch` | Unexpected RCODE, such as SERVFAIL or REFUSED |
| `answer_mismatch` | The A or AAAA set differs from the expected set |
| `oversized`, `timeout`, `unreachable`, `network_error`, `budget_exhausted` | Transport and limit failures |

Invalid input produces `{"verdict": "invalid_input", "reason": "..."}`, with `case_index` added when one case is at fault.

## Python interface

`compare_lab(server, cases, *, dot, doh, ca_file, rounds=1, timeout=1.0, qps=20.0)`
returns the comparison report. Use the same endpoint strings as on the
command line. The four transports share the same validated cases.

`run_lab(server, cases, *, transport, rounds, timeout, qps)` returns the same report as the CLI. `load_cases(document)` and `load_cases_json(raw)` validate the cases. `LoopbackZone(records, zones=..., faults=...)` is the in-process fixture used by `self_test()` and the tests. It answers only for its zones, returns NXDOMAIN for unknown names in them, returns REFUSED outside them, and never recurses. Its `faults` simulate a faulty server in tests.

Run `python -m unittest tests.test_dns_lab_reliability` to reproduce failures over local sockets. Use `faults={'a.lab.test': {'tc_udp', 'short_tcp'}}` to force a UDP retry followed by a TCP length prefix and DNS header with the body missing. `short_tcp` closes the stream, `stall_tcp` keeps it open, `drop_tcp` sends nothing and `refuse_tcp` returns a complete DNS refusal. With `tcp=False` the fixture reserves the TCP port without listening. Depending on the OS, connection attempts time out or receive a refusal.
