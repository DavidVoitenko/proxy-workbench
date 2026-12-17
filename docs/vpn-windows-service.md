# Run an administrator-approved personal tunnel on Windows

**Experimental source checkout.** This service changes routing for every
user. Test it first on a disposable Windows machine with a local console.
It has no independent Windows Filtering Platform traffic block. Traffic
can leave directly during startup, after stopping, or if the service or
driver fails. Do not use this option when direct connections must be
prevented. Keep other tunnels stopped and close applications that should
stay offline before starting a test.

The [standalone service](../native/windows-tun/) is separate from the
Desktop package. Desktop never installs a service or driver, requests
elevation, accepts an executable or profile path from the page, or changes
service permissions. The administrator chooses and installs one profile.
Use the external client workflow for [split routes](vpn-windows-status.md#export-a-personal-profile).

## Prepare the profile and digest

Export the Windows default route using [VPN setup](vpn-windows-status.md#export-a-personal-profile).
Keep the original file private. The credential is readable in this file.
The following steps use a source checkout, Python 3.13 or later and
PowerShell. Specify absolute local paths on Windows. Set the target
architecture to `amd64` or `arm64` according to the host running the service.

```powershell
$profilePath = Join-Path $PWD 'windows-personal-default-tun.yaml'
$approval = Join-Path $PWD 'approval'
$options = @('vpn-policy', 'windows-service', '--profile', $profilePath,
    '--output', $approval, '--arch', 'amd64', '--confirm-owner')
python -m proxy_workbench @options
```

Check the service name, architecture, expected core version, size and
SHA-256, and the profile SHA-256. Compare the core with the exact
[project pin](../proxy_workbench/vpn-cores.json). The preview never runs
the core. After review, use its `confirmation` for the write.

```powershell
python -m proxy_workbench @options --confirm $confirmation
```

The new private directory contains only `profile.sha256`. Keep its
lowercase hex digest and single LF intact. Transfer the reviewed profile
and its digest to the administrator securely. Compare the digest through
an independent channel. The file protects against mismatches, and is
not proof of the publisher's identity.

## Build and verify the service

Build from a trusted checkout on a clean build machine. The local
verification used [Go 1.27.5](https://go.dev/dl/) and the versions in
[go.mod](../native/windows-tun/go.mod) and [go.sum](../native/windows-tun/go.sum).
The first module download may contact the configured Go module proxy.
A prepared build cache allows the same build with `GOPROXY=off`.

```powershell
Set-Location native/windows-tun
go mod verify
go test -mod=readonly ./...
go vet -mod=readonly ./...
go build -trimpath -buildvcs=false -mod=readonly -o service.exe .
```

Check each exit code. Use a matching 64-bit build for the target system.
Preserve the [x/sys license](../native/windows-tun/LICENSE-x-sys) with
redistributed copies. Verify the origin and digest of the resulting binary
independently. The development build is unsigned. Use the organization's
code-signing process before distribution. Never bypass Windows warnings.

| Direct build dependency | Evidence | Review |
| --- | --- | --- |
| Go module `golang.org/x/sys` v0.32.0 | Locked module and go.mod hashes verified. Uses the [Windows service package](https://pkg.go.dev/golang.org/x/sys/windows/svc) and Win32 bindings. | No advisory report was supplied. Vulnerability applicability remains unassessed. Rebuild and repeat native checks after any change. |

## Administrator installation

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
2. Install four ordinary files with no additional hard links. Copy the
   reviewed `service.exe`, the pinned Windows `mihomo.exe`, the exact bytes
   of the export renamed `profile.json`, and `profile.sha256`. Do not copy
   a user-writable working directory or a third-party DLL. The core comes
   separately from Workbench.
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

As the authorized ordinary user, run Desktop with
`PROXY_WORKBENCH_HOST_VPN=1`. Enable VPN setup for this session in
**Sources** if needed. Open **VPN setup → Installed Windows tunnel**.
Choose **Check installed service**, review the network warning and choose
**Start installed Windows tunnel**. Each confirmation applies to the
observed service and Desktop network state for at most 60 seconds. If the
state changes, refresh the panel. Selecting another account in the export
form does not change the installed profile.

The service verifies the protected files, core digest, exact default-route
structure and configuration syntax. It refuses to start over an existing
`pwbtun0`. It waits for the adapter and two route samples before reporting
a running service. The core starts in a private [Windows job](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects)
with a single-process limit and termination on last handle close.
[Assignment at creation](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-updateprocthreadattribute)
avoids a gap between launch and supervision.

Check [both route families and DNS](vpn-windows-status.md) and verify your
own endpoint and resolver independently before relying on the connection.
The local route samples cannot establish exit identity, DNS behavior or
leak protection. Use **Stop installed Windows tunnel** and confirm the
return to ordinary routing. Closing Desktop alone does not stop the
system service. If the core exits or the required routes stay down, the
service reports a failure. Review the system locally before another start.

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
| 7 | Unconfirmed process termination |

For removal or replacement, stop the service with the local administrator
console. Confirm that its process and adapter have stopped and the original
routes and DNS have returned. If they have not, keep sensitive applications
offline and use the administrator's network recovery procedure. Remove
the service registration through normal Windows service administration
before retiring its files. Revoke compromised credentials at the provider.

## What was verified

On macOS ARM64 we cross-compiled x64 and ARM64 Windows service and test
executables. The portable Go tests verified exact agreement with three
Python exports, rejected altered rules and endpoints and exercised the
readiness state machine. Python tests exercised [the CLI and Chrome
controls](../tests/test_service203.py) with simulated service APIs.
The Windows workflow includes native ACL and job-object tests without
installing a service or starting a real tunnel. Those Windows tests have
not run in this environment. Actual installation, driver loading, routing,
forced shutdown, DNS behavior and restoration on Windows remain unverified.
