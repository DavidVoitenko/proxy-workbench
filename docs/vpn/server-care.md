# Look after your own server
[Русский](server-care.ru.md)

Set up a VPN on your Debian or Ubuntu server over SSH. You can see what will change before you agree, check the service later or remove the VPN.

## Give the app access to your server

1. Open Proxy Workbench and choose **Internet** on the left.
2. Press **All ways and settings**.
3. Expand **For experienced people**.
4. Choose **Set up my own server**.
5. In **Server address**, enter the address from your hosting panel.
6. In **User**, enter your SSH login. Use `root` or an account that can run `sudo` without a password.
7. In **SSH key file on this computer**, enter the path to your private key. Keep this file to yourself.

**SSH port** is `22` unless your host gave you another number. The server needs Python 3 and systemd.

No SSH key yet? Press **Create a key**. The app fills in the path. Press **Copy the command** and run it in the server console in your hosting panel as the user from step 6. This adds the public key to that account.

## Make sure this is your server

1. In your hosting panel, find the server’s Ed25519 fingerprint. If it is missing, run `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` in the server console there.
2. In a terminal on your computer, run `proxy-workbench unblock server host-key HOST`. Replace `HOST` with the server address. For a different SSH port, add `--ssh-port PORT` with your port number.
3. Compare the entire `SHA256:` fingerprint with the one from the panel. If they differ, stop and check with your host.
4. In **Server key, if you know it (ssh-ed25519 …)**, paste the verified line starting with `ssh-ed25519`. The fingerprint alone will not fit.

Without the command line, leave the server key field empty. The app will ask the server for its key and show the fingerprint with the planned changes.

## Choose how to connect

1. In **Cover site**, enter the name of a site that opens for you, or leave it blank for the app to choose. The main connection uses VLESS Reality on TCP port `443`.
2. Leave **Add a second, faster way in** checked for Hysteria 2 on UDP port `443`. Clear it if your network blocks UDP.
3. In **Your domain, if you have one**, enter a domain you already route to this server through the Cloudflare CDN. Otherwise leave it blank.

The domain adds VLESS over WebSocket on TCP port `8443`. The app uses Cloudflare addresses for the firewall rules. You set up the domain and CDN yourself. Keep the cover site separate from your domain and server address.

Changing the cover site, domain or Hysteria 2 setting on an existing server can replace its VPN keys. Other devices may need new keys.

## Review the changes and set up the VPN

1. In the same form, press **See what will change**. This reads the server over SSH without changing it.
2. Read **What will change on the server**. Look for files the app will replace, services it will restart and ports it will open.
3. Compare the fingerprint with the one in your hosting panel. Stop if they differ.
4. If you agree to the changes, press **Set up the server**. The app saves a key for each way in.
5. Press **Connect**.

If you edit the form, press **See what will change** again.

## Check whether the VPN is running

1. On the computer you used for setup, return to **Set up my own server**. The app checks the last server it set up here, even if you type another address.
2. Press **Check the server**.
3. Look for **The server works.** The app checked over SSH that the VPN service is running. Your network may still block the connection.

## Remove the VPN from a rented server

1. Return to **Set up my own server** on the same computer. Make sure the last server you set up here is the one you want. Changing the address in the form does not change which server loses its VPN.
2. Press **Remove from the server**.
3. Confirm only if everyone can stop using those keys. The prompt says **Remove everything the app installed on the server? Keys to it will stop working.**
4. Wait for **Removed from the server.** The VPN keys stay in the app, switched off.

The app removes its VPN service, files and firewall rules. The rental continues until you end it with your host.

## If it did not work

- **Could not work with the server. Check the address, user, key file and fingerprint.** Check the SSH port too. Make sure the public key belongs to the account in **User**.
- **This cover site is not suitable. Choose another large site.** Clear **Cover site** to let the app choose.
- **Something changed since the review. Look through it again and confirm.** Press **See what will change** and check the new list before you agree.
- **The server is set up, but it does not answer from here.** Allow the ports listed in the message in your hosting panel’s firewall. Then press **Connect**.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
