# System tray on Windows and Linux

macOS has its own menu bar helper (`desktop.Tray`, a small Swift program). Windows and Linux can show an optional tray icon from `proxy_workbench.platform_tray`. The icon is off unless you turn it on.

## Turning it on

In **Help → The background layer**, select **Show the system tray icon** and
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
0.5, 1, 2, 4 and 6 seconds. If these attempts fail, the application stays open.
Check `--status` for the Explorer diagnostic. While **Help** is open, it
checks the Windows tray every five seconds and updates the message when
Explorer reconnects. Unsaved checkbox changes stay in the form. Desktop
can still recover on a later taskbar notification. You can also click
**Apply** in **Help → The background layer** to try again. Turning off
the tray or quitting cancels pending retries. Windows may put the restored icon under **Show hidden icons**.

## The icon

The first file that exists is used:

1. `--tray-icon PATH`, `PROXY_WORKBENCH_TRAY_ICON` or the stored `icon`;
2. a packaged `tray/tray-icon.png` or `tray/tray-icon.ico` (`desktop.resource_path`);
3. the existing demo asset `demo/assets/social-preview.png` in the package or `docs/assets/social-preview.png` in the source tree and Windows GUI bundle.

A non-square image is cropped to its centre square. Anything larger than 64×64 is scaled down.
The application tints the loaded icon in memory and leaves the source file
intact. Green means a running gateway, amber a check in progress, and red an
error. Errors take precedence. Idle uses the original colours. The tooltip
and menu also describe the state in text.

## The menu

The tray holds no product logic. Every few seconds it asks the running instance for `status` over the local control channel, the same one the macOS helper and a second launch use. It shows:

- the tooltip `Proxy Workbench — <headline> [<badge>]`, at most 127 UTF-16 code units;
- the menu from `desktop.tray_menu`: status lines (disabled), **Open the interface** (the default item), **Pause the check**, **Start the check**, **Start at login**, **Version … available** when there is one, and **Quit**.

**Pause gateway** stops the local listener and disconnects its clients.
**Start local gateway** opens the local listener again. These actions are
available for loopback only, with the system proxy off. They are separate
from **Pause the check** and **Start the check**, which stop the current
check and start a fresh check with the saved settings.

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

## Desktop integration

The desktop host reads the opt-in before passing the remaining arguments to the interface. On Windows and Linux it starts the backend in a background thread. The tray reports its backend, readiness and any failure through the existing desktop status channel. The tray shares the host process, so its independent PID is zero. Quitting the host stops the tray.

The Windows GUI build includes the optional backend. For a Python installation on Windows or Linux, install the extra with `python -m pip install ".[tray]"` from the checkout. The macOS application keeps its existing menu bar helper.

## Tests

`tests/test_platform_tray.py` runs offline with a fake backend and fake `pystray` and `PIL` modules. The instance is a real `ControlServer`, or a real `DesktopHost`, on a temporary local socket. No tray is drawn, no login item is touched, and nothing goes past `127.0.0.1`.

`tests/test_tray172.py` simulates the Windows backend and shell DLL. It
checks late login, taskbar recreation, updated menu actions and cancellation.
It does not restart Explorer or verify the Windows notification area visually.

### Windows graphical acceptance

Use a disposable Windows user session with Explorer and a taskbar. Install the
tray extra in the Python environment, then run from the checkout root

```powershell
python packaging/verify_tray_windows.py
```

The check requires an interactive desktop. A service session without a shell
fails the check. The default timeout is 120 seconds per launch. Use
`--timeout SECONDS` to change it. Require exit code 0 and the final line
`WINDOWS_TRAY_PASS`.

Each launch gets a clean process and temporary profile. The check stores the
Windows Run value in memory, validates the generated login command, and
passes its arguments to Desktop with the gateway off and on. It checks quiet
startup, the authenticated Help settings, the loopback listener on an
OS-assigned port, the pystray Win32 backend and the native menu labels,
states and command IDs.

The check removes only its own notification icon, sends `TaskbarCreated`
only to its own window, then checks that Explorer accepts updates again.
It sends the left-click message, records the browser request and loads the
interface over HTTP. It invokes pystray’s menu callbacks by native command
ID to control the gateway, switch off the in-memory login item and quit.
It checks that the listener, tray and Desktop close.

This check never restarts Explorer or writes the user's Run key. It does
not simulate a full Windows sign-in, move the pointer, open a real browser
or verify notification-area pixels. Windows can hide the registered icon
in the overflow panel.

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
