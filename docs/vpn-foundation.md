# Personal exits and core preflight

This is an internal, opt-in foundation for a separate process. It does not
start a tunnel, change a system setting, install a service, download a binary,
or contact a provider. The intended external core is mihomo (GPL-3.0).
Proxy Workbench is independent of its authors. No core is linked or bundled.

See [the Linux service pair](vpn-linux-tun.md) to use the default-route
export with a dedicated Linux account and an independent firewall guard.
The standalone check below performs no installation or activation.

## Trust boundary

`vpn_exits.from_personal(entry, *, source)` takes an existing
`personal.Entry`. `vpn_exits.parse_exit(text, *, source)` uses the same
personal-list parser for one HTTP, HTTPS, SOCKS5 or SOCKS5H entry. Bulk
importers should use `personal.parse_list` first and review its rejected and
ambiguous records. Neither adapter reads a vault or a database.

Only a trusted application action may provide `Source.OWNER_APPROVED`.
A saved login, paid plan, provider name, import field or past check does not
establish ownership. Never parse the source enum from a subscription, a URL,
or a client-supplied trust label. Bind approval to the selected personal
access and its current revision. On credential or provider changes, invalidate
the old decision and measurements before rebuilding the pool.

| Source | Trust class | Allowed here |
| --- | --- | --- |
| `Source.OWNER_APPROVED` | `Trust.OWN` | Explicitly approved personal exits |
| `Source.ADMITTED_NODE` | `Trust.VERIFIED` | Reserved. This parser cannot admit a node |
| `Source.IMPORT` | `Trust.UNTRUSTED` | Inspection only |

Use [vpn-policy explain](vpn-policy.md#compare-the-three-trust-classes) to
compare the three classes for one destination. The same class and transport
check applies to personal policy decisions and the offline lab export. Only
owner-approved TCP can proceed to evidence checks. An imported entry can
have the same ID as a personal exit and still fail this check.

`Exit` is immutable. Its ID hashes a versioned tuple of scheme, canonical
host, port, login and TCP transport. The ID survives a password rotation.
It identifies an exit for deduplication and confers no authority. The model
holds a private entry in memory. Keep the original credentials in the
existing vault. Do not retain source URIs or put passwords in labels.

An exit starts without evidence for UDP and IPv6. An IPv6 server address
does not prove IPv6 forwarding. A trusted measurement adapter can call
`item.confirmed(udp=False, ipv6=True)` to return a new exit with that
evidence. Each call replaces both findings. Omitted values remain unknown.
There is no measurement probe in this module.

## Configuration contract

```python
from proxy_workbench.vpn_exits import Source, from_personal
from proxy_workbench.vpn_core import Mihomo, render_config, render_provider, reserve_ports

# Only after independent owner approval of this access revision.
pool = [from_personal(approved_entry, source=Source.OWNER_APPROVED)]
with reserve_ports() as bindings:
    private_config = render_config(pool, bindings)
    private_provider = render_provider(pool)

# The trusted pin is supplied independently of the executable.
status = Mihomo(absolute_local_path, trusted_sha256).check(pool)
event = status.public()
```

- A pool is a list or tuple of 1–1,000 distinct approved exits. Any invalid
  member, duplicate ID or missing approval rejects the entire pool. Parser
  and renderer failures use `VpnError.code`.
- Both renderers return `PrivateConfig`. Its `to_bytes()` returns UTF-8 JSON,
  also valid YAML, with plain credentials. Give these bytes only to a private
  core file or a later authenticated provider adapter. Never log the bytes.
  For a fixed pool and bindings, ordering and serialization are deterministic.
- `render_provider` writes only a `proxies` list, sorted by ID. Every name is
  `exit-<id>`. The standalone configuration embeds the same list. It uses
  a manual `Personal` group, rejects UDP and routes remaining traffic to the
  group. No direct fallback, automatic probe, remote provider, TUN, DNS
  listener, IPv6 forwarding or LAN listener is enabled. HTTPS uses HTTP with
  TLS and certificate verification. Both SOCKS5 forms map to the core's
  SOCKS5 type. Resolver behavior has not been validated on a real core.
- `reserve_ports()` holds two distinct ephemeral TCP ports on `127.0.0.1`
  without listening. The controller uses `control_port` and `secret`.
  The mixed inbound uses `mixed_port`, login `workbench` and `password`.
  Both secrets are independently generated for each reservation.
  Leaving the context releases both sockets. It does not guarantee a
  handoff to a future process. A supervisor must handle conflicts by
  discarding the reservation and preparing a fresh session.

## Preflight and status

`Mihomo(path, sha256, expected_version=version, timeout=5).check(pool)` builds its own config and
accepts no free-form arguments, environment, user config or extra paths.
It requires an absolute path to a regular executable of at most 256 MiB,
rejects symlinks and set-ID files, and checks an independently pinned
64-digit SHA-256 against a private copy. A matching digest verifies the
copy only. The caller must trust the origin of the pin and executable.
The check is not an operating-system sandbox.

The POSIX adapter creates a private directory (0700), stages the executable
at 0600, verifies its digest and changes its mode to 0500. It runs only
`-v`, compares the release version within 4 KiB, verifies the
copy again, and runs `-t -d <private directory> -f -` with a private pipe. The check never writes a credential-bearing configuration file. Each child has a separate timeout of at most 30 seconds.
Home, cache, configuration and working directories point at the temporary
directory. No user environment is inherited. Output is discarded, and the
temporary directory is removed on normal completion, refusal and timeout.
Platforms without these file protections, including Windows pending ACL
support, report `check_unavailable`.

Use only `status.public()` and `item.public()` in UI responses and events.
Do not recursively serialize private objects. Exit metadata contains the ID,
scheme, source, trust and confirmed capabilities only. Status contains
`operation`, `ok`, `code` and `running`. The latter is always false for this
check. Codes are `ok`, `invalid_pool`, `invalid_pin`, `wrong_hash`,
`invalid_binary`, `check_unavailable`, `invalid_version`, `invalid_config`
and `timeout`. None includes child output, arguments, URLs, paths or ports.

## Desktop integration

Set `PROXY_WORKBENCH_VPN_PREVIEW=1` for one desktop session and open **Sources → VPN setup**. Select a fresh, explicitly trusted personal access and confirm the action. The service pins the executable using [the bundled release policy](vpn-distribution.md). A successful configuration check does not route device traffic.

[Personal approval](vpn-personal.md), [device exports](vpn-devices.md), [same-machine subscriptions](vpn-subscription.md), [controller verification](vpn-controller.md) and [the helper command gate](vpn-helper.md) are separate components. The command gate does not grant system privileges. No cross-platform TUN service, system firewall protection or leak-free device connection is claimed.

## Loopback delivery test

Run `python packaging/vpn_core_lab.py --archive ./mihomo-darwin-arm64-v1.19.35.gz --relay-test` from the checkout on Apple Silicon. The test starts three isolated HTTP fixtures bound to the local machine. None forwards requests. A separate sandbox policy permits the core to connect to just those fixtures. The test checks a 407 challenge, delivers one request to each of two fixtures around a provider reload and verifies that the direct destination receives zero requests. The process must keep its identity and stop when the test ends. This exercises an HTTP proxy path only. It doesn't qualify device routing.

## Pinned external release

[Archive and executable hashes](../proxy_workbench/vpn-cores.json) cover six builds of [mihomo v1.19.35](https://github.com/MetaCubeX/mihomo/releases/tag/v1.19.35). The archive hashes are the SHA-256 digests of the official release assets. The executable hashes were computed after verifying and decompressing each archive. The app does not bundle or link the core. See its [upstream license](https://github.com/MetaCubeX/mihomo/blob/v1.19.35/LICENSE).

On macOS arm64, an isolated trial of this version accepted the four personal proxy formats using the configuration check. A loopback-only process refused an unauthenticated status read, reloaded a local [file provider](https://wiki.metacubex.one/en/config/proxy-providers/) over the [controller API](https://wiki.metacubex.one/en/api/) and showed the new membership without restarting. The test disabled TUN, DNS, LAN and health probes and denied outbound connections to the core. It does not establish traffic isolation, leak protection, or compatibility on Windows or Linux.
