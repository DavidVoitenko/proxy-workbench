# Prepare one private profile for several clients

`device-bundle` reads one local [Workbench device export](../vpn/vpn-devices.md).
It previews each requested client format and writes complete profiles for
compatible targets after confirmation. By default it checks structure
without running any client. You can also ask locally installed clients
to validate the generated files offline. The optional
[existing-server exchange](#send-a-test-through-the-running-server) and
[loopback check](#test-a-local-server-and-client-together) start temporary
listeners. No mode starts a subscription.

Use only a file you exported from Workbench and reviewed yourself. The
file cannot prove ownership, the current status of an account or whether
a grant has since been revoked. Supply `--confirm-owner` only if you still
have permission to use every access in the file.

## Preview

Choose a new directory under a trusted, existing local parent. For example,
to compare two sing-box versions with Clash and plain URI output, run

```sh
python -m proxy_workbench device-bundle \
  --input ./personal-device.yaml --input-format clash \
  --client sing-box@1.10.0 --client sing-box@1.14.0 \
  --client clash --client links \
  --output ./family-devices --confirm-owner --table
```

Each row gives the client, the input types it can represent, the rejected
record numbers with a reason and the proposed filename. Numbers start at
one in the input member list or the decoded URI lines. The selector itself
does not count as a member. One rejected record prevents that client's
file from being written. Compatible clients still get the whole selection
unless you [require every client to pass](#require-every-client-to-pass-in-offline-ci)
or require the whole bundle to pass an exchange through the
[running server](#send-a-test-through-the-running-server) or a
[temporary server](#test-a-local-server-and-client-together). For a mixed
URI list, the strict matrix can [omit individually approved records](#approve-individual-uri-omissions)
from every profile or [keep a different selection for each client](#keep-a-different-selection-for-each-client).

Omit `--table` to receive JSON. The `clients` array contains
`supported_input_types`, `rejected_records`, `rejected`, `ready` and
`filename` for each target. `confirmation` is null if no file can be
prepared. The preview creates no directory. Its output excludes addresses,
rules, credentials, local paths and the profile contents.

### Keep TCP destination limits

Start with a full Workbench profile saved after a
[signed regional update](../proxies/region-presets.md#limit-tcp-destination-ports).
For example, to prepare both formats from a sing-box file, preview

```sh
python -m proxy_workbench device-bundle \
  --input ./personal-device.json --input-format sing-box \
  --client clash --client sing-box@1.14.9 \
  --output ./limited-devices --confirm-owner
```

For a Clash source use `--input ./personal-device.yaml --input-format clash`.
Both conversions keep the manual selector, default exit, ordered exact
site rules and the same TCP destination ports for every allowed site.
UDP and unmatched destinations stay blocked. Check that both clients
are ready and that `allowed_tcp_port_count` matches the number of ports
you reviewed. The table shows the count too. Neither report lists the
ports or sites. Repeat the command with
[`--confirm "$CONFIRMATION"`](#write-the-reviewed-bundle) from this preview.
Changing even one port requires a fresh confirmation.

An empty regional list produces only rejections. Its count is zero, just
like any other profile with no allowed sites. Older profiles that allow
sites without a port filter omit the count and keep their original rules.
Workbench accepts port filters only with HTTPS exits and a single list of
1–32 distinct, increasing integers from 1 to 65535. It rejects mixed
filtered and unfiltered permissions, empty port matchers, direct routes,
extra selector choices and arbitrary YAML. URI targets including Hiddify
cannot keep these rules. If removing two different logins would leave
indistinguishable exits in the selector, `duplicate_exit` stops the
export. Keep both logins only if you approve plaintext credentials.

This is a local copy. The file alone cannot prove which signed release
produced it or fetch later changes. For a bundle issued with a manifest,
[verify the saved files](#verify-the-files-before-handoff) or
[reissue the checked bundle](#reissue-a-checked-bundle) to keep the exact
profile bytes. To apply a newer restriction, start from the updated full
profile and preview a new bundle.

## Check with installed clients

Use this mode when you have trusted local executables and independently
verified SHA-256 digests **of the executable files**. Use an absolute
path to each real file. Workbench rejects symbolic links and never
searches PATH, downloads a client or installs one.

```sh
python -m proxy_workbench device-bundle \
  --input ./personal-device.yaml --input-format clash \
  --client sing-box@1.14.0 --client clash \
  --check-client sing-box@1.14.0 /opt/clients/sing-box "$SING_BOX_SHA256" \
  --check-client clash /opt/clients/mihomo "$MIHOMO_SHA256" \
  --confirm-client-check --output ./checked-devices --confirm-owner
```

`--confirm-client-check` allows local programs to read candidate profiles
**even during preview**, including credentials if you explicitly retain
them. Use only a trusted program. A matching digest verifies the selected
bytes and cannot establish the publisher's identity. Supply one
`--check-client TARGET PATH SHA256` for every structured target in this
mode. The generic `links` and `base64` targets accept structural checks
only. Choose [`hiddify`](#check-a-hiddify-core-import) to check a URI list
with Hiddify Core. That target always requires a pinned checker.

| Target | Workbench minimum | Checks |
| --- | --- | --- |
| `sing-box@VERSION` | 1.11.0 | `sing-box version` must match the requested release exactly. Then `sing-box check -c config.json` must succeed. |
| `hiddify` | Hiddify Core 6.1.0 only | `hiddify-core version`, then `hiddify-core parse config.txt -o imported.json` and a comparison of the parsed records. |
| `clash` | Mihomo 1.19.35 | `mihomo -v` must meet the [minimum version](../../proxy_workbench/vpn/devices/bundle_check.py). Workbench ships [Mihomo 1.19.36](../../proxy_workbench/vpn-cores.json). Then `mihomo -t -d . -f config.yaml` must succeed. |

Each checked row includes `client_check` with `program`,
`minimum_version`, `installed_version`, `status` and `compatibility`.
Only `passed` allows that file to be written. By default, preview can succeed even
when some or all files are blocked. Check each row before confirming.

| Compatibility | What the local check established |
| --- | --- |
| `compatible` | The pinned version met the requirements and accepted the exact configuration (`passed`). |
| `incompatible` | The release is below a required minimum (`version_too_old`), the client rejected the file (`invalid_config`) or the parsed records changed (`import_mismatch`). |
| `unverified` | The requested check could not establish compatibility. Check the digest for `wrong_hash`, the target for `version_mismatch`, and structural rejection reasons for `not_run`. Timeouts, an unavailable sandbox and unreadable versions also prevent validation. |

The checker runs a verified private copy with a clean environment and
network access blocked by macOS `/usr/bin/sandbox-exec` or Linux
user and network namespaces with loopback down. Linux uses
`/usr/bin/unshare --user --map-current-user --net` or the equivalent
kernel calls when that path points to BusyBox. Both checks
have a five-second timeout each. Platforms without working isolation
can still use the default structural preview. Each check uses a temporary
directory (mode `0700`) with a private candidate file (mode `0600`).
Workbench removes it on return, discards diagnostics and only reports
the parsed version and status. A forced shutdown may leave temporary
files behind. Successful validation does not establish mobile import,
connectivity or DNS behavior.

To keep a saved DoT or DoH selection, use
[DNS Lab's checked sing-box export](../vpn/dns-lab.md#check-the-dns-profile-with-an-installed-sing-box)
with the original Workbench Clash selector, selection, trusted binding
and CA. It uses this same checker on the finished DNS profile and writes
one private JSON file. The typed DNS server and default domain resolver
raise the minimum to 1.12.0. The regular bundle converter accepts only
its original selector formats and cannot carry DNS overrides.

### Check a Hiddify Core import

Start with a Workbench `links` or `base64` file. This example checks
Hiddify Core against the owner-approved minimum on a local Mihomo installation.

```sh
python -m proxy_workbench device-bundle \
  --input ./personal-device.txt --input-format links \
  --server-data ./data --server-minimum hiddify-core 6.1.0 \
  --client hiddify --minimum-client hiddify 6.1.0 \
  --check-client hiddify /opt/clients/hiddify-core "$HIDDIFY_SHA256" \
  --confirm-client-check --with-manifest --output ./checked-devices --confirm-owner
```

Check the `hiddify-core` release itself. Its bundled sing-box fork has a
separate version. A lower release gives `version_too_old`, a higher one
gives `version_unverified` and a prerelease or wrong program gives
`invalid_version`. No candidate is passed to these binaries.
A higher minimum in the server policy can therefore block every currently
verified Hiddify release.

On success the file is `hiddify.txt`. Workbench compares the number, order,
host, port, HTTP or SOCKS5 type, TLS settings and credentials of the parsed
entries with the exact URI file. Missing entries, added options, duplicate
tags and changed values block the whole file. The temporary JSON stays
private. `--recheck` and `--reissue` repeat the import. The two optional
exchange modes are unavailable for Hiddify (`hiddify_exchange_unsupported`).
Use a separate bundle to run those tests with Mihomo and sing-box.

**Keep structured profiles in their original client.** In an isolated
Linux ARM64 test, Hiddify Core 6.1.0 reported success while dropping
`route.rules` from sing-box and Clash imports, including the UDP rejection.
Its Clash conversion also changed the manual selector to automatic testing.
Workbench refuses both structured input formats for this target before
launch. A `socks5h` URI is refused because the parser loses the remote DNS
marker. This check covers the local parser only. It cannot verify a phone,
the app's saved settings or a connection to a remote server.

To repeat the [integration tests](../../tests/vpn/test_profiles218.py) use a
disposable loopback-only Linux ARM64 guest and a regular user with user
and network namespaces. Set `PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE` to the
pinned 1.19.36 archive and `PROXY_WORKBENCH_TEST_HIDDIFY` and
`PROXY_WORKBENCH_TEST_SING_BOX` to the absolute paths of the unpacked
6.1.0 and 1.14.11 executables. For the rejection tests set
`PROXY_WORKBENCH_TEST_HIDDIFY_600` and `PROXY_WORKBENCH_TEST_SING_BOX_BETA`
to Hiddify Core 6.0.0 and sing-box 1.15.0-beta.1 respectively.
Run `python -m unittest -v tests.vpn.test_profiles218`.

## Apply the server's client requirements

### Create a snapshot from the installed server core

On the server host, pass the same local data directory used by the
[Workbench core installer](../development/vpn-distribution.md). Supply the approved
server minimum for each selected program with `--server-minimum`. Mihomo
reports its own version only. The client minima come from the server
owner's policy. Keep the separate `--minimum-client` approval for each
client target, even if it matches the server minimum.

```sh
python -m proxy_workbench device-bundle \
  --input ./personal-device.yaml --input-format clash \
  --server-data ./data --server-minimum mihomo 1.19.35 \
  --client clash --minimum-client clash 1.19.35 \
  --check-client clash /opt/clients/mihomo "$MIHOMO_SHA256" \
  --confirm-client-check --output ./checked-devices --confirm-owner
```

For multiple sing-box targets, add one `--server-minimum sing-box X.Y.Z`
and a separate check and approval for each target. Supply exactly one
server minimum per selected program. Choose `clash`, `sing-box@VERSION` or
`hiddify` with its corresponding checker.

Even in preview, Workbench verifies the selected local executable against
the packaged manifest and runs a private copy with `-v` under the same
network isolation as the client checks. The server probe receives no
profile. A version that differs from the selected release gives
`server_version_mismatch`. The preview shows `server_version` and the
proposed `server_snapshot` filename. After confirmation, Workbench
checks the installation and version again before publishing `server.json`
alongside the compatible profiles. If no client passes, nothing is written.

To compare an earlier snapshot, add
`--server-requirements ./checked-devices/server.json` to the same preview
with a **new** output directory. Workbench compares the release and the
entire program-to-minimum mapping. A difference stops the export with
`stale_server_requirements`. Review the changes, then omit the old file
to create a fresh snapshot. Workbench never replaces the previous bundle.
By itself this checks the installation selected for the next run. To
verify the process already running on the same host, use the additional
option below.

### Verify the running Mihomo version on Linux

If you already run the installed binary under your own non-root account,
add `--running-server PID CONFIG` to the installed-core check. For example,
use the PID of your existing process and its private local JSON file.

```sh
python -m proxy_workbench device-bundle \
  --input ./personal-device.yaml --input-format clash \
  --server-data ./data --server-minimum mihomo 1.19.35 \
  --running-server "$MIHOMO_PID" ./private/config.json \
  --client clash --minimum-client clash 1.19.35 \
  --check-client clash /opt/clients/mihomo "$MIHOMO_SHA256" \
  --confirm-client-check --confirm-owner --with-manifest --output ./checked-live
```

The JSON file must belong to you, have no group or other permissions
and be at most 8 MiB. The check uses `mixed-port`, `external-controller`
in the form `127.0.0.1:PORT` and `secret` (32–128 ASCII letters, digits,
underscores or hyphens). The two ports must differ and be in 1024–65535.
Keep the secret in the file. Never pass it on the command line.

Even in preview, Workbench checks the process's user, network namespace,
executable identity and SHA-256 against the selected installation. Both
IPv4 listeners must belong to that PID on `127.0.0.1`. Workbench checks
each connected socket in `/proc` before sending anything. It expects an
anonymous `GET /version` to return 401, then authenticates and requires
the live version to equal the installed release. It sends no profile,
starts no server and changes no settings. A successful check reports
`server_source` as `running_core`. It does not prove which full configuration
the process loaded or establish reachability from a device. Client
minima still come from your policy. You can also test the
[existing process](#send-a-test-through-the-running-server) or a
[temporary server](#test-a-local-server-and-client-together).

A missing process, unreadable socket ownership or a different executable
gives `running_server_unverified`. Check the private settings for
`invalid_running_config` or `running_server_auth_failed`. A different
live release gives `server_version_mismatch`. There is no fallback to
the installed version alone. Repeat the preview after a restart or
configuration change. Confirmation binds the process and configuration,
and Workbench repeats the live check just before publishing.

With `--with-manifest`, the manifest records `running_core` without the
PID, path or secret. Each later `--recheck` or `--reissue` requires
`--running-server` with the current process and `--server-data` again
(`running_server_required` if the process check is omitted). The saved
`server.json` alone remains an offline policy snapshot.

### Send a test through the running server

Use `--confirm-running-exchange` with `--running-server` in an isolated
Linux guest or network namespace where **only lo exists**. Start with
an existing test instance in `direct` mode, with `allow-lan` disabled.
The mixed listener must accept local HTTP CONNECT without a proxy login.
The controller still requires its secret. Keep the instance isolated and
idle for the whole check. Leave your regular server's routing and
authentication settings alone.

```sh
python -m proxy_workbench device-bundle \
  --input ./personal-device.yaml --input-format clash \
  --server-data ./data --server-minimum mihomo 1.19.35 \
  --running-server "$MIHOMO_PID" ./private/config.json --confirm-running-exchange \
  --client clash --minimum-client clash 1.19.35 \
  --check-client clash /opt/clients/mihomo "$MIHOMO_SHA256" \
  --confirm-client-check --confirm-owner --with-manifest --output ./checked-exchange
```

Even in preview, Workbench reads the live mode, mixed port and LAN setting
from the authenticated controller's `/configs`. After each offline profile
check passes, a fresh verified copy of that client runs with a temporary
one-member selector. It sends HTTP CONNECT to the **existing** mixed
listener. The destination is a temporary socket on `127.0.0.1`. Workbench
checks the socket owners on all three hops and requires independent random
bytes in both directions. It rechecks the process and mode around the
exchange. Only the temporary client is stopped. The running pair receives
no saved profile, credentials or destination. The controller secret stays
out of the client configuration.

Look for `clients[].client_check.running_exchange` in JSON or
`Running HTTP CONNECT` in the recheck table. Each client needs `passed`.
A prior rejection gives `not_run`. An extra interface or unsafe live
settings give `running_exchange_unsafe`. A login challenge, unverifiable
peer or failed byte check can give `running_exchange_failed` or
`running_exchange_timeout`. An incomplete preview withholds the entire
bundle (`running_exchange_incomplete`, no confirmation). Workbench never
changes routing, switches to a replacement server or retries on another
network.

Keep the flag for the confirmed write. With `--with-manifest`, the saved
`running_exchange_required` also requires the flag on every `--recheck`
and `--reissue` (`running_exchange_confirmation_required` if omitted).
By default this tests one HTTP CONNECT per client regardless of profile
protocols. To check the profile protocols on **this same server**, add
`--confirm-running-protocols` alongside `--confirm-running-exchange`.
The original HTTP CONNECT remains mandatory. A client with one or more
SOCKS5 entries also gets a separate SOCKS5 CONNECT over TCP. Its new,
temporary configuration selects only the synthetic SOCKS5 upstream on
the verified mixed port. That port must accept SOCKS5 without a login.
Each exchange repeats the process, socket and byte checks above. No UDP
or remote DNS behavior is tested.

The mixed listener has no approved TLS settings for this test. An HTTPS
entry gives `running_exchange_unsupported` and blocks the bundle. To test
HTTPS on a temporary server, see the [separate loopback check](#test-a-local-server-and-client-together).
Neither check establishes remote access or device import.

With both flags, inspect `clients[].client_check.running_exchange_protocols`
or the `Running protocols` column. A failed check stops that client's
remaining exchanges, which show `not_run`. Any failure gives exit 2,
even in preview, and blocks publication. A new manifest records
`running_protocols_required`. Repeat both flags for rechecks and reissues,
including the confirmed write.
Omitting the second flag gives `running_protocols_confirmation_required`.
File-only verification remains available without either flag.

### Test a local server and client together

On macOS or Linux, run as a regular user and add `--confirm-loopback-check` to
the installed-core command. For example, to test the installed Mihomo
server with both pinned clients, run

```sh
python -m proxy_workbench device-bundle \
  --input ./personal-device.yaml --input-format clash \
  --server-data ./data --server-minimum mihomo 1.19.35 --server-minimum sing-box 1.11.0 \
  --client clash --minimum-client clash 1.19.35 \
  --check-client clash /opt/clients/mihomo "$MIHOMO_SHA256" \
  --client sing-box@1.14.9 --minimum-client sing-box@1.14.9 1.11.0 \
  --check-client sing-box@1.14.9 /opt/clients/sing-box "$SING_BOX_SHA256" \
  --confirm-client-check --confirm-loopback-check --with-manifest \
  --output ./tested-devices --confirm-owner
```

Keep the flag on the confirmed write. Workbench automatically tests each
distinct proxy protocol in each accepted profile after checking its exact
bytes offline. Two clients with both HTTP and SOCKS5 require four successful
exchanges in preview and four more on write. Repeated entries of the same
protocol share one test per client.

| Client to Mihomo server | Loopback check |
| --- | --- |
| HTTP | Authenticated HTTP CONNECT over TCP |
| SOCKS5 | Authenticated SOCKS5 CONNECT over TCP, with UDP disabled in the profile |
| HTTPS | Authenticated HTTP CONNECT inside TLS to the local Mihomo proxy |
| SOCKS5h | Refused by the structured profile check before launch |

For a local pair, Workbench reserves both input ports while writing the
configurations. It releases each port just before starting its process
and checks the listener owner. If another process acquired a port, the
check cannot confirm the pair. Stop competing work and retry the preview.

For HTTPS the selected client establishes TLS directly to a temporary
Mihomo listener on `127.0.0.1`. Workbench generates a fresh, short-lived
self-signed certificate for that IP for each pair. The Mihomo client checks
its SHA-256 fingerprint. The sing-box client trusts that certificate for
this outbound and checks the IP. Verification stays enabled. Workbench
neither changes system trust nor saves test certificates, private keys or
fingerprints in the exported files. The destination behind the proxy
exchanges random bytes and does not have to serve HTTPS.

For each supported protocol Workbench starts fresh verified copies of the
selected programs. It generates a separate one-member `Personal` selector
using the ordinary profile renderer, loopback addresses and one-time logins.
A local socket issues HTTP CONNECT to the client. The client uses the
protocol in the table to reach the server, which connects to a temporary
listener on `127.0.0.1`.
The macOS sandbox limits each program to its own listening port and the
next local port.

On Linux, use a Python installation or virtual environment with Workbench
and its dependencies available in isolated mode (`python -I`). The kernel
must allow unprivileged user and network namespaces and access to the
child processes through `/proc`. Workbench starts a separate helper for
each pair and protocol. It creates a new network namespace and brings up
only its own `lo`. Both programs share this private loopback network.
The host's interfaces and routes stay unchanged. Linux checks each
program's executable, user, group, privileges and network namespace,
then matches TCP sockets to process descriptors. If isolation or
verification fails, Workbench blocks the export. It never retries on
the host network. Use only trusted executables. Network namespaces
do not restrict access to your files.

Workbench compares the versions reported by both private copies with
the releases that passed the installed server and offline client checks.
A difference gives `loopback_version_mismatch` before either listener starts.
Workbench checks the socket owners on all three hops, sends random bytes
and requires a separate random reply through the same tunnel. It stops
the temporary processes and removes their private directories. The
running pair receives no private profile data. The test cannot verify the
user's endpoints, destination policy, credentials, DNS, a remote deployment
or mobile import.

Read `clients[].client_check.loopback_protocols` or use `--table` for the
individual results. The overall `loopback_status` is `passed` only if all
protocols passed. `not_run` means an earlier
check blocked it. An unavailable platform or sandbox, a timeout, an
unverified peer, a failed tunnel or incorrect bytes give
`loopback_unavailable`, `loopback_timeout`, `loopback_unverified_peer`,
`loopback_failed` or `loopback_mismatch`. The client remains `unverified`.
If the client rejects the certificate, the exchange can fail or time out.
Workbench never retries HTTPS as plain HTTP.
One rejected or unverified client blocks the entire initial export
(`loopback_incomplete`, no confirmation) and any reissue.

With `--with-manifest`, the approved manifest records `loopback_required`.
Each `--recheck` and `--reissue` of that bundle requires
`--confirm-loopback-check` again, otherwise Workbench stops with
`loopback_confirmation_required`. A snapshot alone cannot run a test and
gives `server_probe_required`. Older manifests have no such requirement.
Add the flag to a reissue to make it mandatory for the new bundle.
Offline export remains available without the flag.

### Use a saved snapshot offline

If the installation is elsewhere, obtain the snapshot from the server
owner or save the reviewed values in a private UTF-8 JSON file, for
example `server.json` (mode `0600`, up to 4096 bytes). With
`--server-requirements` alone, Workbench cannot verify the file's origin
or detect later changes on the server.

```json
{
  "schema": 1,
  "serverVersion": "1.19.35",
  "minClientVer": {"mihomo": "1.19.35", "sing-box": "1.11.0"}
}
```

Include the minimum for each selected program. Use `mihomo` for `clash`,
`sing-box` for all sing-box targets and `hiddify-core` for `hiddify`.
Use explicit `X.Y.Z` versions.
Duplicate keys, other fields and missing program requirements cause
`invalid_server_requirements`. This file requires a pinned checker for each target.

Choose an approved minimum for each target before running the check.
For example, to require sing-box 1.14.0 even though the server accepts
1.11.0, run

```sh
python -m proxy_workbench device-bundle \
  --input ./personal-device.yaml --input-format clash \
  --server-requirements ./server.json \
  --client sing-box@1.14.0 --minimum-client sing-box@1.14.0 1.14.0 \
  --client clash --minimum-client clash 1.19.35 \
  --check-client sing-box@1.14.0 /opt/clients/sing-box "$SING_BOX_SHA256" \
  --check-client clash /opt/clients/mihomo "$MIHOMO_SHA256" \
  --confirm-client-check --output ./checked-devices --confirm-owner
```

You can use `--minimum-client` without a server file to enforce a local
minimum. All server options and `--minimum-client` require installed-client
checks and exactly one approved minimum per checked target.
Use a release within the project limits in the table above. A missing
approval gives `missing_client_minimum`. Invalid or duplicate approvals
give `invalid_client_minimum`. By default, installed-client checks use the
project minimum.

The preview shows `server_version` from the snapshot. Each `client_check`
lists the profile's `versioned_fields`, `profile_minimum_version` and,
when supplied, `approved_minimum_version` and `server_minimum_version`.
The highest of these limits becomes `minimum_version`. A program reporting
an older `installed_version` gets `version_too_old` before it receives a
profile. The sing-box rule action for UDP rejection requires 1.11.0.
Its `maximum_verified_version` is 1.15.0. Mihomo's project minimum covers
the manual selector and routing rules as a group. Workbench also checks
the final field names and refuses unreviewed options before running the
client. Compatible targets remain eligible for writing.

### Require every client to pass in offline CI

On macOS and a loopback-only Linux ARM64 guest, the CLI checked the same
profile with installed Mihomo 1.19.35 and sing-box 1.14.9. A wrong binary
hash or incompatible client minimum prevented publication to a new folder.
Successful reissue preserved the original files. This test exercised the
local clients without connecting a phone or deploying a remote server.

Add `--require-client-matrix` to check one owned profile against at least
two pinned client releases and one server policy. For example, run this
preview on a private runner with the installed server and both clients
already present.

```sh
python -m proxy_workbench device-bundle \
  --input ./personal-device.yaml --input-format clash \
  --server-data ./data --server-minimum mihomo 1.19.35 --server-minimum sing-box 1.11.0 \
  --client clash --minimum-client clash 1.19.35 \
  --check-client clash /opt/clients/mihomo "$MIHOMO_SHA256" \
  --client sing-box@1.14.9 --minimum-client sing-box@1.14.9 1.11.0 \
  --check-client sing-box@1.14.9 /opt/clients/sing-box "$SING_BOX_SHA256" \
  --require-client-matrix --confirm-client-check --confirm-owner \
  --with-manifest --output ./checked-matrix
```

For a remote installation, replace `--server-data` and both
`--server-minimum` arguments with `--server-requirements ./server.json`.
This tests the reviewed snapshot only. Neither example starts a listener.
Each release needs its own checker and approved minimum. Two versions
of sing-box also work. Generic URI files cannot serve as checked targets.

Use the process exit status as the CI result. Exit 0 means every selected
client accepted its complete candidate. Workbench verifies the pinned
versions, server and source again before returning a successful preview.
Exit 2 blocks the entire export. A single target gives
`multiple_clients_required`. After validation, inspect each
`clients[].client_check` for its release, effective minimum and result.
An incompatible client gives `client_incompatible`. If the remaining
problem is an inconclusive or skipped check, expect `client_unverified`.
Both failures withhold confirmation and keep the per-client results
even when you supplied an earlier confirmation.

Within one offline matrix command, Workbench can reuse a private executable
after checking its SHA-256. Before reuse, it reads both the original and the
private copy and compares every byte with the verified bytes held in memory.
It runs the version probe in a fresh directory, checks the executable again
and only then supplies a profile if needed. A confirmed write starts over.
Keep the original programs in place until the command finishes.

Keep the flag for the confirmed write. With `--with-manifest`, the
trusted manifest carries `client_matrix_required` into rechecks and
reissues automatically. An installed-core matrix still needs
`--server-data`. Two saved targets upgraded to the same program and
release give `duplicate_client` even if each file passes individually.
Older Workbench versions may reject these manifests. You can add the
flag when reissuing an older bundle to require it for the new one.

### Limit memory for offline checks

On a small machine, add `--client-cache-mib 0` to the offline matrix
command above to use fresh copies and streaming SHA-256 throughout.
For a smaller cache, use a whole number of MiB from 1 through 144, for
example `--client-cache-mib 64`. The setting applies to one command.
Repeat it on the confirmed write if you want the same limit. Changing
the limit preserves the approval and manifest.

Use the option once with an offline `--require-client-matrix` export,
`--recheck` or `--recheck-bundle`, including reissues. Other uses,
including `--verify-files`, a running server or a temporary loopback
pair, return `invalid_arguments`. Those modes have no executable cache.

By default, Workbench retains up to 144 MiB of verified executable
bytes across all clients and the installed core. It also caps retention
at one quarter of estimated available memory, even with an explicit
limit. On Linux this estimate includes readable cgroup v2 limits up the
parent chain and a finite process address-space limit. Workbench samples
once when checking the first eligible executable. If the estimate is
unavailable, it streams. The cap covers only retained executable bytes.
Allow additional memory for Workbench, each validator and the OS.

Hard-linked originals and programs that exceed the remaining budget
use fresh copies and full streaming hashes. If memory allocation fails
during capture or comparison, Workbench drops the retained blocks and
restarts the interrupted check from byte zero with streaming SHA-256.
It still verifies the original and the private copy before reuse.
A mismatch stops that check. The installed core keeps its independent
manifest checks. See [measurements for two clients](#offline-matrix-work-per-command).

### Approve individual URI omissions

Use the [strict matrix command](#require-every-client-to-pass-in-offline-ci)
with `--input ./personal-device.txt --input-format links` or a Workbench
`base64` export. If the only incompatibility in every target is the remote
DNS marker on some `socks5h` records, the first preview exits 2 with
`omission_approval_required`. It gives no write confirmation. No client
receives the incompatible list.

Inspect the original file privately. Each `omissions[]` item shows the
one-based decoded line number (`record`), protocol, reason, approval status
and a separate `approval_sha256`. The table prints the corresponding
argument for each line. For example, if you approve dropping lines 2 and 5,
add these arguments to the same preview command.

```sh
--approve-omission 2 "$LINE_2_SHA256" --approve-omission 5 "$LINE_5_SHA256"
```

Every listed line needs its own approval. A missing one keeps the bundle
blocked. A duplicate, stale digest or attempt to omit another record gives
`invalid_omission_approval`. Repeat the first preview if the input, target
releases, minimums, pins, policy or output changes.

Review `included_records` and `omissions` in the new preview. Every client
checks the same remaining records. Numbers still refer to the original
input, even on a client failure. Workbench never rewrites an omitted line
as HTTP or SOCKS5. An empty selection, malformed input, duplicate identity,
unsupported selector policy or failed client check still blocks export.

Keep all approval arguments and add `--confirm "$CONFIRMATION"` from the
successful preview. Workbench repeats the checks before publishing the
whole bundle. Keep the JSON report with your review if you need the
omission history. The saved manifest covers the resulting files. Rechecking
or reissuing those files does not accept omission arguments.

### Keep a different selection for each client

Suppose a reviewed URI list contains HTTP on line 1, SOCKS5 on line 2
and SOCKS5H on line 3. The recipient using Clash accepts only HTTP and
HTTPS. The recipient using sing-box can also use SOCKS5. To keep line 2
in the sing-box profile, run the strict matrix with a limit for Clash.

```sh
python -m proxy_workbench device-bundle \
  --input ./personal-device.txt --input-format links --output ./devices \
  --server-requirements ./server.json --with-manifest \
  --client clash --minimum-client clash 1.19.35 \
  --check-client clash /opt/clients/mihomo "$MIHOMO_SHA256" \
  --client sing-box@1.14.9 --minimum-client sing-box@1.14.9 1.11.0 \
  --check-client sing-box@1.14.9 /opt/clients/sing-box "$SING_BOX_SHA256" \
  --require-client-matrix --per-client-subsets --client-protocols clash http,https \
  --confirm-client-check --confirm-owner --table
```

Use `links` or `base64` input. Each target defaults to `http,https,socks5`.
You can narrow this list once per target using `--client-protocols TARGET LIST`.
This is a recipient restriction you supply. Workbench still checks the
exact resulting profile with the pinned client. The remote DNS marker
on `socks5h` cannot be preserved by any checked target. Workbench never
converts it to `socks5`.

The example exits 2 with `omission_approval_required`. Review the proposed
selection and each `omissions[]` item. Line 2 has reason
`excluded_by_client_protocols` for Clash. Line 3 has reason
`remote_dns_marker_not_representable` for both targets. To accept these
three omissions, append the three arguments printed by the table to the
same command, using each pair's own `approval_sha256`.

```sh
--approve-client-omission clash 2 "$CLASH_2" \
--approve-client-omission clash 3 "$CLASH_3" \
--approve-client-omission sing-box@1.14.9 3 "$SING_3"
```

Missing approvals block every client check. Stale, extra and duplicate
approvals fail with `invalid_omission_approval`. Keep the target labels
exactly as printed. The shared `--approve-omission` option cannot be mixed
with this mode. A target with no records left gives `empty_client_subset`.
If removing logins would make two retained records identical,
`duplicate_exit` blocks the export.
Other rendering or validation failures cannot be approved as omissions.

Review each client's `included_records` in source order and `output_records`
in file order. Both use one-based positions in the original decoded list.
The example keeps line 1 for Clash and lines 1 and 2 for sing-box.
Repeat the successful preview with all the same arguments and one
`--confirm "$CONFIRMATION"`. Every client must pass again before the
whole folder appears. Give each recipient only their file. Keep the JSON
report privately for the mapping and omission history. With `--with-manifest`
you can [reissue the selections after an update](#reissue-different-selections-after-an-update).

## Write the reviewed bundle

Repeat the same command with the digest from the preview.

```sh
python -m proxy_workbench device-bundle \
  --input ./personal-device.yaml --input-format clash \
  --client sing-box@1.10.0 --client sing-box@1.14.0 \
  --client clash --client links \
  --output ./family-devices --confirm-owner --confirm "$CONFIRMATION"
```

The digest covers the input and destination paths, source bytes, credential
decision, requested targets and generated files. If the plan changes,
preview it again. In installed-client mode keep all checker arguments
when adding `--confirm "$CONFIRMATION"` to your preview command. The digest
also covers checker paths, executable digests, results, approved minima
and the server snapshot's path and exact bytes when supplied. With
`--server-data` it also covers the active executable path, SHA-256,
verified release and generated snapshot. Workbench repeats the checks
before writing. After staging the files privately, Workbench probes
the pinned clients for the selected profiles again without giving them a
profile. It checks the versions, the active server core when selected,
the original input and any server snapshot before publishing.
If any check fails or the files change, repeat the preview. It refuses to replace an existing
destination.
Keep both the original and the new files private. On POSIX, the input
must belong to the current user with no group or other permissions. The
output parent must belong to that user and exclude group and other writes.
New files use mode `0600` inside a `0700` directory.

By default the export omits credentials. If the input contains credentials,
the receiving device may need a separate login. To retain them, add both
`--include-credentials` and `--confirm-credentials` to the preview and the
write command. This writes reusable credentials in plaintext or reversible
encoding. Missing credentials cannot be reconstructed.

## Recheck a saved bundle

Before the first export, add `--with-manifest` to both the preview and
the confirmed write. Choose [the installed server core](#create-a-snapshot-from-the-installed-server-core)
or [a reviewed server snapshot](#use-a-saved-snapshot-offline).
With `--server-requirements` alone, this option saves an exact private
copy of the supplied file as `server.json`. The manifest records that
the requirements came from a snapshot. Older Workbench versions may
reject these manifests. Existing installed-core manifests still work.

Keep the preview's `manifest_sha256` separately in a trusted place.
Use `confirmation` for the write. It covers the manifest too. Only
successfully checked profiles appear in the private `bundle.json`, with
their SHA-256 values, the original client releases and the digest of
`server.json`. Exports without this option keep their usual file layout.
An older folder alone cannot establish what you originally approved.
Never derive a trusted digest from the folder you are about to check.

### Compare selected bundles in Desktop

Before sharing a private copy, open **Advanced mode → Mobile & Clients →
Check device bundles before or after copying**. Repeat the check on the
receiving computer with the same trusted manifest digests, the current server
policy and the intended client's own executable. You can leave VPN setup off.

1. Select the **current** server requirements JSON from the server owner.
   Enter its SHA-256 obtained separately. This fingerprint covers the exact
   policy bytes, including line endings. Desktop cannot verify the running
   server or the freshness of this policy.
2. Select the unpacked client executable. The browser computes SHA-256
   locally without running the file. Enter the owner's approved minimum
   yourself, even if Desktop recognizes the release.

   - **Release identified by SHA-256** fills the program, version and
     fingerprint and displays the build platform. Compare the platform
     with the intended device. The list identifies Mihomo `1.19.36` and
     [sing-box `1.14.11`](https://github.com/SagerNet/sing-box/releases/tag/v1.14.11)
     for macOS, Linux and Windows on ARM64 and AMD64. Only the exact executable
     bytes match. Renaming a file has no effect. A conflicting program,
     version or fingerprint blocks the check.
   - **Unknown release** requires a manual declaration. Choose `sing-box`,
     `mihomo` (Clash) or `hiddify-core`. Enter the exact `X.Y.Z` release
     and executable SHA-256 from the same trusted independent source.
     Do not use the archive digest or a value computed from the file
     being checked. If either detail is missing, use
     [file verification](#verify-the-files-before-handoff) alone.

3. In **Bundle 1**, select `bundle.json`, the original `server.json` and
   every profile in one file picker. Enter the manifest SHA-256 saved
   separately at export. Use **Add bundle** for each additional set.
   Select up to 16 bundles and 16 profiles in total, up to 20 MiB combined.
   Limits per file are 32 KiB for a manifest, 4 KiB for server requirements,
   8 MiB for a profile and 256 MiB for the separately selected executable.
4. Confirm permission. Allow checks of profiles with credentials separately
   if applicable. Choose **Verify and preview**. Changing the selection
   clears the result and requires fresh consent. Use **Close and clear**
   to discard inputs.

Read each numbered result. A missing, extra, malformed or changed file
blocks the entire affected set. Recover the original files from trusted
storage. Other sets keep their own results. **SHA-256 ≠** beside the
server versions means the verified saved and current policy bytes differ.
Review the change even when both server releases show the same number.
A server downgrade blocks the version comparison.

**Profiles within version limits** counts only profiles of the chosen core
in intact selections. The effective minimum is the highest of the saved
release, the profile format floor, today's server minimum and the owner's
minimum. A missing server minimum or a release above a verified ceiling
leaves the version unverified. For example, with a server minimum of
`1.13.5`, sing-box `1.13.5` can meet a saved `1.13.5` profile's limits
while falling short of another profile saved for `1.14.0`.

The browser sends the selected bundle and policy bytes to the local
Desktop session for in-memory checks. For the client, the browser sends
only the program, version, approved minimum and fingerprints after
confirmation. No paths or client binaries are sent. Desktop checks the
release against the reported digest and rereads the selection before
showing the result. It cannot inspect unselected files, directory
permissions, links or subsequent edits.
Use the CLI below to verify the whole private directory. A version match
does not prove actual client acceptance, device import, connectivity or
permission to use a profile. For a required matrix, server probe, exchange
or reissue, run the [full recheck](#recheck-with-the-installed-server-core).

### Verify the files before handoff

If you have the private folder and its separately saved digest, add
`--verify-files` to inspect every saved profile **without running a client
or server**. For one bundle, run

```sh
python -m proxy_workbench device-bundle \
  --verify-files --recheck ./checked-devices \
  --manifest-sha256 "$MANIFEST_SHA256" --confirm-owner --table
```

For several folders, pair each with its own trusted digest. The limit is
16 folders and 16 profiles in total.

```sh
python -m proxy_workbench device-bundle \
  --verify-files --recheck-bundle ./laptop "$LAPTOP_MANIFEST_SHA256" \
  --recheck-bundle ./phone "$PHONE_MANIFEST_SHA256" --confirm-owner --table
```

Add `--confirm-credentials` if the profiles include logins. Workbench
checks the private directory, manifest, saved server snapshot and profile
bytes and structure. It reports each damaged or missing profile and keeps
checking the others. If the manifest itself cannot be verified, Workbench
skips the profiles in that folder and continues with the next folder.
An extra file also blocks the handoff. No files are written.

**Use the overall exit status.** Exit 0 means every bundle passed the
file checks. Exit 2 means at least one failed or the request was invalid.
The table numbers folders in command order and totals passed and failed
profiles by original client target. Without `--table`, the
`device-bundle-files/1` JSON report includes `bundles[].code`,
`bundles[].snapshot`, `bundles[].clients[].code` and `client_summary`.
Counts cover profiles from verified manifests only. A profile can match
while its folder fails because of a bad snapshot or an unexpected file.
A change during verification invalidates earlier results for that folder.
The report omits paths, digests, addresses and credentials.

This checks saved files only. It cannot establish current compatibility,
satisfy a client matrix or exchange requirement, or authorize reissue.
For those checks, omit `--verify-files` and follow the instructions below.

### Recheck with the installed server core

After upgrading a client or the local server core, run the following
for a bundle containing one Clash profile. Use the digest of the
**current** client executable and the **original** manifest digest.

```sh
python -m proxy_workbench device-bundle \
  --recheck ./checked-devices --manifest-sha256 "$MANIFEST_SHA256" \
  --server-data ./data --server-minimum mihomo 1.19.35 \
  --minimum-client clash 1.19.35 \
  --check-client clash /opt/clients/mihomo "$MIHOMO_SHA256" \
  --confirm-client-check --confirm-owner
```

Supply a checker and an approved minimum for **every saved target**.
For sing-box, keep the original label such as `sing-box@1.14.0` even
when the pinned executable is now 1.15.0. Add `--server-minimum sing-box`
with the current server policy once for all sing-box profiles. Add
`--confirm-credentials` if the saved profiles contain logins. The
checker receives a private copy of the exact profile, including any
credentials. The command needs no source export and writes nothing to
the bundle. Keep the saved snapshot in place. With `--server-data`, the
command verifies the current server installation and builds a fresh
snapshot in memory. An optional `--server-requirements` file must match
this **current** snapshot. A failed installation check stops the command.

### Check several saved profiles with a server snapshot

When the server is elsewhere, obtain a current private snapshot from
its owner. To check both profiles from the earlier two-client example
in one run, use the following command. The original bundle must have
been saved with `--with-manifest`.

```sh
python -m proxy_workbench device-bundle \
  --recheck ./checked-devices --manifest-sha256 "$MANIFEST_SHA256" \
  --server-requirements ./current-server.json \
  --minimum-client clash 1.19.35 --minimum-client sing-box@1.14.0 1.14.0 \
  --check-client clash /opt/clients/mihomo "$MIHOMO_SHA256" \
  --check-client sing-box@1.14.0 /opt/clients/sing-box "$SING_BOX_SHA256" \
  --confirm-client-check --confirm-owner --table
```

The report shows `previous_server_source` and `server_source`. The value
`installed_core` means Workbench verified the local server executable.
`running_core` also verifies the [running process](#verify-the-running-mihomo-version-on-linux).
With `snapshot`, Workbench checked the supplied policy only. The command
cannot establish the snapshot's origin, freshness or the installed
server release. Using the bundle's own `server.json` as the requirements
file only tests the clients against the original policy.

Exit status 0 means every check passed. Exit status 2 means the bundle
could not be verified. Use `--table` or read `clients[].client_check.compatibility`
and `clients[].client_check.status` in JSON. The report compares previous
and current releases. Rechecks require at least the original client
release as well as today's project, owner and server minima. The usual
exact sing-box version requirement still applies when creating a bundle.

| Code | What to check |
| --- | --- |
| `missing_manifest`, `manifest_mismatch`, `invalid_manifest` | Check the original approved digest and recover the original manifest from trusted storage. |
| `missing_file`, `unexpected_file`, `profile_mismatch`, `snapshot_mismatch` | Restore the exact approved directory, including its original snapshot. |
| `changed_file`, `plan_changed` | Stop concurrent edits or updates before checking again. |
| `server_downgrade` | The supplied or locally verified server release predates the saved release. |
| `client_incompatible` | At least one client is below a required minimum or rejected the configuration. Other rows may still be unverified. |
| `client_unverified` | At least one client could not be checked and no client was found incompatible. This includes `version_unverified` when sing-box exceeds the verified ceiling. |

The default recheck is offline. Even the optional loopback exchanges
cannot confirm device import, remote access, DNS behavior or permission
to continue using a profile.

### Recheck several saved bundles offline

After a server policy change, use one command to find which saved bundles
still work. Repeat `--recheck-bundle DIRECTORY SHA256` for 2 to 16 distinct
private directories with at most 16 profiles in total. Pair each directory
with the **original manifest digest** you kept separately at export.
For example, the laptop has a Clash profile and the phone has a sing-box
profile. Both use the same reviewed server snapshot for this check.

```sh
python -m proxy_workbench device-bundle \
  --recheck-bundle ./laptop "$LAPTOP_MANIFEST_SHA256" \
  --recheck-bundle ./phone "$PHONE_MANIFEST_SHA256" \
  --server-requirements ./current-server.json \
  --minimum-client clash 1.19.35 --minimum-client sing-box@1.14.0 1.11.0 \
  --check-client clash /opt/clients/mihomo "$MIHOMO_SHA256" \
  --check-client sing-box@1.14.0 /opt/clients/sing-box "$SING_BOX_SHA256" \
  --confirm-client-check --confirm-owner
```

By default, one checker and one approved minimum apply to every bundle
with that original target. For different installations, use
[separate checks per device](#check-different-upgrades-of-the-same-client).
If any profile contains logins, add `--confirm-credentials` after reviewing all of them.
To verify a local installation, replace the snapshot option above with
`--server-data ./data --server-minimum mihomo 1.19.35 --server-minimum sing-box 1.11.0`.
An optional snapshot alongside these flags must match the installation.

Exit 0 means every bundle passed. Exit 2 means at least one failed or
the request could not be verified. In the `device-bundle-batch/1` JSON
report, `bundles[].index` starts at 1 in command order. Look at each
bundle's `code` and `clients[].client_check`, or add `--table`. Reports
omit directory names. A failed client check leaves the results for the
other bundles available. Workbench rechecks the directories, shared
policy and successful client versions before reporting success.

If a directory fails initial validation, no checker starts. Look for
`duplicate_bundle`, `too_many_profiles` or a saved bundle error above.
Other bundles show `not_run`. A saved client matrix applies only to its
own bundle. Adding `--require-client-matrix` requires each bundle to pass
its own matrix. An installed-core matrix still requires `--server-data`.

Batch mode leaves the original bundles unchanged. To create new copies,
[reissue the batch](#reissue-several-bundles-together). Use the single
`--recheck` command with `--manifest-sha256` for a version-only check of a
running process. To require a local exchange for each protocol, use the
[temporary server test](#test-each-protocol-across-several-bundles).

### Check different upgrades of the same client

Suppose the laptop and phone both received `sing-box@1.14.0`. The laptop
still uses that release and the phone now uses 1.14.9. To check each
profile with the intended program, prefix its **saved** label with the
bundle number in command order. This example checks a local Mihomo
installation and a server policy requiring sing-box 1.14.5.

```sh
python -m proxy_workbench device-bundle \
  --recheck-bundle ./laptop "$LAPTOP_MANIFEST_SHA256" \
  --recheck-bundle ./phone "$PHONE_MANIFEST_SHA256" \
  --server-data ./data --server-minimum sing-box 1.14.5 \
  --check-client bundle-01/sing-box@1.14.0 /opt/clients/sing-box-1.14.0 "$LAPTOP_SHA256" \
  --check-client bundle-02/sing-box@1.14.0 /opt/clients/sing-box-1.14.9 "$PHONE_SHA256" \
  --minimum-client sing-box@1.14.0 1.14.0 \
  --confirm-client-check --confirm-owner --table
```

With the stated versions the laptop fails with `version_too_old` and
the phone can still pass. Exit 2 blocks the whole reissue. In JSON,
`clients[].client_check` in each bundle shows the saved
`previous_server_minimum_version` and today's `server_minimum_version`.
For `version_too_old`, `unmet_minimums` lists only the limits the program
falls below. These can be `server`, `approved` (owner), `previous` (saved
release) or `profile` (Workbench format). The example gives only
`server` for the laptop. A higher minimum that the program meets is
safe for this check. A wrong digest leaves compatibility unverified.

You can also split the owner minimum by replacing the shared
`--minimum-client` above with these two options.

```sh
--minimum-client bundle-01/sing-box@1.14.0 1.14.0 \
--minimum-client bundle-02/sing-box@1.14.0 1.14.9
```

For each option, cover every saved profile exactly once. A shared checker
and separate minima work too. Overlapping, missing or unknown assignments
stop the batch before any program starts. Keep one server policy for the
whole batch. After updating the laptop, use the new path and digest with
its saved label and add [`--reissue-batch`](#reissue-several-bundles-together).
Review the new filenames and each recipient's selection. Changing any
assignment requires a fresh preview and fresh omission approvals.

### Test each protocol across several bundles

After changing the server's client minima or updating a device, check
several private folders together with `--server-data` and
`--confirm-loopback-check`. This uses the same [local pair test](#test-a-local-server-and-client-together)
on macOS and Linux as the initial export. Supply the original trusted
manifest digest for each folder and the current pins and approved minima.
For example, the server now requires sing-box 1.14.9.

```sh
python -m proxy_workbench device-bundle \
  --recheck-bundle ./laptop "$LAPTOP_MANIFEST_SHA256" \
  --recheck-bundle ./phone "$PHONE_MANIFEST_SHA256" \
  --server-data ./data --server-minimum mihomo 1.19.35 --server-minimum sing-box 1.14.9 \
  --minimum-client clash 1.19.35 --minimum-client sing-box@1.14.9 1.11.0 \
  --check-client clash /opt/clients/mihomo "$MIHOMO_SHA256" \
  --check-client sing-box@1.14.9 /opt/clients/sing-box "$SING_BOX_SHA256" \
  --confirm-owner --confirm-client-check --confirm-loopback-check --table
```

Add `--confirm-credentials` if you approve the logins in the saved files.
The offline checker reads each exact candidate. Only protocols retained
in that candidate receive tests. Each profile gets its own fresh pairs,
even for the same client and protocol in two folders. The running pairs
use synthetic loopback settings. They never receive saved addresses or
logins. A client below the required minimum shows `version_too_old` and
its exchanges show `not_run`.

Read the **Loopback** column or
`bundles[].clients[].client_check.loopback_protocols`. Exit 0 requires
every profile to pass. To publish new copies, add
[`--reissue-batch`](#reissue-several-bundles-together) and keep the
loopback flag on the confirmed run. A failed exchange withholds the
entire batch. Each new manifest requires the flag on future checks
and reissues, including folders previously checked only offline.
For a batch, choose either these temporary pairs or the existing Linux
process below. A snapshot alone cannot start temporary pairs. Hiddify
supports offline checks only.

To repeat the automated test with [both pinned archives](../development/ci-checks.md),
use a regular account on macOS 26 or later or an isolated Linux runner.
From the checkout, with `assets` set to the absolute archive directory,
the macOS command is

```sh
python -IB packaging/ci_clients.py --confirm-loopback-check \
  --mihomo-archive "$assets/mihomo-darwin-arm64-v1.19.36.gz" \
  --sing-box-archive "$assets/sing-box-1.14.11-darwin-arm64.tar.gz"
```

For Linux use both `linux-arm64` or both `linux-amd64` archives. On Intel Mac
use `darwin-amd64`, and on Apple silicon use `darwin-arm64` even under Rosetta. This run requires five
offline checks plus the batch exchange test. The two
[temporary server profiles](../gateway/ssh-port.md#verify-the-subscription-before-sending-it-to-the-server)
must match the files accepted by the installed validators before SSH.
Those two checks simulate SSH and subscription delivery. It checks different approved
selections, refusal of a higher minimum, a policy update and a narrower
reissue, then checks the new files again. The binaries stay at their
pinned releases. On macOS run this command separately from the offline
job's network-denying wrapper. Each validator and each temporary process
uses its own sandbox. The command fails if isolation or any test fails.

### Recheck several bundles through one running server

To test all the saved clients against one existing Mihomo process, use
the [isolated Linux setup](#send-a-test-through-the-running-server).
Only `lo` may exist. The server must already run in `direct` mode with
LAN access disabled and an authenticated local controller. Supply both
`--running-server PID CONFIG` and `--confirm-running-exchange` with
`--server-data`. A batch rejects either flag alone, even if only one
manifest requires the running server. To also check SOCKS5 wherever it
occurs in the saved profiles, include `--confirm-running-protocols` as shown.

```sh
python -m proxy_workbench device-bundle \
  --recheck-bundle ./laptop "$LAPTOP_MANIFEST_SHA256" \
  --recheck-bundle ./phone "$PHONE_MANIFEST_SHA256" \
  --server-data ./data --server-minimum mihomo 1.19.35 --server-minimum sing-box 1.11.0 \
  --running-server "$MIHOMO_PID" ./private/config.json --confirm-running-exchange \
  --confirm-running-protocols \
  --minimum-client clash 1.19.35 --minimum-client sing-box@1.14.0 1.11.0 \
  --check-client clash /opt/clients/mihomo "$MIHOMO_SHA256" \
  --check-client sing-box@1.14.0 /opt/clients/sing-box "$SING_BOX_SHA256" \
  --confirm-client-check --confirm-owner
```

Workbench validates every directory before probing the server. Each
profile that passes its offline client check gets a separate HTTP CONNECT
test, even when two bundles share a client. With the extra flag each
profile containing SOCKS5 also gets a separate SOCKS5 test. Workbench
uses each client's actual selection after any approved omissions.
An HTTPS entry blocks the whole batch in this mode. The exchanges use
temporary settings and random bytes on loopback. They never contact the
saved destinations. Hiddify and bundles requiring a temporary server
test cannot use this mode.

Check `bundles[].clients[].client_check.running_exchange` for the overall
status. With both flags the same object contains
`running_exchange_protocols`, for example
`{"http":"passed","socks5":"passed"}`. The table shows `Running protocols`.
Without the extra flag the original `Running HTTP CONNECT` column applies.
A rejected profile shows `not_run`. Every exchange must pass for exit 0.
A failed batch cannot publish even one directory with `--reissue-batch`.
If the final check detects a change to the process or its private
configuration, all earlier bundle successes are invalidated. Check the
overall `code` as well as each bundle's result.
Workbench never falls back to a snapshot or a replacement server.

### Isolated Linux x86-64 check

An x86-64 Debian 13.8 guest without a physical network adapter used the
pinned Linux amd64 Mihomo 1.19.35 and sing-box 1.14.9 executables. UID
1000 ran `device-bundle` with `--require-client-matrix` on one synthetic
HTTPS input. Each validator ran in a separate user and network namespace.
Both programs reported the expected version and accepted the profile at
preview, at the confirmed write, and when reading the manifest again.

A second isolated guest ran the same three commands on `33f6690b`, then
previewed and confirmed a reissue. All four files in the new bundle
matched their original bytes. Both clients accepted the profiles at each
of the five steps, which took 116, 76, 89, 122 and 99 seconds respectively
under whole-system CPU emulation. The standard CI test commands exceeded
their subprocess timeouts under emulation. The separate CLI run verifies
these operations only.

#### Retest with executable reuse

On `6894ee7a` the same five CLI actions took 30.54, 37.46, 37.28,
37.76 and 37.67 seconds in a separate guest. Both clients passed at
each step. All four files in the reissued bundle matched byte for byte.
These individual timings reflect whole-system emulation and host load.

The subsequent runs used the original 65-second per-command timeout.
[Initial verification and reissue](../../tests/vpn/devices/test_proof227.py) passed
in one guest. [Client-specific selection](../../tests/vpn/devices/test_kit239.py)
and [publication after an upgrade](../../tests/vpn/devices/test_kit240.py) passed
in another. All three ran on the guest's loopback-only system. The
tests used no external providers or hardware networking.

### Offline matrix work per command

A separate macOS ARM64 run compared the same five operations before and
after executable reuse with Mihomo 1.19.35 serving as both installed
core and Clash validator, plus sing-box 1.14.9. Each command used one
synthetic profile and ran all eight version and configuration checks.
The counts include the independent installed-core checks.

| Work per successful command | Before | With reuse |
| --- | ---: | ---: |
| Executable copies | 6 | 2 |
| Bytes copied | 396,394,892 | 141,464,356 |
| Full executable SHA-256 calculations | 16 | 6 |
| Bytes hashed | 1,019,722,144 | 368,396,716 |

Executable staging and verification read 1,416,117,036 bytes in both
runs. With reuse, direct comparisons account for 906,255,964 of those
bytes. These are application reads. Physical disk traffic depends on the
operating system. The Linux timings above predate this change.

A later macOS ARM64 run measured the same five operations in fresh CLI
processes using the same two releases. The table shows the median elapsed
time and median peak resident size reported across the five commands.
The run used a synthetic profile and the ordinary offline sandbox.

| Client cache setting | Median peak RSS | Median elapsed time |
| --- | ---: | ---: |
| Automatic, both validators fit | 203 MiB | 2.74 s |
| `--client-cache-mib 64`, only Mihomo fit | 121 MiB | 3.39 s |
| `--client-cache-mib 0`, streaming | 65 MiB | 3.74 s |

All modes produced matching files at reissue. These local measurements
include CLI startup. They do not predict peak memory for an entire
container with child processes or measure network speed.

## Reissue several bundles together

Add `--reissue-batch DIRECTORY` to a [batch recheck](#recheck-several-saved-bundles-offline).
Choose a new directory outside all original bundles under a trusted
local parent. The owner must have permission to use **every** profile.
If any profile has logins, add `--confirm-credentials` to both commands.
Each new copy retains the exact checked bytes, including any credentials.
To narrow one selection, use the [numbered target](#reissue-different-selections-after-an-update).

For example, preview two new bundles against a reviewed server snapshot.

```sh
python -m proxy_workbench device-bundle \
  --recheck-bundle ./laptop "$LAPTOP_MANIFEST_SHA256" \
  --recheck-bundle ./phone "$PHONE_MANIFEST_SHA256" \
  --server-requirements ./current-server.json \
  --minimum-client clash 1.19.35 --minimum-client sing-box@1.14.0 1.11.0 \
  --check-client clash /opt/clients/mihomo "$MIHOMO_SHA256" \
  --check-client sing-box@1.14.0 /opt/clients/sing-box "$SING_BOX_SHA256" \
  --confirm-client-check --confirm-owner --reissue-batch ./updated-devices
```

Review each `bundles[].directory`, the checked versions and proposed
filenames. The laptop will be in `updated-devices/bundle-01` and the phone
in `updated-devices/bundle-02`, in command order. Each gets its own profiles,
current `server.json` and new `bundle.json`. Keep each new
`bundles[].manifest_sha256` separately with its directory number for future
checks. A sing-box upgrade changes the target label as in a
[single reissue](#reissue-a-checked-bundle).

Repeat the command with the **original** manifest digests and one
`--confirm "$CONFIRMATION"` from the preview's top-level `confirmation`.
It covers the ordered inputs, destination, policy, pinned programs,
check results and exact output. A changed plan needs a fresh preview.
`--table` also shows the directory numbers, new digests and one approval.

Every client must pass again, including each saved matrix and any
required [temporary pair tests](#test-each-protocol-across-several-bundles)
or [running server exchanges](#recheck-several-bundles-through-one-running-server).
File-only verification cannot authorize publication. Workbench stages all
copies privately, checks the inputs, versions and server again, then
reads back the staged files before publishing the entire directory in
one rename. It compares the actual bytes even when the file size and
timestamps are unchanged. Exit 2 means the operation
failed. A failure leaves no partial batch at the destination. An existing
destination, even an empty directory, is never replaced. After a successful
write, `written` is true. Hand off only the intended numbered subdirectory
to each recipient.

## Reissue a checked bundle

To give your devices a new copy after an upgrade, add
`--reissue DIRECTORY` to a [saved bundle check](#recheck-a-saved-bundle).
Use a new directory outside the original bundle. Leave out `--output` and
`--with-manifest`. A reissue always includes the current `server.json`
and a new `bundle.json`. The original folder stays intact.

For example, to check both clients against the installed core, run

```sh
python -m proxy_workbench device-bundle \
  --recheck ./checked-devices --manifest-sha256 "$MANIFEST_SHA256" \
  --server-data ./data --server-minimum mihomo 1.19.35 --server-minimum sing-box 1.11.0 \
  --minimum-client clash 1.19.35 --minimum-client sing-box@1.14.0 1.14.0 \
  --check-client clash /opt/clients/mihomo "$MIHOMO_SHA256" \
  --check-client sing-box@1.14.0 /opt/clients/sing-box "$SING_BOX_SHA256" \
  --confirm-client-check --confirm-owner --reissue ./updated-devices
```

You can also use `--server-requirements` as in the
[two-client snapshot example](#check-several-saved-profiles-with-a-server-snapshot).
For files containing credentials, add `--confirm-credentials` to both runs.
Workbench preserves the checked profile bytes, including any logins.

Every saved target must pass. An incompatible or unverified client blocks
the entire reissue. Review the installed versions and proposed filenames.
Save the preview's `manifest_sha256` separately for the **new** bundle.
Repeat the same command with `--confirm "$CONFIRMATION"` using the preview's
`confirmation` value. Keep the **original** manifest digest on this command.
Approval covers the original manifest and directory, destination, pinned
executables, results, policy and exact output. Workbench checks the
profiles again and verifies the versions and files before publishing
the directory. A failed check leaves no partial bundle at the destination.

If sing-box advanced to 1.15.0, use the original label `sing-box@1.14.0`
for both runs above. The new bundle contains `sing-box-1.15.0.json` and
uses `sing-box@1.15.0` for future checks. The new installed releases
become the minimum versions for those checks. If two saved profiles
would get the same filename, `duplicate_client` stops the reissue.
Use distinct releases or create a fresh bundle from the source export.

### Reissue different selections after an update

For new `--per-client-subsets` exports, `bundle.json` records the protocol of
each original line, the file ordering and each target's allowed protocols.
This includes the protocol and position of lines skipped by every target.
It stores no addresses, credentials or original URIs. Keep the manifest
private. Older readers may reject this format. Older bundles still support
exact reissue. To narrow a bundle without this mapping, start a fresh
export from the reviewed URI list.

Use the ordinary single or batch reissue command. Workbench restores the
limits automatically, even after a sing-box label changes. By default it
checks and copies each saved profile unchanged. No original URI file is
needed. To further restrict sing-box in the [earlier example](#keep-a-different-selection-for-each-client),
preview with its **saved** label and the smaller set of protocols.

```sh
python -m proxy_workbench device-bundle \
  --recheck ./devices --manifest-sha256 "$MANIFEST_SHA256" \
  --server-requirements ./current-server.json \
  --minimum-client clash 1.19.35 --minimum-client sing-box@1.14.9 1.11.0 \
  --check-client clash /opt/clients/mihomo "$MIHOMO_SHA256" \
  --check-client sing-box@1.14.9 /opt/clients/sing-box "$SING_BOX_SHA256" \
  --confirm-client-check --confirm-owner --reissue ./updated-devices \
  --client-protocols sing-box@1.14.9 http,https --table
```

Add `--confirm-credentials` if the saved profiles include logins.
Compare `previous_client_protocols` with `client_protocols` and
`previous_included_records` with `included_records`. The new
`omitted_records` use the original line numbers. The example removes
line 2 from sing-box and leaves Clash unchanged. It cannot add back line 3.
If the default member disappears, the first remaining member in
`output_records` becomes the default. Widening a limit or leaving a client
empty is refused.

For each **new** omission, the preview exits 2 with
`omission_approval_required`. Add the exact option printed for it, such as
`--approve-client-omission sing-box@1.14.9 2 "$SING_2"`. In a batch, prefix
the target with the bundle number in command order on both options, for
example `--client-protocols bundle-02/sing-box@1.14.9 http,https` and
`--approve-client-omission bundle-02/sing-box@1.14.9 2 "$SECOND_SING_2"`.
Review `bundles[].omissions` for the corresponding digests. Changing the
order, policy, pins, destination or selection requires a fresh preview.

Once all omissions are approved, every pinned client checks its proposed
file. Keep the approvals when repeating with the single top-level
`--confirm` digest. Workbench verifies all clients again and publishes
the entire result together. Save the new manifest digest for each bundle.
The next reissue inherits the narrower limits without requesting approval
for those omissions again. A damaged file or a failed client check blocks
publication and cannot be approved as an omission.

<a id="applications"></a>

## What other applications have really opened

The checks above read a file. They do not start the application of somebody else. So once a week and before a release GitHub sets up an own server with the command `proxy-workbench unblock server install`, on a machine of its own. Only for Windows the same server runs beside the programs. Each key then goes into published versions of other programs, by link, by profile and by the picture of the code, and the program has to open a page that only this server can reach. On computers the same key with one wrong part must open nothing, and on the phone the page must be closed again without the application.

- sing-box, Xray and Mihomo on Linux and Windows.
- v2rayNG, sing-box and Hiddify on an Android phone in an emulator.

Two things came out of the first check. Hiddify 6.5.0 takes the link of a single key for a subscription and fails, so our
window offers to copy the key or to scan its code instead. And the second key of an own server, Hysteria 2 with a pinned
certificate, is not offered to sing-box and Hiddify, because they pin the key of a
certificate and not the certificate itself.

`proxy-workbench vpn-compat --apps` prints the table with versions and the date. The window shows the same line beside an application when you give a key to a phone. It speaks about that version and that day. Nothing of your keys is used for it.

## Compatibility boundaries

Choose one input format and up to 16 distinct targets.

| Target | Output and limits |
| --- | --- |
| `sing-box@VERSION` | `sing-box-VERSION.json`. The personal selector uses rule actions. The project version gate currently accepts 1.11.0 through 1.15.0. |
| `clash` | `personal-device.yaml`. Workbench's JSON-compatible manual selector. No version claim for a particular Clash build. |
| `hiddify` | `hiddify.txt`. Checked HTTP, HTTPS and SOCKS5 URIs from `links` or `base64` only. Requires Hiddify Core 6.1.0. |
| `links` | `personal-device.txt`. Canonical UTF-8 proxy URIs with one entry per line. |
| `base64` | `personal-device-base64.txt`. The same URI list in reversible Base64. |

For `--input-format`, use `sing-box` without a version, `clash`, `links`
or `base64`. Only the Workbench manual `Personal` selector and its exact
destination rules are recognized for structured input. Arbitrary YAML,
additional listeners, per-site exit assignments, ambiguous duplicate
identities and unsupported policy shapes are refused. URI inputs must
use Workbench's canonical spelling and LF terminators.

- A structured profile always rejects UDP. URI lists cannot preserve
  that rule or a destination policy, so `links`, `base64` and `hiddify` are
  refused for structured input. An empty destination rule list still blocks every site.
- A URI list can contain `http`, `https`, `socks5` and `socks5h`. The
  structured renderers cannot encode the remote DNS marker in `socks5h`.
  The affected rows block structured and Hiddify files unless you
  [approve each omission](#approve-individual-uri-omissions) for the strict matrix.
- Supported types refer to the supplied records. The default assessment
  covers structure only. Client import, DNS behavior, availability and
  network performance remain unknown in both modes.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
