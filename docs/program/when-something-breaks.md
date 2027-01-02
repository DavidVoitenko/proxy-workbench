# When data or the disk fail
[Русский](when-something-breaks.ru.md)

Use this guide to restore network settings, personal marks, and databases after a crash, a full disk, or a bad update. It also shows how to check why a scan returned nothing, inspect the background layer, and open built-in hints.

## Restore computer network settings after a crash

1. Open Proxy Workbench and choose **Internet** on the left.
2. Check the warning at the top: **The computer’s network settings are not back to what they were before the connection. Sites may not open.**
3. Press **Restore the settings**. The app restores both the system proxy and DNS settings from before the connection.
4. Open a site in your browser to confirm pages load again.

If someone else changed the system proxy settings while the address of this app was still there, **Keep the current settings** appears after you press **Restore the settings**.

## Keep a connection working when the disk is full

1. Open Proxy Workbench and stay on **Internet** without closing your active connection. An active connection and search continue running even when disk writes fail.
2. Do not add keys or download components until you free space. When a download fails on a full disk, the app drops the incomplete component files so broken parts do not remain.
3. If you run a volunteer bridge and want to stop it, turn it off as usual. Stopping halts the bridge process first, even if the full disk prevents saving settings.
4. Free space on the drive with the data folder, then repeat any save or download that failed.

While the disk is full, saving settings, adding keys, or downloading components stops with a disk-space error, and the app cannot remember which connection method worked for the next run. Strangers run free servers and proxies, so do not enter passwords or open your bank through them.

## Back up and restore favorites, tags, and notes

1. Open Proxy Workbench, press **Advanced mode** at the top if **How it works** is not on the left, and choose **How it works**.
2. Scroll to **Settings Management** and find **Back up personal marks**.
3. To include notes in the backup file, tick **Include note text in the file**.
4. Press **Save marks to JSON** and store the downloaded file privately.
5. To restore marks later, press **Restore marks** and pick that JSON file.
6. Under **Fields to restore**, choose **Favorites**, **Tags**, and notes, review the preview counts, and press **Import marks**.

- **Replace conflicting local notes with those in the file**. Tick this when you want notes from the file to overwrite different local notes; the confirmation button then shows how many notes will be replaced.

Database backups leave out personal marks. The marks JSON file keeps addresses, tags, and optional notes in plain text, so do not publish or share it. Restoring merges into your lists, deletes nothing, starts no check, and accepts files smaller than 32 MiB.

## Recover addresses removed during an import

1. Open Proxy Workbench and choose **Sources** on the left.
2. Scroll to **Import a list from a file, with a preview** and press **Import history**.
3. Find an applied import that replaced a list and press **Open report**.
4. Press **Recover removed addresses**. This button appears only for an applied replace import that removed at least one address.
5. Enter **Name of a new collection**, choose **Still missing from the original** or **All available removals**, and press **Preview**.
6. Check the counts, press **Create private list**, and press **Open recovered list** to view it.

Only addresses still kept in the local database can be copied. The original list and check settings stay unchanged.

## Roll back a database update and rebind saved secrets

1. Close Proxy Workbench and open a terminal on the computer.
2. Preview the rollback into a new empty folder: `proxy-workbench backup rollback --to-data /path/to/restored`. Add `--data /path/to/data` if you use a custom data folder, or put the path to a specific backup file right after `rollback` instead of taking the newest copy.
3. Review the preview and run the same command with `--apply` to restore the verified copy into the new folder without changing the current database.
4. If secret vault references changed after a restore, create a JSON file that maps each old vault reference to its new vault reference. Put only vault references in it, never raw passwords or URLs with credentials.
5. Preview the changes with `proxy-workbench backup rebind --data /path/to/restored --mapping /path/to/map.json`.
6. Run the same command with `--apply` to rebind the references and advance their access revisions.

Rollback checks the backup checksum first and refuses to write into a folder with conflicting files. After rebinding, update each new vault entry to the revision printed in the report, otherwise the app refuses to use that access until it is updated.

## Find out why a check returned nothing and save a diagnostic file

1. Open Proxy Workbench, press **Advanced mode** at the top if **How it works** is not on the left, and choose **How it works**.
2. Scroll to **Why there is nothing to show** and press **Refresh** to see how many addresses entered and dropped at each stage of the last check, without table filters.
3. When nothing passed, read the cause and action at the top, or expand **Where addresses are lost, with an action for each reason**.
4. Expand **Health of this installation** to check **Application version**, **Database format**, **Check scope**, **Current job**, **Result lifetime**, **Server lists source**, and **Updates source**.
5. Under **Diagnostic package for a bug report**, check **File name** (default `diagnostic.json`) and press **Preview**.
6. To remove extra lines before saving, tick **Let me remove lines before saving**, edit **Package text, editable**, and press **Save**.

From a terminal, run `proxy-workbench diagnose funnel`, `proxy-workbench diagnose zero`, `proxy-workbench diagnose health`, or `proxy-workbench diagnose bundle` (writes `diagnostics/bundle.json` inside the data folder). Note that `diagnose health` in the terminal checks the app version, expected database format, and default result lifetime without an active check scope (so its scope check reports unspecified); the app shows the active check scope, database format, and download sources.

The diagnostic file replaces passwords, tokens, and authorization headers with `***`, checks the text against live secrets before saving, writes into the `diagnostics` folder inside your data folder, and sends nothing anywhere. Still inspect the preview before sharing it. To prepare a public issue draft, see [Report a problem](issue-report.md).

## Check the background layer and its journal

1. Open Proxy Workbench, press **Advanced mode** at the top if **How it works** is not on the left, and choose **How it works**.
2. Scroll to **The background layer** and press **Refresh**.
3. Check **Running instance** (process ID and address), **Data folder**, **Logs**, **Power** (battery or mains), and **Network addresses**.
4. Expand **Journal of the background layer** to read recorded events, including sleep and wake.

From a terminal, run `proxy-workbench --status` to inspect the running background instance and `proxy-workbench --print-paths` to print the data and log folders.

## Open step-by-step hints and term explanations

1. Open Proxy Workbench, press **Advanced mode** at the top, and open any page other than **Internet**, for example **Scan**.
2. In the **What would you like to do?** bar at the top, pick a task: **Compare saved results**, **Errors and export**, **Import a list**, or **Import settings**.
3. Press **Go to …** (with the page name) or **Show here** to move focus straight to the needed control, then use **Next**, **Back**, or **Finish**.
4. Press **Hide** to collapse the bar, and press **Resume guide** or **Getting started** to open it again.
5. On **Scan**, **Results**, or **Rotating Gateway**, press **?** next to a setting to read what it means, then press **Open the local guide** or **Close**.

- **Minimum anonymity**, **Anonymity judge URL (optional)** (inside **Performance and response size**), and **Check public DNSBLs** on **Scan**. Explains what the judge and DNSBL check and what they do not guarantee.
- **Anonymity** and **PAC** on **Results**. Explains the anonymity filter and browser PAC files.
- **4. Route control** under **Connection path** on **Rotating Gateway** (the hint window is titled **Active sessions**). Explains sticky sessions and that they can expire.

Turning on a judge or DNSBL sends requests or checked addresses to a third-party service, so enable them only if you trust the operator.

## If it did not work

- **Somebody changed the proxy settings, but the address of this app is still there.** Turn the proxy off in the computer’s network settings and press **Restore the settings** again. Only press **Keep the current settings** if you want to keep those settings as they are.
- **There is not enough space on the disk. Free some and try again.** Free space on the drive that holds the data folder, then repeat the download, save, or backup. An active connection stays on while you clear space.
- **None of the removed addresses are still in the local database.** Those addresses were already cleaned up and cannot be recovered from import history. Import them again from the original file or restore an earlier database backup.
- **Nothing has been measured yet, so there is no funnel to show. Start a check first.** Run a check on **Scan** first, then press **Refresh** under **Why there is nothing to show**.
- **The background layer resolves another folder than this window uses.** This window was started with a different data folder than the background layer. Close extra windows and open Proxy Workbench normally, or run `proxy-workbench --print-paths` to see which folder the background layer uses.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
