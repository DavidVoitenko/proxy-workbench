# Start Desktop at Windows sign-in

Open **Help → The background layer**, select **Start when I log in** and
confirm **Apply**. Leave **Start the local gateway at login** clear for a
quiet start. Selecting it allows a listener on `127.0.0.1` only. The tray
icon has a [separate setting](platform-tray.md#turning-it-on).

At sign-in, Desktop uses the selected data folder without opening the
browser or the separate API server. Launch Desktop normally with that same
folder to open the existing interface. Select **Do not start** and apply
to remove the login entry and clear the gateway choice. Portable copies
do not offer this option.

## Check the selected folder

Run the following command from the installation directory. Substitute your
own data folder, or omit `--data` and its argument for the default folder.

```powershell
.\proxy-workbench-cli.exe --data "C:\Users\Me\Мои данные" --autostart-status
```

The check reads the current user's `ProxyWorkbench` Run value and the switch
of Windows for it. If you turned the entry off in Task Manager or in
**Settings → Apps → Startup**, the app shows start at login as off. Select
**Start when I log in** and apply to allow it again. A policy of your
organization can still prevent the start.

To change the choice from the command line, replace `--autostart-status`
with `--autostart on` for a quiet start with the gateway off, or
`--autostart off` to remove it. A missing or unrecognized choice fails.
For a source installation, use `python -m proxy_workbench` in place of
the executable.

## If saving fails

- Desktop prefers the installed GUI next to the CLI, or `pythonw.exe`
  next to `python.exe` for a source installation. With only a console
  executable available, a console may appear. To update an older console
  entry, disable it and enable it again from the same installation.
- The full command, including quotes and paths, must fit in 260 UTF-16
  code units. Use shorter paths if Desktop reports that it is too long.
- If a different installation or profile owns the entry, disable it from
  that installation first. Desktop leaves unrecognized entries alone.
- If saving preferences fails, Desktop tries to restore the previous Run
  value while its own change is still present. An intervening external
  change is preserved. After a restore error or an interrupted process,
  check the status and the gateway choice again before signing out.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
