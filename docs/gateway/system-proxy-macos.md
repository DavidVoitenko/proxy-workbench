# macOS system proxy operations

`proxy_workbench.network.system_proxy_macos.Operations()` implements the native side
of the [proxy switch and recovery model](system-proxy.md). Construction
performs no I/O. A trusted host supplies this object to
`Switch(private_directory, MacOS, operations)`. The host remains responsible
for explicit consent, gateway readiness and the stop event. The adapter
does not install a helper or inspect Keychain items.

With a private directory, `Operations(directory)` writes in two ways:

1. Apple's `/usr/sbin/networksetup` changes the settings for an administrator
   without a password.
2. If it refuses the account, the system password window opens. The same change
   then goes through SystemConfiguration as one commit. The right is not shared
   with other programs, and macOS asks again for the next change.

`Operations()` without a directory only uses the second way and never shows a
window. It succeeds only in a process that may already take the lock.

## Scope of a change

Each call opens a new SystemConfiguration preferences session. Reading takes
no lock and needs no right. The session identifies the primary service and BSD
interface from the IPv4 and IPv6 dynamic store records and requires a single
consistent choice. Both the service and its existing Proxies protocol must be
enabled. Other active networks do not matter, only the entry of this one is
compared. macOS translates service names such as *Wi-Fi* for each program, so
the name for `networksetup` comes from its own list, by interface.

`read()` returns the service ID and the six HTTP/HTTPS enable, host and
port fields. It checks the active proxy settings against the saved ones. An
absent key, an empty address and port 0 mean the same switched-off setting. A
split primary service, forced preferences, management markers,
PAC, auto-discovery, user or credential fields and unknown proxy keys
prevent a change. The adapter checks management markers on the service and
forced SystemConfiguration and global HTTP proxy preferences. These checks
cannot certify that a Mac is unmanaged or inspect credentials outside
SystemConfiguration. A host that cannot establish eligibility independently
must keep the operation unavailable.

`compare_exchange(expected, replacement)` rereads the snapshot before every
write and edits only the six owned keys, so exclusions and unrelated proxy
protocols survive restoration. A mismatched snapshot or a service change
detected before the first write returns `False`, and nothing has changed.

`networksetup` needs at least two runs for the two protocols, so the pair is
not atomic. A private locked file marks the exchange in progress. Only with
that mark may recovery finish a half-written pair, and a command that outlived
a killed process is waited for first. The change after the password window is a
single commit under the preferences lock. Afterwards both the saved and the
effective settings are checked. Nothing can freeze the active network interface.

A short loss of the network does not end a session: the adapter remembers the
service, and a stop without a network still returns the settings. A new route is
not set without a network. If another service becomes the primary one, the
session ends, and the settings of the first one return after it is primary again.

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

The synthetic tests in `tests.network.test_system_proxy_macos136` replace the native
transport, guard library loading and exercise the real switch and its
temporary recovery journal. `tests.network.test_system_proxy_macos_setup` does the same
with a model of `networksetup`. They do not read or change macOS settings.
The C signatures were checked against the local Apple SDK headers for
SystemConfiguration and CoreFoundation.

`packaging/native_checks/system_proxy_macos.py` runs real sessions, forced exits
and a foreign edit on a disposable GitHub-hosted Mac and refuses any other. The
password window has to be checked by a person, and management coverage on a
managed Mac remains unverified.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
