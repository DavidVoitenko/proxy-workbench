# System tray on Windows and Linux

macOS has its own menu bar helper (`desktop.Tray`, a small Swift program). Windows and Linux can show an optional tray icon from `proxy_workbench.desktop.platform_tray`. The icon is off unless you turn it on.

## Turning it on

After a connection the page **Internet** offers the icon once: **Show the icon**. Nothing is switched on without that press,
and who closes the line is not asked again. If a panel refuses the icon, the page names the reason.

In **Help → The background layer**, select **Show icon next to the clock (tray)** and
click **Apply**. The icon starts immediately. Clear the checkbox and apply to
remove it. The choice is saved for this data folder. If the icon fails, the
same panel explains what is missing. Click **Apply** to retry. Launch the
application again to open the existing interface even without a tray.

These settings are checked in order.

1. the command line: `python -m proxy_workbench --platform-tray [--tray-icon PATH]`;
2. the environment: `PROXY_WORKBENCH_PLATFORM_TRAY=1` and, optionally, `PROXY_WORKBENCH_TRAY_ICON=PATH`;
3. the stored choice `platform_tray` in `desktop-preferences.json` inside the data folder, written by `platform_tray.remember(layout, True, icon=PATH)`.

`--no-tray` always wins. A command-line or environment opt-in keeps the
icon active for that session. Saving a different preference takes effect
when the override is removed.

## Starting at login

Select **Start when I log in**. Leave **Start the local gateway at login**
unchecked for a quiet start without the gateway, or check it to start the
gateway on this computer only. Click **Apply** and confirm the choice.
The change affects the next login. It does not interrupt current connections.
Selecting **Do not start** and applying removes the login item and clears the
gateway choice. Toggling login on from the tray starts with the gateway off.

Windows uses the current user's Run entry. Linux uses an XDG desktop entry.
Both launch Desktop with `--background` and the selected data folder. The
silent launch skips the browser window and the separate API server. It only
starts a gateway when the saved login choice explicitly requests one. That
gateway binds to `127.0.0.1` and grants no LAN or system proxy access.
You can still start a local gateway manually. An explicit `--no-gateway`
disables manual start as well. A normal foreground launch is unchanged.

At login the icon can appear before the local interface is ready.
**Open the interface** stays disabled until Desktop has a local address.
Desktop then requests an immediate menu and gateway indicator refresh on
Windows and Linux, even if the tray is still registering with the panel.

## What it needs

The optional tray uses two packages.

- `pystray` draws the icon and the menu;
- `Pillow` reads the icon file.

On Linux the session also needs a display (`DISPLAY` or `WAYLAND_DISPLAY`) and a `pystray` backend that supports menus: AppIndicator or GTK. The plain X11 backend has no menu, so the tray refuses to start with it.

On native Wayland, install the distribution's GTK 3 and AppIndicator
bindings (on Debian, `python3-gi`, `gir1.2-gtk-3.0` and
`gir1.2-ayatanaappindicator3-0.1`). Enable a panel with a StatusNotifier
tray, such as Waybar with the `tray` module. The GTK fallback uses XEmbed
and requires an X11 display, even if the session also sets `DISPLAY` for
XWayland.

Without a usable backend, the application keeps running. Check `--status`
and the journal (`platform_tray.unavailable`) for details. On Wayland,
Desktop waits for the StatusNotifier watcher to acknowledge the indicator.
If no watcher responds within 15 seconds, `--status` reports a missing
acknowledgement. Desktop can reconnect when the panel starts or restarts.
Registration confirms the connection to the watcher. The panel controls
whether the icon is visible, including any rules for hiding icons.

## Windows Explorer restarts

Desktop keeps the same tray menu and restores the current icon, tooltip and
click actions when Windows Explorer recreates the taskbar. If the taskbar is
unavailable at login or during a restart, Desktop retries after delays of
0.5, 1, 2, 4 and 6 seconds. After that, each regular status check (normally
every five seconds) tries again. The same check detects a missing icon even
when Explorer sends no restart notification and the gateway stays idle.
Recovery leaves the gateway and existing connections alone.

If Explorer still refuses the icon after startup, Desktop keeps retrying
and opens a minimized control window. Use **Alt+Tab** to reach it. You
can open the interface, connect or disconnect the VPN, start or pause the local gateway, change the
login setting or quit. The window closes when the tray icon returns.
On Windows 11 ARM64 the notification area can reject even a Windows
system icon. In this case the tray remains unconfirmed in the status
report and the control window is listed separately.

Check `--status` for the Explorer diagnostic. **Help** refreshes the message
every five seconds and keeps unsaved checkbox changes. You can also click
**Apply** in **Help → The background layer** to retry. Turning off the tray
or quitting cancels pending retries. Windows may put the restored icon
under **Show hidden icons**.

## The icon

The first file that exists is used:

1. `--tray-icon PATH`, `PROXY_WORKBENCH_TRAY_ICON` or the stored `icon`;
2. a packaged `tray/tray-icon.png` or `tray/tray-icon.ico` (`desktop.resource_path`);
   Every build has the sign of the app there: a green glass sphere with a white power symbol.

A non-square image is cropped to its centre square. Anything larger than 64×64 is scaled down.
The application tints the loaded icon in memory and leaves the source file
intact. Green means a running gateway, amber a check in progress, and red an
error. Errors take precedence. Idle uses the original colours. The tooltip
and menu also describe the state in text.

## The menu

The tray holds no product logic. Every few seconds it asks the running instance for `status` over the local control channel, the same one the macOS helper and a second launch use. It shows:

- the tooltip `Proxy Workbench — <headline> [<badge>]`, at most 127 UTF-16 code units;
- the menu from `desktop.tray_menu`: status lines (disabled), **Open the interface** (the default item), **Pause the check**, **Start the check**, **Start at login**, **Version … available** when there is one, and **Quit**.

When the page **Internet** has something to connect, the menu also has its part, see [The icon next to the clock](../start/connect.md#clock-icon):

| Entry | When | Action of the control channel |
| --- | --- | --- |
| **Internet: connect**, **Internet: disconnect** | always | `open-internet-start`, `open-internet-stop` |
| **Pause** → **5 minutes**, **15 minutes**, **1 hour** | connected | `open-internet-pause:5`, `:15`, `:60` |
| **Turn on now** | during a pause, with its end in the line above | `open-internet-resume` |
| **Pause** → **Turn off completely in an hour**, **Cancel auto turn off** | connected | `open-internet-later`, `open-internet-later-off` |
| **Return to the previous server** | two minutes after a change by hand | `open-internet-back` |
| **Another server** | there is another one that works | `open-internet-other` |
| **Country** → **The fastest one**, the last three, countries with a working server, **All countries…** | no chain of two servers is set | `open-internet-country:`, `open-internet-country:DE`, `open-internet-countries` |
| **Clear the last countries** | there are any | `open-internet-forget` |

An entry that does not fit the state is ignored: the menu was out of date. Where a person has to answer first, for example before a
pause with “Always hide my address”, the click opens the page with that question. The menu speaks the language of the page, in all 24
languages. The names of the countries are in `proxy_workbench/tray/countries.json`, written by `python packaging/country_names.py --write`.

**Pause gateway** stops the local listener and disconnects its clients.
**Start local gateway** opens the local listener again. These actions are
available only for a loopback listener. An active system proxy session
or pending recovery blocks both actions. **Pause the check** and
**Start the check** separately stop the current check and start a fresh
check with the saved settings. Both entries and the line about the pool are
absent while somebody uses only the VPN and has never checked a proxy.

A click sends the item's action to Desktop and redraws from the answer. If the instance refuses, for example *the interface is not up yet*, its own sentence appears as a disabled line under the headline. After **Quit** the icon goes away. If the instance stops answering three times in a row, the icon removes itself (`platform_tray.lost`).

## System proxy indicator on all three platforms

When the experimental system proxy feature is active, look for `Proxy`
in the macOS menu bar or the Windows and Linux tray tooltip. The menu
shows the gateway type and the local port when known. `Proxy…` indicates
a transition. `Proxy!` means the settings need recovery or the app
reported an error. Open the interface to review the next step.

Choose **Turn off system proxy** while the proxy is on. The host checks
the current state before sending the stop request to the app. This
leaves the proxy check running. The tray cannot enable the system proxy
or approve a recovery. When the feature is off or absent, the usual
pool count and LAN indicator remain unchanged.

On Windows and Linux, if the selected gateway becomes unavailable or is
replaced, **Proxy!** can remain visible after Workbench restores the
previous settings. You can then pause or restart the local gateway from
the tray. Restarting it leaves the system proxy session closed. To use
the system proxy again, review the gateway in the interface and confirm
a new session. If the menu asks you to restore settings, the gateway
controls stay unavailable until [recovery](../gateway/system-proxy.md#if-the-session-was-interrupted)
is complete.

## Desktop integration

The desktop host reads the opt-in before passing the remaining arguments to the interface. On Windows and Linux it starts the backend in a background thread. The tray reports its backend, readiness and any failure through the existing desktop status channel. The tray shares the host process, so its independent PID is zero. Quitting the host stops the tray.

The Windows GUI build includes the optional backend. For a Python installation on Windows or Linux, install the extra with `python -m pip install ".[tray]"` from the checkout. The macOS application keeps its existing menu bar helper.

## Tests

`tests/desktop/test_platform_tray.py` runs offline with a fake backend and fake `pystray` and `PIL` modules. The instance is a real `ControlServer`, or a real `DesktopHost`, on a temporary local socket. No tray is drawn, no login item is touched, and nothing goes past `127.0.0.1`.

`tests/desktop/test_tray172.py` simulates the Windows backend and shell DLL. It
checks late login, taskbar recreation, updated menu actions and cancellation.
It does not restart Explorer or verify the Windows notification area visually.

### Windows graphical acceptance

On a disposable Windows account with the tray extra installed, run the
commands from the checkout root. The checks run without pointer input or
manual confirmation. The default timeout is 120 seconds per launch.
Use `--timeout SECONDS` to change it.

| Command | Required result with exit code 0 |
| --- | --- |
| `python packaging/verify_tray_windows.py` | `WINDOWS_TRAY_PASS` with an interactive Explorer desktop |
| `python packaging/verify_tray_windows.py --simulate-shell` | `WINDOWS_TRAY_SIMULATED_SHELL_PASS` with a private notification area |

On a desktop that rejects even a separate system icon,
`python packaging/verify_tray_windows.py --status-window` exercises the
real window, its buttons, local gateway and shutdown for both login
settings. It requires the tray to report an Explorer failure. Its marker
is `WINDOWS_STATUS_WINDOW_PASS`. It cannot verify tray registration.

The Windows runtime CI job runs the second command on both x64 and ARM64
hosts, even in a service session. It also runs the first check when Explorer
is present. On ARM64 the real check always runs on an interactive desktop.
If Desktop reports a missing icon at first login, the runtime verifies that
Explorer also rejects an independent Windows system icon with 0x80004005.
Only then does it require the native window test and a second independent
icon refusal, and its report names the missing tray. A missing
desktop, an unexpected failure or a missing control fails that job.
Use `--require-tray` to require Explorer registration in every case.

Each launch gets a temporary profile. The check saves the tray and login
preferences with the gateway off, then repeats with the gateway on in a
fresh profile. It holds the Run value in memory. Windows starts the selected
Python interpreter with the generated command’s quoted script and arguments.
An extra `-I -B -c` test driver provides the private Run value, intercepts
browser requests and selects a free loopback gateway port before running
`desktop.py`. The worker checks its actual arguments against the saved
command, verifies a quiet launch and reads the authenticated Help settings.

Both modes use the Win32 pystray window and native menu. The worker calls
the Desktop entry point twice more in the same process, each time with a
fresh lock handle. A second background launch must stay quiet. A normal
launch must request the existing interface exactly once. The check removes
only its own icon and waits for recovery without a taskbar notification,
with the gateway still in its initial state. It then tests recovery with a
running gateway by directing `TaskbarCreated` to its window. In simulated
mode it also delays notification-area availability, checks the Explorer
diagnostic and verifies the restored icon handle, tooltip and callback.
The check sends a left-click message, loads the requested interface over
HTTP and invokes pystray callbacks by native menu command ID. It pauses
the gateway, checks the icon change, switches off login, resumes the
gateway and quits with the listener active. It checks that both the gateway
and interface ports close and the icon and Desktop instance disappear.

Neither mode changes the user's Run key, signs in to Windows, restarts
Explorer, opens a real browser or checks notification-area pixels. Windows
may place the registered icon in the overflow panel. The offline regression
in `tests/desktop/test_wintray203.py` exercises the flow with Win32 and pystray
stand-ins, a real Desktop control channel and loopback HTTP.
`tests/desktop/test_wintray321.py` also covers a late taskbar, a lost notification
with the gateway on or off, and quitting during a pending retry.

Add `--simulate-proxy` to either Windows command to check system proxy
recovery during the gateway-on login. For example, run
`python packaging/verify_tray_windows.py --simulate-shell --simulate-proxy`
from the checkout. Expect `WINDOWS_TRAY_SIMULATED_PROXY_PASS` as well as
the shell result. The test uses a temporary session-only personal account,
a simulated upstream check and a real loopback listener. It reviews and
confirms the port through the local interface, verifies the active tray
menu after taskbar recreation, then disconnects that listener. It checks
the previous proxy server, absence of the original enable flag, preserved
exclusions and the ability to pause and restart the background gateway.
A second session exercises a conflicting route and confirmed recovery.
The registry and WinINet views are held in memory. The separate recovery
process uses the test journal and has no native proxy adapter. This test
does not verify changes to a Windows account or WinINet propagation.

### The VPN part of the menu

`packaging/verify_tray_vpn.py` opens the real menu and goes through connect, country, pause, **Turn on now**, the previous server,
another server, the end after an hour and disconnect, in English, Arabic, Hindi and Japanese. It also ends the application in the
middle of a pause and starts it again. It runs on machines of GitHub only and writes pictures of the open menu. The server behind
the menu is imitated by `tests/support/desk_app.py`, so nothing is connected.

| Command | Where | How an entry is chosen |
| --- | --- | --- |
| `python packaging/verify_tray_vpn.py --pictures FOLDER` | Windows with Explorer | the pointer |
| `... --panel macos` | the menu bar of macOS | System Events, as a screen reader does |
| `... --panel x11` | Xvfb, trayer, GTK 3 | the pointer opens the menu, the keyboard chooses |
| `... --panel wayland` | Sway, Waybar, AppIndicator | DBusMenu. The picture shows the icon, not the menu |

What sites see before, during and after a pause is measured with the real core and a loopback server by
`python packaging/native_checks/pause.py`, in the browser and for the entire computer, on Windows, macOS and Linux.
With `--real` it also waits for a pause of five minutes by the clock.

### Windows sign-in check

Use a disposable Windows account with Explorer, a non-portable installation
and an unused loopback gateway port. Save work before signing out.

1. In **Help**, enable the tray and **Start when I log in**. Leave the
   gateway unchecked. Apply, quit Desktop, sign out and sign back in.
2. Verify that no browser opened. Check the tray, including **Show hidden
   icons**, for the idle icon and **Start local gateway**. Run the CLI with
   `--status` for the same data folder and note the process ID and GUI URL.
3. Launch Desktop normally. Verify one browser request to that URL and
   the same process ID, gateway state and single icon. Close the page.
4. In the disposable session, restart Windows Explorer from Task Manager.
   Wait for the icon to return without interacting with Desktop. Check that
   the icon opens the same interface and the gateway state is unchanged.
5. In **Help**, enable **Start the local gateway at login**. Apply, quit
   and repeat the sign-in and checks. Expect a green icon, **Pause gateway**
   and a listener on `127.0.0.1` this time. Verify the port stays the same
   through the second launch and Explorer restart.
6. Pause and resume the gateway from the tray. Check that the listener
   closes and reopens and the icon changes accordingly. Clear **Start at
   login** and choose **Quit**. Verify that the icon and process disappear,
   both ports close and `--autostart-status` reports a disabled login item.

### Linux graphical acceptance

For the GTK backend, install the distribution's Python GObject bindings
and GTK 3 introspection data in the Python environment used by Desktop.
On Debian these are `python3-gi` and `gir1.2-gtk-3.0`. A virtual environment
needs access to those bindings. The panel must support XEmbed. When the
AppIndicator bindings are missing, Desktop tries GTK automatically.
An explicit `PYSTRAY_BACKEND` still takes precedence. On native Wayland
the GTK fallback is rejected with a diagnostic.

Run this check as an ordinary user in a disposable, headless Linux guest
with only loopback, the tray extra, GTK 3, Xvfb, trayer, dex, xdotool and
a session bus. Use a GTK-only image without AppIndicator or Ayatana for
the fallback test. Leave both display variables and `PYSTRAY_BACKEND` unset.

```sh
dbus-run-session -- python3 packaging/verify_tray_linux.py
```

The check uses a temporary home, a private X display and the actual XDG
autostart entry. It checks quiet launch with the gateway off and on, samples
the icon, opens the menu, starts and pauses the loopback listener, removes
the login entry and quits. A browser command records the URL from a left
click and the test loads the interface over HTTP. It does not launch a full
browser or exercise a display manager, Wayland or an AppIndicator panel.

### X11 sign-in check

To check the login itself, use a disposable Linux guest with only loopback,
XDM, an LXSession desktop, an XEmbed panel such as trayer and a browser.
XDM can use Xvfb for the display. Let LXSession discover the saved XDG
entry on its own. Leave Desktop out of the session startup script.

1. In **Help** enable the tray and **Start when I log in**. Leave the gateway
   unchecked, apply the change and quit Desktop. Sign out and back in via XDM.
2. Check for an idle icon, no browser window and no gateway listener.
   Choose **Open the interface** as soon as the interface is ready.
   Verify the browser opens the local Proxy Workbench page.
3. Choose **Start local gateway** and check for a green icon and a listener
   on `127.0.0.1:8899`. Choose **Pause gateway** and verify both return
   to idle. The interface should still respond.
4. Save **Start the local gateway at login** and repeat the sign-in.
   Expect a green icon and a listener immediately, with no browser window.
   Check **Open the interface** and **Pause gateway** again.
5. Turn off **Start at login** in the menu. Restart the gateway and choose
   **Quit**. Verify that the XDG entry and icon are gone and that neither
   the gateway nor the interface accepts connections.

The offline regression in `tests/desktop/test_wintray215.py` checks the startup
refresh over the Desktop control channel using a test backend. It cannot
establish that a display manager, browser or panel works.

### Wayland graphical acceptance

In a disposable, headless Linux guest with only loopback, use an ordinary
user, a writable `/dev/shm`, the tray extra, the Wayland bindings above,
Sway, Waybar and grim. From the checkout root, leave both display variables
and `PYSTRAY_BACKEND` unset and run

```sh
dbus-run-session -- python3 packaging/verify_tray_wayland.py
```

The check uses Sway's headless output with XWayland disabled. It starts
Desktop with `--platform-tray --background` before the panel, verifies the
missing watcher diagnostic and then checks the active item in Waybar's
StatusNotifier registry. It samples the panel pixels independently with
grim. It uses DBusMenu to start and pause the loopback gateway, checks the
listener and the icon change, restarts Waybar and selects **Quit**. It
requires a clean exit, removal from the registry and restoration of the
empty panel. This exercises the exported menu actions without simulating
pointer input or a graphical login. Other panels may present the icon and
menu differently.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
