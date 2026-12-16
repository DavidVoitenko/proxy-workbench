# System tray on Windows and Linux

macOS has its own menu bar helper (`desktop.Tray`, a small Swift program). Windows and Linux can show an optional tray icon from `proxy_workbench.platform_tray`. The icon is off unless you turn it on.

## Turning it on

Use one of these. They are checked in this order:

1. the command line: `python -m proxy_workbench --platform-tray [--tray-icon PATH]`;
2. the environment: `PROXY_WORKBENCH_PLATFORM_TRAY=1` and, optionally, `PROXY_WORKBENCH_TRAY_ICON=PATH`;
3. the stored choice `platform_tray` in `desktop-preferences.json` inside the data folder, written by `platform_tray.remember(layout, True, icon=PATH)`.

`--no-tray` always wins. The stored choice exists for the login item. **Start at login** runs the application with `--background` and nothing else. With the choice stored, that start shows the tray too. The login item is not changed.

## What it needs

The optional tray uses two packages.

- `pystray` draws the icon and the menu;
- `Pillow` reads the icon file.

On Linux the session also needs a display (`DISPLAY` or `WAYLAND_DISPLAY`) and a `pystray` backend that supports menus: AppIndicator or GTK. The plain X11 backend has no menu, so the tray refuses to start with it.

If something is missing, the application keeps running without an icon. `--status` and the journal (`platform_tray.unavailable`) say what is missing. The tray never claims to be running when it is not.

## The icon

No image is drawn by the application. The first file that exists is used:

1. `--tray-icon PATH`, `PROXY_WORKBENCH_TRAY_ICON` or the stored `icon`;
2. a packaged `tray/tray-icon.png` or `tray/tray-icon.ico` (`desktop.resource_path`);
3. the existing demo asset `demo/assets/social-preview.png` in the package or `docs/assets/social-preview.png` in the source tree and Windows GUI bundle.

A non-square image is cropped to its centre square. Anything larger than 64×64 is scaled down.

## The menu

The tray holds no product logic. Every few seconds it asks the running instance for `status` over the local control channel, the same one the macOS helper and a second launch use. It shows:

- the tooltip `Proxy Workbench — <headline> [<badge>]`, at most 127 characters;
- the menu from `desktop.tray_menu`: status lines (disabled), **Open the interface** (the default item), **Pause the check**, **Start the check**, **Start at login**, **Version … available** when there is one, and **Quit**.

A click sends the item's action (`activate`, `pause`, `resume`, `autostart`, `version`, `quit`) and redraws from the answer. If the instance refuses, for example *the interface is not up yet*, its own sentence appears as a disabled line under the headline. After **Quit** the icon goes away. If the instance stops answering three times in a row, the icon removes itself (`platform_tray.lost`).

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
