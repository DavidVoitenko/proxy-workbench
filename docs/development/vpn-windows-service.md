# Run an administrator-approved personal tunnel on Windows

**Experimental source checkout.** This service changes routing for every
user. Test it first on a disposable Windows machine with a local console.
**The computer may stay offline after a crash or restart.** Have a
local administrator and the [recovery procedure](#local-recovery) ready
offline. Do not rely on remote administration. Driver operation and
firewall enforcement have not been verified on Windows. Do not rely on
this build to prevent leaks. Close sensitive applications and stop other
tunnels first.

The [standalone service](../../native/windows-tun) is separate from the
Desktop package. Desktop never installs a service or driver, requests
elevation, accepts an executable or profile path from the page, or changes
service permissions. The administrator chooses and installs one profile.
Use the external client workflow for [split routes](vpn-windows-status.md#export-a-personal-profile).

## Prepare the profile and digest

Export the Windows default route using [VPN setup](vpn-windows-status.md#export-a-personal-profile).
Keep the original file private. The credential is readable in this file.
The following steps use a source checkout, Python 3.13 or later and
PowerShell. Specify absolute local paths on Windows.

### Choose the Windows core

Choose one value for `--arch` during approval and both private kit commands.
Use that same value for `-Arch` during offline preflight.

| Target Windows machine | Choice | Mihomo build |
| --- | --- | --- |
| x64 with x86-64-v3 support | `amd64` | Standard x64 |
| x64 needing the baseline instruction set | `amd64-compatible` | x86-64-v1 |
| ARM64, including a Desktop app running under x64 emulation | `arm64` | ARM64 |

For baseline x64, change `'amd64'` to `'amd64-compatible'` in the
examples below and set `$arch = 'amd64-compatible'` in the
[private kit procedure](../vpn/windows-tunnel-kit.md). Use
`mihomo-windows-amd64-compatible-v1.19.35.zip` unchanged. The service and
embedded Wintun DLL are still x64. Set `$env:GOAMD64 = 'v1'` before
building the x64 service with the Go commands below. The service has
no automatic CPU fallback. The per-user core selection cannot change
the system service.

### Review the profile

For the profile that rejects IPv6, set the architecture as above. For
the optional IPv6 TCP export, also add `$options += '--confirm-ipv6'` **before**
the first invocation. Keep that option for the write. Review
`ipv6_tcp=via_approved_https` and `direct_ipv6=false` in the preview.
These describe the rules in the file. The digest check cannot repeat the
proxy measurement or verify live traffic.

```powershell
$profilePath = Join-Path $PWD 'windows-personal-default-tun.yaml'
$approval = Join-Path $PWD 'approval'
$options = @('vpn-policy', 'windows-service', '--profile', $profilePath,
    '--output', $approval, '--arch', 'amd64', '--confirm-owner')
python -m proxy_workbench @options
```

Check the service name, architecture, expected core version, size and
SHA-256, and the profile SHA-256. Compare the core with the exact
[project pin](../../proxy_workbench/vpn-cores.json). The preview never runs
the core. After review, use its `confirmation` for the write.

```powershell
python -m proxy_workbench @options --confirm $confirmation
```

The new private directory contains only `profile.sha256`. Its first line
is the lowercase profile digest. For `amd64-compatible` it also contains
a required second line with `pwb-core-v1 windows-amd64-compatible`, the
core byte count and its SHA-256, separated by spaces. Preserve every
line including its final LF. Transfer the reviewed profile and approval
securely. Compare the entire approval through an independent channel.
It detects mismatches and cannot establish publisher identity.

Switching between the x64 builds requires a new approval, a new kit
and a new guard approval even if the personal profile is unchanged.
Check `core_bytes` and `core_sha256` against the preview when preparing
and verifying the kit. For an existing installation, follow the
[replacement procedure](#troubleshooting-and-removal) first. Never
swap the executable in place.

For the IPv6 TCP export, also pass `--confirm-ipv6` to **both** `prepare`
and `verify` in the [private kit procedure](../vpn/windows-tunnel-kit.md).
The service accepts only a byte-for-byte match to one of the two exports.
Switching modes requires a new profile approval, a new kit and its matching
guard approval. Desktop cannot change the approved mode at startup.

## Build and verify the service

Build from a trusted checkout on a clean build machine. The local
verification used [Go 1.27.5](https://go.dev/dl/) and the versions in
[go.mod](../../native/windows-tun/go.mod) and [go.sum](../../native/windows-tun/go.sum).
The first module download may contact the configured Go module proxy.
A prepared build cache allows the same build with `GOPROXY=off`.

The JSON fixtures in `native/windows-tun/testdata` must match the Python
export byte for byte, including its final LF. If `TestWindowsExport` and
`TestConsentBindsToOneWindowsExport` both fail on `login` in an older
Windows checkout, check for CRLF conversion with
`git ls-files --eol native/windows-tun/testdata/*.json` from the repository
root. A fresh checkout should show `w/lf` for all four files. Never edit
an approved profile to change its line endings.

```powershell
Set-Location native/windows-tun
go mod verify
go test -mod=readonly ./...
go vet -mod=readonly ./...
go build -trimpath -buildvcs=false -mod=readonly -o service.exe .
```

Check each exit code. Use a matching 64-bit build for the target system.
Keep the [x/sys](../../native/windows-tun/LICENSE-x-sys),
[wf](../../native/windows-tun/LICENSE-wf) and [netipx](../../native/windows-tun/LICENSE-netipx)
licenses with any redistributed service. Verify the origin and digest of the resulting binary
independently. The development build is unsigned. Use the organization's
code-signing process before distribution. Never bypass Windows warnings.

| Build dependency | Evidence | Review |
| --- | --- | --- |
| Direct `golang.org/x/sys` v0.50.0 | Locked module and go.mod hashes verified. Uses the [Windows service package](https://pkg.go.dev/golang.org/x/sys/windows/svc) and Win32 bindings. | No advisory report was supplied. Vulnerability applicability remains unassessed. Rebuild and repeat native checks after any change. |
| Direct `github.com/tailscale/wf` `v0.0.0-20261217075928-a7e78b7e3968` | Pinned [WFP bindings](https://pkg.go.dev/github.com/tailscale/wf), verified module and go.mod hashes. Used for transactions, filters and app IDs. | Native enforcement and advisory applicability remain unverified. |
| Indirect `go4.org/netipx` `v0.0.0-20260823151212-3075585bcbeb` | Pinned address conversion dependency of wf. Both hashes verified. | No separate advisory assessment. |

## Offline preflight

Before creating the service directory, run
[Test-WindowsTunnel.ps1](../../native/windows-tun/Test-WindowsTunnel.ps1)
on the **target** Windows 10 or later machine. Use an ordinary, non-elevated
64-bit PowerShell session in the root of a trusted local checkout. Use the
same local 64-bit Python 3.13+ environment and installed project dependencies
as for the [private kit](../vpn/windows-tunnel-kit.md). Check that `python.exe` on
PATH belongs to this environment. The script calls the local verifier with
isolated imports and bytecode writes disabled. No download or network probe
is needed. Keep execution policy and Windows security checks in force.

Set `$serviceHash` from the approved build record and `$checksumsHash` from
the independently retained `checksums_sha256` printed at preparation. Bring
the separate profile approval. Never take these values from the received
kit. Choose `arm64` for Windows on ARM, even when a desktop app runs under x64
emulation. Use absolute paths on private fixed storage.

For the IPv6 TCP export, append `-ConfirmIPv6` to the script arguments
after `$checksumsHash`. Omit this switch for the default profile that
rejects IPv6. A mismatch in either direction blocks preflight.

```powershell
$work = Join-Path $HOME 'TunnelReview'
$arch = 'amd64'
$kit = Join-Path $work 'kit'
$approvalFile = Join-Path $work 'approval/profile.sha256'
& .\native\windows-tun\Test-WindowsTunnel.ps1 -Arch $arch -Kit $kit `
    -Approval $approvalFile -ServiceSha256 $serviceHash -ChecksumsSha256 $checksumsHash
if ($LASTEXITCODE -ne 0) { throw 'Stop before installation' }
```

Require exit code 0 and `preflight=ok` with the expected architecture for
Windows, the service, Mihomo and embedded Wintun. A baseline kit reports
`mihomo=amd64-compatible` and `amd64` for the other three. The verifier obtains
the native OS architecture with `IsWow64Process2`, checks the complete kit
and canonical profile, and compares the regenerated listing to the trusted
hash. It checks the embedded Wintun DLL's PE32+ header and exact SHA-256
inside the pinned Mihomo executable. Do not add a separate DLL. Repeat
the review of each embedded image whenever the core pins change,
including the separate offset in the baseline build.

On `preflight=blocked` (exit 2), stop at the first reported problem. Treat
any other output or inability to run the script as an incomplete check.

| Reason | Next check |
| --- | --- |
| `windows_64bit_required`, `windows_python_required`, `ordinary_user_required`, `verifier_unavailable` | Check the Windows version, non-elevated session, Python environment and trusted source tree. |
| `unsupported_windows_arch`, `windows_arch_mismatch`, `invalid_windows_executable` | Confirm native x64 or ARM64, target choice and both console PE images. |
| `service_mismatch`, `binary_mismatch`, `wintun_mismatch`, `invalid_wintun_image` | Review the service build record and exact release ZIP for that architecture. |
| `profile_mismatch`, `invalid_default_tun`, `external_approval_required` | Recheck the original Windows default-route export, IPv6 choice and separate approval file. |
| `checksums_mismatch`, `kit_mismatch`, `invalid_kit_file_size`, `missing_file`, `unexpected_file` | Recheck the independent listing hash and entire private transfer, including the target architecture and guard approval. |
| `service_exists`, `installation_path_exists`, `adapter_exists`, `mihomo_running` | Review the previous installation, existing `pwbtun0` or running core locally. Follow recovery guidance before replacement. |
| `base_filtering_engine_stopped`, `base_filtering_engine_unknown` | Ask the Windows administrator to check the Base Filtering Engine required by WFP. |
| `network_changed`, `missing_ipv4_route`, `conflicting_ipv4_routes` | Check the local IPv4 routes and other tunnels. Retry on a stable network. |
| Query or path failures | Verify local access and fixed storage. Do not assume an unreadable service, directory or adapter is absent. |

This is a read-only snapshot. It never runs the kit, loads Wintun, installs
a service, enables filters or changes routes. The IP Helper samples require
a stable route to the approved proxy and the same interface for the IPv4
sample `192.0.2.1`. A special route to this sample can cause a refusal.
The service still checks actual default-route metrics and ties at start.
Signatures, final ACLs, driver loading, existing WFP registrations, DNS,
connectivity and recovery still need separate checks.

## Administrator installation

Complete the [offline preflight](#offline-preflight) first.
A local administrator must approve the **complete** profile and the exact
executable bytes. The service runs as LocalSystem to manage the adapter.
Review [service accounts](https://learn.microsoft.com/en-us/windows/win32/services/service-user-accounts)
and [service permissions](https://learn.microsoft.com/en-us/windows/win32/services/service-security-and-access-rights)
before delegating any access.

1. In native Windows **Program Files**, create a new local directory named
   `ProxyWorkbenchTunnel`. Use a fixed disk. Do not use an existing directory,
   a junction, a mapped drive or symbolic links. Before copying any files,
   use Advanced Security Settings to restrict the owner and access rules to
   **SYSTEM** and **Administrators**. Only allow entries for those two
   identities are accepted. Grant them full control on the directory, all
   child folders and files. Remove unrelated inherited permissions from
   this new directory only. Verify these permissions on every installed file.
2. [Prepare and verify the private kit](../vpn/windows-tunnel-kit.md) with
   explicit approval of possible network loss. Copy only its five runtime
   files, `service.exe`, `mihomo.exe`, `profile.json`, `profile.sha256`
   and `guard.approval`, as ordinary files without additional hard links.
   Check the resulting ownership and ACLs. The separate approval contains
   `pwb-wfp-v1`, one space and all bytes of `profile.sha256`, including
   the second line for baseline x64.
   An older four-file installation cannot activate this service. Do not
   copy any DLL, writable working directory or previous approval.
3. Independently compare both executable hashes and the exact profile
   hash in the final directory. Stop on any mismatch. The administrator
   should keep the intended hashes outside this directory as well.
4. In an elevated **64-bit administrator PowerShell** on the test host,
   register a demand-start service only after the directory, files,
   certificates and local network recovery plan are reviewed. The
   ordinary Desktop user does not perform this step.

```powershell
$folder = Join-Path ([Environment]::GetFolderPath('ProgramFiles')) 'ProxyWorkbenchTunnel'
$exe = Join-Path $folder 'service.exe'
New-Service -Name ProxyWorkbenchTunnel -BinaryPathName ('"' + $exe + '"') -StartupType Manual
```

5. Do not configure failure restarts, trigger starts or a custom binary
   command. Grant a specific trusted operator only query configuration,
   query status, start and stop permissions on this service through the
   organization's service policy. Leave installation files inaccessible
   to this account. Never grant change configuration, write permissions
   or ownership. Without authorization, Desktop operations fail.

## Start and stop from Desktop

As the authorized ordinary user, run Desktop. Enable VPN setup for this
session in **Sources** if needed. [Show the installed tunnel panel](vpn-linux-tun.md#show-the-installed-tunnel-panel),
then open **VPN setup → Installed Windows tunnel**. If you already set
`PROXY_WORKBENCH_HOST_VPN=1` at launch, the panel is available immediately.
Choose **Check installed service**, review the network warning and choose
**Start installed Windows tunnel**. Each confirmation applies to the
observed service and Desktop network state for at most 60 seconds. If the
state changes, refresh the panel. Selecting another account in the export
form does not change the installed profile.

The service verifies the native Windows architecture, protected files,
approved core size and digest, exact default-route structure and
configuration syntax. It refuses to start over an existing
`pwbtun0`. It waits for the adapter and two route samples before reporting
a running service. The core starts in a private [Windows job](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects)
with a single-process limit and termination on last handle close.
[Assignment at creation](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-updateprocthreadattribute)
avoids a gap between launch and supervision.

### Follow a confirmed service command

Keep **Installed Windows tunnel** open. After Windows accepts a start,
recovery or stop, Desktop checks the service and the local adapter, DNS
listing and IPv4 and IPv6 routes for up to 30 seconds. The confirmation
covers these reads. They send no probes. Desktop sends the command once.

- **Start or recovery.** A running service may still be reconnecting.
  Wait for two consecutive checks with the same service process and
  Desktop network state, an active `pwbtun0` and both sample routes via
  that adapter. The panel shows each family separately. If a route is
  missing or unknown, keep sensitive applications closed.
- **Stop.** Choose **Stop installed Windows tunnel** and confirm. The panel
  waits for two matching checks with the service stopped and the adapter
  absent or inactive, with neither sample still selecting it. Missing routes
  can mean the computer is still offline. Verify normal routing and DNS
  independently. Closing Desktop alone leaves the system service running.
- **Failure or timeout.** Check any [service code](#troubleshooting-and-removal).
  A timeout ends observation only. The command can still finish. If the
  outcome is unknown, choose **Check installed service** and use the separate
  [route check](vpn-windows-status.md) before considering another command.

Closing the panel ends the watch. **Check installed service** replaces it
with a single service read and a fresh review. Opening the panel or checking
the service alone does not read routes. Each new command requires a new
confirmation. A change to the reviewed service or connectivity invalidates
the previous decision. No failure automatically releases the guard.

A match describes sampled local routes only. Check
[both route families and DNS](vpn-windows-status.md) and verify your own
endpoint and resolver independently before relying on the connection.
These checks cannot establish adapter ownership, exit identity, DNS
behavior or leak protection.

## Restart after an unexpected service exit

If the service crashes or exhausts its retries, Windows may report limited
or offline connectivity while the persistent blocks remain. Keep sensitive
applications closed. Do not release the guard to retry.

1. At the local console, check the physical link and the approved network.
   Open **Installed Windows tunnel** and choose **Check installed service**.
2. Check any [service code](#troubleshooting-and-removal) and correct the
   cause first. For example, after code 10 check the IPv4 gateway and
   competing routes to the proxy.
3. If offered, confirm **Start installed Windows tunnel** once. The request
   needs no direct Internet access. A change to the observed service or
   connectivity invalidates the confirmation.
4. Watch the two [route results](#follow-a-confirmed-service-command).
   If either route is missing, keep sensitive applications closed. In
   **VPN setup**, choose **Check Windows routes for IPv4 and IPv6** to
   check again after recovery. [Compare the routes with the approved profile](vpn-windows-status.md#compare-your-windows-export)
   and check DNS and your exit again. If startup fails again or the option
   is missing, see [local recovery](#local-recovery).

Under limited or offline connectivity Desktop offers this manual attempt
only for a **stopped** service with one of these [Windows errors](https://learn.microsoft.com/en-us/windows/win32/debug/system-error-codes--1000-1299-).

| Windows error | Service code | Reason |
| --- | --- | --- |
| 1067 | None | The service process exited unexpectedly. |
| 1066 | 5, 6 or 10 | The service exhausted its retries starting the core or confirming routes. |

A captive portal or unsettled network still prevents startup. Desktop
never retries automatically after the service has stopped.
Desktop passes only the fixed `--resume-guard` argument through
[StartServiceW](https://learn.microsoft.com/en-us/windows/win32/api/winsvc/nf-winsvc-startservicew).
This is a service start argument, not a command to run from PowerShell.
This request cannot install a missing guard or switch to an ordinary start.

On first activation the service records a protected digest of the service
name and exact service, core and approved personal profile bytes in the
same transaction as the persistent blocks. It uses [Windows DPAPI](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata)
under the service account. Desktop receives no profile, digest or key.
On every subsequent start with an existing registration the service checks
that digest before the core's syntax check. It checks the registration
again inside the replacement transaction. Missing recovery data, changed
files or failure to decrypt the digest stop startup. The service makes
no separate request to lift the blocks.

**Before upgrading**, use the original service to stop normally and verify
that the old guard is absent. A registration from the earlier version
lacks the digest. This build can inspect and explicitly release that
registration at the local console, but cannot restart over it. Keep a
trusted recovery copy of the matching executable. Older binaries cannot
recognize the new registration.

## Persistent network guard

After the pinned core passes offline configuration review, the service
installs its own persistent Windows Filtering Platform (WFP) provider,
sublayer and two outbound transport blocks in one transaction. Other than
loopback, the blocks cover both IP families. They can interrupt access to
the LAN, DNS, DHCP and remote administration. There is no LAN exception.
The provider has no dependency on a running service. See Microsoft's
[lifetime rules](https://learn.microsoft.com/en-us/windows/win32/fwp/object-management).

The service then starts the core. Only after the adapter and both routes
are ready does it create temporary exceptions in a dynamic session.
Traffic may use the tunnel interface identified by its local identifier
(LUID). The only external endpoint exception is the exact TCP port and
IPv4 address of the personal HTTPS proxy on the selected external
interface. This stays the same when the proxy carries IPv6 TCP.
The guard grants no direct IPv6 uplink exception. Separate ALE connect rules
restrict new connections to that endpoint to the installed core image.
These are [soft permits](https://learn.microsoft.com/en-us/windows/win32/fwp/filter-arbitration).
Other firewall policies may still reject them. The program does not
inspect the content of existing connections or bind them to a process.
The [conditions differ by layer](https://learn.microsoft.com/en-us/windows/win32/fwp/filtering-conditions-available-at-each-filtering-layer).

## Sleep, wake and network changes

Leave the installed service running when switching between Ethernet and
Wi-Fi. On a suspend notification it closes the temporary exceptions and
pauses recovery. On wake it repeats the route checks, even if Windows
skipped the suspend notification. A healthy core can continue after two
matching samples. There is no need to reopen Desktop.

The service checks the local route table about once a second while
connected. Both IPv4 and IPv6 samples must select `pwbtun0`. For the
approved proxy IP it examines routes outside that tunnel because the
core selects its outbound interface separately. The most specific route
to the proxy and the IPv4 default route must select the same connected
interface. The service uses the combined route and interface metrics
and refuses ambiguous results. It checks again on both sides of creating
the temporary exceptions. This local check sends no requests to the proxy
and cannot detect a failed login or an unreachable upstream server.

The service checks the adapter name, index and LUID on both sides of each
route check. The first missing or inconsistent sample closes the temporary
exceptions. Two matching samples are required to reopen them. A previously
connected core restarts after four consecutive missing samples, even if it
is still running and the physical network has stayed the same. One good
sample resets the missing count. It cannot restore traffic on its own.

Initial startup and recovery each allow up to 60 checks, about 15 seconds,
for two matches. Suspend pauses these checks. Wake discards any earlier
positive sample and preserves the remaining checks and retry budget.
A changed interface or gateway, a core exit or a route timeout triggers
a restart under the persistent blocks. All retries share the same delays
of 1, 2, 4 and 8 seconds. Five failures within 120 seconds stop the service
with an error. Refresh Desktop and check the service code below. A Wi-Fi
login page or DHCP renewal may be blocked. There is no automatic portal
exception. Use a network that is ready to connect, or follow
[local recovery](#local-recovery) if ordinary routing is acceptable.

On a normal **Stop**, the service removes the blocks only after closing
the temporary exceptions and confirming the core has stopped.
Shutdown, a lost control channel or an unexpected exit leaves the blocks
in place. There is no automatic start at login. These are persistent
filters, without early boot coverage. The service does not guarantee
protection before activation, across engine restarts, for forwarded
packets, or against changes by an administrator.

## Local recovery

Save these steps offline. Keep sensitive applications closed. Use an
elevated PowerShell session at the physical Windows console. Verify the
service executable against the administrator's trusted hash first.

```powershell
$folder = Join-Path ([Environment]::GetFolderPath('ProgramFiles')) 'ProxyWorkbenchTunnel'
$exe = Join-Path $folder 'service.exe'
Get-Service ProxyWorkbenchTunnel
& $exe --guard-status
```

`guard_registration=present` means the provider and sublayer match the
service's registration. It does not prove which packets are being blocked or that the protected digest can be read.
On any nonzero exit treat the state as unknown. If the service is running,
use the normal Stop action only when direct traffic can resume safely.
If the service has failed and you wish to keep the machine offline, do
not release the guard. Correct the cause and start the reviewed service
again locally.

To restore direct networking after a failure, first confirm the service
has stopped, the core has exited, and you accept direct traffic for every
user. If registration is still present, run

```powershell
& $exe --release-guard --allow-direct
if ($LASTEXITCODE -ne 0) { throw 'Guard release unconfirmed' }
& $exe --guard-status
```

Require `guard_registration=absent` and exit code 0. Check routes and DNS
independently. The recovery command can run from a trusted copy of the
same binary without a usable profile or a service registration. It
refuses concurrent startup, a running service or a non-console session.
Exit codes 2, 3 and 4 indicate invalid arguments or console rights, a
busy or unconfirmed service, and an unconfirmed WFP operation respectively.
If recovery fails, use the local administrator's recovery procedure.
Never clear the system firewall. Preserve the verified recovery executable
until cleanup is confirmed.

## Troubleshooting and removal

Read the Service Control Manager status at the local console.
The service-specific failure codes contain no credentials.

| Code | Check |
| --- | --- |
| 1 | Demand start, service name and LocalSystem account |
| 2 | Folder and file ownership, ACLs, profile bytes, approved hash, core pin and private runtime directory |
| 3 | Existing adapter or unreadable interface list |
| 4 | Pinned core configuration preflight |
| 5 | Child creation and job assignment |
| 6 | Early core exit, adapter creation or missing routes |
| 7 | Unconfirmed child termination or removal of temporary exceptions |
| 8 | WFP operation, interface lookup, core application identity or protected registration check failed. Check for a previous version or changed installation. |
| 9 | Concurrent operation or failure to acquire the guard lock |
| 10 | No stable external route to the approved proxy after retries. Check the IPv4 default interface, gateway and any conflicting or equally preferred routes. The persistent blocks remain installed. |

For removal or replacement, stop the service with the local administrator
console. Verify the guard is absent. Confirm the process and adapter have stopped and the original
routes and DNS have returned. If they have not, keep sensitive applications
offline and use the administrator's network recovery procedure. Remove
the service registration through normal Windows service administration
before retiring its files. Revoke compromised credentials at the provider.

## What was verified

On macOS ARM64 we cross-compiled x64 and ARM64 Windows service and test
executables. Both default and IPv6 TCP fixtures passed offline approval,
kit preparation, verification and the embedded DLL check with the three
pinned Windows ZIPs. Portable Go tests rejected mixed core sizes and
hashes, host architecture mismatches and swapped x64 approvals. They
verified exact agreement with four Python exports including IPv6 TCP,
rejected altered rules, DNS settings,
endpoints and receipts from the other mode, and exercised the
readiness state machine. [Portable guard tests](../../native/windows-tun/guard_test.go)
checked approval binding, the rolling retry limit and teardown ordering.
[Supervisor tests](../../native/windows-tun/supervisor_test.go) simulated
sleep and wake, conflicting routes, loss of a route, interface changes,
a route change during WFP activation and a manual stop during suspension.
[Reconnect tests](../../native/windows-tun/reconnect_test.go) simulated
loss of one or both routes with a live core, adapter index reuse, a core
exit during sampling, interrupted recovery and exhaustion of retries.
For both architectures the IPv6 TCP tests passed the reviewed profile
digest and cross-compiled service to the offline kit tool with a synthetic
core. The [preflight tests](../../tests/test_wintun220.py) used simulated
Windows APIs and synthetic inputs for both modes and architectures.
Earlier checks verified kits with pinned Mihomo ZIPs, inspected both pinned
embedded DLLs as data on macOS and exercised the PowerShell refusal on
a non-Windows host.
Python tests exercised [the CLI and Chrome
controls](../../tests/test_service203.py) with simulated service APIs.
[Desktop recovery tests](../../tests/test_windows246.py) exercised cancellation,
confirmation after error 1067, service identity and connectivity changes
with a simulated Service Control Manager. [Desktop retry tests](../../tests/test_windows_tun_reconnect.py)
covered the allowed codes after error 1066. Chrome exercised cancellation
and confirmation after code 6, a missing IPv6 route, recovery with two
matching checks, unknown routes, timeout and closing a pending watch using
simulated IP Helper results. [Portable restart tests](../../native/windows-tun/resume_test.go)
used a substitute for DPAPI to test changed files, missing or stale
registrations and recovery arguments. Both architectures were rebuilt
and passed Go vet. The Windows workflow includes DPAPI round-trip,
filter-plan, ACL and job-object tests without
installing a service or starting a real tunnel. Those Windows tests have
not run in this environment. Actual installation, LocalSystem DPAPI use, driver loading, routing,
actual filter enforcement, forced shutdown, power notification delivery,
live adapter changes, DNS behavior and recovery on Windows remain unverified.
