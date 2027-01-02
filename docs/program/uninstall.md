# Move to another computer, or remove Proxy Workbench

[Русский](uninstall.ru.md)

Both pages are under **Internet → All ways and settings → This computer**.

## Move to another computer

1. On the old computer open **Move to another computer** and press **Make the file**.
   Your browser saves `workbench-<date>.pwopen` to the Downloads folder.
2. Write the password down. The file cannot be opened without it, and the app does not keep it.
3. On the new computer open the same page, press **Open a file from the old computer**, choose the file and type the password.
4. Answer **Is this your old computer?** With **Yes, move everything** the app takes the servers, subscriptions, settings, names, lists of sites and "My proxies" with their passwords. With **No, only the servers** it takes the servers and nothing else. Choose this if somebody else gave you the file.

The file also holds the keys of a server that the app has set up for you, so you can manage it from the new computer.

These stay on the old computer, and the page names the ones you have:

- results of checks. To take them along, [copy the data folder](storage.md#copy-a-workspace-in-desktop);
- access keys to cloud providers, because they are in the password store of the system;
- invitations for people close to you, because they lead to this computer;
- Tor and other additional programs;
- the SSH key file of your server. Copy it yourself.

Servers, subscriptions, names and lists that the new computer already has stay. The choices of the internet part, such as sites and countries, become those of the old computer. If the password store of the new computer cannot be used, your proxies go into the list of servers instead of "My proxies", and the app says so.

The app for Android opens the same file and takes the servers from it.

## Remove everything from this computer

1. Open **Remove everything from this computer** and press **Put everything back**. The app
   - disconnects and gives the internet settings back,
   - closes the access that you gave to others, also to other devices in your network,
   - gives the former DNS settings back,
   - no longer starts with the computer,
   - removes the helper for the whole computer if you allowed **Do not ask any more**.

   A tick appears only after the app has looked again and found nothing of its own. A line without a tick says what is wrong or what only you can do. For example, on a Mac you remove a DNS profile yourself in the system settings. If you let the app write its address into the settings of git, pip or npm, a fifth step takes it out again.
2. Your servers and passwords are still there. To delete them too, read what goes, tick **I understand that nothing can be brought back** and press **Delete everything and close the app**. If the helper could not be removed, deletion stops so the app and instructions stay available. Otherwise the app closes, deletes its folders and the passwords in the password store of the system, looks again and tells the open page what it has found. This cannot be taken back.
3. Delete the app itself (always remove the helper in step 1 first, including for a portable copy on Windows and on a Mac).

| System | How |
| --- | --- |
| Windows, installed | **Settings → Apps → Installed apps → Proxy Workbench → Uninstall** |
| Windows, portable copy | Delete the folder with the app |
| Mac | Drag Proxy Workbench from **Applications** to the Bin. Installed by command, it is in `~/Applications` |
| Linux, AppImage | Delete the file |
| pipx | `pipx uninstall proxy-workbench` |

The uninstaller of Windows removes the `ProxyWorkbenchHelper` service first (and stops if it cannot be removed), then does the same steps and asks whether to delete your servers, passwords and results too. **No** is chosen beforehand. A silent removal (`/VERYSILENT`) keeps them.

If you have chosen the data folder yourself, only files of the app are deleted there. Your own files stay, and the page lists them.

### On a Mac: you have only dragged the app to the Bin

macOS removes nothing but the app itself. These stay:

- the internet settings, if you were connected. No page opens now? [Fix the internet](../start/fix-internet.md);
- the login item `~/Library/LaunchAgents/com.proxy-workbench.desktop.plist`, if **Start at login** was on;
- the helper for the whole computer in `/Library/PrivilegedHelperTools/org.proxyworkbench.helper` and `/Library/LaunchDaemons/org.proxyworkbench.helper.plist`, if **Do not ask any more** was allowed (see [how to remove it](../start/remove-the-app.md#if-it-did-not-work));
- your servers, results and settings in `~/Library/Application Support/proxy-workbench`, and the folders `proxy-workbench` in `~/Library/Caches` and `~/Library/Logs`;
- `~/.proxy-workbench` with the record of your former internet and DNS settings;
- saved passwords in the keychain.

Install the app again and do the two steps above: it takes out all of these, also a login item of a copy that is gone. After that drag it to the Bin once more. Delete the folders by hand only when the internet works: `~/.proxy-workbench` is the only record of your former settings.

### What the app cannot remove

- The downloaded installer and the history of your browser.
- On a Mac, the lines with the name of the app under **System Settings → Privacy & Security** and **Login Items**. They do nothing only if the helper from **Do not ask any more** was removed in step 1 (or [by hand](../start/remove-the-app.md#if-it-did-not-work)); otherwise `launchd` can still start the helper for programs of your account.
- What your provider has already recorded.
- Servers that you gave to other people. They work until you change the password on the server itself.
- The proxy inside Telegram, if you added it. Turn it off in the settings of Telegram.
- The app on your phone.
- A rented server. It goes on costing money until you cancel it with the hosting company.
- A free Cloudflare WARP registration. It holds no name of yours. `proxy-workbench unblock warp --forget` deletes it while the app is still here.

## In a terminal

```sh
proxy-workbench unblock move --output my-computer.pwopen
proxy-workbench unblock handoff open my-computer.pwopen --keep --mine
proxy-workbench unblock undo
proxy-workbench unblock undo --everything
```

`undo` puts the settings back and keeps your data. `undo --everything` shows the paths, asks and deletes them. With `--yes` it does not ask. The exit code is 0 only when every step was confirmed.

## Give access for a day

A server that you give to somebody stays with that person until you change the password on the server itself. For a day or a week use **Share my internet** under **For experienced people** and choose **1 day**, **7 days** or **30 days**. That access ends by itself. Your computer has to stay on meanwhile.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
