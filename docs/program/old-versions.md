# Update from an older version, and go back

[По-русски](old-versions.ru.md) · [Automatic updates](auto-update.md)

Usually there is nothing to do: [the app updates itself](auto-update.md). This page is for installing a new version by hand or returning to an earlier one.

## What stays as it was

Everything that you have chosen or added since version 4.3:

- servers, keys and subscriptions, with their names, stars and the chosen server;
- the settings of the connection and its protections: hidden address, double protection, no internet when the connection is lost;
- the access that you gave to others. Their links keep working, and there is no need to send new ones;
- proxies, lists, marks, check results and schedules;
- purchased proxies and the password of that list;
- keys for your own programs;
- start at login and the icon near the clock.

New functions are off after the update, or wait until you choose them.

## Install a new version by hand

| System | What to do |
| --- | --- |
| Windows, installer | Run the new installer. It asks to close the app and installs the new version in the same folder. |
| Windows, ZIP | Unpack the new ZIP into a folder of its own and open the app there. If the old copy was [portable](portable.md), follow its instructions. |
| macOS | Quit the app and drag the new one to Applications, replacing the old one. |
| Linux, AppImage | Download the new file, allow it to run and open it. |
| Android | Open the new APK and tap **Update**. A VPN that was on comes back by itself. |
| Docker | `docker compose pull && docker compose up -d` |

**Is the old app still running?** Just open the new one. It asks the old app to close, takes its place and connects again if you were connected. The connection is interrupted for a few seconds.

**Start at login** moves to the new app as soon as you open it, even if the file has another name or lies in another folder. You can delete the old file after that. One exception: a copy from a ZIP that you open beside an installed app does not take its place.

## Go back to an earlier version

1. Turn off automatic updates: **How it works → Updates → Update automatically**. Otherwise the earlier version updates again. On Linux, and with a ZIP for Windows, turn off start at login too: it leads to the new file. You can turn it on in the earlier version afterwards.
2. Quit the app from the menu of its icon near the clock, or with the button in the app.
3. Download the release that you want from the [releases page](https://github.com/DavidVoitenko/proxy-workbench/releases) and install it in the same way as a new version.

The earlier version opens the same data. It does not show what it does not know, and it does not delete it: when you update again, the choices of the new version are still there.

The copy of your data from before an automatic update is in the `backups` folder inside the [data folder](storage.md). You usually do not need it to go back.

**On Android** an older version cannot be installed over a newer one. The system forbids it. First save everything to a file: **More → Move to another phone**. Then uninstall the app, install the earlier version and open that file in it.

## If an update was interrupted

Did the computer turn off, or did the disk fill up? Open the app as usual. Either the earlier or the new version starts, with the same data. If there is no space at all, free some and open the app again.

[What to do if the new version does not start](auto-update.md#if-something-goes-wrong).
