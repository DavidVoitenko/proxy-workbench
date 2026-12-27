# Launch one program with a local gateway

Use this command for a trusted local application that reads `HTTP_PROXY` and
`HTTPS_PROXY`. **Routing is not guaranteed.** An application can ignore these
variables, honor `NO_PROXY`, use its own connection settings or connect
directly. The launcher leaves the system proxy settings and the parent
terminal unchanged. The application and any children it creates can inherit
the new settings.

## Browser window

Start a passwordless local HTTP gateway or [group port](group-ports.md).
Run the following command on the desktop with `PROXY_WORKBENCH_GATEWAY_TOKEN`
unset.

```sh
python -m proxy_workbench launch-local --choose-browser
```

Choose an installed browser, enter the port and select **Launch through gateway**.
Use `--port N` to prefill the field instead of 8899. Cancel closes the dialog
without checking the port or launching a browser. Errors appear in the terminal.
The local chooser uses macOS system dialogs or Tkinter on Windows and Linux.
It is separate from the web UI.

For a direct launch, select one of `chrome`, `chromium` or `edge`.

```sh
python -m proxy_workbench launch-local --port 8899 --browser chrome
```

Both modes check standard installation locations in macOS Applications,
Windows Program Files and Local AppData, or Linux `/usr/bin`. They accept
no custom browser path, URL or additional browser arguments. The launcher
uses `--proxy-server=http://127.0.0.1:PORT` and opens `about:blank` with a
fresh temporary user data directory. It does not copy your regular profile
or pass `NO_PROXY`. On Linux it passes display and desktop session paths.
Quit the browser fully so the launcher can remove the directory. Forced
termination may leave temporary files behind. Keep any downloads you need
outside this profile.

The browser may still make background requests or ignore these settings.
This is not a traffic filter. Verify the route with gateway counters.

## Other programs

1. Start a Workbench gateway that already permits local clients without
   a password. Note its loopback port. Keep protected gateways protected.
2. Run the command in an environment without `PROXY_WORKBENCH_GATEWAY_TOKEN`.
   For example, with port 8899 and your own Python program, run

   ```sh
   python -m proxy_workbench.launch_local --port 8899 -- python my_client.py --mode test
   ```

3. Check the [gateway traffic counters](gateway-stats.md) and your
   application's test results to verify the route.

The port must be a decimal integer from 1 to 65535. The separator `--` is
required. Give a local executable path or an executable name on `PATH`,
followed by its arguments. The launcher passes them directly, waits for the
program and returns its exit status. Windows batch files are unsupported.
This generic mode adds no browser flags.

## Readiness and credentials

Before launch, [check_gateway](../automation/clients.md) requests `GET /status` once from
`127.0.0.1` on the selected port. An unreachable listener, invalid status,
empty pool or authentication challenge stops the launch. Availability may
change after this check. A nonempty `PROXY_WORKBENCH_GATEWAY_TOKEN` stops
the command even before the check because the SDK would send that password.
For a protected gateway, use the [authenticated client helpers](../automation/clients.md)
instead.

Both proxy variables point to `http://127.0.0.1:PORT` without credentials.
The launcher also sets lowercase equivalents on case-sensitive systems.
It preserves the executable search path, standard home and temporary
directories, common locale and terminal settings, Windows system paths and
existing `NO_PROXY` exclusions in generic program mode. An exclusion of `*` may bypass the gateway
for all requests. Workbench variables, `ALL_PROXY`, `PYTHONPATH` and custom
application environment variables are left out.

Never put secrets in command arguments. They may enter shell history or the
process list before the launcher can check anything. The launcher rejects
common credential options and URLs containing user information. An arbitrary
positional value cannot reliably be identified as a password. Only run
programs you trust with your normal user permissions.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
