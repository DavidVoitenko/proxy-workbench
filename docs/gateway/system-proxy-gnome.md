# GNOME system proxy

## Linux desktop

Use **Gateway → Use for the whole computer** with the
[usual confirmation and recovery steps](system-proxy.md). On that page only a personal
gateway on `127.0.0.1` is eligible. The page **Internet** uses the same switch for its
connection, also through free servers once you have agreed to them. The switch starts off. Leave the GNOME
proxy turned off before starting. Do not edit the system proxy during use.

Desktop requires a regular GNOME login, the standard session bus at
`/run/user/<uid>/bus`, the default user dconf profile and the GNOME proxy
schemas. It uses PyGObject with Gio 2.0 where Python has it. The release AppImage
does not, so it calls `gsettings` and `gdbus`, which every GNOME brings along.
Without both, or with a custom profile, redirected configuration directory, other backend or
privileged account, the switch is unavailable. No administrator access
is requested. Only applications following GNOME HTTP and HTTPS settings
can use this route.

### Other desktops

The same settings exist on nearly every Linux desktop, because GTK brings them along. Firefox
follows them everywhere. Chrome, Chromium and Edge follow them where `XDG_CURRENT_DESKTOP` has one
of the names `GNOME`, `X-Cinnamon`, `Pantheon`, `Unity` or `COSMIC`, and on MATE. On KDE they read
`~/.config/kioslaverc` instead, so the app sets both places there and keeps both in one record.
Since 4.8.0 KDE needs no variable. `PROXY_WORKBENCH_SYSTEM_PROXY=0` still leaves it alone.
`packaging/linux_packages/check_desktops.py` asks real browsers under each of these names.

On XFCE, LXQt and bare window managers only Firefox follows. The page **Internet** says which
browsers go past. The page **Gateway** speaks of the whole computer, so it offers the switch only
where every browser follows.

### What changes

After approval, `DesktopOperations` reads GSettings through Gio. It verifies
writability and rejects automatic configuration, an explicit shared proxy override, active
authentication and configured SOCKS or FTP routes. It never requests proxy
usernames or passwords. It saves only explicit user overrides for mode and
the two HTTP and HTTPS host/port pairs and the shared-proxy flag.
During use, Workbench turns off the inherited option to use HTTP settings
for all protocols. On exit it resets the key if previously absent or
restores the explicit false value. Exclusions stay untouched.

The app arms its recovery process before the first change. It calls
[GSettings.delay](https://docs.gtk.org/gio/class.Settings.html#delay-apply-mode)
on the parent and then opens the
[child settings](https://docs.gtk.org/gio/method.Settings.get_child.html).
The children inherit delay mode. A single apply publishes the six fields
together. The app synchronizes the backend and checks a fresh view before
reporting the connection. There is no sequence of individual command-line
writes to the desktop. Without PyGObject the app hands the same six fields to
the dconf service in one `Change` call and then reads them back. `gsettings`
cannot tell a default value from the same value set by hand, so on exit such a
key returns to its default.

A batch commit cannot compare the old values atomically with the write.
The app checks the account, mode, permissions and fields again immediately
before applying. Another program can still race the final check. Avoid
running another proxy manager during the session.

### Recovery

Stopping, losing the gateway or an unexpected desktop exit triggers guarded
restoration. The app restores only from the exact local route in the original
scope. It resets previously absent keys. If the initial values are already
present it only retires the journal. A changed route, incomplete write or
uncertain result can leave recovery pending. Check GNOME settings in the
original account. Once the original values or the unchanged session route
are present, confirm recovery in the app. A manual retry works even with
`PROXY_WORKBENCH_SYSTEM_PROXY=0`.

A power cut ends the app and its recovery process together. As long as the record of a session
exists, `~/.config/autostart/proxy-workbench-restore-proxy.desktop` runs the same guarded restoration
once at the next login of this account and then goes. It carries no address and no password. With
**Always hide my address**, a stronger protection or **Stay offline if the connection drops** it changes
nothing, and the settings wait for the app.

### Diagnostic interface

The existing `system_proxy_gnome.Operations()` remains read-only. Its
explicit `read()` uses the `gsettings` command for a diagnostic sample.
The diagnostic and isolated adapters do not enable desktop switching.

## Explicitly isolated profile

`Operations.isolated(directory)` uses a dedicated `pwb-gnome-profile` child
of an existing private local directory. It requires a POSIX filesystem,
GLib `gsettings` and the GNOME proxy schemas. An optional `schema_dir=` selects
compiled test schemas. No administrator privileges are required. The directory
must be dedicated to this operation and controlled by the signed-in user.

This profile is for **one cooperating writer**. Only use it with processes
that read settings and never edit them. To start such a child, merge
`ops.environment()` into that child's environment only. This selects the
[GSettings backend](https://docs.gtk.org/gio/class.SettingsBackend.html)
`keyfile` and a private `XDG_CONFIG_HOME`. Changing that directory also
affects other user preferences of the child. Do not export these variables
in the desktop session. A child must actually use GSettings and the selected
backend for these settings to matter. The adapter does not enforce routing
in applications that use their own proxy configuration.

Use the existing `Switch` with `GNOME`, the isolated operations object,
and a separate private recovery directory. The ordinary confirmation,
gateway health, personal-pool and recovery requirements still apply.
The target selects manual mode with both HTTP and HTTPS pointing at
`127.0.0.1` and one port. Incompatible automatic or authenticated settings
block the operation. Explicit field omissions are preserved for restoration.

The adapter locks the profile, compares its snapshot, edits an unpublished
copy with native `gsettings` and checks the resulting fields. It rereads
the original bytes before one atomic file replacement. A failed edit never
publishes a partial HTTP/HTTPS route. A process ignoring the lock could race
the last check, so do not point this adapter at a shared desktop profile.
If another writer changes the active route, recovery stops and retains the
journal for review.

## Verification

In an isolated Debian ARM64 guest with no external network adapter, the
Desktop manager selected an authenticated personal gateway. A separate
libsoup 3 client had no proxy arguments. The GNOME resolver selected
the Workbench port and the client's connected socket matched that port.
The origin returned a unique marker through the local Mihomo SOCKS
listener. Stopping the session restored the original six values and
removed the recovery journal. Only the earlier account check was seeded.
This exercise did not change the Mac host or use the public internet.

Run `python -m unittest tests.network.test_system_proxy_linux177` for the desktop
workflow with a simulated Gio tree, session bus identity and recovery pipe.
The tests cover grouped writes, permission and mode failures, partial writes,
conflicting edits, recovery after relaunch and watcher recovery.

A disposable Debian ARM64 guest with no external network adapter ran
the real dconf service, Gio and GNOME settings schemas as an ordinary
user. The gateway readiness signal was simulated. An independent
`gsettings` process saw both loopback endpoints during use and the
original values after a normal stop. After a second owner process exited
abruptly, the watcher also restored those values, including the inherited
shared-proxy setting, and cleared the journal. This did not exercise a
graphical desktop or application traffic.

For the other adapters, run `python -m unittest tests.network.test_system_proxy_gnome136`. The diagnostic
test injects command results. The integration checks use temporary schemas
compiled with `glib-compile-schemas` and native `gsettings` on a temporary
keyfile. Without the tools, those cases are skipped. The tests cover an
empty profile, original manual routes, cancellation, exclusions, a failed
staged edit and a conflicting writer. These checks ran on macOS with GLib.
The isolated keyfile tests do not involve a desktop session.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
