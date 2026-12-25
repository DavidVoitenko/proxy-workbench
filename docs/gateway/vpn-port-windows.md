# Check local core authentication on Windows

This opt-in experiment checks the two local TCP ports of one temporary core.
It does not read a personal account, use an exit, change Windows networking,
activate TUN or test delivery to a destination.

## Run the check

Use an ordinary Windows account with Python 3.13 or newer. Start in an
isolated Windows test machine without external network access. The probe
has no OS network sandbox. Keep the temporary directory on a local fixed
drive. Use a disposable data folder with the matching
[manifest-pinned core already installed](../development/vpn-distribution.md).

```powershell
py -3.13 -m proxy_workbench vpn-port-windows --data .\preview-data
```

The command takes no executable path or network target. It checks the
installed digest and hashes a fresh copy under a Windows file lock before
launch. A pipe carries a temporary configuration with random credentials,
no providers and only a reject rule. The command stops the child and removes
the temporary directory before reporting success. A forced termination of
the parent can interrupt cleanup. Discard the isolated machine after testing.

## Interpret the result

- A zero exit code requires `ok`, `controller`, `socks5` and `child_stopped`
  to be true. The [controller](../development/vpn-controller.md) must reject the anonymous
  request, accept the token and return the pinned version. The mixed port
  must negotiate SOCKS5 authentication, refuse an incorrect password and
  accept the session password. No CONNECT request follows.
- `not_owned` means ownership could not be established. Stop and investigate
  the test environment. Do not retry with weaker checks. `auth_not_enforced`
  or `auth_unconfirmed` means a required authentication step failed.
  `check_unavailable` covers an unsupported environment or local API failure.
  Failures return exit code 2.
- IP Helper returns system TCP snapshots. The check saves no table and opens
  no handles to other programs. Both IPv4 listeners must belong to the live
  child identified through its original process handle and PID. Duplicate
  listeners, wildcard binds, an IPv6 listener on either port or any extra
  TCP listener owned by the child prevent success.
- The check records the creation time of each listener when first observed,
  even during startup. A missing listener or a changed creation time stops
  the run, including a rebind by the same child. Windows must supply creation
  times through `TCP_TABLE_OWNER_MODULE_ALL`. Missing evidence fails the
  check. The probe does not fall back to matching only a PID and port.
- Before sending application data, the probe checks the expected service
  port and both ends of the exact established loopback connection. It checks
  the socket addresses, owners and connection creation times again before
  each SOCKS5 password. It checks the listeners again after authentication.
  An observed early child exit or a failure to confirm shutdown prevents
  success. The waits for startup and shutdown are limited to eight and five
  seconds respectively. If cleanup fails, discard the isolated machine.
- Snapshots are separate observations. They cannot exclude changes between
  observations or distinguish two sockets with identical recorded identity
  and creation time.

## Run the Windows integration tests

From a source checkout with project dependencies installed, run the following
on an isolated Windows runner with Python 3.13 or newer.

```powershell
py -3.13 -m unittest -v tests.vpn.windows.test_port_windows184 tests.vpn.windows.test_port_windows_native195
```

The [CLI tests](../../tests/vpn/windows/test_port_windows184.py) exercise the normal command
with real loopback sockets, simulated WinAPI tables and a simulated child.
The [Windows tests](../../tests/vpn/windows/test_port_windows_native195.py) substitute a
[temporary Python server](../../tests/fixtures/port_windows195.py) at process
launch and use actual Winsock connections, IP Helper tables and the retained
process handle. They check successful authentication and shutdown, a listener
rebound by the same process, and an extra listener before the controller
token would be sent. The server uses only IPv4 loopback, disposable secrets
from stdin and a temporary directory. No core installation is needed.
All three Windows tests must run. A skip on another platform provides no
native evidence.

## Verification scope

The synthetic server does not exercise core installation, binary pinning or
the installed core's protocol implementation. Native Windows execution with
the pinned core remains unverified. The [Windows profile preflight](../development/vpn-foundation.md#preflight-and-status) is a separate action.
This experiment does not update providers.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
