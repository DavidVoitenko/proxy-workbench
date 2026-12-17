# Check local core authentication on Windows

This opt-in experiment checks the two local TCP ports of one temporary core.
It does not read a personal account, use an exit, change Windows networking,
activate TUN or test delivery to a destination.

## Run the check

Use an ordinary Windows account with Python 3.13 or newer. Start in an
isolated Windows test machine without external network access. The probe
has no OS network sandbox. Keep the temporary directory on a local fixed
drive. Use a disposable data folder with the matching
[manifest-pinned core already installed](vpn-distribution.md).

```powershell
py -3.13 -m proxy_workbench.vpn_port_windows --data .\preview-data
```

The command takes no executable path or network target. It checks the
installed digest and hashes a fresh copy under a Windows file lock before
launch. A pipe carries a temporary configuration with random credentials,
no providers and only a reject rule. The command stops the child and removes
the temporary directory before reporting success. A forced termination of
the parent can interrupt cleanup. Discard the isolated machine after testing.

## Interpret the result

- A zero exit code requires `ok`, `controller`, `socks5` and `child_stopped`
  to be true. The [controller](vpn-controller.md) must reject the anonymous
  request, accept the token and return the pinned version. The mixed port
  must negotiate SOCKS5 authentication, refuse an incorrect password and
  accept the session password. No CONNECT request follows.
- `not_owned` means ownership could not be established. Stop and investigate
  the test environment. Do not retry with weaker checks. `auth_not_enforced`
  or `auth_unconfirmed` means a required authentication step failed.
  `check_unavailable` covers an unsupported environment or local API failure.
  Failures return exit code 2.
- IP Helper returns system TCP snapshots. The check uses only the requested
  ports and the connected loopback pair. It saves no table and opens no
  handles to other programs. Both IPv4 listeners must belong to the live
  child identified through its retained process handle. Duplicate listeners,
  wildcard binds, an IPv6 listener on either port or ambiguous ownership
  prevent success. Before sending application data the check requires both
  ends of the exact established connection, including the accepted socket
  in that same child. It repeats this check before the SOCKS5 password.
  Snapshots cannot exclude changes between observations.

## Verification scope

[Automated checks](../tests/test_port_windows184.py) exercise the command
with real loopback sockets, simulated WinAPI tables and a simulated child.
Native Windows execution with the pinned core remains unverified. This
experiment does not enable Windows profile preflight or provider updates.
