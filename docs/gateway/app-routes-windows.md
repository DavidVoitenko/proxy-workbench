# App routes on Windows

[Русский](app-routes-windows.ru.md)

For one request from a child Python process, use `app-routes run-windows`.
To check separately whether Mihomo itself recognises the process, go to
[the local test](#checking-the-process-name-rule). Both modes are available
from the project source folder. System network settings do not change.

## One HTTPS request from a child Python

1. Use a regular Windows account, a locally installed `python.exe` version
   3.13 or newer and a folder with [pinned Mihomo](../development/vpn-distribution.md).
   Start your verified proxy on `127.0.0.1` with a port from 1024.
2. For this exit, save a [Desktop profile](app-routes.md#как-выбрать-приложения).
   Allow `python.exe` through the exit, leave the direct-exceptions list
   empty and do not put passwords in the file. Keep the profile and the
   optional certificate on a local disk without links.
3. When the profile is approved, save its SHA-256 separately. Prepare a
   private `exit.txt` file with one line: the URI of the same exit. For a
   local proxy without a password, an example is `http://127.0.0.1:19881`.
   PowerShell reads the file. The command receives the URI through standard input.

```powershell
$profilePath = "C:\Test\workbench-apps.yaml"
$expected = (Get-FileHash -LiteralPath $profilePath -Algorithm SHA256).Hash
```

Give your own IPv4 address of the HTTPS service, port and path. In the
example, the local exit serves a request to a test service at
`127.0.0.1:8443`. Its certificate must be valid for that IP. Use the saved
`$expected` value and your own paths.

```powershell
Get-Content -LiteralPath "C:\Test\exit.txt" | python -m proxy_workbench app-routes run-windows `
  --data "C:\Test\data" --profile $profilePath --sha256 $expected `
  --target 127.0.0.1 --port 8443 --path /health --confirm-owner
```

The `--confirm-owner` flag confirms your permission for the profile, the
exit and the destination address. If the URI contains a login and password,
add `--confirm-credentials` to pass them to the core through a closed input
channel. The `--ca-file` parameter names a trusted PEM for this request and
replaces Python's standard root certificates. By default the port is 443
and the path is `/`. Paths of up to 2048 characters are allowed, with Latin
letters, digits and `/._~-`. Query parameters and redirects are not supported.

On success the exit code is 0. The JSON returns `ok: true`,
`app: "python.exe"`, a 2xx status, the body size in bytes and its SHA-256.
The body is limited to 1 MiB and is not printed. Exit code 2 means refusal.
Besides the [check errors](#checking-the-process-name-rule), the following reasons are possible.

| Code | What to check |
|---|---|
| `windows_required` | Run the command on Windows with Python 3.13 or newer. |
| `local_exit_required`, `invalid_profile` | Compare the local exit with the saved profile without a password. |
| `direct_unsupported` | Export a separate profile without direct rules. |
| `confirmation_required` | An exit with a password needs separate confirmation. |
| `app_blocked`, `unverified_client` | Check the permission for python.exe and the local Python installation without links. |
| `tunnel_failed`, `client_failed`, `client_timeout` | Check the local proxy, access to the chosen service, its TLS certificate and its response. |

Workbench starts one isolated child Python and points it at a single entry
on `127.0.0.1`. At the first connection Workbench compares both ends of the
TCP connection, the PID, the process handle and the full path. Names in the
profile are compared without regard to case, the path exactly. An
unconfirmed or forbidden application gets no route. Before CONNECT and
before passing each block in either direction, Workbench repeats the client check.

For the separate connection to the verified core, Workbench reserves a
source port, compares the socket owners and passes a one-time password.
The `IN-USER` rule chooses the exit by the confirmed name. For other
connections, refusal applies. On error there is no direct attempt. This is
a check of one stream, without control over other programs or UDP. Access
beyond the computer depends on the chosen exit and destination.

### From your own application

For one accepted connection from your own child client, use
`route_export`. Keep the original `Popen` objects and the known
[absolute program paths](app-routes.md#проверка-владельца-tcp-соединения-на-mac-и-windows).
In the example, the listening socket is bound to `127.0.0.1`, and
`approved_exit` is the current confirmed `Exit` object for the same local exit.

```python
from pathlib import Path
from proxy_workbench.vpn_app_routes_windows import route_export

children = {child: Path(r"C:\Apps\client.exe")}
with listener.accept()[0] as client:
    name = route_export(data, approved_exit, client, children, profile,
                        target_ipv4, target_port, sha256=expected)
```

Pass `data` and `profile` as `Path` objects. For an exit with a password,
give `confirm_credentials=True`. The function passes the TCP stream to the
destination you set. The client itself provides data encryption. When it
finishes, the function returns the application name. On refusal, `VpnError`
is raised. Close the socket whatever the result. Do not pass handles to
other processes, because the owner check happens at separate moments.

## Checking the PROCESS-NAME rule

From the project source folder you can check whether Mihomo recognises your
Python process under the `PROCESS-NAME` rule in the [Desktop export](app-routes.md).
The command creates one request on this computer. No connection to a
provider and no change to network settings are needed.

1. Use Windows, Python 3.13 or newer and a data folder with the pinned
   Mihomo version already installed. Start PowerShell under a regular
   account. The program name is shown by
   `python -c "import sys, pathlib; print(pathlib.Path(sys.executable).name)"`.
2. In a separate test profile, put that name, usually `python.exe`, in the
   **through the exit** list. A rule by name applies to all scripts of that
   interpreter. Save `workbench-apps.yaml` on a local disk. For the test, an
   export without a password is enough.
3. Immediately after the export, save the SHA-256 of the trusted file
   separately. If the file came from another person, compare it with the
   sum received from them beforehand. Computing the sum of an already
   replaced file will not reveal the substitution.

```powershell
$profilePath = "C:\Test\workbench-apps.yaml"
$expected = (Get-FileHash -LiteralPath $profilePath -Algorithm SHA256).Hash
```

Later, run the check with the saved sum and your path to the data folder.
It must contain a `vpn-core` folder.

```powershell
python -m proxy_workbench.vpn_app_routes_windows --data "C:\Test\data" --profile $profilePath --sha256 $expected
```

On success the exit code is 0, and the JSON shows `ok: true`,
`rule: PROCESS-NAME`, `verified_owners: true`, `status: 200`,
`direct_requests: 0` and the core version. On refusal the exit code is 2.

| Code in JSON | What to check |
|---|---|
| `profile_mismatch` | The file changed. Take the original export and its checksum. |
| `invalid_profile`, `unsafe_path` | An unchanged app-rules export on a local disk without links is needed. |
| `app_blocked` | The name of the running Python is absent from the through-the-exit list. |
| `binary_mismatch`, `not_installed` | Compare the data folder and the state of the pinned core. |
| `not_owned`, `unverified_client` | Windows did not confirm the socket owners or the core path. |
| `route_unconfirmed`, `check_unavailable` | The test does not confirm the route. Keep the refusal for unknown processes. |

### What the test confirms

While the check runs, Workbench protects the profile file and the verified
temporary copy of the core from writing and replacement. In memory it
substitutes a test HTTP handler on `127.0.0.1` for the exit, and replaces
direct exceptions with refusals. The profile server and passwords are not
passed to the core. The name rules for the chosen exit are kept. The local
entry has a one-time password. The core's DNS and TUN are off.

Before sending the password, Workbench compares the owners of both ends of
the connection to the core through `GetExtendedTcpTable`. On the test-exit
side it re-checks both connections, the original process handle and the
full core path through `QueryFullProcessImageNameW`. The handler compares
the random request path and answers with a unique label. A separate local
port detects a direct connection attempt. After the check, the core ends.
The export file stays as it was.

Success applies to one request from the current Python through a local
port. This command does not check the original exit, transparent
interception of other programs' traffic, or UDP rules.

## Repeating it on Windows

For the native test, give a separate test folder with the pinned core. The
first test checks the PROCESS-NAME rule and a file change. The second
checks refusal for a forbidden application and an HTTPS response received
by an allowed child process through a local test exit.

```powershell
$env:PROXY_WORKBENCH_TEST_WINDOWS_CORE_DATA = "C:\Test\data"
python -m unittest -v tests.vpn.test_winapp210.NativeWindowsRoute tests.vpn.windows.test_winroute157.NativeWindowsLaunch
```

In development, the exchange was checked on macOS with Mihomo v1.19.35 in
a sandbox. Only in that test were `IN-USER` and `lsof` used. Windows API
responses were checked on a model. Native process recognition on Windows
remains unconfirmed.

For `run-windows` on macOS, a real child Python, HTTPS through a test exit
on loopback and the absence of a connection to a control direct port were
[checked](../../tests/vpn/windows/test_winroute157.py). WinAPI and the core
were simulated in that test. A run on Windows itself is not yet confirmed.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or on [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
