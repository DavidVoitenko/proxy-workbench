# macOS system proxy operations

`proxy_workbench.system_proxy_macos.Operations()` implements the native side
of the [proxy switch and recovery model](system-proxy.md). Construction
performs no I/O. A trusted host supplies this object to
`Switch(private_directory, MacOS, operations)`. The host remains responsible
for explicit consent, gateway readiness and the stop event. The adapter
does not install a helper, elevate privileges, launch a program or inspect
Keychain items. Missing native access or a busy preferences lock stops the
operation.

## Scope of a change

Each call opens a new SystemConfiguration preferences session and requests
a nonblocking exclusive lock. It synchronizes the session, identifies the
primary service and BSD interface from the IPv4 and IPv6 dynamic store
records and requires a single consistent choice. Both the service and its
existing Proxies protocol must be enabled.

`read()` returns the service ID and the six HTTP/HTTPS enable, host and
port fields that are present. It checks the active proxy settings against
the enabled preferences. Absent keys remain absent. A conflicting scoped
proxy, a split primary service, forced preferences, management markers,
PAC, auto-discovery, user or credential fields and unknown proxy keys
prevent a change. The adapter checks management markers on the service and
forced SystemConfiguration and global HTTP proxy preferences. These checks
cannot certify that a Mac is unmanaged or inspect credentials outside
SystemConfiguration. A host that cannot establish eligibility independently
must keep the operation unavailable.

`compare_exchange(expected, replacement)` rereads the snapshot under lock.
It edits only the six owned keys on a native copy of the current protocol
dictionary, so exclusions and unrelated proxy protocols survive restoration.
A mismatched snapshot or a service change detected before commit returns
`False` without a persistent write. The adapter rechecks the primary service
and management state before committing, requests application, then checks
both stored and effective settings. The preferences lock serializes
cooperating writers. It cannot freeze the active network interface.

## Failure and recovery

A failed or ambiguous commit, apply or verification raises a fixed
`ProxyError`. During activation the adapter attempts rollback under the
same lock only while the original service is still primary and the stored
owned fields still match its proposed write. A foreign edit stops rollback. The switch
independently verifies restoration and retains its recovery journal on
uncertainty. During restoration, `restore_exchange` keeps the original
fields on disk if applying them fails. This avoids saving a stopped
gateway again. Use **Check recovery** to see if the OS still needs to
apply the saved fields. After resolving a conflict, use the normal explicit
recovery procedure. Never force a stale snapshot onto another service.

## Verification boundary

The synthetic tests in `tests.test_system_proxy_macos136` replace the native
transport, guard library loading and exercise the real switch and its
temporary recovery journal. They do not read or change macOS settings.
The C signatures were checked against the local Apple SDK headers for
SystemConfiguration and CoreFoundation. Native permissions, propagation
timing, management coverage and operation on a live Mac remain unverified.
