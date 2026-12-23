# Diskless Linux test guest on Apple Silicon

This launcher runs one pre-approved ARM64 Linux test image with Apple's
Virtualization.framework on macOS 12 or later. Run as an ordinary user in
a native arm64 shell with the local Swift compiler and macOS SDK installed.
It downloads nothing and installs no service.

**After 3.2.0, from source.** Keep `verify_console.py`, `console_fields.py`
and `console_receipts.py` together in `packaging/vm_lab`. If you move the
verifier to an offline workstation, take all three from the same trusted
checkout. The command line and report format are unchanged.

## Build and probe

From the repository root, use a fresh local output path. The probe checks
the current user and `VZVirtualMachine.isSupported` without creating a VM.

```sh
lab=$(/usr/bin/mktemp -d /private/tmp/vm-lab.XXXXXXXX)
sh packaging/vm_lab/build.sh "$lab/IsolatedLinux"
"$lab/IsolatedLinux" --help
"$lab/IsolatedLinux" --check
```

The build script compiles for arm64, signs the executable ad hoc with
only `com.apple.security.virtualization`, verifies the signature and removes
its temporary module cache and entitlement file. Keep the executable in a
private directory. The caller owns the executable, input files and output.

## Boot contract

Supply exactly these options in order, with absolute local paths and an
integer timeout from 1 to 3600 seconds. Use only verified test inputs.

```sh
"$lab/IsolatedLinux" --kernel "$kernel" --initramfs "$initramfs" --timeout 120 \
    > "$lab/serial.log" 2> "$lab/launcher.log"
```

- `kernel` is an uncompressed arm64 Linux `Image` with built-in support for
  initramfs, gzip, virtio and the virtio console. Include all drivers the
  tests need in the kernel or the approved archive.
- `initramfs` is a gzip-compressed cpio archive containing executable `/init`,
  the tests, dependencies and any required device nodes. Arrange for
  `/init` to print a distinct completion record and power off the guest.
- Verify both artifacts and their hashes before launching and keep them
  unchanged in a private local directory. The launcher checks local regular
  files, rejects symbolic links at the final path component and checks the
  ARM64 and gzip signatures. It cannot attest to archive contents or origin.
- The kernel command line is fixed at `console=hvc0 rdinit=/init panic=-1`.
  No additional boot arguments or guest commands are accepted.

In the default mode the guest gets two virtual CPUs, 1 GiB RAM and an output-only serial port.
There are no virtual network adapters, disks, host directories, host sockets,
graphics or input devices. The boot loader reads only the two supplied
artifacts. Guest console bytes go directly to stdout. Capture them as
untrusted data in a file. The launcher never interprets these bytes. Its
own diagnostics go to stderr. Only the [interactive desktop mode](vpn-lab-desktop.md) enables the four-command guest input channel.

## Shutdown and results

The timeout starts before VM startup. On timeout, SIGINT, SIGTERM or SIGHUP,
the launcher requests a forced stop as soon as the framework permits it and
allows up to five more seconds before exiting. It saves no guest state.

| Exit code | Meaning |
| --- | --- |
| 0 | Help or probe succeeded, or the guest stopped normally |
| 1 | Boot input, VM configuration, startup or runtime error |
| 64 | Invalid arguments |
| 69 | Unsupported virtualization or privileged account |
| 124 | Timeout |
| 128 + signal number | Interrupted |

Require both normal shutdown and the expected success record in the serial
log. A clean shutdown alone cannot establish that the tests passed.

## Repeat the offline TUN experiment

Use the aarch64 [Alpine Virt 3.25.1 ISO](https://dl-cdn.alpinelinux.org/alpine/v3.25/releases/aarch64/) and the Linux ARM64 archive listed in [the core manifest](../../proxy_workbench/vpn-cores.json). The files are separate test inputs. No guest binary is bundled in Workbench. Set `iso` and `archive` to their local paths and run the build above first.

```sh
set -eu
umask 077
test "$(shasum -a 256 "$iso" | cut -d' ' -f1)" = cf1d3e11b10a910f56c09f5c72209f895ad568cc1bf05518958c3d1675bd4ebd
mkdir "$lab/boot"
for f in vmlinuz-virt initramfs-virt modloop-virt; do
  /usr/bin/bsdtar -xOf "$iso" "boot/$f" > "$lab/boot/$f"
done
guest=$(python3 packaging/vm_lab/prepare.py --boot "$lab/boot" --archive "$archive" --parent "$lab")
"$lab/IsolatedLinux" --kernel "$guest/Image" --initramfs "$guest/tests.cpio.gz" --timeout 65 > "$guest/serial"
python3 packaging/vm_lab/verify_console.py --nonce "$(cat "$guest/nonce")" "$guest/serial"
```

Preparation verifies the three boot files, unpacked kernel and both representations of the core. It creates a private directory with one-use synthetic credentials in its ramdisk. Keep that folder private. Run the guest only through this launcher. Never run `guest-init` on a host.

The guest first checks for loopback only. It starts the core on one IPv4 and one IPv6 documentation address and checks that a controller call without its bearer token returns 401. A local fixture accepts a single authenticated HTTP CONNECT and replies itself. The test requires a specific response and an increase in the TUN transmit counter for each of three HTTP requests. It uses provider A, replaces it with B via the provider API, then reloads the same configuration via `PUT /configs` and expects B again. The SOCKS5 checks follow these three deliveries. Finally the guest stops the process and checks that only loopback remains.

### Controller isolation and authentication

The guest asks Linux to assign a free port by binding the controller to IPv4 loopback on port zero. It reads the resulting endpoint from the guest's `/proc/net/tcp` and also checks `/proc/net/tcp6`. Between single-use fixture runs there must be exactly one TCP listener, bound to IPv4 loopback. The guest matches the listener's socket inode against the launched core's open descriptors and checks its executable. A new endpoint, a different listener inode, an additional listener or an unreadable table fails the check.

The guest issues one controller request at a time. Before sending HTTP bytes it requires a single established server-side connection from loopback on that endpoint and verifies that the launched core owns the accepted socket. It rechecks the listener before and after each request. At startup and after provider replacement, configuration reload and SOCKS5 testing, the version endpoint must return 401 without a token, 401 with one altered token character, and 200 with the correct token and expected version.

Only a stable run with all four checkpoints earns `guest_controller_verified: true`. The new records contain no addresses, ports, identifiers or credentials. These are point-in-time checks in a guest with one controller client. They cannot detect a change that occurs and reverses between observations or verify controller isolation on the host.

### Rejection checks inside the guest

After the reload and before delivery C, the guest sends three probes to `192.0.2.1` through the same IPv4 TUN route. The checks cover a DNS A question for `pwb.invalid` over UDP/53, a 1,200-byte datagram with a reserved QUIC version on UDP/443, and the length-prefixed DNS question over TCP/53. Each check requires a fresh increase in the TUN transmit counter, no application reply, and a new `REJECT` decision for that protocol, address and port in the core's private in-memory log. A timeout alone cannot pass. The console records only fixed results.

The guest checks that provider B's single-use HTTP listener is listening on guest loopback before and after each probe. That same listener must still accept the authenticated positive control C on the first connection. `provider_attempts 0` means that none of the four negative probes consumed that listener. It excludes the three successful control deliveries. This is a check of the selected HTTP fixture, with no external packet capture or remote DNS service.

`udp_443_reject 1` covers the tested UDP port and payload. The experiment performs no QUIC handshake. An additional TCP request to `[2001:db8::1]:80` must produce a matching rejection and an increase in TUN transmit packets. Automatic routing alone left this IPv6 test address unreachable in the guest. The fixture therefore installs a single explicit /128 route on the disposable guest and checks it before probing. The result `ipv6 rejected` covers the core rule for this one IPv6 address. It does not certify automatic IPv6 routing or system-wide leak protection.

### SOCKS5 authentication and delivery

After `delivered 3`, the guest loads two successive single-entry providers through the same provider API. Both use the same local SOCKS5 fixture on `127.0.0.1:19883`. It accepts one client per attempt, requires username/password authentication and never opens an onward connection. Both attempts require an increase in the TUN transmit counter.

1. The first provider changes one character of the synthetic password. The fixture compares the complete RFC 1929 frame with the expected login and password. It sends a failure reply and reports `socks_bad_password rejected` only for that exact negative control with no application response. An unrelated error or a timeout cannot satisfy the check.
2. The second provider supplies the correct credentials. The fixture accepts only an IPv4 CONNECT for `192.0.2.1:80` and a request for `/D`. The client must receive the local marker D before the guest emits `socks_auth accepted` and `socks_delivered 1`.

These controls cover TCP and a synthetic local responder. They do not measure SOCKS5 UDP forwarding, DNS resolution or connectivity to a remote proxy.

### Guest TUN byte counts

The guest reads `rx_bytes` and `tx_bytes` from the Linux TUN interface's sysfs statistics at 11 checkpoints. The first pair precedes delivery A. The last follows the successful SOCKS5 control. The intermediate reads bracket the provider changes, configuration reload, rejection probes and individual deliveries.

The verifier requires both counters to increase for each successful delivery. TX must also increase across the block of rejection probes and during the wrong-password attempt. Either counter can stay level during a provider switch or configuration reload. Any decrease, missing sample or value outside the unsigned 64-bit decimal range invalidates the run.

Only a complete `stable` receipt includes `guest_tun_rx_bytes` and `guest_tun_tx_bytes`. These are the last readings minus the first, from the guest kernel's perspective. RX counts bytes received from the core through TUN and TX counts bytes sent into TUN. They include protocol headers, control traffic and test probes crossing that interface. The four application response markers each contain one byte. Interface totals cannot measure application payload alone or attribute usage to a user's device.

The verifier rejects incomplete, stale and mixed captures. Exit 0 means matching PID and interface index at four observation points, including after SOCKS5. Exit 1 means the experiment ran and identifiers changed. Exit 2 means invalid evidence. Matching samples cannot exclude an interruption between observations. The experiment covers Linux ARM64 only, with no external network, physical adapters, DNS service, host routes or firewall changes. It does not validate whole-device VPN operation.

### Per-exit synthetic traffic accounting

Each successful normal `stable` receipt also includes `guest_exit_traffic` (`measurement_basis: "synthetic_guest_exits_not_vpn_billing"`). For every synthetic exit (`a`, `b` combining deliveries B and C, `socks_bad`, and `socks_good`), the guest records both the local responder's measured wire bytes and the guest client's sent/received HTTP bytes:

- **Application payload vs. framing and proxy overhead:** `http_response_body_bytes` isolates the 1-byte delivery marker (`0` on `socks_bad`), separate from `http_response_header_bytes` (`57` per delivery), `http_request_header_bytes` (`55` per delivery, `http_request_body_bytes: 0`), `proxy_overhead_rx_bytes` / `proxy_overhead_tx_bytes` (HTTP `CONNECT` or RFC 1929/SOCKS5 handshake bytes), and total `responder_rx_bytes` / `responder_tx_bytes`.
- **Guest TUN per-exit windows and non-exit remainder:** `tun_rx_bytes` and `tun_tx_bytes` are the `pwbtest0` sysfs deltas across each exit's window, while `tun_overhead_rx_bytes` and `tun_overhead_tx_bytes` subtract the verified HTTP exchange bytes from those TCP/IP TUN totals. `non_exit_tun_rx_bytes` and `non_exit_tun_tx_bytes` capture the remaining `guest_tun_*` bytes outside the exit windows (provider updates, configuration reload, and rejected probes), preserving exact totals per direction.
- **Cross-layer verification and scope limits:** The guest verifies that each responder's HTTP byte counts match the client's request and receipt byte lengths before emitting exit records, and `verify_console.py` refuses captures where any metric is missing, reordered, mismatched, or where TUN bytes fail to exceed the delivered HTTP bytes. These local loopback responder and guest TCP/TUN counters measure synthetic lab behavior only; they are not VPN tariff billing or remote provider metering.
- **Archived TUN receipts and firewall separation:** For archived TUN captures recorded before per-exit metrics were added, pass `--tun-legacy` (`verify_console.py --tun-legacy --nonce NONCE SERIAL` or `verify_console(..., tun_legacy=True)`). Each mode accepts only its own format, and the `--firewall` workflow and receipts remain unchanged.

## Separate guest firewall crash experiment

This opt-in experiment uses Linux Netfilter and nftables to test one IPv4 and one IPv6 documentation address inside the diskless ARM64 guest. The normal continuity experiment and its verifier remain separate. Always use the isolated launcher above. Never source either guest script on a host.

Supply a local directory `alpine_root` with the ten files listed under `FIREWALL_PINS` in [prepare.py](../../packaging/vm_lab/prepare.py). The inputs come from Alpine v3.25 aarch64 packages `nftables` 1.1.7-r1, `musl` 1.2.6-r7, `libnftnl` 1.3.2-r0, `libmnl` 1.0.5-r2, `jansson` 2.15.1-r0, `gmp` 6.3.0-r4, `readline` 8.3.3-r1 and `libncursesw` 6.6_p20261114-r0. Verify the signed package index and packages before extraction. Materialize each loader name as a regular, single-link file in its listed subdirectory. Preparation checks each file's SHA-256, rejects links and ignores unrelated files. The host never executes the guest tools.

The firewall image also requires `/usr/bin/clang` and `/opt/homebrew/bin/ld.lld`. Preparation cross-compiles [udp-marker.c](../../packaging/vm_lab/udp-marker.c) for Linux ARM64 in a temporary directory, linking only the pinned Alpine musl library. The probe runs only inside the guest. The standard continuity experiment does not require these tools.

Using the same verified boot inputs and archive as above, prepare a fresh image and verify its dedicated receipt.

```sh
guest=$(python3 packaging/vm_lab/prepare.py --boot "$lab/boot" --archive "$archive" \
    --parent "$lab" --firewall "$alpine_root")
"$lab/IsolatedLinux" --kernel "$guest/Image" --initramfs "$guest/tests.cpio.gz" \
    --timeout 65 > "$guest/serial"
python3 packaging/vm_lab/verify_console.py --firewall --nonce "$(cat "$guest/nonce")" "$guest/serial"
```

1. The guest verifies delivery to non-forwarding TCP/80 and UDP/443 receivers at `192.0.2.1` and `2001:db8::1` on its own loopback interface. Each must receive a distinct marker. Both temporary addresses are removed before core startup.
2. The guest creates dedicated IPv4 and IPv6 tables in one transaction. Each table counts and drops TCP/80 and UDP/443 separately. A final rule drops all other traffic to that test destination leaving through any interface other than the test TUN. The authenticated IPv4 fixture A must still deliver its marker over TUN, with growth in both TUN byte counters.
3. Before killing the verified core, the guest stages both loopback addresses with four fresh receivers. It checks for the expected signal exit, disappearance of the process and TUN, a working loopback route to each target and four zero initial drop counts.
4. The guest performs two rounds of IPv4 and IPv6 probes for both transports. Each attempt must increase only the corresponding drop counter. TCP retransmissions can produce multiple drops per attempt. For UDP the guest uses a single `sendto()` per marker because BusyBox nc can retry failed writes. Each blocked UDP send must return `EPERM` and cause exactly one drop. Receivers must remain available with no application data received.
5. The guest deletes its two tables in one transaction and checks that both are gone. Each still-running receiver must then receive its own final marker. The guest removes both temporary addresses, checks cleanup and powers off.

Require a normal launcher exit and a `firewall_verified` receipt with `families` equal to `["ipv4", "ipv6"]`, `transports` equal to `["tcp", "udp"]`, eight blocked probes, eight local deliveries and confirmed cleanup. An absent route or timeout alone cannot pass. A forced stop destroys the guest's volatile state and cannot yield a valid receipt. The experiment covers only these two destinations on the staged guest loopback fallback. The UDP markers do not exercise a QUIC handshake. These results cannot certify system-wide leak protection or a kill switch on the user's device.

For archived TCP-only captures, use `verify_console.py --firewall-tcp-legacy --nonce NONCE SERIAL` for dual-stack receipts or `--firewall-ipv4-legacy` for the older IPv4-only receipts. Each mode accepts only its own format. The current `--firewall` verifier requires all TCP and UDP observations.

## Separate guest TUN recovery experiment

This opt-in experiment uses the same NIC-less ARM64 guest, pinned Alpine `nftables` inputs, `/usr/bin/clang` and `/opt/homebrew/bin/ld.lld` as the firewall experiment. Select exactly one mode, `--recovery ALPINE_ROOT` or `--firewall ALPINE_ROOT`. The recovery harness deliberately kills and restarts the core inside the guest. Never source `guest-init`, `firewall-lab` or `recovery-lab` on a host.

```sh
guest=$(python3 packaging/vm_lab/prepare.py --boot "$lab/boot" --archive "$archive" \
    --parent "$lab" --recovery "$alpine_root")
"$lab/IsolatedLinux" --kernel "$guest/Image" --initramfs "$guest/tests.cpio.gz" \
    --timeout 75 > "$guest/serial"
python3 packaging/vm_lab/verify_console.py --recovery --nonce "$(cat "$guest/nonce")" "$guest/serial"
```

1. **Before the crash**, the guest verifies the four local TCP/80 and UDP/443 controls on `192.0.2.1` and `2001:db8::1`. It installs the two `pwb_lab` tables and saves their stateless listings with object handles. It starts the core, verifies controller ownership and authentication, and measures delivery A over TUN. All four drop counters must still be zero.
2. **During the outage**, the guest terminates the core with `SIGKILL` and requires exit status 137, disappearance of the process and TUN, and exactly two TCP listeners. Only the two documentation addresses on port 80 qualify. Wildcard binds, duplicate listeners, any other listener or a missing fixture invalidate the check. Two rounds of IPv4 and IPv6 TCP and UDP probes must yield eight blocked attempts and no direct delivery. The guest then stops the fallback receivers, verifies their files are still empty and removes the aliases. No TCP listener may remain.
3. **After the restart**, the harness requires a new process ID, controller socket inode and TUN index. It checks controller ownership, authentication and provider A, measures a fresh delivery R, and samples the new process and interface again. The guest compares the complete IPv4 and IPv6 table listings with the installed versions before the crash, at the beginning of the outage, after each probe round, after recovery and after delivery. This checks hooks, rule order and handles independently of the four packet counters.
4. **During cleanup**, the guest removes both tables and stops the recovered core with `SIGTERM`. It verifies that TUN and all TCP listeners have disappeared. It uses fresh receivers to repeat the four direct positive controls, removes the temporary addresses and checks again that no TCP listeners or test tables remain.

Require a normal launcher exit and a `recovery_verified` receipt with separate `before`, `during`, `after` and `cleanup` results. The verifier rejects earlier pilot captures missing `outage_listeners`, `guard_rules` or `cleanup_listeners`. Failures report `failed_phase` and a sanitized `failure_reason`.

The results cover the eight outage attempts and the observed rule and socket states. A transient change reversed between samples can go undetected. The harness explicitly restarts the guest core. The result cannot establish automatic recovery or system-wide protection on the host.

## Separate guest TUN UDP capability experiment

This opt-in experiment checks UDP datagram handling across the guest TUN device `pwbtest0` using a static freestanding AArch64 helper (`udp-check-helper.c`) and a one-shot guest loopback SOCKS5 stub on `127.0.0.1:19884`. It requires `/usr/bin/clang` and `/opt/homebrew/bin/ld.lld`, does not require `ALPINE_ROOT`, and is mutually exclusive with `--firewall` and `--recovery`. Never run `guest-init`, `udp-check-lab` or `udp-check-helper` on a host.

```sh
guest=$(python3 packaging/vm_lab/prepare.py --boot "$lab/boot" --archive "$archive" \
    --parent "$lab" --udp-check)
"$lab/IsolatedLinux" --kernel "$guest/Image" --initramfs "$guest/tests.cpio.gz" \
    --timeout 65 > "$guest/serial"
python3 packaging/vm_lab/verify_console.py --udp-check --nonce "$(cat "$guest/nonce")" "$guest/serial"
```

1. **Direct delivery blocked:** Before starting the core, the guest checks that `192.0.2.1` has no route and no local listener, and that a direct UDP send to `192.0.2.1:19443` fails as unreachable. Once the core starts, it requires the route to `192.0.2.1` to point through `pwbtest0` with no direct listener on `192.0.2.1` or port `19443`.
2. **Provider `udp: false` control:** With `lab-udp-disabled` (`udp: false`), the client helper sends one 20-byte run-tagged datagram to `192.0.2.1:19443` and receives nothing, while the idle stub on `127.0.0.1:19884` confirms zero TCP connections and zero UDP packets. TUN `tx_bytes` must grow by at least the 20-byte payload plus 28 bytes of IPv4/UDP framing.
3. **SOCKS5 `UDP ASSOCIATE` refusal control:** With `lab-udp-refuse` (`udp: true`), the stub accepts one authenticated SOCKS5 connection and replies `REP=0x07` without opening a UDP relay socket. The client receives no UDP reply while TUN `tx_bytes` again grows by at least 48 bytes.
4. **End-to-end TUN + SOCKS5 UDP delivery:** With `lab-udp-ok` (`udp: true`), the stub opens one loopback UDP socket, verifies the 30-byte SOCKS5 UDP frame (`192.0.2.1:19443` + request tag) and returns a 30-byte reply containing the distinct response tag. Both the client helper and the stub emit byte/match records, `pwbtest0` `rx_bytes` and `tx_bytes` must each grow by at least `payload + 28`, and controller ownership/auth/PID/ifindex are re-verified after every stage.
5. **Cleanup:** The guest stops the core with `SIGTERM`, verifies `pwbtest0`, routes and all TCP/UDP listeners are gone, and repeats the direct-delivery unreachable check.

Exit `0` returns `udp_check_verified` with `controls` (`provider_udp_disabled`, `socks_udp_refused`, `delivered`) and `direct_delivery_blocked`. Exit `1` (`changed`) indicates PID or TUN interface change across checkpoints; exit `2` rejects incomplete, mismatched or forged receipts. The experiment covers only one synthetic documentation address and a local loopback stub inside the NIC-less guest and cannot certify remote provider UDP forwarding or host VPN isolation.

## Separate guest TUN 256 KiB transfer experiment

This opt-in experiment checks four HTTP downloads over `pwbtest0` inside the NIC-less ARM64 guest. Preparation cross-compiles [transfer-check-helper.c](../../packaging/vm_lab/transfer-check-helper.c) using `/usr/bin/clang` and `/opt/homebrew/bin/ld.lld`. It requires no Alpine library directory. Run this mode separately from `--firewall`, `--recovery` and `--udp-check`. Never run the guest scripts or helper directly on the host.

```sh
guest=$(python3 packaging/vm_lab/prepare.py --boot "$lab/boot" --archive "$archive" \
    --parent "$lab" --transfer-check)
"$lab/IsolatedLinux" --kernel "$guest/Image" --initramfs "$guest/tests.cpio.gz" \
    --timeout 65 > "$guest/serial"
python3 packaging/vm_lab/verify_console.py --transfer-check --nonce "$(cat "$guest/nonce")" "$guest/serial"
```

Before startup and after cleanup the guest requires a direct TCP connection to `192.0.2.1:80` to fail as unreachable. Before each download it checks the provider, the route through TUN and the absence of a local listener for the target. An authenticated, non-forwarding HTTP CONNECT responder on guest loopback generates each response locally. The client must finish each request within 15 seconds and receive a clean end of stream. Socket errors and timeouts cannot count as a successful negative control.

| Request | Expected result |
| --- | --- |
| `GET /full` | All 262,144 bytes match the reference SHA-256. |
| `GET /cutoff` | The responder declares 262,144 bytes and stops after 16,384. The client must report `truncated` and the digest of that prefix. |
| `GET /corrupt` | The responder changes one bit in the last byte. The client must report `corrupted` with the exact digest of the altered 262,144 bytes. |
| `GET /recovery` | A fresh request succeeds with the original 262,144 bytes and digest. |

Both sides must agree on byte counts and digests, and each digest must match the independent reference for its stage. The receipt separates HTTP headers, proxy overhead and payload from guest interface counters. TUN deltas must cover at least the HTTP exchange plus 40 bytes in each direction per request. A successful run receives 802,816 payload bytes across all four stages, of which 524,288 bytes belong to the two verified full downloads.

Require a clean launcher exit and `transfer_check_verified` from the verifier (exit 0). Exit 1 indicates a changed PID or interface index. Exit 2 rejects incomplete or inconsistent evidence. The test verifies a fresh successful download after the two failure controls, with matching process and interface samples. It does not measure a remote service, resume an interrupted connection or certify host VPN performance.

## Separate guest TUN repeated lifecycle experiment

This opt-in experiment runs three consecutive start, synthetic delivery and clean-stop cycles of the test TUN device `pwbtest0` inside the disposable NIC-less ARM64 Linux guest. It uses only the BusyBox tools already present in the Alpine Virt base image, requires no Alpine library directory and no host cross-compiler, and is mutually exclusive with `--firewall`, `--recovery`, `--udp-check` and `--transfer-check`. Never run `guest-init` or `lifecycle-lab` on a host.

```sh
guest=$(python3 packaging/vm_lab/prepare.py --boot "$lab/boot" --archive "$archive" \
    --parent "$lab" --lifecycle-check)
"$lab/IsolatedLinux" --kernel "$guest/Image" --initramfs "$guest/tests.cpio.gz" \
    --timeout 90 > "$guest/serial"
python3 packaging/vm_lab/verify_console.py --lifecycle-check --nonce "$(cat "$guest/nonce")" "$guest/serial"
```

1. **Baseline capture:** Before starting the core, the guest verifies that only `lo` exists, no extra processes or TCP/UDP listeners are present and `192.0.2.1` / `2001:db8::1` are unreachable. It snapshots the initial guest routing tables, interface addresses and `/etc/resolv.conf` / `/etc/hosts` / `/etc/nsswitch.conf` state, along with PID 1's baseline file descriptor count.
2. **Three sequential start/stop cycles:** For each of cycles 1, 2 and 3, the guest launches the core with `pwbtest0`, requires a fresh PID, controller socket inode and interface index not seen in prior cycles, verifies controller authentication and the `192.0.2.1/32` TUN route, and delivers a distinct synthetic 16-byte marker through a local non-forwarding HTTP CONNECT stub on `127.0.0.1:19886` while verifying growth in both TUN directions.
3. **Post-stop restoration checks:** After stopping the core with `SIGTERM` in every cycle, the guest verifies clean exit, disappearance of `pwbtest0`, zero leftover child processes or zombies, zero TCP/UDP listeners, exact byte-for-byte restoration of routes and DNS configuration, no leaked temporary FIFOs or file descriptors relative to baseline, and unreachability of the documentation targets.

A normal launcher exit and exit `0` from `verify_console.py --lifecycle-check` emit a redacted `proxy-workbench.vm-lifecycle-report` JSON receipt (`lifecycle_check_verified: true`) containing per-cycle restoration flags, synthetic byte totals and a `vpn_setup_handoff` block (`can_enable_tunnel: false`, `opens_system_install: false`, `contains_personal_data: false`, `contains_executable_parameters: false`). Exit `2` rejects incomplete, out-of-order, reused-PID/ifindex, FD-leaking or mismatched captures with `failed_phase` and a sanitized `failure_reason`. Like the other guest experiments, this measures disposable NIC-less guest lifecycle hygiene only and does not enable a host tunnel or certify host VPN isolation.

## Separate guest TUN exit authorization experiment

This opt-in experiment tests the full allow -> deny -> restore exit-authorization transition across `pwbtest0` inside the disposable NIC-less ARM64 Linux guest. It uses a synthetic local SOCKS5 RFC 1929 stub on `127.0.0.1:19887` and fixed synthetic allow/deny fixture credentials (`prepare.py` generates no random passwords or brute-force attempts). It requires only the BusyBox tools in the Alpine Virt base image, no Alpine library directory and no host cross-compiler, and is mutually exclusive with `--firewall`, `--recovery`, `--udp-check`, `--transfer-check` and `--lifecycle-check`. Never run `guest-init` or `auth-check-lab` on a host.

```sh
guest=$(python3 packaging/vm_lab/prepare.py --boot "$lab/boot" --archive "$archive" \
    --parent "$lab" --auth-check)
"$lab/IsolatedLinux" --kernel "$guest/Image" --initramfs "$guest/tests.cpio.gz" \
    --timeout 90 > "$guest/serial"
python3 packaging/vm_lab/verify_console.py --auth-check --nonce "$(cat "$guest/nonce")" "$guest/serial"
```

1. **Baseline capture:** Before starting the core, the guest verifies that only `lo` exists, no extra processes or TCP/UDP listeners are present and `192.0.2.1` / `2001:db8::1` are unreachable. It snapshots the initial guest routing tables, interface addresses, `/etc/resolv.conf` / `/etc/hosts` / `/etc/nsswitch.conf` and PID 1's baseline file descriptor count.
2. **Allow before (`allow_before`):** With `lab-auth-allow` active, the guest verifies the `192.0.2.1/32` TUN route and absence of a direct target listener, sends `GET /auth-before` over `pwbtest0`, requires RFC 1929 status `0`, growth in both TUN directions and exact delivery of the 16-byte synthetic marker, and re-verifies controller ownership, auth, PID and `ifindex`.
3. **Negative authorization (`deny`):** The guest replaces the provider with `lab-auth-deny` via `PUT /providers/proxies/Approved` and sends `GET /auth-deny`. The loopback SOCKS5 stub compares the full RFC 1929 frame against the fixed deny credential, replies with failure status `0x01`, closes before CONNECT with zero HTTP bytes, and the guest verifies `tx_bytes` increased, zero application bytes arrived (`auth-receipt-deny` empty), `192.0.2.1` remains routed through `pwbtest0` with no direct listener, and controller/PID/ifindex remain continuous.
4. **Restore and cleanup (`allow_restore`, `cleanup`):** The guest restores `lab-auth-allow`, verifies fresh delivery of the second distinct 16-byte marker (`GET /auth-restore`), stops the core with `SIGTERM`, and checks clean exit, removal of `pwbtest0`, zero leftover processes or listeners, exact byte-for-byte restoration of guest routes and DNS state, stable FD count, and renewed direct-delivery unreachability.

A normal launcher exit and exit `0` from `verify_console.py --auth-check` emit a redacted `proxy-workbench.vm-auth-report` JSON receipt (`auth_check_verified: true`) with no credentials, markers, addresses or host identifiers, plus a `vpn_setup_handoff` block (`can_enable_tunnel: false`, `protection_confirmed: false`, `host_state_changed: false`, `opens_system_install: false`, `contains_personal_data: false`, `contains_executable_parameters: false`). Exit `1` (`changed`) reports PID or TUN interface discontinuity; exit `2` rejects incomplete, out-of-order or mismatched captures with `failed_phase` and a sanitized `failure_reason`. Like the other guest experiments, this measures disposable NIC-less guest behavior only and does not modify host network state or certify host VPN protection.

## Separate guest TUN DNS check experiment

This opt-in experiment measures DNS hijack and failure handling across `pwbtest0` inside the disposable NIC-less ARM64 Linux guest for synthetic `.invalid` names (`before.dns.pwb.invalid`, `down.dns.pwb.invalid`, `wrong.dns.pwb.invalid`, `restore.dns.pwb.invalid`). It enables the core's DNS engine only on loopback upstream `127.0.0.1:19888` with `tun.dns-hijack: ["udp://192.0.2.53:53"]`, keeps all direct DNS/UDP/TCP rules set to `REJECT`, and cross-builds `dns-check-helper.c` statically for AArch64. It is mutually exclusive with `--firewall`, `--recovery`, `--udp-check`, `--transfer-check`, `--lifecycle-check` and `--auth-check`. Never run `guest-init`, `dns-check-lab` or `dns-check-helper` on a host.

```sh
guest=$(python3 packaging/vm_lab/prepare.py --boot "$lab/boot" --archive "$archive" \
    --parent "$lab" --dns-check)
"$lab/IsolatedLinux" --kernel "$guest/Image" --initramfs "$guest/tests.cpio.gz" \
    --timeout 110 > "$guest/serial"
python3 packaging/vm_lab/verify_console.py --dns-check --nonce "$(cat "$guest/nonce")" "$guest/serial"
```

1. **Baseline capture:** Before starting the core, the guest verifies that only `lo` exists, no extra processes or TCP/UDP listeners are present and `192.0.2.53` / `2001:db8::1` are unreachable. It snapshots the initial guest routing tables, interface addresses, `/etc/resolv.conf` / `/etc/hosts` / `/etc/nsswitch.conf` and PID 1's baseline file descriptor count.
2. **Positive before (`positive_before`):** With the loopback DNS stub listening on `127.0.0.1:19888`, the guest client sends a DNS A query to `192.0.2.53:53` across `pwbtest0`, verifies TUN packet/byte growth, TXID/QNAME/IP match (`198.51.100.53`), absence of any direct `192.0.2.53` or `:53` socket, and controller/PID/`ifindex` continuity.
3. **Source unavailable (`source_unavailable`):** With no stub listening on `127.0.0.1:19888`, the client queries `down.dns.pwb.invalid`, verifies TUN transmission, no direct fallback/listener, and fail-closed outcome (`rcode` `2`/`5` or timeout with zero answer RRs).
4. **Wrong answer (`wrong_answer`):** With the stub returning `198.51.100.99` instead of `198.51.100.53`, the client detects `answer_match=0` and `wrong_match=1`, while confirming TUN routing and absence of direct delivery.
5. **Restore and cleanup (`positive_restore`, `cleanup`):** The stub returns the expected `198.51.100.54` record for `restore.dns.pwb.invalid`, the guest stops the core with `SIGTERM`, and verifies clean exit, removal of `pwbtest0`, zero leftover processes or listeners, exact restoration of guest routes and DNS files, stable FD count and renewed direct unreachability.

Exit `0` from `verify_console.py --dns-check` emits a redacted `proxy-workbench.vm-dns-report` JSON receipt (`dns_check_verified: true`) with `vpn_setup_handoff.protection_confirmed: false` and `dns_protection_measured_in_guest_only: true`. This measures disposable NIC-less guest behavior only and does not confirm host-wide DNS or VPN protection.

## Personal split TUN with DNS over TLS

Choose **one** client DNS destination per profile, either an IPv4 /32 or
an IPv6 /128. Without `tun_dns`, both DNS and TUN stay disabled. Rendering
creates private bytes and starts no service. This example uses the disposable
guest's addresses and an already approved pool of exits with numeric IPv4
addresses.

```python
from proxy_workbench.vpn_core import TunDns, render_supervised

profile = TunDns(upstream_ip="127.0.0.1", dns_ip="2001:db8::53", targets=("192.0.2.1",))
config, provider = render_supervised(exits, bindings, tun_dns=profile)
```

Use `dns_ip="192.0.2.53"` for the IPv4 experiment below. Pass a canonical
address without brackets, port, prefix or zone. IPv6 accepts unicast
addresses in `2000::/3` or `fc00::/7`, excluding Teredo, 6to4 and the TUN
link `fd00:7777::/126`. A mapped IPv4 address is invalid.

The same keyword works with `render_config` for inline exits. In the isolated
test environment, `checker.check(exits, tun_dns=profile)` on a pinned
`Mihomo` instance tests inline syntax only. For a provider replacement use
`render_provider(exits, tun_dns=profile)` to check the new addresses against
the active routes. Keep all output private. A supervised session reads its
provider from `./approved.json`.

- The profile opens only the authenticated loopback controller. It routes
  the chosen DNS IP and 1–256 distinct IPv4 targets as individual host routes.
  TCP traffic to those targets uses Personal. Other traffic entering this
  TUN is rejected, including TCP/53 and UDP outside the DNS interception.
- Clients must send UDP/53 to `dns_ip`. The core intercepts those questions
  and contacts one resolver directly over TLS on port 853. Its certificate
  must cover `upstream_ip` and chain to a trusted root. All resolver lists
  use that numeric endpoint. There is no plaintext bootstrap or fallback.
  The resolver and exits must be reachable over IPv4 outside the captured
  routes. Selecting IPv6 changes only how the client reaches DNS in the TUN.
  AAAA resolution and IPv6 forwarding through Personal stay disabled.
- This profile does not select the system resolver, change DNS files, send
  DNS through a proxy, or capture all traffic. Queries addressed elsewhere
  and traffic after core exit are outside this guarantee.

### Check the IPv6 destination in a disposable guest

Run the [guest commands below](#verify-the-profile-in-the-isolated-arm64-guest)
with `--dot6-check` in **both** commands instead of `--dot-check`.
The guest sends four different A questions over IPv6 UDP to
`[2001:db8::53]:53`. It checks the destination route before each question
and refuses any additional UDP/53 or TCP/53 packet in either IP family.

In the isolated Linux ARM64 run, automatic routing left the IPv6
destination unreachable. The guest added only `2001:db8::53/128` to
`pwbtest0`, confirmed the route and checked that it disappeared on exit.
The receipt showed `dns_transport: ipv6`, `dns_route: explicit`, two
correct answers, two SERVFAIL replies and no plaintext fallback.
The IPv4 control used an automatic route. Receipts for the two modes
are not interchangeable. The TLS resolver and personal TCP exit in
both experiments used IPv4. Neither experiment changes the host network.

### Verify the profile in the isolated ARM64 guest

Use the verified Alpine ISO, boot files, core archive and launcher from the
[offline experiment](#repeat-the-offline-tun-experiment), the pinned
`alpine_root` and compiler tools from the [firewall experiment](#separate-guest-firewall-crash-experiment)
and Python with `cryptography`. Run from the repository root. Never run
guest code on the host. The private ramdisk contains a disposable leaf key.

```sh
set -eu
umask 077
guest=$(PYTHONPATH="$PWD" python3 packaging/vm_lab/prepare.py --boot "$lab/boot" \
    --archive "$archive" --parent "$lab" --dot-check "$iso" "$alpine_root")
"$lab/IsolatedLinux" --kernel "$guest/Image" --initramfs "$guest/tests.cpio.gz" \
    --timeout 90 > "$guest/serial" 2> "$guest/launcher.log"
python3 packaging/vm_lab/verify_console.py --dot-check --nonce "$(cat "$guest/nonce")" "$guest/serial"
```

Preparation uses the supervised renderer above and changes only the
interface name to match the guest's counters. The isolated guest supplies
one disposable CA, checks the configuration with the pinned core and
queries four distinct synthetic names. The local responder accepts TLS
1.2 or newer and never forwards traffic.

| Stage | Required evidence |
| --- | --- |
| Trusted issuer | Exact DNS question inside TLS and expected A record via TUN |
| Foreign issuer, same leaf key and address | Fatal certificate alert before application data and an explicit SERVFAIL reply |
| Resolver stopped | Fresh TCP connection attempt to port 853 with no listener and an explicit SERVFAIL reply |
| Trust restored | Fresh TLS question and a different expected A record via the same TUN |

The guest matches reply sources, transaction IDs and question names.
A timeout fails. During the core's lifetime, guest nftables counts outbound
packets without blocking them. Exactly one UDP/53 packet to the designated
address through TUN is allowed per stage. Any additional outbound UDP/53
or TCP/53 packet in either IP family fails the run. The counters observe
packets reaching the output hook, so they cannot detect an attempt that
failed before routing or identify DNS on arbitrary ports.

Finally the guest requires authenticated delivery via the personal HTTP
exit and cleanup of the observer, core, TUN, listeners and routes. Require
normal launcher exit and `dot_check_verified: true`, with two TLS answers,
two SERVFAIL replies and `plaintext_fallback_packets: 0`. The receipt keeps
`protection_confirmed: false` because this checks only the NIC-less Linux
guest. The guest's DNS policy does not protect the host or control how
external resolvers handle queries.

## Separate guest TUN pool expiry experiment

Run from the checkout root with the project's Python environment and the same
verified inputs and isolated launcher as above. Select only `--pool-check`.
Never execute the ramdisk scripts on the host.

```sh
set -eu
umask 077
guest=$(PYTHONPATH="$PWD" python3 packaging/vm_lab/prepare.py --boot "$lab/boot" \
    --archive "$archive" --parent "$lab" --pool-check)
"$lab/IsolatedLinux" --kernel "$guest/Image" --initramfs "$guest/tests.cpio.gz" \
    --timeout 90 > "$guest/serial" 2> "$guest/launcher.log"
python3 packaging/vm_lab/verify_console.py --pool-check --nonce "$(cat "$guest/nonce")" "$guest/serial"
```

Preparation runs [the pool refresh adapter](../vpn/vpn-pool-update.md) with an
offline, temporary session desk and a recording controller. Two of three
synthetic entries have approval. Advancing the test clock expires the first,
then the second, while the unselected entry stays fresh. Preparation requires
two provider files from `render_provider`, then `PoolStopRequired` with
approval revoked. No host proxy or controller runs.

The NIC-less guest replays those files and the stop decision. It verifies
both names in the running provider and receives marker A through TUN from
the first guest loopback responder. A reload without authorization must
return 401 and leave membership unchanged. After the authenticated reload,
the controller must report only the remaining name. The second responder
must deliver marker B through the same guest TUN. Both responders terminate
the exchange locally. The guest then follows the stop decision, checks a
clean core exit and verifies that TUN, child processes and listeners are
gone, routes and DNS files match the baseline and direct delivery is still
unreachable.

Require a normal launcher exit and `pool_check_verified: true`. The verifier
returns 1 on a change of PID or interface index across samples, and 2 for
invalid or incomplete evidence. The report identifies the plan as
`offline_replay`. The guest does not run the Python scheduler or detect
expiry itself.

## Separate HTTPS exit trust experiment

This mode tests the TLS connection from the guest core to a local HTTPS
proxy fixture. The inner HTTP request targets the same documentation address
as the original TUN experiment. The fixture accepts one connection on guest
loopback and returns its own marker without forwarding traffic.

Use the same pinned Alpine ISO, boot files, core archive and isolated launcher
as above. Preparation uses the project's Python environment with
`cryptography`, macOS `bsdtar`, `clang` and `ld.lld`. It checks the ISO
and the extracted ARM64 musl and OpenSSL 3.5.10 library digests, then
cross-builds the responder. Never run the responder or guest scripts on the
host. Use a private lab directory because the ramdisk contains a disposable
server key. Both CA private keys stay in preparation memory.

```sh
set -eu
umask 077
guest=$(PYTHONPATH="$PWD" python3 packaging/vm_lab/prepare.py --boot "$lab/boot" \
    --archive "$archive" --parent "$lab" --https-check "$iso")
"$lab/IsolatedLinux" --kernel "$guest/Image" --initramfs "$guest/tests.cpio.gz" \
    --timeout 90 > "$guest/serial" 2> "$guest/launcher.log"
python3 packaging/vm_lab/verify_console.py --https-check --nonce "$(cat "$guest/nonce")" "$guest/serial"
```

The provider comes from `vpn_core.render_provider` with TLS enabled and
`skip-cert-verify` false. The guest trusts the disposable test root. The
negative control presents the same server public key, loopback IP SAN and
validity period under a different issuer. No trust store on the host changes.

1. With the trusted signature, require TLS 1.2 or newer, authenticated
   CONNECT and delivery of marker A through TUN.
2. With the foreign signature, require an incoming fatal TLS
   `bad_certificate` or `unknown_ca` alert during the handshake, no
   application response and traffic on TUN. An unrelated error or a timeout
   cannot pass. The guest checks the TUN route and absence of a direct target.
3. Restore the original certificate and require marker B. Recheck controller
   authentication, PID and interface index at each stage. Stop the core and
   verify removal of TUN, restoration of guest routes and DNS files, and
   absence of leftover listeners and child processes.

Require normal VM shutdown and `https_check_verified: true`. The verifier
returns 1 on a sampled PID or interface change and 2 for invalid evidence.
This experiment covers a foreign issuer with a matching IP identity. It
does not exercise certificate expiry, a mismatched hostname, remote services
or host VPN operation.

## Separate SOCKS5h domain forwarding experiment

Use the verified boot files, pinned core archive, local AArch64 cross-build
tools and isolated launcher from the DNS experiment. Run from the checkout
root. Never execute the guest scripts or DNS helper on the host.

```sh
set -eu
umask 077
guest=$(PYTHONPATH="$PWD" python3 packaging/vm_lab/prepare.py --boot "$lab/boot" \
    --archive "$archive" --parent "$lab" --socks-check)
"$lab/IsolatedLinux" --kernel "$guest/Image" --initramfs "$guest/tests.cpio.gz" \
    --timeout 90 > "$guest/serial" 2> "$guest/launcher.log"
python3 packaging/vm_lab/verify_console.py --socks-check --nonce "$(cat "$guest/nonce")" "$guest/serial"
```

Preparation passes an approved synthetic `socks5h` entry for
`exit.pwb.invalid` to `vpn_core.render_provider`. The unmodified provider
uses the core's SOCKS5 protocol with UDP forwarding disabled. The guest
maps that **proxy server** name to its loopback responder in the core's
hosts configuration. The **destination** is a separate name,
`before.dns.pwb.invalid`. The responder never opens an onward connection.

1. Before core startup the guest binds a UDP monitor to the sole configured
   DNS upstream on guest loopback. A DNS A question through TUN must yield
   one synthetic address in the guest's `198.19.0.0/16` fake-IP range.
   The helper checks the sender, transaction ID, question and answer. No
   request may reach the monitored upstream. Packet sniffing is disabled.
2. The guest connects to that synthetic address through TUN. Only the exact
   destination domain and TCP port 80 can use the approved provider.
   All three exchanges require RFC 1929 authentication and an exact SOCKS
   CONNECT frame containing `ATYP=3`, the destination name and port.
   A numeric CONNECT cannot pass, even with a correct HTTP Host header.
3. The first request returns marker A. The second receives SOCKS reply
   `0x04` (host unreachable) before any application response. The final
   request must return marker B. Each stage checks controller ownership,
   authorization, TUN traffic, route and absence of a local target listener.
   After stopping the core, the guest checks process and socket cleanup,
   TUN removal and restoration of its original routes and DNS files.

Require normal shutdown and `socks_check_verified: true`, three domain
CONNECT requests, two deliveries and zero observed upstream queries. Exit 1
signals a sampled PID or interface change and exit 2 rejects incomplete or
invalid evidence. This verifies domain forwarding with the tested TUN DNS
mapping. The provider file alone cannot recover a domain from an arbitrary
numeric connection. Forwarding a domain name does not guarantee that the
provider resolves it remotely, that traffic cannot leak on the physical
network or that the host is protected.

## Separate guest TUN link outage experiment

Use the verified boot inputs, core archive, local Alpine library directory
and cross-build tools from the [crash recovery experiment](#separate-guest-tun-recovery-experiment).
Select only `--link-check`. This trial keeps the core alive while the guest
harness administratively lowers and raises `pwbtest0`. Run only via the
diskless launcher. Never run or source any ramdisk scripts on the host.

```sh
set -eu
umask 077
guest=$(python3 packaging/vm_lab/prepare.py --boot "$lab/boot" --archive "$archive" \
    --parent "$lab" --link-check "$alpine_root")
"$lab/IsolatedLinux" --kernel "$guest/Image" --initramfs "$guest/tests.cpio.gz" \
    --timeout 180 > "$guest/serial" 2> "$guest/launcher.log"
python3 packaging/vm_lab/verify_console.py --link-check --nonce "$(cat "$guest/nonce")" "$guest/serial"
```

1. The Linux ARM64 guest starts with loopback only. Direct TCP/80 and
   UDP/443 markers must reach both local IPv4 and IPv6 receivers before the
   guard is installed. With the guard armed, an authenticated HTTP CONNECT
   responder delivers marker A over TUN.
2. The harness clears `IFF_UP` and verifies that the same core still owns
   the same controller socket. It stages working direct paths to two
   documentation destinations on guest loopback. Each of two rounds sends
   one TCP and one UDP probe per address family. Each attempt must increase
   only its corresponding drop counter. TCP may retransmit. Each UDP send
   must fail with `EPERM` and account for exactly one drop.
3. The receivers must remain available and empty. The harness checks the
   link flag, interface index, controller ownership and guard rules at
   checkpoints. Both TUN byte counters must remain unchanged across the
   probe window. A timeout or missing route alone cannot pass.
4. The harness removes the fallback paths and raises the same interface.
   `route_recovery: present` means the first route lookup already pointed to
   TUN. With `route_recovery: fixture` the harness explicitly installed and
   checked a guest-only route for `192.0.2.1/32`. The core must deliver a
   fresh marker R over TUN with unchanged guard rules. The guest removes
   both guard tables, stops the core, verifies TUN removal, repeats the four
   direct controls and checks for leftover aliases and TCP listeners.

Require a normal launcher exit and `link_check_verified: true`. The verifier
returns 2 for missing or inconsistent evidence, including PID or interface
index changes, counter resets and unknown route recovery modes. Compare
`blocked_probes` with the eight attempts. `drop_packets` counts packets,
including possible retransmissions.

The observed run required the explicit guest route repair (`fixture`).
It demonstrates protected interruption and harness-assisted recovery for
the tested destinations. It cannot establish automatic recovery after sleep,
physical network switching, uninterrupted protection between observations
or host VPN behavior.

## Separate guest route recovery on a TUN link event

This opt-in experiment runs a **one-shot guest supervisor**. The fault
injector still lowers and raises the TUN link. Only the supervisor can
decide to restart the core after the link comes up. The supervisor image
excludes the manual IPv4 route repair from [the link outage control](#separate-guest-tun-link-outage-experiment).

Use the same pinned Alpine libraries, AArch64 cross-build tools, core
archive, boot files and diskless launcher as the link outage control.
Never run or source any guest program on the host.

```sh
set -eu
umask 077
guest=$(python3 packaging/vm_lab/prepare.py --boot "$lab/boot" --archive "$archive" \
    --parent "$lab" --link-supervisor "$alpine_root")
"$lab/IsolatedLinux" --kernel "$guest/Image" --initramfs "$guest/tests.cpio.gz" \
    --timeout 180 > "$guest/serial" 2> "$guest/launcher.log"
python3 packaging/vm_lab/verify_console.py --link-supervisor --nonce "$(cat "$guest/nonce")" "$guest/serial"
```

1. After an authenticated delivery over the original TUN, an independent
   process starts a read-only Linux rtnetlink subscription before fault
   injection. The observer accepts kernel `RTM_NEWLINK` notifications for
   the original interface index and requires `IFF_UP` to clear and then
   return. Interface deletion, missing events and notification loss fail
   the trial.
2. While the link is down, two rounds of IPv4 and IPv6 TCP and UDP probes
   must reach the guard's drop counters. The four local fallback receivers
   stay empty and TUN byte counters stay unchanged during the probes.
   The harness removes those receivers and addresses before raising TUN.
3. On the up event the supervisor verifies the original process, controller
   socket and link identity. Three successive guest route lookups must
   explicitly report the IPv4 test destination unreachable. A route already
   available or an unrelated command failure cannot demonstrate this restart.
4. The supervisor checks guard rules and SHA-256 digests of the core,
   configuration and provider. It sends SIGTERM to the original core,
   waits for its process, TUN and controller to disappear, rechecks the
   guard and digests, then replaces itself with the verified core via
   `exec`. The core's normal route setup must restore the IPv4 test path.
5. The replacement must have the previously recorded supervisor PID,
   a new interface index and a new controller socket. Controller ownership,
   authentication, the approved provider, the TUN route and a fresh marker
   delivery must all pass. Guard rules stay in place through delivery.
   Cleanup repeats the direct positive controls and checks for residual
   TCP listeners, test tables, TUN and guest loopback aliases.

Require normal shutdown and `link_supervisor_verified: true`. The report
separates `link_restored_by_fixture: true` from
`route_written_by_fixture: false` and `route_recovery: core_restart`.
The guest supervisor reacted to the observed event and restarted the core.
The link toggle and probes were synthetic. No direct delivery was observed
during the tested outage window. This does not establish protection between
samples, autonomous recovery by the core alone, recovery after physical
sleep or a network switch, or a running supervisor on the host.

## Separate guest device destination policy experiment

This test exercises an exported Clash profile in the pinned Linux ARM64
Mihomo core. The client and non-forwarding SOCKS5h responder are separate
processes in the same diskless guest. Use the same verified inputs and
cross-build tools as the [SOCKS5h test](#separate-socks5h-domain-forwarding-experiment).
Never execute the ramdisk scripts or DNS helper on the host.

```sh
set -eu
umask 077
guest=$(PYTHONPATH="$PWD" python3 packaging/vm_lab/prepare.py --boot "$lab/boot" \
    --archive "$archive" --parent "$lab" --policy-check)
"$lab/IsolatedLinux" --kernel "$guest/Image" --initramfs "$guest/tests.cpio.gz" \
    --timeout 180 > "$guest/serial" 2> "$guest/launcher.log"
python3 packaging/vm_lab/verify_console.py --policy-check --nonce "$(cat "$guest/nonce")" "$guest/serial"
```

Preparation calls `vpn_devices.render_clash` with an approved synthetic
account, confirmed credentials and two exact destination rules. It keeps
all exported fields, including proxies, group membership and rule order.
The guest adds its TUN, synthetic DNS mapping, loopback controller and
private logging settings. It has no network adapter. Packet sniffing stays
off. The test checks the selected member through the controller.

| Guest request | Required evidence |
| --- | --- |
| `before.dns.pwb.invalid` | Authenticated domain CONNECT to the selected exit and marker A. |
| `down.dns.pwb.invalid` | A new `Domain` rejection for this exact host and zero response bytes. |
| `child.before.dns.pwb.invalid` | A new `Match` rejection and zero response bytes. The exact permission does not include subdomains. |
| `before.dns.pwb.invalid` again | The same one-shot responder left waiting through both denials accepts the authenticated CONNECT and delivers marker B. |

The three DNS aliases must be distinct and routed through TUN. Each
denial requires its own TUN counter increases, absence of a local target
listener and a fresh matching rule decision in the private core log.
A timeout cannot establish enforcement. The sole configured DNS upstream
must receive no queries. The verifier checks PID and interface continuity,
clean shutdown and restoration of guest routes and DNS files.

Require normal launcher exit and `policy_check_verified: true`. Exit 1
signals a sampled process or interface change and exit 2 rejects incomplete
or inconsistent evidence. This is a Linux test of the exported rules.
The guest rules apply only inside Linux. They do not enforce policy on
Android, other devices, public DNS servers, external routes or the host.

## Reloading two device policies on one guest core

Use the [device policy experiment](#separate-guest-device-destination-policy-experiment)
inputs in a fresh diskless guest. Select only `--policy-reload`. Keep the
ramdisk private and never execute its scripts on the host.

```sh
set -eu
umask 077
guest=$(PYTHONPATH="$PWD" python3 packaging/vm_lab/prepare.py --boot "$lab/boot" \
    --archive "$archive" --parent "$lab" --policy-reload)
"$lab/IsolatedLinux" --kernel "$guest/Image" --initramfs "$guest/tests.cpio.gz" \
    --timeout 180 > "$guest/serial" 2> "$guest/launcher.log"
python3 packaging/vm_lab/verify_console.py --policy-reload --nonce "$(cat "$guest/nonce")" "$guest/serial"
```

Preparation calls `render_clash` twice with the same owner-approved synthetic
exit and explicit permission to include its credentials. The two profiles
must match in every field except their destination rules. The guest checks
the selected exit through the controller before and after the switch.

1. With the first profile active, the permitted name receives marker A.
   A request to reload the second profile without authorization must return
   HTTP 401. The first policy must still produce its explicit rejection,
   default rejection and successful delivery of marker B.
2. An authorized `PUT /configs` loads the second file and must return HTTP
   204. The guest authenticates the controller again and obtains three new
   DNS observations before issuing separate TCP requests through TUN.
3. The second profile must reject the formerly permitted name by its exact
   domain rule and reject the unlisted child name by its default rule.
   The formerly blocked name must now reach the same authenticated SOCKS5h
   responder and receive marker C. Both denials leave the waiting one-shot
   responder available for that delivery.

Require normal shutdown and `policy_reload_verified: true`. The receipt
requires four fresh rejection decisions with zero application responses,
three distinct successful markers, zero observed upstream DNS queries and
no direct deliveries. A changed PID or interface index at a checkpoint
fails the continuity check. This measures **new connections after reload**
in a single Linux guest. Do not assume that a reload changes existing
connections or applies the same policy simultaneously on other devices,
including Android phones.

## Two exact destinations on independent exits

The `--country-check` guest tests the device profile from
`vpn_country_routes.render('clash', ...)` with two approved synthetic SOCKS5h
accounts and confirmed credential inclusion. All exported fields are kept.
The guest adds its private controller, TUN, DNS mapping and logging settings.
**DE and FR are fixture labels.** Both responders run on guest loopback at
different ports, use separate credentials and terminate requests locally.
The experiment cannot establish the geographic location of an exit.

Use the same pinned inputs, AArch64 cross-build tools and diskless launcher
as the [SOCKS5h experiment](#separate-socks5h-domain-forwarding-experiment).
Run from the checkout root. Keep the image private. Never execute ramdisk
scripts or binaries on the host.

```sh
set -eu
umask 077
guest=$(PYTHONPATH="$PWD" python3 packaging/vm_lab/prepare.py --boot "$lab/boot" \
    --archive "$archive" --parent "$lab" --country-check)
"$lab/IsolatedLinux" --kernel "$guest/Image" --initramfs "$guest/tests.cpio.gz" \
    --timeout 180 > "$guest/serial" 2> "$guest/launcher.log"
python3 packaging/vm_lab/verify_console.py --country-check --nonce "$(cat "$guest/nonce")" "$guest/serial"
```

| Request | Required result |
| --- | --- |
| `child.before.dns.pwb.invalid` | Fresh default rejection with no response bytes. Both one-shot responders must still be available. |
| `before.dns.pwb.invalid` | The DE responder verifies the authentication frame and exact domain CONNECT, sends the first seven bytes of a 14-byte body and holds the response open. |
| `down.dns.pwb.invalid` | The FR responder checks its own credentials and destination, delivers its distinct 14-byte body and closes. |
| New request for `down.dns.pwb.invalid` | A fresh connection-refused error must name the FR exit. There must be no payload, successful route or attempt to substitute DE. |
| Continuation of the original DE response | After a three-second pause, the established server socket must retain its inode and the client must still have only the first chunk. Only then may the responder send the final seven bytes. |

Require normal shutdown and `country_check_verified: true`. The two
successful bodies total 28 bytes, split equally by design. The guest TUN
counters include headers, acknowledgments, synthetic DNS and rejected
requests from overlapping flows. They are aggregate measurements and
cannot establish equal network usage, load balancing or billing.
The verifier requires a stable sampled PID and interface index, zero
direct deliveries and upstream DNS queries, and clean teardown with guest
routes and DNS restored. The test covers a short held-open stream and one
failed reconnect. It makes no claim about external providers or endurance.

## Guest pool update after a live TCP refusal

Use the diskless ARM64 launcher, pinned Alpine boot files and local core
archive. This separate mode uses the project's Python environment,
`/usr/bin/clang` and `/opt/homebrew/bin/ld.lld`. It cross-builds
`pool-probe.c` for the guest only. Never run or source guest files on the
host. Keep the image private because it holds synthetic credentials.

```sh
set -eu
umask 077
guest=$(PYTHONPATH="$PWD" python3 packaging/vm_lab/prepare.py --boot "$lab/boot" \
    --archive "$archive" --parent "$lab" --pool-loss)
"$lab/IsolatedLinux" --kernel "$guest/Image" --initramfs "$guest/tests.cpio.gz" \
    --timeout 180 > "$guest/serial" 2> "$guest/launcher.log"
python3 packaging/vm_lab/verify_console.py --pool-loss --nonce "$(cat "$guest/nonce")" "$guest/serial"
```

Preparation uses the temporary personal desk, synthetic check records and
explicit selection from the [pool expiry experiment](#separate-guest-tun-pool-expiry-experiment).
It stages the two approved loopback exits, their exact serialized records
and integrity digests. The guest receives no future composition, expiry
decision or switch time.

1. An independent observer starts before the first request. The selected
   exit A delivers a marker through TUN. A simulated HTTP 403 inside the
   authenticated CONNECT tunnel must leave both the selected exit and the
   two-member provider unchanged. A new success on A confirms the control.
2. The harness leaves A's TCP port closed and stages a single-use responder
   on B. The next request through TUN must receive zero application bytes.
   The observer requires a fresh core log entry identifying a connection
   refusal on an approved loopback port and independently requires Linux
   `connect(2)` to return `ECONNREFUSED` on that port. Timeouts fail the test.
3. The observer authenticates to the other responder with a distinct health
   request. Replaying the failed user request there would consume the
   listener and fail this check. The observer verifies hashes, controller
   ownership, current membership and selected exit. It retains only the
   surviving original record, updates the file atomically, reloads it via
   the authenticated provider API and checks the result.
4. Only a **new user request** may receive marker B through the narrowed
   provider. The guest rechecks membership, controller identity, PID and
   interface index, then stops the core and verifies cleanup.

Require normal launcher exit and `pool_loss_verified: true`. The report
identifies `guest_observer` as the decision source. The direct health
exchange stays on guest loopback and is separate from application traffic
through TUN. This experiment exercises one controlled refusal with fixed
synthetic endpoints inside Linux. It does not enable automatic switching
in the desktop application or test an external provider.

## Linux process name rules on a single TUN destination

The `--process-check` experiment uses two persistent Linux clients and the
pinned Mihomo core inside the NIC-less ARM64 guest. It uses the project
Python environment, the local Swift launcher, the verified Alpine boot
artifacts and core archive, `/usr/bin/clang` and `/opt/homebrew/bin/ld.lld`.
Run only the launcher and Python preparation and verification tools on the
host. Keep the private ramdisk local.

```sh
set -eu
umask 077
guest=$(PYTHONPATH="$PWD" python3 packaging/vm_lab/prepare.py --boot "$lab/boot" \
    --archive "$archive" --parent "$lab" --process-check)
"$lab/IsolatedLinux" --kernel "$guest/Image" --initramfs "$guest/tests.cpio.gz" \
    --timeout 180 > "$guest/serial" 2> "$guest/launcher.log"
python3 packaging/vm_lab/verify_console.py --process-check --nonce "$(cat "$guest/nonce")" "$guest/serial"
```

Preparation renders and verifies two `vpn_app_routes` profiles for the same
approved synthetic exit. Each contains one exact `PROCESS-NAME` permission,
UDP rejection and a final rejection. The guest adds TUN and controller
settings while retaining all profile fields. It loads the kernel's socket
diagnostic modules from the pinned guest image if needed.

The two executable files contain identical ARM64 code. They run under
different filenames, `pwb-alpha` and `pwb-beta`. Each receives only a request
or shutdown command and reports the observed response and local socket
port. Both make the same HTTP request for `192.0.2.1:80`. Neither client
receives a policy decision. The guest checks the live executable paths and
process names in `/proc` and correlates each source port with a fresh
decision in the core's private log.

| Active allowlist | First request | Second request |
| --- | --- | --- |
| `pwb-alpha` | Beta receives no response bytes and matches the final reject rule. | Alpha matches the exact process rule and receives marker P. |
| `pwb-beta` after authenticated reload | Alpha receives no response bytes and matches the final reject rule. | Beta matches the exact process rule and receives marker P. |

For each pair the same single-use authenticated CONNECT responder must
remain available after the denied request and serve the permitted one.
No direct target listener is allowed. Each attempt must move both TUN
counters. A missing process match, timeout or unrelated connection failure
cannot demonstrate enforcement. Cleanup stops both clients and the core,
removes TUN and checks processes, sockets, guest routes and DNS files.

Require normal launcher exit and `process_check_verified: true`. Exit 1
signals a sampled PID or interface change and exit 2 rejects incomplete or
inconsistent evidence. The test verifies Linux filename matching for new
TCP connections while both clients stay alive. An executable name is not
proof of application identity or code signing. Do not rely on this rule
to filter existing connections, traffic on other operating systems or
traffic on the host.

## Separate guest helper and unprivileged client

This opt-in experiment exercises a complete command cycle on the diskless
Linux ARM64 guest. It uses a **guest-only C admission helper**, a fixed
privileged worker and a client running as guest UID/GID 1200. The guest has
no NIC, external command listener, host socket, disk or shared directory.
The host performs only preparation, isolated launch and receipt verification.

Use the same pinned inputs and launcher as the basic TUN experiment, with
`/usr/bin/clang` and `/opt/homebrew/bin/ld.lld` for the static ARM64 helper.
Keep the ramdisk private. Never run or source guest programs on the host.

```sh
set -eu
umask 077
guest=$(python3 packaging/vm_lab/prepare.py --boot "$lab/boot" --archive "$archive" \
    --parent "$lab" --service-check)
"$lab/IsolatedLinux" --kernel "$guest/Image" --initramfs "$guest/tests.cpio.gz" \
    --timeout 180 > "$guest/serial" 2> "$guest/launcher.log"
python3 packaging/vm_lab/verify_console.py --service-check --nonce "$(cat "$guest/nonce")" "$guest/serial"
```

Preparation creates two complete profiles for separate synthetic loopback
responders. SHA-256 revisions bind the exact profile bytes including the
fixture credentials. The worker checks both profiles with the pinned core's
`-t` mode and verifies the hashes before start and apply. The client cannot
supply a path, arbitrary configuration, executable, URL or API request.

### Command admission in this experiment

- The client closes unrelated descriptors, clears supplementary groups,
  drops real, effective and saved IDs and enables `no_new_privs`. It checks
  that it cannot read the private configuration.
- The client inherits one unnamed Unix `SOCK_SEQPACKET` endpoint. The helper
  checks Linux `SCM_CREDENTIALS` for the sender's PID, UID and GID on every
  message. The socket pair predates the UID drop, so its original creator
  identity alone cannot authenticate the sender.
- The helper fixes the operation sequence in advance and uses the
  [109-byte command fields](vpn-helper.md#wire-format), a fresh random
  32-byte challenge, a monotonically increasing operation ID and a five-second
  receive deadline. Only a matching reply can forward a fixed operation
  number to the worker through private guest pipes. Each attempt consumes
  its challenge. The worker enforces its own command order.
- A different UID, unknown operation, mismatched start and apply revisions
  and replayed status response must all be denied. The guest reports these
  controls only after both clients and the helper exit successfully.

### Lifecycle evidence

The admitted sequence is **start → status → apply → status → stop → status**.
At each active status the harness checks the selected exit and sends a fresh
request through guest TUN to the same test address. The authenticated local
responders must deliver different markers A and B. The worker applies the
second profile through the verified core's configuration API. The sampled
core PID, TUN index and controller listener must remain stable through apply.
After stop, the guest requires a stopped status, removal of TUN, no remaining
listeners or client processes, restoration of routes and DNS files, unchanged
descriptor count and renewed direct unreachability.

Require normal launcher exit and `service_check_verified: true`. Exit 1
signals a sampled PID or interface change and exit 2 rejects incomplete or
inconsistent evidence. The test uses a scripted approval sequence and its
own Linux packet transport. It does not execute the Rust stream library,
install a service or demonstrate host-wide VPN operation.

## Control client death and a fresh guest session

The `--service-disconnect` experiment uses the [guest admission helper and
worker](#separate-guest-helper-and-unprivileged-client) and the same pinned
local inputs. Use only the isolated launcher. Never run or source guest
programs on the host.

```sh
set -eu
umask 077
guest=$(python3 packaging/vm_lab/prepare.py --boot "$lab/boot" --archive "$archive" \
    --parent "$lab" --service-disconnect)
"$lab/IsolatedLinux" --kernel "$guest/Image" --initramfs "$guest/tests.cpio.gz" \
    --timeout 180 > "$guest/serial" 2> "$guest/launcher.log"
python3 packaging/vm_lab/verify_console.py --service-disconnect --nonce "$(cat "$guest/nonce")" "$guest/serial"
```

1. The guest client drops privileges to UID/GID 1200, confirms start and
   requests status. The controller must report the selected exit. Marker L
   must arrive over TUN before the interruption.
2. On receipt of the next challenge the client sends itself SIGKILL before
   replying. The gate requires a kernel socket hangup and a zero-length
   receive. It immediately closes the worker's command pipe and checks the
   child's signal termination with `wait4`. No stop command is submitted.
   The worker reacts to EOF while active, verifies the executable of its
   own child, sends SIGTERM and requires a clean core exit.
3. Before any new admission, PID 1 checks that TUN, listeners and child
   processes are gone. It compares guest routes, DNS files and descriptor
   count with the pre-start baseline and checks direct unreachability.
4. Only after these checks does the harness revalidate the pinned inputs
   and explicitly start a fresh admission cycle. A new client and a new
   core must have distinct PIDs and TUN must have a new interface index.
   The replacement must complete the original service check, including
   markers A and B across hot apply, normal stop and a second cleanup
   against the original baseline.

Require normal launcher exit and `service_disconnect_verified: true`.
The verifier rejects an ordinary client exit, timeout, missing signal or
hangup evidence, absent delivery, incomplete cleanup or reused identities.
Counters for the interrupted session and replacement are separate.
**Shutdown is automatic on command-channel EOF. The harness explicitly
requests the restart.** This test covers client death between commands
inside one guest. It does not cover a hung client with an open socket,
a crash during apply, the Rust stream library or host service behavior.

## Control client death during apply and a refused profile

The `--service-apply` mode runs three sessions in one diskless ARM64 guest
using the [fixed guest helper and worker](#separate-guest-helper-and-unprivileged-client).
Use the same pinned inputs and cross-build tools. Keep the ramdisk private.
Never run or source guest programs on the host.

```sh
set -eu
umask 077
guest=$(python3 packaging/vm_lab/prepare.py --boot "$lab/boot" --archive "$archive" \
    --parent "$lab" --service-apply)
"$lab/IsolatedLinux" --kernel "$guest/Image" --initramfs "$guest/tests.cpio.gz" \
    --timeout 180 > "$guest/serial" 2> "$guest/launcher.log"
python3 packaging/vm_lab/verify_console.py --service-apply --nonce "$(cat "$guest/nonce")" "$guest/serial"
```

**Pending request.** After a successful marker on profile A, the UID 1200
client confirms apply. The test pauses the guest core after it accepts the
verified controller connection. It submits the complete authenticated
`PUT /configs` for profile B. Before signalling progress, the worker requires
the exact request length in the receive queue of that core-owned socket and
an empty response. The client then sends itself SIGKILL. The gate requires
socket hangup and signal termination. On command EOF, the worker rechecks
the queue, discards the connection and resumes the core only for shutdown.
The result is `revision: unconfirmed` and `ack: absent`. This establishes
loss with a submitted request pending. The experiment cannot determine
whether B was ever committed while the core was shutting down.

**Explicit refusal.** A new client and core start from A. After the worker
verifies the approved files, the harness temporarily withdraws B. The same
authenticated request to the fixed path must return an explicit error
(HTTP 400 in the observed run). The worker reads back A, stops the core and
returns an error to the waiting client. A timeout, a success response or
an unknown selection cannot satisfy this check.

**Recovery.** Before each new session the harness checks for no remaining
core, TUN, child processes or listeners. It compares DNS, routes and the
descriptor count against the original baseline and checks direct
unreachability. It restores the withheld file and verifies the hashes.
The third session must deliver marker A, apply B over the same TUN and
deliver marker B, then stop normally. All three client and core PIDs must
be distinct and each session must have a new TUN index.

Require normal launcher exit and `service_apply_verified: true`. The top-level
result covers the experiment. Inspect `pending`, `refused` and `restart`
separately. Only the last session confirms the new revision. Restarts are
explicit requests by the harness. This is a guest test of the C gate and
fixed worker.

## Interactive guest service

Prepare a fresh private image with the same pinned local files and compiler
as the [guest service experiment](#separate-guest-helper-and-unprivileged-client).
Only the interactive launcher mode provides guest input. The Linux guest
still has no NIC, shared directories or host sockets. Keep the ramdisk and
serial capture private. Never execute the guest programs on the host.

```sh
set -eu
umask 077
guest=$(python3 packaging/vm_lab/prepare.py --boot "$lab/boot" --archive "$archive" \
    --parent "$lab" --service-interactive)
```

The manager starts `IsolatedLinux --kernel IMAGE --initramfs RAMDISK
--timeout 180 --interactive` with a pipe for standard input. Use the generated
`Image` and `tests.cpio.gz`. Capture stdout separately from launcher stderr.
The guest sends an initial `PWBCTRL/1 <nonce> READY` line after preflight
and admission. Match the 32 hexadecimal characters from the image's
`nonce` file. Wait for one reply per command. Ignore non-control lines for
display and retain them for verification.

| Exact ASCII command followed by LF | Allowed current state | Reply after checks |
| --- | --- | --- |
| `START` | `READY` | `ACTIVE_A` after TUN creation and marker A |
| `STATUS` | `READY`, `ACTIVE_A`, `ACTIVE_B` | Same state after a fresh check |
| `APPLY` | `ACTIVE_A` | `ACTIVE_B` after authenticated reload and marker B |
| `STOP` | Any of the three states | `STOPPED` after cleanup, then poweroff |

The gate opens guest `/dev/hvc0` without terminal echo and accepts only
those four commands. A complete line must arrive within 90 seconds of
the previous reply. Input never becomes a shell argument or a path.
The guest uses the same UID 1200 confirmer, one-time challenges and fixed
worker as the service check. A malformed command, invalid transition,
timeout or failed check causes `ERROR` and shutdown. Send an explicit
`STOP` even when skipping the profile change.

Require a normal launcher exit **and** successful verification of the full
stdout capture. With `verify_console(raw, nonce, service_interactive=True)`,
require `service_interactive_verified: true`, `final_status: STOPPED` and
the expected `commands` list. The equivalent CLI is
`python3 packaging/vm_lab/verify_console.py --service-interactive --nonce NONCE SERIAL`.
A stop before start has zero markers. A stop after start alone has one.
Require two for evidence of both profiles. Each active state must follow
the corresponding marker and controller checks. The host network is
outside this experiment.

## Separate guest client behind a TUN gateway

This experiment places a second client in a **separate Linux network
namespace** inside the diskless ARM64 guest. A veth pair connects it to
the guest's original namespace, which runs the core and TUN. There are no
virtual NICs to the outside, host shares, external servers or general proxy
listeners. The client has a connected link and one IPv4 host route, with no
default route. The sole test destination is `192.0.2.1:80` over TCP.

Use the same pinned local Alpine library directory and compiler tools as
the [guest firewall experiment](#separate-guest-firewall-crash-experiment).
The pinned Alpine modloop supplies `veth`, `tun` and `nf_tables`. Preparation
cross-builds the guest-only helper that creates the veth pair. Never run or
source guest programs on the host. A run can take over a minute while the
guest waits for the local control socket to leave TCP `TIME_WAIT`.

```sh
set -eu
umask 077
guest=$(python3 packaging/vm_lab/prepare.py --boot "$lab/boot" --archive "$archive" \
    --parent "$lab" --home-check "$alpine_root")
"$lab/IsolatedLinux" --kernel "$guest/Image" --initramfs "$guest/tests.cpio.gz" \
    --timeout 180 > "$guest/serial" 2> "$guest/launcher.log"
python3 packaging/vm_lab/verify_console.py --home-check --nonce "$(cat "$guest/nonce")" "$guest/serial"
```

1. **Forwarding.** The guest checks the namespace identities and installs
   a dedicated nftables table before bringing the veth ends up. It permits
   only the test flow from the specified client through TUN and its return
   direction. The client cannot connect to gateway-local services. An
   authenticated HTTP CONNECT responder on gateway loopback returns marker A
   without forwarding traffic. Both forwarding counters and TUN byte
   counters must increase.
2. **Loss.** The harness kills the core and verifies that TUN and the
   controller are gone. It temporarily binds a non-forwarding receiver to
   the same test address in the gateway namespace. Two new client requests
   must each increase the input drop counter, with no receipt at the
   receiver and no application reply. The gateway itself then sends a
   distinct local control marker to that same receiver. This proves it
   could receive data during the trial. A missing route alone cannot pass.
3. **Restart and cleanup.** The harness removes the fallback address,
   requires all listeners gone and waits only for closed, unowned sockets
   in `TIME_WAIT`. The original strict direct-target check must pass again.
   It explicitly restarts the core and checks for new process, controller
   socket and TUN identities. The same client namespace must receive marker
   R with fresh forwarding in both directions. The guest disables forwarding
   on the test interfaces, terminates the client namespace, verifies removal
   of the veth pair, removes its nftables table and stops the core. It checks
   for remaining processes, sockets and interfaces and compares routes,
   DNS files and descriptor count against the baseline.

Require a normal launcher exit and `home_check_verified: true`. The
`client_direct_deliveries` count excludes the gateway's local control.
Packet counts may exceed the number of requests because TCP carries
handshakes, acknowledgements and retransmissions. The guest gateway
filters one client's IPv4 TCP traffic to a single destination. Do not
rely on it for LAN or Wi-Fi protection, external DNS, UDP or IPv6
forwarding, other devices, automatic restart or host gateway protection.
