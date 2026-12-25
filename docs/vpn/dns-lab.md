# Test your own loopback DNS stand

`proxy_workbench.network.dns.lab` sends real DNS queries to an authoritative server that you run yourself on `127.0.0.1`. It measures response time and checks each answer against expectations you supply. Use it for a reproducible check of a local test stand. It is not a resolver benchmark. [vpn-leaks.md](vpn-leaks.md) covers the passive leak comparison.

```sh
python -m proxy_workbench.dns_lab self-test
python -m proxy_workbench.dns_lab run --server 127.0.0.1:5353 --cases cases.json
```

`self-test` starts a built-in authoritative fixture on a free `127.0.0.1` port inside the process, runs a short readiness suite against it and stops the fixture. The suite covers A, AAAA, NODATA, NXDOMAIN and a truncated UDP answer that is retried over TCP. Nothing is installed and no other address is contacted.

## Restrictions

- The server must be given as exactly `127.0.0.1:PORT`. Other forms are rejected, including host names, `localhost`, `::1` and other `127.x` addresses.
- Query names must end in `.test` or `.invalid`, the reserved names from RFC 6761. Labels must be ASCII letters, digits and hyphens.
- Queries are standard queries with RD (recursion desired) cleared. The tool never follows referrals or CNAMEs and never forwards queries.
- Each server handles one query at a time. Only `servers` runs different servers in parallel. Limits: at most 32 cases, 20 rounds, 200 logical queries, 50 queries per second, a timeout from 0.05 to 5 s and 60 s for the whole run. Remaining queries are reported as `budget_exhausted` when the time runs out.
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
deliberate tampering. This transport comparison leaves
system, gateway and VPN settings unchanged.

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
`python -B -m unittest tests.network.dns.test_dns_lab_encrypted` or
`python -B -m unittest tests.network.dns.test_dns_baseline` from the checkout.
The tests generate disposable certificates and start local fixtures.
They also verify rejection of an untrusted self-signed server certificate
and a trusted certificate for the wrong host.

### Transport recommendation and per-case conditions (`--recommend`)

Add `--recommend` to `compare` to add `run_conditions`, `recommendation` and
`case_conditions` to the report without changing the default output when
the flag is omitted:

```sh
python -m proxy_workbench dns-lab compare \
  --server 127.0.0.1:5353 --dot 127.0.0.1:8853 --doh 127.0.0.1:8443 \
  --ca-file lab-ca.pem --cases cases.json --rounds 3 --recommend
```

- **Eligibility**: only a transport that completes all cases correctly in
  every round (`matched == queries`, zero mismatches, zero timeouts, zero
  unexpected failures and zero `budget_exhausted` outcomes) can be
  recommended.
- **Priority order**: `correctness`, then fewer `unexpected_failures`
  (transport timeouts, unreachable sockets, malformed/protocol errors,
  TLS/HTTP failures, or non-UDP truncation), then median latency on common
  successful queries across eligible transports (`common_latency`), then
  stability (`p95 - median` tail spread and `pstdev`).
- **Explicit outcomes**: `recommendation.status` is one of `recommended`,
  `tie` (remaining contenders are within the configured latency and
  stability tie margins, listed in `tied_transports`),
  `no_eligible_transport`, or `insufficient_data` (fewer than two common
  samples across multiple eligible transports, or any `budget_exhausted`
  event).
- **Separated diagnostics**: `recommendation.timeouts` isolates timeout
  counts, rates and affected case indices per transport, and
  `recommendation.uncomparable` lists `budget_exhausted_transports`,
  `unmeasured_transports`, `ineligible_transports` and
  `uncomparable_cases`.
- **Per-case scenario report**: `case_conditions[i]` summarizes each
  numbered case with `status` (`all_pass`, `partial_pass`, `none_pass` or
  `incomplete`), closed-vocabulary `conditions` (such as `udp_truncated`,
  `stream_only_matched`, `timeout_observed`, `tls_failure`, `http_failure`,
  `answer_divergence`, `not_paired_comparable`), `passing_transports`,
  `failing_transports`, `timed_out_transports`, `paired_samples` and
  `fastest_passing_transport`.

### Check ordinary DNS against encrypted replies in the same round

Use `compare --recommend --rounds 5` with the local endpoints and cases
above. Each `case_conditions[i].encrypted_reference` counts a round as
`confirmed_rounds` only when **both DoT and DoH** returned the expected
answer for that case on time. Other rounds count as `unconfirmed_rounds`.
If none were confirmed, there is no encrypted reference for comparison.

Within those confirmed rounds, `udp` and `tcp` separately report `matched`,
`mismatched` (unexpected response code or address set) and `missing`.
The last count includes `timeouts`. The `longest_timeout_streak` is the
longest run of consecutive timeouts for this case. An unconfirmed round
breaks the run. For example, two UDP timeouts followed by one differing
answer give two missing responses and one mismatch. Neither result proves
tampering. The full report still includes all rounds for eligibility, so
a failed encrypted check cannot hide a failure on another transport.
The comparison adds no queries and stores no answer values.

This report is purely advisory for testing a client stand: it never
modifies system DNS settings, routing, gateways, VPN configuration or TLS
trust.

### Save and compare against a baseline (`--output`, `--baseline`)

Save a `compare` report to a new local file, then compare a later run
against it. Workbench creates the file with mode `0600` on POSIX and a
protected access list for your account on Windows. It never replaces
existing files or symlinks.

```sh
python -m proxy_workbench dns-lab compare \
  --server 127.0.0.1:5353 --dot 127.0.0.1:8853 --doh 127.0.0.1:8443 \
  --ca-file lab-ca.pem --cases cases.json --rounds 3 --recommend \
  --output baseline.json

python -m proxy_workbench dns-lab compare \
  --server 127.0.0.1:5353 --dot 127.0.0.1:8853 --doh 127.0.0.1:8443 \
  --ca-file lab-ca.pem --cases cases.json --rounds 3 --recommend \
  --baseline baseline.json
```

- `--baseline FILE` reads a regular local JSON file (not a symlink or UNC
  path) up to 128 KiB and strictly validates schema, outcome codes, latency
  ordering and internal count consistency before opening any socket.
  Invalid inputs fail with `baseline_unreadable`, `baseline_too_large` or
  `invalid_baseline` (exit code `2`).
- **Task compatibility**: `baseline_comparison.status` is `comparable` only
  when `rounds`, case count, per-case `(type, expected_rcode,
  expected_count)` profile, and (when `run_conditions` is present in both
  reports) `timeout_s` and `qps` match. Mismatches yield
  `not_comparable` with explicit `reasons` (`rounds_differs`,
  `case_count_differs`, `case_profile_differs`, `timeout_differs`,
  `qps_differs`). `scope_verified` is always `false` because reports omit
  query names, IP addresses, ports and file paths.
- **Anonymous deltas**: when comparable, `baseline_comparison` reports
  overall and per-transport changes for correctness, availability
  (`queries - missing`), timeouts, `unexpected_failures`, `latency_ms`
  (`median`, `p95`, `paired_median`, `paired_p95`), `outcome_deltas`,
  `recommendation` changes and `regression_detected` /
  `regression_reasons`.

## Compare multiple local servers of the same type

Measure 2 to 8 local servers on distinct `127.0.0.1:PORT` addresses in
parallel using one transport (`auto`, `udp`, `tcp`, `dot`, or `doh`):

```sh
python -m proxy_workbench.dns_lab servers \
  --server 127.0.0.1:5353 --server 127.0.0.1:5354 \
  --cases cases.json --transport udp --rounds 3 --timeout 1 --qps 20
```

The same options work with `python -m proxy_workbench dns-lab servers`.
Each server processes the complete case list in order. All workers share
one 60-second deadline and one rate limit, including TCP retries in
`auto` mode. The 200-query cap counts logical queries
(`cases × rounds × servers`). A TCP retry counts as one additional send.
For `dot` or `doh`, supply one local PEM trust anchor file with
`--ca-file`. Other modes reject that option.

The report identifies servers as `server_1` through `server_N` in input
order. It omits ports, addresses, query names and paths. Use `--output`
to create a new private report file. By default the result is advisory.

- A server is eligible only when every case matches in every round.
  `coverage_rate` is the fraction of cases meeting that condition.
  `attempt_coverage_rate` counts started logical queries, including
  those still in flight when the budget expired.
- `selection.ranking` orders servers by correctness, failures, coverage
  and p95 latency. Compare `paired_latency_ms` across all servers for
  case/round pairs that matched everywhere. Eligible servers can use
  every match for their p95 comparison even if another server failed.
- Any budget exhaustion yields `insufficient_data`. Otherwise, zero
  eligible servers yields `no_eligible_server` and a sole eligible server
  is `selected`. With several eligible servers, fewer than two common
  samples yields `insufficient_data`. The lowest p95 wins unless another
  p95 falls within the larger of 1 ms and 5% of that value (`tie`).
  Only `selected` sets `best_server`.
- One failed query makes the overall verdict `fail` (exit 1), even when
  another server qualifies. Without an export request all matches yield
  `pass` (exit 0), including a tie. Invalid input returns exit 2.

### Save the selected DNS server in a Mihomo profile

In VPN setup, export your reviewed personal **Clash** profile. Keep the
file on the same device as the local DNS servers. Approve only servers you
control and intend the client to use. To measure and save a new copy in
one command, run

```sh
python -m proxy_workbench dns-lab servers \
  --server 127.0.0.1:5353 --server 127.0.0.1:5354 \
  --cases cases.json --rounds 3 --transport udp \
  --apply-to-clash personal-device.yaml personal-dns.yaml --confirm-owner
```

- `--confirm-owner` approves the source exits and **every** listed DNS
  server. Only a fresh measurement in this command can supply the winner.
  Saved reports omit the addresses and cannot be replayed for export.
- The input must be a Workbench Clash export in JSON-compatible YAML,
  up to 8 MiB. The command keeps all exits, selectors and routing rules,
  including site restrictions and UDP rejection. It refuses foreign
  options, existing DNS blocks and direct fallback routes. For a profile
  containing a login, keep the input private (mode `0600` on POSIX) and
  add `--confirm-credentials` to allow a plaintext copy.
- Check `profile.status`. On `written`, `profile.server` gives the winning
  label and `profile.transport` the configured transport. The copy is a new
  private file. The source and existing destination files are never
  replaced. Optional `--output` takes a separate path for the anonymous
  report. A failed competitor can still produce overall exit code 1 and
  a written profile. If the separate report cannot be saved after the
  profile has been written, stdout retains the profile status (exit 2).
- On `refused`, no copy is created and the command returns 1, even if the
  measurements passed. Check `profile.reason`. Selection must have a unique
  winner, at least two matching samples for the eligible candidates and
  a positive A case for this IPv4 profile. For ordinary DNS use `udp` or
  `tcp`. The default `auto` exports UDP only when the winner needed no TCP
  retry. A retry yields `mixed_transport`. For encrypted DNS follow the
  [additional trust check](#export-dot-or-doh-to-mihomo) below.
  Unsupported options, missing approvals and file errors return 2.

Import the new file as a **full local profile** in a compatible Mihomo
client. Disable client overrides to preserve its DNS configuration. Verify
that the sole upstream for internal, proxy-host and bootstrap lookups
matches the selected loopback port and that the fallback list is empty.
Keep that server running. To undo the choice, import the original profile.

The command neither starts a client nor changes system DNS, gateway or VPN
settings. Testing reserved names proves only how the local server answered
these cases. It cannot establish how the server handles other names,
where a remote proxy resolves destinations or whether other applications
use this resolver.

### Export DoT or DoH to Mihomo

Use this option only if the target client **already trusts the test CA**
and verifies the server certificate for IP address `127.0.0.1`. The client
must support the encrypted address in all three DNS lists, including
`default-nameserver`. Mihomo v1.19.35 accepted both profiles on macOS. In a separate
Linux ARM64 guest with loopback only, the same core version resolved a
test name using the selected DoT and DoH servers. The fixture supplied
a local DNS listening port and a process-only CA file. With an unrelated
CA, TLS failed before either test server received a DNS question.
This exercise did not change host DNS or test a live tunnel. If you cannot confirm support and trust, or need to restrict
trust to just your PEM, use [the DNS Lab selection](#reuse-a-dot-or-doh-selection-in-dns-lab)
instead. Leave certificate verification enabled.

Inspect the public PEM with
`python -m proxy_workbench corporate-ca --pem "$PWD/lab-ca.pem"`.
Compare its top-level `sha256` with the independently approved SHA-256
of the entire PEM file. Set `MIHOMO_CA_SHA256` to that approved 64-digit
hex value. To compare your DoT servers and save the winner, run

```sh
python -m proxy_workbench dns-lab servers \
  --server 127.0.0.1:8853 --server 127.0.0.1:8854 \
  --transport dot --ca-file lab-ca.pem --cases cases.json --rounds 3 \
  --apply-to-clash personal-device.yaml personal-dot.yaml --confirm-owner \
  --confirm-mihomo-ca-sha256 "$MIHOMO_CA_SHA256"
```

For DoH, use `--transport doh`, your HTTPS ports and a new destination.
DNS Lab verifies the CA chain and IP identity on each connection. Missing
approval gives `unsupported_profile_transport`. A different or repeated
digest gives `mihomo_ca_mismatch` before any query. DNS Lab rechecks the
PEM and original export after measurement. If either changed, review the
files and repeat the comparison.

On success, `profile.target` is `mihomo` and `profile.trust` is
`client_store`. The copy uses only `tls://127.0.0.1:PORT` for DoT or
`https://127.0.0.1:PORT/dns-query` for DoH in `nameserver`,
`proxy-server-nameserver` and `default-nameserver`. It has no fallback.
The digest confirms your choice for this export. The profile contains
no CA or pin. Workbench neither inspects nor changes the client's trust
store, which may accept other roots. Before use, verify in an isolated
client that a certificate error stops resolution and that no plaintext
DNS server appears in its effective configuration.

### Save one selection for the gateway and Mihomo

For one client and an approved personal account on the same host, use
`--save-client-pair INPUT DIRECTORY` instead of `--apply-to-clash`.
Choose a new private directory and supply the same trusted CA confirmation
as above. One comparison writes both files together or leaves neither.

```sh
proxy-workbench dns-lab servers --transport dot --rounds 3 \
  --server 127.0.0.1:8853 --server 127.0.0.1:8854 \
  --ca-file lab-ca.pem --cases cases.json --confirm-owner \
  --confirm-mihomo-ca-sha256 "$MIHOMO_CA_SHA256" \
  --save-client-pair personal-device.yaml ./selected
```

Use `selected/mihomo.json` as a full local client profile. For the
[personal gateway](#use-the-saved-choice-for-a-personal-proxy) keep the
original Workbench export and use `--dns-profile personal-device.yaml
selected/gateway.json --ca-file lab-ca.pem --confirm-dns`. The client
uses its own trust store. The gateway checks the pinned CA and resolves
only the selected upstream name. Neither client starts automatically.
If the source contains credentials, both the original and the Mihomo
file contain readable secrets. Review `--confirm-credentials` before use.

### Prepare Desktop and Mihomo together

Use this for an existing Desktop data folder on the **same computer** as the
client. You need a checked account with a hostname in the unlocked file
vault, the matching Workbench Clash export and two local encrypted resolvers.
First verify that Mihomo already trusts your CA for the loopback IP. Set
`MIHOMO_CA_SHA256` to the independently verified SHA-256 of the entire PEM.
Replace `./data` with the actual private Desktop data directory. Its
`dns-lab` subfolder must be absent.

```sh
proxy-workbench dns-lab servers --transport doh --rounds 3 \
  --server 127.0.0.1:8853 --server 127.0.0.1:8854 \
  --ca-file lab-ca.pem --cases cases.json --confirm-owner \
  --confirm-mihomo-ca-sha256 "$MIHOMO_CA_SHA256" \
  --save-desktop-pair personal-device.yaml ./data
```

For DoT use `--transport dot` and the matching ports. If the source includes
a login, protect it with mode `0600` on POSIX and pass `--confirm-credentials`
only if you approve saving that login in plaintext in **mihomo.json**. A
redacted source cannot supply credentials to Mihomo. Choose a suitable
source for the intended client. The gateway takes its login from the vault.

1. Look for `profile.status` equal to `written` and `profile.target` equal to
   `mihomo_and_desktop`. A failed alternative can still give exit code 1.
   Check the chosen server against the command. No eligible server or a
   failed file write leaves no new selection.
2. Keep the entire `dns-lab` folder private. It contains `mihomo.json`, the
   redacted `device.yaml`, the verified public `lab-ca.pem` and the selection
   `gateway.json`. Inspect the latter immediately and keep its
   `binding_sha256` separately. The binding covers the redacted snapshot,
   CA and resolver. Do not copy it later from a file of unknown origin.
3. In **Gateway → DNS Lab for a personal gateway**, use **Check status**,
   select the matching account, enter the saved binding and review the
   choice. Approve the session separately. Load `mihomo.json` in the
   intended local client. This command never starts either service, updates
   system trust or changes system DNS. To replace a choice, stop both
   clients and move the old folder to private storage first.

In an isolated Linux ARM64 guest with no external network adapter, the CLI
selected the correct server over both DoT and DoH when another resolver
returned a different address. Mihomo 1.19.35 used that same selection for
a DNS query, and the Desktop gateway resolved its upstream and returned a
unique response from a local HTTP fixture. The test enabled a loopback
DNS listener in the client for measurement. Only the account's prior
check was seeded. The DNS exchange and the gateway request used real sockets.
This exercise covers local client use, without a system VPN or mobile client.

### Reuse a DoT or DoH selection in DNS Lab

Use a reviewed personal Workbench Clash export to identify your local
stand. Keep the export, your approved test CA and the new selection in
a directory you control. The first command compares two of your own DoT
servers and saves a private selection. The second runs fresh cases over
TLS against just the selected server.

```sh
python -m proxy_workbench dns-lab servers \
  --server 127.0.0.1:8853 --server 127.0.0.1:8854 \
  --transport dot --ca-file lab-ca.pem --cases cases.json --rounds 3 \
  --save-lab-profile personal-device.yaml selected-dns.json --confirm-owner

python -m proxy_workbench dns-lab run-profile \
  --profile personal-device.yaml selected-dns.json --confirm-owner \
  --ca-file lab-ca.pem --cases cases.json
```

For DoH, use `--transport doh` and your two HTTPS ports in the first
command. The second command reads the transport and loopback port from
the selection. DoH uses the same fixed `/dns-query` POST as `compare`.
Both commands require `--confirm-owner` for the exits, servers and CA.
For an export containing a login, keep it private and add
`--confirm-credentials` to both commands.

- Check for `profile.status` of `written` and `profile.target` of `dns_lab`.
  The same eligibility, sample count, positive A answer and exclusive file
  creation rules apply as for the Mihomo copy. The new file contains the
  endpoint, transport, schema and a SHA-256 checksum binding that choice
  to the exact export and PEM bytes. It omits credentials, certificates
  and file paths. Use only a selection you created and kept private.
  The checksum detects changes and provides no signature of origin.
- `run-profile` reviews the source again, checks the binding and validates
  the CA before connecting. A changed input can cause `invalid_lab_profile`,
  `invalid_profile` or `invalid_ca` (exit 2). Rerun selection after changing
  the export or CA. Each query verifies a new TLS connection against only
  those anchors and the IP identity `127.0.0.1`. A certificate failure
  gives `certificate_error` (exit 1) without sending a DNS question or
  trying another server or transport.
- This setting applies only to the current DNS Lab run, with the usual
  reserved names and limits. It leaves the export, other clients, gateways,
  system DNS and trust stores unchanged. To stop using the selection, omit
  `run-profile` from your workflow.

### Export a saved selection to sing-box

Use the original Workbench **Clash selector** and the selection from
`--save-lab-profile` above or the `gateway.json` from `--save-client-pair`.
Keep the server and client on the same host. Review the selected port and
transport when you create the selection and record its `binding_sha256`
independently. Use that trusted value for `DNS_BINDING`. If you lack it,
repeat the comparison. A checksum copied from a replacement selection
cannot establish approval.

Choose the exact installed sing-box release. This export accepts
**1.12.0 through 1.15.0** for typed DNS servers and the default domain
resolver. Preview the conversion offline with a new output path.

```sh
proxy-workbench dns-lab export-sing-box \
  --profile personal-device.yaml selected-dns.json --ca-file lab-ca.pem \
  --binding-sha256 "$DNS_BINDING" --client-version 1.14.0 \
  --output personal-dns.json --confirm-owner
```

Check `profile.status` for `preview`, the transport, exit count, site
restrictions and credential status. The command creates no file yet.
For a source with a login, keep it private (mode `0600` on POSIX) and
add `--confirm-credentials` to **both** commands to approve plaintext
copying. Set `PREVIEW` to the returned `profile.preview_sha256` only after
review. Keep both digests private. Confirm the same plan with

```sh
proxy-workbench dns-lab export-sing-box \
  --profile personal-device.yaml selected-dns.json --ca-file lab-ca.pem \
  --binding-sha256 "$DNS_BINDING" --client-version 1.14.0 \
  --output personal-dns.json --confirm-owner --confirm-export "$PREVIEW"
```

- `written` means a new private JSON file was created. It keeps the selector,
  default exit, UDP rejection and any exact-domain policy. A profile that
  assigns domains directly to individual exits has no manual selector and
  is refused. Existing DNS overrides and DIRECT routes are refused too.
- The sole DNS server is the approved loopback IP and port, with DoT
  (`tls`) or DoH (`https` at `/dns-query`). Internal DNS and outbound
  hostname resolution both select it. Its TLS settings require TLS 1.2
  or newer, verify the IP identity and include the approved public PEM
  certificates for this DNS connection only. No fallback resolver,
  direct outbound, listener or system trust change is added.
- On exit 2, inspect `reason`. For `incompatible_target`, check the exact
  version. For `invalid_lab_profile` or `lab_binding_mismatch`, verify the
  original files and trusted record. Repeat selection if they changed.
  For `plan_changed`, preview again and review the new plan. An existing
  file gives `output_exists`. No error authorizes a different resolver.
- By default, `profile.client_check` is `not_run`. Workbench checks the
  structure offline without starting a client. To check the actual JSON
  with your installed client, use the following procedure.

#### Check the DNS profile with an installed sing-box

Use the [device-bundle checker](../phone/device-bundle.md#check-with-installed-clients)
with an absolute path and an independently trusted SHA-256 digest of the
**executable**. In this example the installed release is 1.14.9. Specify the
same exact version twice. Even in preview, `--confirm-client-check` lets the
program read the complete candidate, including the public CA and any logins
you approved with `--confirm-credentials`.

```sh
proxy-workbench dns-lab export-sing-box \
  --profile personal-device.yaml selected-dns.json --ca-file lab-ca.pem \
  --binding-sha256 "$DNS_BINDING" --client-version 1.14.9 \
  --check-client sing-box@1.14.9 /opt/clients/sing-box "$SING_BOX_SHA256" \
  --confirm-client-check --output personal-dns.json --confirm-owner
```

Look for `profile.client_check` equal to `passed`. Check the installed
version and the 1.12.0 minimum in `profile.client_check_details`. Review
the preview and repeat the **entire** command with
`--confirm-export "$PREVIEW"` using its `profile.preview_sha256`.
The approval covers the checker path, executable digest, result and exact
candidate. Both steps run `sing-box version` and, on a version match,
`sing-box check -c config.json` with networking blocked. A failed check
returns exit 1, `profile.status` of `refused` and a reason such as
`wrong_hash`, `version_mismatch` or `invalid_config`. It supplies no approval
and writes no file. An incomplete or mismatched checker option gives exit 2.

Neither export mode queries the server or starts a proxy service. Use
`run-profile` to retest the selected server. Check certificate rejection
separately in isolation. Client validation cannot establish connectivity,
mobile import, where a remote proxy resolves destinations or how other
applications perform DNS.

### Update a regional sing-box profile

Use this offline export to keep one personal sing-box file at a fixed
path as the operator changes the [signed DNS reference](../proxies/region-presets.md#dns-lab-reference).
On each computer, use the same local data folder for installation and export.
Review the country warning with `region-presets show`. Verify the publisher’s
key and the SHA-256 of the entire signed release independently. Keep the
original Clash selector, CA and each [saved selection](#reuse-a-dot-or-doh-selection-in-dns-lab)
with its independently recorded binding. Use an existing private output
folder outside the preset store (mode `0700` on POSIX).

For a first export of revision 7 referring to `office`, preview a new file.
Replace the variables with your trusted values.

```sh
proxy-workbench dns-lab export-region-sing-box --data ./data --region-preset DE \
  --region-key "$PUBLIC_KEY" --region-revision 7 --region-sha256 "$RELEASE_7_SHA" --confirm-region \
  --local-profile office personal-device.yaml office.json "$OFFICE_BINDING" \
  --ca-file lab-ca.pem --client-version 1.14.9 --confirm-owner --output ./private/client.json
```

Check `profile.status` for `preview`. Verify the publisher fingerprint,
release digest, revision, country, profile name, transport and client
settings. Repeat the command with `--confirm-export "$PREVIEW"` using the
returned `profile.preview_sha256`. Expect `written`. The usual
[sing-box export requirements](#export-a-saved-selection-to-sing-box)
and optional [pinned client check](#check-the-dns-profile-with-an-installed-sing-box)
apply to both steps. No DNS queries are sent during export.

After installing and reviewing revision 8 referring to `branch`, keep
the same input selector, CA and output. To preview the replacement, give
the previous revision, name, selection and binding as well.

```sh
proxy-workbench dns-lab export-region-sing-box --data ./data --region-preset DE \
  --region-key "$PUBLIC_KEY" --region-revision 8 --region-sha256 "$RELEASE_8_SHA" --confirm-region \
  --local-profile branch personal-device.yaml branch.json "$BRANCH_BINDING" \
  --refresh-from 7 office office.json "$OFFICE_BINDING" \
  --ca-file lab-ca.pem --client-version 1.14.9 --confirm-owner --output ./private/client.json
```

Compare the previous and proposed selections. Repeat the command with
`--confirm-export "$PREVIEW"` using the **new** preview digest. Expect
`updated`. Keep the revision 8 inputs for the next update. Reload the
file yourself when ready. Workbench never starts a service, changes system
DNS or sends the file to another device.

- The archived signature identifies the old reference even after expiry.
  The existing private file must match its reconstructed export byte for
  byte. For `invalid_previous_profile`, inspect the file and old inputs.
  Preserve local edits by choosing a new output and omitting `--refresh-from`.
- A newer catalog invalidates an earlier preview even if DNS is identical.
  For `release_digest_mismatch` or `plan_changed`, review the current release
  and preview again. A missing reference prevents regional export.
- Workbench stages and checks the new file before a single atomic rename.
  A failed check or rename leaves the previous file active. After an
  interruption inspect which file is present before retrying. A
  `directory_sync_failed` warning means the new file is visible but its
  durability after a restart is uncertain. Check it again after restarting.

### Run a regional DNS selection

Use this when an [installed regional preset](../proxies/region-presets.md#dns-lab-reference)
names one of your saved choices. After a successful `--save-lab-profile` above,
review the local server and transport in your private selection. Record its
64-digit `binding_sha256` separately in a trusted location at that time.
This digest covers the endpoint, transport, original export and CA file.
It cannot prove who made the selection or how the server performed. If
you lack a trusted record, compare the servers again. Reading a fresh pin
from an untrusted selection at every run defeats the check.

Review the installed country with the independently trusted public key.
For example, if revision 7 names `office` with transport `dot`, set
`OFFICE_BINDING` to your retained digest and run the second command only
after approving that choice.

```sh
proxy-workbench region-presets show --data ./data --country DE --public-key "$PUBLIC_KEY"
proxy-workbench dns-lab run-region --data ./data --region-preset DE \
  --region-key "$PUBLIC_KEY" --region-revision 7 --confirm-region \
  --local-profile office personal-device.yaml selected-dns.json "$OFFICE_BINDING" \
  --ca-file lab-ca.pem --cases cases.json --confirm-owner
```

Repeat `--local-profile ID INPUT SELECTION BINDING_SHA256` for other
approved choices using the same CA file. Use each ID once. DNS Lab opens
only the files mapped to the signed ID. `--confirm-owner` approves the local inputs and
`--confirm-region` approves this regional choice for one run. For an export
with a login, add `--confirm-credentials`. Keep the mapping and digest local.

DNS Lab checks the installed signature, validity and revision again before
the first query. A changed revision, missing reference, unknown name, wrong
transport or changed binding stops the run with exit 2. Review the current
release and your original approval before retrying. No other choice is tried.
The usual lab limits and report apply. The updater never starts queries,
and the lab run leaves system DNS, routes, gateways and scan settings alone.

### Save a regional choice for Desktop and Mihomo

By default, `run-region` only measures the selected server. To prepare both
clients on this computer, first review the [Desktop prerequisites and CA
approval](#prepare-desktop-and-mihomo-together). Repeat the exact selected
`INPUT` from `--local-profile` and the same `DATA` as `--data`. The installed
preset must be in that existing Desktop data folder. Use your separately
approved PEM digest for Mihomo and your retained **original** binding.
On Windows, check the [private storage requirements](#regional-dns-pairs-on-windows) first.

```sh
proxy-workbench dns-lab run-region --data ./data --region-preset DE \
  --region-key "$PUBLIC_KEY" --region-revision 7 --confirm-region \
  --local-profile office personal-device.yaml selected-dns.json "$OFFICE_BINDING" \
  --ca-file lab-ca.pem --cases cases.json --rounds 2 --confirm-owner \
  --confirm-mihomo-ca-sha256 "$MIHOMO_CA_SHA256" \
  --save-desktop-pair personal-device.yaml ./data
```

Add `--confirm-credentials` only if you approve copying a login from the
private input into `mihomo.json` in plaintext. Every fresh query must match
over the signed transport. The run needs at least two matches, including
a positive A answer. Otherwise `profile.status` is `refused` and the command
exits 1. DNS Lab rechecks the signed release, local binding and CA after
measurement and again before publishing the folder. A changed revision,
expired release or changed input stops publication with exit 2. Review
the latest release and local files before retrying.

Look for `profile.status` equal to `written` and `profile.target` equal to
`mihomo_and_desktop`. The new `./data/dns-lab` folder never replaces an
existing folder. Record the country, revision and **new** binding from
`gateway.json` for Desktop in your trusted records. It covers the redacted
source and can differ from `OFFICE_BINDING`.
[Review and start each client separately](#prepare-desktop-and-mihomo-together).
The files are a snapshot. Installing or expiring a release leaves them intact.

### Refresh a saved regional pair

Stop the Desktop personal gateway and Mihomo. Leave your local DNS stand
running. Keep the original export, CA, installed release history and private
`dns-lab` folder together on this host. You can now update both client files
in place with a single confirmed run. macOS and Linux require atomic
directory exchange. [Windows](#regional-dns-pairs-on-windows) requires
the complete release digest and uses a recoverable two-step move.

For example, suppose you recorded revision 7 for DE and its Desktop
`binding_sha256` as `DESKTOP_BINDING`. You have since installed revision 8.
Review it with `show`. If it names `branch` with transport `doh`, supply
the matching local DoH selection and its **original** independently approved
`BRANCH_BINDING`. Use the same export and PEM as before. If the export has
a login, add `--confirm-credentials` to approve the plaintext Mihomo copy.

```sh
proxy-workbench region-presets show --data ./data --country DE --public-key "$PUBLIC_KEY"
proxy-workbench dns-lab run-region --data ./data --region-preset DE \
  --region-key "$PUBLIC_KEY" --region-revision 8 --confirm-region \
  --local-profile branch personal-device.yaml branch-doh.json "$BRANCH_BINDING" \
  --ca-file lab-ca.pem --cases cases.json --rounds 2 --confirm-owner \
  --confirm-mihomo-ca-sha256 "$MIHOMO_CA_SHA256" \
  --refresh-desktop-pair 7 "$DESKTOP_BINDING"
```

- Use `--refresh-desktop-pair` **instead of** `--save-desktop-pair`. Keep any
  separate report outside `dns-lab`. The old pair stores no release number.
  Use your original records. If they are missing, prepare a new pair after
  review. The command checks the archived signature, country and transport
  and compares all four private files with the expected pair. The archived
  release may have expired. Only the newly approved endpoint is queried.
- Only a newer, current signed revision can supply the new name and transport.
  The same local approvals and fresh answer checks apply as for the first
  export. A failed check, changed file, concurrent update or failed exchange
  leaves the old pair in place. For `atomic_refresh_unavailable` or
  `atomic_refresh_failed`, check platform and filesystem support. The
  command never falls back to replacing files individually.
- On `profile.status` of `updated`, verify `previous_revision`, `revision`
  and `transport`. Check the files, retain the new Desktop binding and revision,
  review the gateway again and reload the Mihomo profile. No client restarts
  automatically. A failure to save a separate report can still show
  `updated` on stdout. In `profile.warnings`, `directory_sync_failed` means
  the new pair is visible but durability is uncertain. Check it after restart.
  For `previous_pair_retained`, inspect private `.pwb-dns-*` leftovers in
  the data directory. They may contain a login.

### Regional DNS pairs on Windows

Run as an ordinary user. Use a private data directory on a fixed local
drive with persistent Windows access control lists. Check **Properties
→ Security → Advanced** for the data directory, `region-presets`, the local
profile, selection and CA, and the Desktop `dns-region` and `dns-lab`
folders and their contents. Your account must own them. Only your account,
SYSTEM and local Administrators may have access. Ensure private permissions
pass to new folders and files. Shared grants, links, junctions, network
paths or unverifiable permissions can block the operation. Workbench
does not change permissions. Keep both clients stopped during the update.

Use a full drive path or a path relative to the current directory. Avoid
drive-relative names such as `C:input.yaml`, alternate data streams and
mapped drives. Windows short names in a temporary directory are accepted
only when they expand to the same verified path. If you see `unsafe_storage`,
check the owner and permissions above and reopen the terminal without
administrator privileges.

Use the normal first save above. For a CLI refresh, add
`--region-sha256 "$RELEASE_SHA"` with the independently verified digest
as in the [transfer example](#apply-a-transferred-release). Desktop uses
`release_sha256` from the local approval. All four new files are staged
and checked before moving the old directory aside. There can be a short
interval without `dns-lab`. If the second move fails, Workbench attempts
to restore the verified original without overwriting an existing folder.

After an interruption, leave any `.pwb-dns-previous-*` directory in place.
Repeat the same refresh with the same approval, inputs and signed history.
In Desktop, review and confirm again. Fresh measurements must pass.
With `dns-lab` missing, Workbench verifies the saved original and finishes
the update. Workbench also reads back all four files in their final
location before removing the backup. With the new pair already present,
it checks all four files and returns `unchanged`. A conflicting backup
or a changed pair blocks recovery. Keep both clients stopped in this case
and check the original records. Never use a first save to bypass recovery.
Protect any remaining `.pwb-dns-*` folders, which may contain a plaintext
Mihomo login.

### Apply a transferred release

After [importing a signed release](../proxies/region-presets.md#transfer-a-signed-dns-reference-to-another-computer),
use the receiving computer’s own approved selection, export, trusted CA
and test cases. Keep the sender’s independently verified `release_sha256`
as `RELEASE_SHA`. Add `--region-sha256 "$RELEASE_SHA"` to `run-region`
for measurements, first save or refresh. It checks the complete installed
file against the transferred digest before queries and again before
publication. A mismatch gives `release_digest_mismatch`.

For example, to refresh an existing revision 7 pair after installing
revision 8, stop both clients and keep the local DNS stand running.
Follow the [refresh prerequisites](#refresh-a-saved-regional-pair),
including separate credentials approval if needed.

```sh
proxy-workbench dns-lab run-region --data ./data --region-preset DE \
  --region-key "$PUBLIC_KEY" --region-revision 8 --region-sha256 "$RELEASE_SHA" --confirm-region \
  --local-profile branch personal-device.yaml branch-doh.json "$BRANCH_BINDING" \
  --ca-file lab-ca.pem --cases cases.json --rounds 2 --confirm-owner \
  --confirm-mihomo-ca-sha256 "$MIHOMO_CA_SHA256" \
  --refresh-desktop-pair 7 "$DESKTOP_BINDING"
```

If the command was interrupted, repeat it with the same digest and inputs.
On macOS and Linux the working pair remains in place until the exchange.
For Windows follow the [recovery steps above](#regional-dns-pairs-on-windows).
If all four files
already match the new selection byte for byte, the pinned refresh checks
fresh answers and returns `profile.status` of `unchanged` without rewriting
them. This confirms the current contents only. A replacement still requires
the previous signed history and Desktop binding. For either `updated` or
`unchanged`, review the files and record the current revision and Desktop
binding before restarting clients. A hard interruption can leave private
`.pwb-dns-*` directories containing credentials. Keep them protected.

### Apply a signed revision in Desktop

Use this route for a **credential-free** pair. First
[transfer and install the signed release](../proxies/region-presets.md#transfer-a-signed-dns-reference-to-another-computer)
in the same Desktop data directory. Keep your independently trusted
publisher key and release digest. Stop both clients. Leave your own
loopback DNS stand running. Check [Mihomo trust](#export-dot-or-doh-to-mihomo)
before approving any write.

Create a private folder named `dns-region` beside the installed
`region-presets` folder. Keep it separate from the output `dns-lab`.
On POSIX use mode 0700 for the folder and 0600 for each file. Use
ordinary files owned by your account. Copy the following inputs intact.

- `device.yaml` is the original Workbench Clash export without logins.
- `gateway.json` is the selection from `--save-lab-profile` for that export.
- `lab-ca.pem` is the same public CA file used in that comparison.
- `cases.json` contains your [reserved test cases](#cases-file), including
  at least one A query with a nonempty expected answer.
- Write `approval.json` locally using your independent records. For example,
  replace each placeholder below with 64 hexadecimal digits. Use the exact
  approved country, revision and signed profile name. The CA digest covers
  the complete PEM file. Never copy a key or approval file from a release.

```json
{
  "schema": 1,
  "country": "DE",
  "revision": 7,
  "profile": "office",
  "public_key": "<trusted Ed25519 public key>",
  "release_sha256": "<approved complete signed release digest>",
  "binding_sha256": "<independently recorded local selection binding>",
  "ca_sha256": "<approved Mihomo CA digest>"
}
```

For a first save, `dns-lab` must be absent. For a
[refresh](#refresh-a-saved-regional-pair) on macOS, Linux or
[Windows](#regional-dns-pairs-on-windows), retain
the old signed history and all four old files. Update the approved
inputs for the newer release and add two fields to `approval.json`,
for example `"previous_revision": 7` and
`"previous_binding_sha256": "<previous Desktop gateway binding>"`.
A three-file import or a credentialed pair cannot be replaced this way.

1. Unlock the file vault and check the matching personal account in **My
   proxies**. In **Gateway → DNS Lab for a personal gateway → Check status**,
   select that account and choose **Review signed DNS revision**. This path
   ignores the separate import fields. It accepts no key, address, path or
   measurement from the browser.
2. Review the country, revision, signed warning, account, endpoint, transport,
   release and publisher fingerprints, CA and proposed Desktop binding.
   Preview sends no queries. Confirm this exact set and choose **Measure and
   apply DNS** within two minutes. Each attempt needs fresh consent.
3. Review matching answers, timeouts, p95 latency and outcome counts. Desktop
   runs two rounds over the selected DoT or DoH endpoint. All answers must
   match. A failed measurement leaves the current pair in place. A changed
   input, expired release or closed vault blocks publication. If the response
   is lost, inspect the saved files before retrying. An already matching
   refresh measures again without rewriting the files.
4. After success, record the displayed **Desktop** binding and revision.
   The binding may differ from the original selection because Desktop
   re-encodes the export. Reload `dns-lab/mihomo.json` manually and
   [review the personal gateway](#start-the-personal-gateway-in-desktop)
   separately. Desktop starts neither client and changes no system DNS,
   trust or routes. For a storage warning, follow the refresh checks above.

### Use the saved choice for a personal proxy

After saving the selection, you can separately opt in to
[encrypted upstream DNS in proxybroker serve](../automation/proxybroker.md#resolve-the-personal-proxy-over-dot-or-doh).
Use the same original export, private selection and CA file on the same
host. Keep your selected authoritative server running on its loopback
port. Configure direct A and AAAA answers for the proxy hostname on that
server. A family without an address must return authoritative NODATA.

DNS Lab cases still require `.test` or `.invalid` names. The gateway can
ask only for the exact upstream hostname shared by the approved export
and the selected checked account. It sends no client destinations to DNS
Lab. A successful lab comparison alone cannot establish that the server
has the correct records for your proxy.

#### Start the personal gateway in Desktop

1. In **My proxies**, unlock the file vault. Use a recently checked,
   authenticated HTTP, HTTPS or SOCKS5H account with the matching proxy
   hostname. Ordinary account checks use their own DNS settings.
2. Open **Gateway → DNS Lab for a personal gateway → Check status**.
   Choose one account and enter the 64 hexadecimal characters of
   `binding_sha256` recorded independently when you approved the selection.
   If you lack that trusted value, repeat the comparison before proceeding.
3. For a first import, choose three local files in the browser. Keep the
   original bytes intact. Select the **credential-free** Workbench Clash
   export (up to 8 MiB), the JSON selection from `--save-lab-profile` or
   `gateway.json` from `--save-client-pair` (up to 1 KiB), and the public
   CA certificate file (PEM, up to 256 KiB). Never select a private key.
   The browser sends the contents to the local Desktop service. You do not
   need to rename or move the files.
4. Choose **Review without DNS queries**. Verify the account ID and
   revision, server, transport, binding and SHA-256 of the entire CA file.
   Desktop checks the original files together in a private temporary
   directory. To keep them, confirm and choose **Save and verify files**
   within two minutes. Desktop creates a private `dns-lab` folder in its
   data directory, publishes all three files together and reads them back.
   The gateway remains stopped.
5. Review the saved selection. Confirm separately and choose **Start
   personal gateway** within two minutes. Desktop checks the files and
   account again. Each approval works once in this vault session.
6. Use the displayed loopback address in your client. The first client
   connection triggers the DNS queries. Failed validation or a DNS failure
   blocks the connection without a system DNS retry. Replacing a profile
   file blocks new connections. **Check status** checks local files only
   and does not probe server availability.
7. Choose **Stop this personal gateway** to close the listener. Repeat
   the review for each new session. This leaves system trust, system DNS
   and the rotating gateway unchanged.

If `dns-lab` already exists, Desktop skips import and reviews the existing
`device.yaml`, `gateway.json` and `lab-ca.pem` in place. Keep `gateway.json`
private to your user (0600 on macOS and Linux). Import refuses even an
empty folder or a link. To replace a selection, stop the gateway, move the
old folder aside and check status again. If saving was interrupted, first
check status and verify any saved selection against your independent record.

## Single-server transport options

`--transport auto` (default) uses UDP. If a reply with a matching ID arrives with TC (truncated) set, the query is retried once over TCP with a new ID, and the reply time includes both exchanges. With `udp` a truncated reply is the outcome `truncated`. `tcp` uses TCP only.

A truncated UDP reply cannot establish that the answer is empty. In `auto` mode only the final TCP response can confirm the result. A connection refusal yields `unreachable`, silence or a stalled response yields `timeout`, and EOF before the announced TCP length yields `malformed`. None of these supplies a response code or a latency sample. A complete DNS response with `REFUSED` records that code and counts as `rcode_mismatch`.

Each exchange shares one timeout across connection, sending and reading. The 60-second run budget also limits retries and pacing. If the next TCP attempt cannot start within the budget, the outcome is `budget_exhausted` and the retry does not increase `sent` or `tcp_fallbacks`.

## Report

The tool emits one JSON object. The exit code is `0` for `pass`, `1` for `fail` or a refused profile export, and `2` for `invalid_input`.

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

`compare_lab(server, cases, *, dot, doh, ca_file, rounds=1, timeout=1.0, qps=20.0, recommend=False, baseline=None, include_conditions=False)`
returns the comparison report. Without `recommend`, `baseline` or
`include_conditions`, its output is unchanged. Use the same endpoint
strings as on the command line. The four transports share the same
validated cases. `proxy_workbench.network.dns.lab_baseline` (also re-exported from
`proxy_workbench.network.dns.lab`) provides `recommend_transport`,
`build_case_conditions`, `build_run_conditions`, `load_baseline_file`,
`load_baseline_json`, `validate_baseline_report`,
`compare_with_baseline`, `validate_output_path` and `write_report_file`.

`compare_servers(servers, cases, *, transport='auto', ca_file=None, rounds=1, timeout=1.0, qps=20.0)`
(defined in `proxy_workbench.network.dns.servers` and re-exported from
`proxy_workbench.network.dns.lab`) runs the parallel multi-server comparison and
selection report.

`run_lab(server, cases, *, transport, rounds, timeout, qps)` returns the same report as the CLI. `load_cases(document)` and `load_cases_json(raw)` validate the cases. `LoopbackZone(records, zones=..., faults=...)` is the in-process fixture used by `self_test()` and the tests. It answers only for its zones, returns NXDOMAIN for unknown names in them, returns REFUSED outside them, and never recurses. Its `faults` simulate a faulty server in tests.

Run `python -m unittest tests.network.dns.test_dns_lab_reliability` to reproduce failures over local sockets. Use `faults={'a.lab.test': {'tc_udp', 'short_tcp'}}` to force a UDP retry followed by a TCP length prefix and DNS header with the body missing. `short_tcp` closes the stream, `stall_tcp` keeps it open, `drop_tcp` sends nothing and `refuse_tcp` returns a complete DNS refusal. With `tcp=False` the fixture reserves the TCP port without listening. Depending on the OS, connection attempts time out or receive a refusal.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
