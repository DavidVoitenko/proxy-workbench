# GNOME proxy diagnostics and isolated sessions

## Linux desktop

`system_proxy_gnome.Operations()` is **read-only**. Construction and
`GNOME.target(port)` perform no settings access. An explicit `read()` on a
Linux GNOME desktop queries `gsettings` for manual HTTP and HTTPS routes,
writability, automatic configuration and authentication flags. It does
not query usernames or passwords. It rejects unsupported routes such as
shared proxy settings and configured SOCKS or FTP endpoints. Treat the
result as a diagnostic sample. Separate reads can observe different times.

`write_supported` is false and `compare_exchange` returns false without
calling a writer. The [Switch contract](system-proxy.md) requires the same
operation to compare the expected scope, flags and fields and commit the
replacement. [GSettings writability](https://docs.gtk.org/gio/method.Settings.is_writable.html)
only describes whether a key can be changed. [GSettings apply](https://docs.gtk.org/gio/method.Settings.apply.html)
commits pending edits, and the [backend tree operation](https://docs.gtk.org/gio/vfunc.SettingsBackend.write_tree.html)
takes new values without an expected prior snapshot. A private application lock
cannot coordinate with GNOME Settings or other desktop writers. The adapter
therefore provides no live desktop switch or desktop recovery action.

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

Run `python -m unittest tests.test_system_proxy_gnome136`. The diagnostic
test injects command results. The integration checks use temporary schemas
compiled with `glib-compile-schemas` and native `gsettings` on a temporary
keyfile. Without the tools, those cases are skipped. The tests cover an
empty profile, original manual routes, cancellation, exclusions, a failed
staged edit and a conflicting writer. These checks ran on macOS with GLib.
No real GNOME session, D-Bus service or desktop setting was exercised.
