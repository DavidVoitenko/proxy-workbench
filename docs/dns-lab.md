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

## Transport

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

`run_lab(server, cases, *, transport, rounds, timeout, qps)` returns the same report as the CLI. `load_cases(document)` and `load_cases_json(raw)` validate the cases. `LoopbackZone(records, zones=..., faults=...)` is the in-process fixture used by `self_test()` and the tests. It answers only for its zones, returns NXDOMAIN for unknown names in them, returns REFUSED outside them, and never recurses. Its `faults` simulate a faulty server in tests.

Run `python -m unittest tests.test_dns_lab_reliability` to reproduce failures over local sockets. Use `faults={'a.lab.test': {'tc_udp', 'short_tcp'}}` to force a UDP retry followed by a TCP length prefix and DNS header with the body missing. `short_tcp` closes the stream, `stall_tcp` keeps it open, `drop_tcp` sends nothing and `refuse_tcp` returns a complete DNS refusal. With `tcp=False` the fixture reserves the TCP port without listening. Depending on the OS, connection attempts time out or receive a refusal.
