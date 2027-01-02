# App routes on Windows

[Русский](app-routes-windows.ru.md)

Use `app-routes run-windows` to send one request from a child Python process. To check separately whether Mihomo itself recognizes the process, go to the [local test](#checking-the-process-name-rule). Run both from the project source folder. Neither changes system network settings.

## One HTTPS request from a child Python

1. Use a regular Windows account, a locally installed `python.exe` version 3.13 or newer and a folder with the [pinned Mihomo](../development/vpn-distribution.md). Start your own checked proxy on `127.0.0.1`, on port 1024 or higher.
2. Save a [Desktop profile (in Russian)](app-routes.md#как-выбрать-приложения) for this exit. Under **Allowed applications**, add `python.exe` to **TCP via the selected personal exit**. Leave **Direct TCP without the exit** empty and do not include passwords in the file. Keep the profile and the optional certificate on a local disk, in a path without links.
3. When you approve the profile, save its SHA-256 separately. Prepare a private file `exit.txt` with one line: the URI of the same exit. For a local proxy without a password, this could be `http://127.0.0.1:19881`. PowerShell reads the file and passes the URI to the command through standard input.

```powershell
$profilePath = "C:\Test\workbench-apps.yaml"
$expected = (Get-FileHash -LiteralPath $profilePath -Algorithm SHA256).Hash
```

Enter the IPv4 address, port and path of your own HTTPS service. In this example, the local exit handles a request to a test service at `127.0.0.1:8443`. The service certificate must be valid for that IP address. Use the saved `$expected` value and your own paths.

```powershell
Get-Content -LiteralPath "C:\Test\exit.txt" | python -m proxy_workbench app-routes run-windows `
  --data "C:\Test\data" --profile $profilePath --sha256 $expected `
  --target 127.0.0.1 --port 8443 --path /health --confirm-owner
```

The `--confirm-owner` flag confirms that you approve the profile, the exit and the destination address. If the URI contains a login and password, add `--confirm-credentials` to pass them to the core through a private input channel. The `--ca-file` option sets a trusted PEM file for this request and replaces Python’s default root certificates. The default port is 443 and the default path is `/`. A path can have up to 2048 characters: Latin letters, digits and `/._~-`. Query parameters and redirects are not supported.

On success, the exit code is 0. The JSON contains `ok: true`, `app: "python.exe"`, a 2xx status, the size of the body in bytes and its SHA-256. The body is limited to 1 MiB and is not printed. Exit code 2 means the request was refused. Besides the [errors of the local test](#checking-the-process-name-rule), you may see these codes.

| Code | What to check |
|---|---|
| `windows_required` | Run the command on Windows with Python 3.13 or newer. |
| `local_exit_required` | Use a local exit on `127.0.0.1` with port 1024 or higher. |
| `invalid_profile` | Check that the exit matches the saved profile without a password. |
| `direct_unsupported` | Export a separate profile without direct rules. |
| `confirmation_required` | An exit with a password needs a separate confirmation. |
| `app_blocked`, `unverified_client` | Check that python.exe is allowed and that Python is installed locally, in a path without links. |
| `tunnel_failed`, `client_failed`, `client_timeout` | Check the local proxy, access to the chosen service, its TLS certificate and its response. |

Workbench starts one isolated child Python process and gives it a single entry point on `127.0.0.1`. On the first connection, Workbench checks both ends of the TCP connection, the PID, the process handle and the full path. Names in the profile are not case-sensitive, but the path must match exactly. An unconfirmed or blocked application gets no route. Workbench checks the client again before CONNECT and before passing each block of data in either direction.

For the separate connection to the verified core, Workbench reserves a source port, checks who owns the sockets and passes a one-time password. The `IN-USER` rule selects the exit by the confirmed name. All other connections are blocked. If something fails, there is no direct attempt. This covers a single stream. It does not control other programs or UDP. Whether the request can reach anything outside this computer depends on the exit and the destination you choose.

### From your own application

Use `route_export` for one accepted connection from your own child client. Keep the original `Popen` objects and the [absolute program paths (in Russian)](app-routes.md#проверка-владельца-tcp-соединения-на-mac-и-windows) you know in advance. In this example, the listening socket is bound to `127.0.0.1` and `approved_exit` is a current, confirmed `Exit` object for the same local exit.

```python
from pathlib import Path
from proxy_workbench.vpn_app_routes_windows import route_export

children = {child: Path(r"C:\Apps\client.exe")}
with listener.accept()[0] as client:
    name = route_export(data, approved_exit, client, children, profile,
                        target_ipv4, target_port, sha256=expected)
```

Pass `data` and `profile` as `Path` objects. For an exit with a password, set `confirm_credentials=True`. The function relays the TCP stream to the destination you specify. Encrypting the data is up to the client. When it finishes, the function returns the application name. If the connection is refused, it raises `VpnError`. Close the socket in either case. Do not pass handles to other processes, because ownership is checked only at certain moments.

## Checking the PROCESS-NAME rule

From the project source folder, you can check whether Mihomo recognizes your Python process by the `PROCESS-NAME` rule in the [Desktop export (in Russian)](app-routes.md). The command makes one request on this computer. You do not need to connect to a provider or change network settings.

1. Use Windows, Python 3.13 or newer and a data folder where the pinned version of Mihomo is already installed. Start PowerShell from a regular account. To see the program name, run `python -c "import sys, pathlib; print(pathlib.Path(sys.executable).name)"`.
2. In a separate test profile, add this name, usually `python.exe`, to **TCP via the selected personal exit**. A rule by name applies to every script run by this interpreter. Save `workbench-apps.yaml` on a local disk. An export without a password is enough for this test.
3. Right after the export, save the SHA-256 of the trusted file separately. If someone else gave you the file, compare it with a checksum they sent you beforehand. Calculating the checksum of a file that has already been replaced will not reveal the change.

```powershell
$profilePath = "C:\Test\workbench-apps.yaml"
$expected = (Get-FileHash -LiteralPath $profilePath -Algorithm SHA256).Hash
```

Later, run the check with the saved checksum and the path to your data folder. It must contain the `vpn-core` folder.

```powershell
python -m proxy_workbench.vpn_app_routes_windows --data "C:\Test\data" --profile $profilePath --sha256 $expected
```

On success, the exit code is 0 and the JSON contains `ok: true`, `rule: PROCESS-NAME`, `verified_owners: true`, `status: 200`, `direct_requests: 0` and the core version. If the check is refused, the exit code is 2.

| Code in JSON | What to check |
|---|---|
| `profile_mismatch` | The file has changed. Use the original export and its checksum. |
| `invalid_profile`, `unsafe_path` | Use an unchanged export of the application rules on a local disk, in a path without links. |
| `app_blocked` | The name of the running Python is not in the list of applications that use the exit. |
| `binary_mismatch`, `not_installed` | Check the data folder and the state of the pinned core. |
| `not_owned`, `unverified_client` | Windows did not confirm who owns the sockets or the path of the core. |
| `core_timeout` | The core opened its port but did not start passing connections within 8 seconds. Run the check again. |
| `route_unconfirmed` | The test does not confirm the route. Keep unknown processes blocked. |
| `check_unavailable` | Outside Windows or on Python older than 3.13, or Windows refused one step of the check, so nothing is known about the route. When an OS error occurs, the `reason` field names the step and error number. Keep unknown processes blocked and run the check again. |

### What the test confirms

During the check, Workbench protects the profile file and a verified temporary copy of the core from being changed or replaced. In memory, it puts a test HTTP handler on `127.0.0.1` in place of the exit and turns direct exceptions into blocks. The core does not receive the server or passwords from the profile. The rules by name for the selected exit stay the same. The local entry point has a one-time password. DNS and TUN are off in the core.

The core opens its port a moment before it starts passing connections. Workbench therefore waits until a request of its own, sent under a separate name, reaches the test exit. This request does not check the rules of the profile.

Before sending the password, Workbench uses `GetExtendedTcpTable` to check who owns both ends of the connection to the core. On the side of the test exit, it checks both connections again, along with the original process handle and the full path of the core through `QueryFullProcessImageNameW`. The handler checks the random request path and replies with a unique marker. A separate local port detects any attempt to connect directly. The core stops after the check. The export file is not changed.

A successful result applies to one request from the current Python process through a local port. This command does not test the original exit, transparent interception of traffic from other programs or UDP rules.

## Repeating it on Windows

For the native test, specify a separate test folder with the pinned core. The first test checks the PROCESS-NAME rule and a changed file. The second checks that a blocked application is refused and that an allowed child process gets an HTTPS response through a local test exit.

```powershell
$env:PROXY_WORKBENCH_TEST_WINDOWS_CORE_DATA = "C:\Test\data"
python -m unittest -v tests.vpn.test_winapp210.NativeWindowsRoute tests.vpn.windows.test_winroute157.NativeWindowsLaunch
```

During development, the exchange was tested on macOS with Mihomo v1.19.35 in a sandbox. Only that test used `IN-USER` and `lsof`. The Windows API responses were simulated. To check process recognition on Windows itself, run the native test above.

For `run-windows`, [a test on macOS](../../tests/vpn/windows/test_winroute157.py) covers a real child Python process, HTTPS through a test exit on loopback and the absence of connections to a control port that would reveal a direct attempt. WinAPI and the core were simulated in this test. The second native test above covers a launch on Windows itself.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
