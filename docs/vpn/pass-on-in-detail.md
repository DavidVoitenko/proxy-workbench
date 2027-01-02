# Pass servers and the app on
[Русский](pass-on-in-detail.ru.md)

If someone cannot reach the download page, give them the app and servers on a USB stick or over Wi-Fi. If they already have the app, they can scan the server keys from your screen.

## Put the app and servers in one file

1. Open Proxy Workbench and choose **Internet** on the left.
2. Press **All ways and settings**, then choose **Share the app**.
3. Expand **GitHub does not open?** and press **Give it without internet**.
4. Check **Which servers to give**. All working servers may already be selected. To leave out your keys, choose **Only the app, without servers**.
5. Under **Add the app for**, tick the systems you need. Leave them all blank for servers alone.
6. If only approved sites open on the other network, tick **Add the reserve: servers for restricted networks**. This appears only if you have saved public servers in reserve and allow their use.
7. Press **Make a file**. The app needs internet to download and check the installers you chose.

Press **Show in folder** to find the `.pwopen` file to copy to the stick. The password protects the keys. Give it separately, for example by phone. If the other computer has no Proxy Workbench yet, put a separate copy of the installer on the stick so the person can open the package.

Give keys only to people you trust. To take back access to your server, change its password on the server itself. The owners of public servers and proxies can see which sites you visit. Never enter passwords or use your bank through them.

## Check a file someone gave you

If the file contains only keys (not a settings backup) and they have not expired, **Check the file** adds them immediately. To look first without saving anything, run `proxy-workbench unblock handoff open FILE` in a terminal. Replace `FILE` with the path to the `.pwopen` file.

1. Open Proxy Workbench and choose **Internet** on the left.
2. Open **I was given a file**. If it is out of sight, follow steps 2 and 3 above to find it.
3. Choose the `.pwopen` file.
4. Enter the password if the sender gave you one.
5. Press **Check the file**.
6. If a list appears, check the server count and the label beside each file. If you see **origin not confirmed**, ask for a verified copy. **Save them anyway** lets you save files someone may have changed.
7. If you trust the sender and the files, press **Add the servers and save the files**.

The app saves the files without running them. Press **Show in folder** to see them. Public servers go into the reserve and need your consent before use.

## Share over the same Wi-Fi

1. On the sending computer, follow steps 1 to 6 under “Put the app and servers in one file”.
2. Connect the other device to the same private Wi-Fi or phone hotspot.
3. On the computer, press **Share over Wi-Fi**. Leave the app running.
4. On the other device, scan the QR code or open the address shown. If the browser warns about the certificate, check the address against the computer screen.
5. Enter the **Number to enter** shown on the computer.
6. Download the files you need. On Android, open `pool.pwb` in Workbench VPN with the separate **Password** for the keys.
7. On the computer, press **Stop sharing** when everyone has finished.

Up to three devices can open the page. The first has 15 minutes to join. Keep the number private. The page can also show server links that work without the file password.

## Scan the keys with an Android phone

1. On the computer, follow steps 1 to 4 under “Put the app and servers in one file”.
2. Press **Show codes (servers only)**. The codes contain only the selected keys. The installers and the extra reserve stay out.
3. In Workbench VPN on the phone, go to **More** → **My own server or proxy** → **Scan a QR code**.
4. Scan every code in the set, in any order. Use **Next** and **Previous** on the computer if there is more than one.
5. Enter the password shown on the computer.
6. Tap **Open**.
7. Review the servers before you add them.

## Add the keys from scanned text on a computer

1. On the receiving computer, save the text of each QR code on a separate line in `codes.txt`. Use one set only. The order does not matter.
2. Save the password on the first line of a separate file called `password.txt` that only you can read.
3. Open a terminal in the folder with those files.
4. Run `proxy-workbench unblock handoff join --file codes.txt --password-file password.txt`. The command adds the keys immediately and reports how many were already there.
5. Delete the temporary password file.

For codes without a password, use `proxy-workbench unblock handoff join --file codes.txt`. The computer’s **Show codes (servers only)** always sets a password.

## Give someone seven days to add the keys

1. On the sending computer, run `proxy-workbench unblock list` in a terminal.
2. Copy the ID at the start of the server’s row.
3. Run `proxy-workbench unblock handoff create ID --days 7` with that ID in place of `ID`.
4. Give the person the `.pwopen` file at the path shown. Tell them the password separately.

The seven days start when you make the file. After that, the app skips the keys but can still save the files. Keys already added keep working.

## Take the VPN component to another computer

1. On the sending computer, open a terminal while you still have internet.
2. For a Windows computer with an x64 processor, run `proxy-workbench unblock handoff create --component windows-amd64`. The app downloads Mihomo if needed.
3. Copy the resulting `.pwopen` file to the other computer.
4. There, run `proxy-workbench unblock install --file FILE` in a terminal. Replace `FILE` with the full path to the copy.

Choose the system and processor of the receiving computer. For a Mac with Apple silicon use `darwin-arm64`, for Linux on x64 use `linux-amd64`. This command packages just Mihomo. The other computer needs Proxy Workbench.

## If it did not work

- **Choose keys or an app to give.** Select a server or tick a system under **Add the app for**.
- **Too much for codes. Choose fewer keys or make a file.** Try one server at a time or press **Make a file**.
- **The password does not fit. Check it and try again.** Ask the sender to read out the four groups under **Password**. The Wi-Fi page number only opens the page.
- **The keys have expired and will not be added.** Ask the sender to make a new file.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
