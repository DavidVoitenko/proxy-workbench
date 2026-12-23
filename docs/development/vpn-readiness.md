# VPN readiness diagnostics

The current build can check a personal proxy configuration on supported platforms. **It cannot enable a system tunnel.** This report identifies the missing components even when every supplied measurement looks good.

## Run offline

From the repository root, point the command at your Workbench data directory. Both evidence files are optional.

```sh
python -m proxy_workbench.vpn_readiness --data ./data \
  --leaks ./observations.json --conflicts ./routes.json
```

- `--data` is used only by [core status](vpn-distribution.md) to check the private installation against the packaged pins. No files are created. The command never downloads or starts the core.
- `--leaks` takes the original [paired observations](../vpn/vpn-leaks.md), including the expected addresses. `--conflicts` takes a [saved route export](../vpn/vpn-conflicts.md), optionally including a plan and proxy settings. Use local regular files. Keep them private.
- The command runs both analyzers afresh. A saved verdict, a claimed permission or a list of exit IDs cannot replace the original evidence. No live routes, local port owners, personal accounts or system settings are queried.

The CLI cannot confirm personal exits. It leaves `checks.exits.state` at `unknown` and `can_check_config` at `false`. A successful command means that the diagnosis ran. Inspect the JSON even on exit 0. Exit 2 indicates invalid arguments and exit 3 an unreadable or invalid export. A broken export leaves other findings available.

## Read the version 1 report

Each entry under `checks` has a `state` of `passed`, `failed` or `unknown` and a fixed `code`. The report includes no addresses, interface names, file paths, access IDs or credentials.

| Field | Meaning |
| --- | --- |
| `can_check_config` | The pinned binary passed verification, this platform supports the configuration checker, and the trusted caller supplied 1–30 distinct approved personal exits. This permits an attempt. The actual version and configuration checks remain separate. |
| `leak_evidence_complete` | IPv4, IPv6, DNS and WebRTC observations each support a conclusion. A complete test can still show a leak. Inspect `checks.leaks.state` and `checks.leaks.channels` for the result. |
| `can_enable_tunnel` | Always `false` in this build. No combination of inputs changes this value. |

| Check | How to interpret it |
| --- | --- |
| `core`, `checker` | A verified installation and a supported checker are separate requirements. The [configuration checker](vpn-foundation.md#preflight-and-status) supports POSIX with `O_NOFOLLOW` and Windows with Python 3.13+. Readiness never starts it. |
| `exits` | Only a count and selection status are shown. A missing selection is unknown. Unapproved or duplicate entries fail the entire selection. |
| `leaks` | A known leak takes precedence over missing evidence. An absent baseline or policy still makes the evidence incomplete. A network without IPv6 cannot demonstrate IPv6 blocking. |
| `conflicts` | A conflict fails this check. Warnings requiring review and incomplete data remain unknown. `findings` preserves each analyzer code, evidence basis, severity and count. |
| `helper`, `tun`, `firewall` | The [command gate](vpn-helper.md) has no privileged executor. The application cannot install TUN routes or enforce a system kill switch. |
| `dns`, `ipv6`, `datagrams`, `recovery` | Core-local settings cannot enforce system DNS, IPv6 or UDP/QUIC policy, or maintain isolation across a crash or network change. |

The supplied measurements can describe a different time, computer or configuration. There is no proof they correspond to the current selection. They do not establish packet capture coverage, failure isolation or protection on the current system.

## Desktop integration

The personal VPN preview can call `vpn_readiness.assess(data, *, exits=None, leaks=None, conflicts=None)` on the application side. Pass original export bytes if available. Omitting either export keeps its check unknown. Never accept a data directory, executable path, build capability or authorization flag from a client.

For the initial preview, omit `exits`. After explicit confirmation, the caller can pass the result of [PersonalPool.resolve()](../vpn/vpn-personal.md) for the approved selection. Keep the resolved objects private, invalidate the preview when the selection or vault changes, and revoke the temporary approval after use. Display only the returned report. The normal check action must still revalidate the pin and the selection before invoking the checker. A readiness report grants no authority.
