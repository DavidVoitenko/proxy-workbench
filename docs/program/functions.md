---
title: "All 1,470 functions"
---

<!-- Generated. Edit packaging/functions/*.json and run python packaging/functions/build.py -->

# All functions

[Русский](functions.ru.md)

Version 4.7.0 includes 1,470 functions. Everyday tasks come first, followed by advanced tools.

- For everybody: [VPN and connected devices](#simple-vpn) · [Proxies](#simple-proxies) · [The gateway and the API](#simple-gateway) · [The Android app](#simple-phone) · [The program itself](#simple-system)
- For experienced people: [VPN and connected devices](#expert-vpn) · [Proxies](#expert-proxies) · [The gateway and the API](#expert-gateway) · [The Android app](#expert-phone) · [The program itself](#expert-system)

## For everybody

<a id="simple-vpn"></a>

### VPN and connected devices

**Connection**

- [Open sites in Safari through the app](../start/safari-mac.md). Safari needs no extension: the app sets the system proxy of macOS and puts the old settings back when you disconnect. · `Internet → Connect`
- [Next-step buttons in empty states and dead ends](../start/connect.md). The first screen notes how to change the start page, and empty states and error messages show one clear next-step button. · `Internet → first screen, empty states and error messages`
- [Connect without a personal key](../vpn/connection-control.md). The app looks for a working connection and asks before using other people's servers.
- [Avoid other people's servers](../vpn/connection-control.md). The search uses only your servers, proxies and methods that need no server.
- [Reuse a connection on a familiar network](../vpn/connection-control.md). The app remembers which method worked on this network and tries it again.
- [Resume connecting after Wi-Fi sign-in](../vpn/connection-control.md). The search resumes once the network stops showing its sign-in page.
- [Recover after sleep or a network change](../vpn/internet-connection.md). The program checks available routes again. Reconnecting may take time. · `Internet → Connect`
- [Disconnect and restore normal internet access](../vpn/connection-control.md). The computer returns to its previous network settings.
- [Connect when the computer starts](../vpn/connection-control.md). After sign-in the app starts and attempts to restore the connection.
- [Check connection status and data usage](../vpn/connection-control.md). See how long the session has lasted and how much data moved in each direction.
- [Monitor live transfer speeds](../vpn/connection-control.md). The main screen shows the current download and upload rates.
- [View the connection event log](../vpn/connection-control.md). See when servers changed and what interrupted the connection.
- [Restore network settings after a crash](../start/it-does-not-work.md). If a crash left a proxy enabled, restore the previous settings or keep the current ones.
- [Connect the browser alongside another VPN](../vpn/connection-control.md). When a VPN is already active, use browser proxy settings instead of a second system tunnel.
- Connect for the first time without downloading Mihomo separately. Packaged Windows, Mac and Linux builds use the verified component included with the app.
- [Resume the connection on app restart](../vpn/connection-control.md). If you closed the app with the system proxy connected, it tries to reconnect next time.
- [Switch to a personal server when available](../vpn/connection-control.md). If a new key opens your required sites, the app can use it in place of a public server.
- [The browser through the VPN on any Linux desktop](../start/free-vpn-linux.md). Connect points the browser at the VPN on GNOME, KDE, Cinnamon, MATE, XFCE and other desktops. If a browser does not follow, the page says so and opens a separate window of it through the VPN.
- [Get the internet back on Linux after a power cut](../start/free-vpn-linux.md). If the computer lost its power with the VPN on, the previous proxy settings come back at the next login, before the app is opened.
- [Connect only the browser with the extension](../start/extension.md). One button in Chrome, Edge, Brave, Opera or Firefox: a checked free proxy, your own proxy or your gateway. For a computer on which programs cannot be installed. A ready archive is on the website.
- [Go on when a server falls silent](../start/connect.md). Notices the silence and changes to another server of the list in about four seconds.
- [A spare server at hand](../vpn/internet-connection.md). When the server falls silent, the app changes in about three seconds to a spare one that is known to work.
- [Open the first page sooner on a slow line](../vpn/server-lists.md). The servers that are already on the computer go first, and the lists are read after connecting.
- [Only this site or tab in the browser extension](../start/extension.md). Routes only the current site (or a single tab in Firefox) through the proxy, warning that other traffic goes directly.
- [Quick site groups in the browser extension](../start/extension.md). Adds preset domain groups for video, AI services and social media in one click.
- Stay on a working public server without jumping. When a connection moves to another public server, it stays there while that server works. It returns only to your own server, a favourite, a pair with one of them or an order you set yourself.
- [Show one connection button](look-and-reading.md). Simple view keeps safety warnings visible. Choose Full view to bring the settings back. · `Internet → Simple view`
- [Remember which hosting companies pass in your network](../vpn/server-lists.md). The next search begins with servers of the companies that opened pages in this very network. The counts stay on the device, and no server is left out. · `Runs by itself: Internet → Connect; on Android → Connect`
- [Pause the VPN for 5, 15 or 60 minutes](../start/connect.md). Sites open directly, and then the same server takes over by itself. If you hide your address, the app asks first. · `Internet → Pause; menu of the icon next to the clock → Pause`
- [Turn the VPN off in an hour](../start/connect.md). The VPN works as usual and ends by itself. The end can be cancelled. · `Internet → Pause → Turn off completely in an hour`
- [See what you have changed and go back to the usual settings](everyday-help.md). Shows only what differs from the usual settings, takes it back one by one or together and leaves the protection alone. · `Internet → All ways and settings → What you have changed`
- [See how long the connection lasted](everyday-help.md). After a disconnection it names the time, the checked country and the amount of data. The numbers stay in memory. · `Internet, after Disconnect`

**Double protection**

- [Find a server pair in different countries](../vpn/double-protection.md). The app looks for two servers with no apparent common owner and tests the route through both.
- [Choose entry and exit countries](../vpn/double-protection.md). Set the first server's country and the country that websites see.
- [Switch to another server pair](../vpn/double-protection.md). The app takes a tested backup pair or searches for a new one.
- [Maintain double protection after a failure](../vpn/double-protection.md). If a pair fails, the app seeks a replacement without dropping to a single server on its own.
- [Require Tor for the connection](../vpn/double-protection.md). If Tor stops, the connection stays closed until Tor returns.
- [Hide sites from the owner of a server through Cloudflare](../vpn/double-protection.md). Traffic goes through a server and then through Cloudflare: the owner does not see the sites and Cloudflare does not see your address.

**Devices at home**

- [Connect a TV or console through the computer](../phone/other-devices.md). Use the proxy address and port for videos and downloads while games may connect directly.
- [Find connection options for a TV without proxy settings](../phone/other-devices.md). The guide explains when screen mirroring or a router can help, including options for Xbox.
- [Approve access for a new device](../phone/other-devices.md). Check the device address, approve or decline its request and reconsider a previous denial.
- [See which devices use the connection](../phone/other-devices.md). The list shows allowed devices, their addresses and connection status.
- [Disconnect one home device](../phone/other-devices.md). Revoke one device's access while keeping other devices connected.
- [Stop sharing with all home devices](../phone/other-devices.md). The app closes the sharing port and forgets approved devices.
- [Save WireGuard settings for a router](../phone/other-devices.md). Turn a compatible personal key into a router file for home use without the computer.
- [Prepare a server list for OpenClash](../phone/other-devices.md). The file includes compatible working servers so the router can switch between them.
- [Give the VPN to the whole home](../start/home-gateway.md). A small Linux computer becomes the gateway of a console, a TV and an iPhone. Nothing is installed on them.
- [Get the numbers for a console, a TV and a phone](../start/home-gateway.md). One command prints the addresses for your network and the steps for PlayStation, Xbox, Switch, Apple TV, iPhone, Android and Windows.
- [Choose what happens at home when the VPN drops](../start/home-gateway.md). By default the devices stay offline, or you let them go directly.
- [Change the server of the whole home when it drops](../start/home-gateway.md). When the server falls silent, the gateway changes to another one. Nothing has to be changed on the devices.
- [Keep the TV online when the VPN of the home drops](../start/home-gateway.md). While no server works the chosen devices go directly, and all others stay closed.
- [Switch on kids mode for devices of the home](../start/home-gateway.md). Sites for adults from a public list are closed for the chosen devices. It is a help and not a guarantee.
- [See fewer ads on the TV and other devices of the home](../start/home-gateway.md). The gateway refuses the names of ads and trackers for all devices at once.
- [See which way each device of the home went](../start/home-gateway.md). A command lists the addresses of the last ten minutes: through the VPN, directly or refused. It holds no sites.
- [Check on the device itself whether it uses the VPN of the home](../start/home-gateway.md). A page on the address of the container names the country or says what is missing.
- [“VPN is working” card on the home gateway page](../start/home-gateway.md). Shows a green TV checkmark sign and three check steps once the browser reaches the gateway and its DNS.
- [Check local device discovery](../vpn/nearby-devices.md). With the whole computer on the VPN, run a scan on a trusted network to investigate missing Chromecast or AirPlay devices, printers and cameras. · `Internet → All ways and settings → Can I see my home devices?`
- [Control local network access](../vpn/nearby-devices.md). You can allow local discovery outside the VPN until you disconnect or block local access. DNS protection stays in place. · `Internet → All ways and settings → Can I see my home devices?`
- [Install the TV app from your computer](../start/android-tv.md). Find an Android TV, Google TV or Fire TV device and confirm APK installation. Local discovery and transfer bypass the VPN with your permission. · `Internet → All ways and settings → Connect a phone, a TV, a console or a router → TV and console → Android TV, Google TV or Fire TV → Find a TV → Install on the TV`
- [Share your VPN with a console from Windows 11](../start/xbox.md). Use Windows 11 24H2 or later with a whole-computer VPN and the kill switch on. Set DNS manually on the console. · `Internet → All ways and settings → Connect a phone, a TV, a console or a router → TV and console → Share VPN over Wi-Fi`
- [Open one port of the home computer by invitation](../start/home-pc-remote.md). Make an invitation to the screen, files or a game and paste it on the other computer. Only the chosen port is open, the access closes by itself at the hour you set, and you see who is connected. Your home has to be reachable from outside. · `Internet → All ways and settings → Home computer from another city`
- [Go online through your home while travelling](../start/home-exit.md). The app checks whether your home can be reached from outside, explains the reason in plain words, opens a port, gives each of your devices a QR code and shows which of them are online. · `Internet → All ways and settings → For experienced people → Exit through your home while travelling → Check my home network`
- [Go online through your home without an open port on the router](../start/home-exit.md). If the provider gives your home no address of its own, the computer and the phone find each other through a meeting point and then talk directly. When the address of the home changes, the code stays the same. The meeting point learns the addresses of both sides but does not see the traffic. · `Internet → All ways and settings → For experienced people → Exit through your home while travelling → Check my home network → Check this way`
- [Find out on the way why your home does not answer](../start/home-exit.md). The app tells apart a home that is off, a network that lets no UDP through or cannot meet your home, and a meeting point that does not answer. · `Internet → All ways and settings → Family and friends → A home that does not answer → Find out why`
- [Invite a friend to Minecraft from the window](../start/minecraft-with-friend.md). Your friend pastes one message, and your world shows up in the game by itself. Only the port of the game is open, and the access closes at the hour you set. Both computers need Proxy Workbench. · `Internet → All ways and settings → Games → Invite a friend to Minecraft`
- [Any TV or console through the computer](../start/tv-through-computer.md). A TV, a PlayStation, an Xbox or a Switch goes online through the VPN of your Mac or Windows computer, games and voice included. Type four numbers into it, the router stays as it was. When the VPN breaks, the internet on the device closes too. · `Internet → All ways and settings → Connect a phone, a TV, a console or a router → TV and console → Any TV or console through this computer`

**Access for others**

- [Use a friend's internet connection](../vpn/access-for-others.md). Paste an invitation to connect through someone you trust.
- [Share your internet with family or friends](../vpn/access-for-others.md). Guests can go online through your computer using your IP while it is on. · `Internet → All ways and settings → With other people → Share internet with someone close → See what will change → Start sharing → Copy invitation`
- [Grant access for a limited time](uninstall.md). Access expires automatically after one, seven or thirty days. · `Internet → All ways and settings → With other people → Share internet with someone close → For how many days`
- [Limit guest count and traffic](../vpn/access-for-others.md). Set a guest count and a daily data allowance before sharing. · `Internet → All ways and settings → With other people → Share internet with someone close → Traffic per day, MB and Number of people`
- [Check data usage by guest](../vpn/access-for-others.md). The guest list shows how much data each person has used. · `Internet → All ways and settings → With other people → Share internet with someone close`
- [Revoke one guest's invitation](../vpn/access-for-others.md). The selected guest loses access while everyone else can stay connected. · `Internet → All ways and settings → With other people → Share internet with someone close → guest row → Turn off`
- [Replace a revoked guest invitation](../vpn/access-for-others.md). Give a freed place to another person with a new invitation. · `Internet → All ways and settings → With other people → Share internet with someone close → Invite somebody new`
- [Stop sharing internet with guests](../vpn/access-for-others.md). End access for all invited guests at once. · `Internet → All ways and settings → With other people → Share internet with someone close → Stop sharing`
- [Share a server with someone close to you](../start/family.md). Share the link or QR code privately. On the computer and on Android you can review what will be added and undo it within ten minutes. · `Internet → All ways and settings → Family and friends`
- [Invite family members individually](../start/family.md). Share your connection first. Each guest has separate limits and an expiry date. The last change of limits can be taken back. · `Internet → All ways and settings → Family and friends → Give a server or send a replacement`
- [Prepare a request for help](../start/family.md). Review a short report without addresses or keys and choose who to share it with. · `Internet → All ways and settings → Family and friends → Ask for help`
- [Share results over home Wi-Fi](../start/family.md). Two devices, for example a phone and a computer, pass each other servers that worked today. The exchange by code stays in the home network, outside the VPN, and needs your consent. · `Internet → All ways and settings → Family and friends → Hand over free servers on home Wi-Fi`
- [Move everyone to a new server address at once](../start/family.md). One signed message changes the address for all guests. It holds no keys, and only those with access can open it. No new invitations are needed, and the old address can be brought back. · `Internet → All ways and settings → Family and friends → Give a server or send a replacement → Make a message with the new address`
- [See guests and limits on a phone or tablet](../start/family.md). A page opened with a code shows one device in the home network the traffic, term and limits of the guests. Limits can be changed and brought back. The page has no keys. · `Internet → All ways and settings → Family and friends → Give a server or send a replacement → Show the guests on a phone or tablet`
- [Share your internet with someone close without an open port](../vpn/access-for-others.md). When the provider lets nobody in from outside, your guest and your computer find each other through a meeting point. You can enter one of your own. · `Internet → All ways and settings → With other people → Share internet with someone close → Without an open port: through a meeting point`

**Protection from strangers’ servers**

- [Review protection on the current connection](../vpn/strangers-servers.md). See which checks ran, when they ran and whether someone could impersonate the server.
- [Block unencrypted web pages and mail](../vpn/strangers-servers.md). The app blocks common unencrypted services on known ports when using other people's servers.
- [Open the secure version of a blocked page](../vpn/strangers-servers.md). The warning page lets you try opening the site over HTTPS.
- [Temporarily allow an unencrypted site](../vpn/strangers-servers.md). The exception covers the site and its subdomains until disconnection.
- [Detect a server that substitutes websites](../vpn/strangers-servers.md). The app checks certificates and excludes a public server when tampering is confirmed.
- [Choose a fallback if your server fails](../vpn/strangers-servers.md). Wait for your server, allow a public one once or save permission for future use.

**Protected DNS**

- [Enable encrypted DNS on the computer](../vpn/protected-dns.md). Encrypt domain lookups separately from the VPN even without a key.
- [Check encrypted DNS status](../vpn/protected-dns.md). See whether the settings took effect or another app changed them.

**Keys and subscriptions**

- [Connect with a VPN key](../vpn/keys-and-subscriptions.md). Paste a VLESS, Trojan or Shadowsocks link to test the server and connect.
- [Save multiple keys without connecting](../vpn/keys-and-subscriptions.md). The app parses pasted lines, skips duplicates and flags errors.
- [Choose a WireGuard .conf file on the Internet tab](../start/wireguard-linux-window.md). Choose or drop a .conf file, review the country and server address without keys, and connect. · `Internet → I have a .conf or .ovpn file`
- [Open an OpenVPN file (.ovpn)](../start/i-have-a-key.md). Choose the file from work, studies or another VPN, review the country and address, enter the name and the password if asked, and connect. Programs named in the file are never started. · `Internet → I have a .conf or .ovpn file`
- [Open server links by a click](../start/i-have-a-key.md). Once you allow it, a server link from a chat or a site opens in the program. It shows the server and asks before it adds anything. · `Internet → All ways and settings → Open server links in this app`
- [Load servers from a subscription](../vpn/keys-and-subscriptions.md). One link adds a server list that the app refreshes later.
- [Check subscription expiry and usage](../vpn/keys-and-subscriptions.md). When the provider supplies them, see data usage, allowance and expiry date.
- [Refresh subscription servers manually](../vpn/keys-and-subscriptions.md). Fetch the latest list without waiting for the next update.
- [Remove a subscription and its servers](../vpn/keys-and-subscriptions.md). The app removes the subscription URL and keys obtained from it.
- [Find a server by name](../vpn/keys-and-subscriptions.md). Filter a list of ten or more servers by part of a name.
- [Test one or all servers](../vpn/keys-and-subscriptions.md). See which servers respond and how long each takes.
- [Rename a saved server](../vpn/keys-and-subscriptions.md). The server list shows the name you choose.
- [Temporarily exclude a server from selection](../vpn/keys-and-subscriptions.md). The key stays in the list and can be enabled again.
- [Pin the connection to a server](../vpn/keys-and-subscriptions.md). Pick a specific server and return to automatic selection later.
- [Remove a saved server](../vpn/keys-and-subscriptions.md). The app removes the selected key from the computer.
- [Remove all failed servers](../vpn/keys-and-subscriptions.md). Remove all servers that failed their last check in one go.
- [Refresh server subscriptions automatically](../vpn/keys-and-subscriptions.md). While connected, the app refreshes server lists that are due for an update.
- [Read a server QR code on a computer](../start/i-have-a-key.md). If your browser can read QR codes, open, paste or drop an image up to 8 MB, or allow camera access. · `Internet → Add a server → Read a server QR code`
- [See which version of another app has opened a page with our key](../phone/device-bundle.md). Once a week and before a release, keys of an own server are checked in v2rayNG, sing-box, Hiddify, Xray and Mihomo. The version and the date stand beside the app. · `Internet → All ways and settings → Connect a phone, a TV, a console or a router → Choose another app; proxy-workbench vpn-compat --apps`

**Ways around blocks**

- [Open a website without a server](../vpn/ways-around-blocks.md). The app tries to get past name-based filtering while leaving your IP visible.
- [Connect Telegram without your own server](../vpn/ways-around-blocks.md). A local proxy link provides access to Telegram while the app runs.
- [Get a Cloudflare WARP key](../vpn/ways-around-blocks.md). After you accept the terms the app registers your computer, finds a working WARP endpoint and saves the key.
- [Download and verify Tor in the app](../vpn/tor-and-warp.md). The app can download and verify Tor ahead of time for use on restricted networks.
- [Allow automatic Tor downloads during connection search](../vpn/tor-and-warp.md). If faster methods fail, the app can download Tor when missing and connect through it.
- [Find Tor bridges for your network](../vpn/tor-and-warp.md). The app requests suitable bridges and tries different ways to reach Tor.
- [Try WARP during automatic connection](../vpn/tor-and-warp.md). Once you accept the Cloudflare terms, automatic search includes WARP unless you require IP hiding.

**Passing on without internet**

- [Bundle the app and servers into one file](../vpn/pass-on-in-detail.md). A .pwopen file can contain installers for selected systems and password-protected keys.
- [Share a reserve for restricted networks](../vpn/pass-on-in-detail.md). Include previously found backup servers for restricted networks in the package.
- [Transfer the app and servers over Wi-Fi](../vpn/pass-on-in-detail.md). A temporary page with a code lets devices on the same network get files without a USB drive.
- [Send keys in a series of QR codes](../vpn/pass-on-in-detail.md). The app splits a password-protected set of keys into codes to scan from the screen.
- [Check a received file before importing](../vpn/pass-on-in-detail.md). Review contents, expired keys and files of unverified origin before saving.
- [Import servers and files from a package](../vpn/pass-on-in-detail.md). After checking the package, add its keys and save the received files locally.

**Moving and removing**

- [Move your connection to another computer](uninstall.md). A password-protected file transfers servers, subscriptions, site lists, settings and accessible personal proxies.
- [Restore settings from an old computer](uninstall.md). A full import adds the saved data and applies your old connection settings.
- [Import only servers from a transfer](uninstall.md). Import servers without taking someone else's subscriptions and settings.
- [Restore computer settings before uninstalling](uninstall.md). The app stops sharing, restores network and startup settings and checks the result while preserving saved data.
- [Review what will be deleted from the computer](uninstall.md). Review the data size, affected files and what will remain before confirming.
- [Erase servers, passwords and results](uninstall.md). After confirmation the app closes, removes its data and reports anything left behind.
- [Find out how to uninstall the app](uninstall.md). Instructions match your installation type and identify any manual cleanup still needed.

**Rules of the connection**

- [Connect the browser and most apps](../vpn/connection-rules.md). Apps that follow the system proxy settings use the connection.
- [Enable VPN for the whole computer](../vpn/linux-server.md). With system approval the VPN also covers apps that ignore proxy settings.
- [Route all sites through the connection](../vpn/connection-rules.md). The rule covers all sites in apps that use the connection.
- [Route only listed sites through the connection](../vpn/connection-rules.md). Other sites open directly from your own address.
- [Open selected sites directly](../vpn/connection-rules.md). A bank or work site sees your regular address while other sites use the connection.
- [Let selected apps bypass the VPN](../vpn/internet-connection.md). On supported systems apps selected by their executable connect directly.
- [Require specific sites to be reachable](../vpn/connection-rules.md). The search accepts only methods that open all required sites, up to eight at once.
- [Always hide your IP address](../vpn/connection-rules.md). Automatic search skips serverless methods that expose your IP address.
- [Block internet access if the connection drops](../vpn/linux-server.md). Covered apps cannot switch to direct access when the server is lost.
- [Get the connection back after a fault, a sleep or a power cut](../vpn/when-it-breaks.md). The app replaces a crashed component or a silent server by itself and puts the old internet settings back after a fault.
- [Get notified when the connection drops](../vpn/internet-connection.md). The computer reports connection loss and recovery even when the page is closed.
- [Block ads and tracking](../vpn/internet-connection.md). While connected the app blocks requests to domains on a blocklist.
- [Save your server's data allowance](../vpn/connection-rules.md). The app can use a direct bypass when the site needs no server.
- [Block internet access while searching for a server](../vpn/connection-truth.md). With permanent IP hiding enabled the browser stays offline even if no server is found.
- [Hide your IP from torrent peers](../vpn/connection-truth.md). For one session the app requires a personal server, whole-computer VPN and a kill switch.
- [Keep work sites on another VPN](../vpn/connection-truth.md). When another VPN is detected, exclude work sites from the browser proxy.
- [Check for partial protection after restart](../vpn/connection-truth.md). A notification warns when only the browser reconnected and whole-computer protection still needs approval.
- [Connect the whole computer without a question each time](../start/whole-computer.md). The permission of the system is given once. Then the VPN for all programs turns on without a question, also after a restart.
- [Take the permission back and be asked every time](../start/whole-computer.md). A button removes the helper from the computer. “Remove everything from this computer” and uninstalling on Windows do the same.
- [Assign different exit countries to websites](../vpn/site-country.md). Choose up to four countries for up to 20 sites and their subdomains. If you also pin a server for a site, both rules must select the same available server or the site will stay closed. · `Internet → All ways and settings → Choose which sites go through the connection → Open a site from a country`
- [Send only the marked programs through the VPN](../start/whole-computer.md). On Windows and Linux the programs of your list use the VPN, and all others go directly.
- [Stop only the marked programs when the connection drops](../start/whole-computer.md). When no server works, the programs of the list lose the connection and the rest of the internet goes on.
- [Begin with the servers that have opened the site](../vpn/connection-rules.md). For the sites you need the app remembers the servers that worked and tries them first. The list stays on your computer.
- [Choose ready-made site rules](../start/whole-computer.md). Review which sites and subdomains use the VPN and which can see your address with your consent. Your rules take priority. · `Internet → All ways and settings → Choose which sites go through the connection → Ready-made site rules`
- [Compare two paths to required sites](../vpn/network-modes.md). Automatic selection remembers which of two servers replied first for each of up to eight required sites. · `Internet → All ways and settings → Choose which sites go through the connection → More settings → Two paths`
- [Find the better way for each new site](../vpn/network-modes.md). When you first open a site, the app compares the direct way and the VPN, remembers the better one for 6 hours and shows it in the list of ways. · `Internet → All ways and settings → Choose which sites go through the connection → The better way for each new site`

**Invitations of devices**

- [Activate and verify an invitation on a device](../phone/device-invite.md). The recipient can verify the profile and import it into a compatible app.
- [Check the connection after invitation activation](../phone/device-invite.md). The recipient can see and refresh the check summary without downloading the profile again.

**Check of the connection**

- [Control the VPN from the system tray](../vpn/internet-connection.md). With the page closed, check status, connect, switch servers or disconnect.
- [Measure connection speed and latency](../vpn/speed-and-cleanliness.md). Measure download and upload speeds with or without the VPN.
- [Check your IP address reputation](../vpn/speed-and-cleanliness.md). See the country, provider, network type, VPN indicators and blocklist matches.
- [Check for IP and DNS leaks](../vpn/speed-and-cleanliness.md). The test checks for bypasses via DNS, IPv6 or WebRTC in this browser.
- [Repeat the test on another server](../vpn/speed-and-cleanliness.md). After switching servers the app checks speed, IP reputation and leaks again.
- [Find out why a website fails](../vpn/connection-checks.md). The app tests the address, shows the likely cause and suggests what to try.
- [Open a blocked site through a server](../vpn/connection-checks.md). After diagnosis, make the site a requirement and find a connection that opens it.
- [Recheck your required sites](../vpn/connection-checks.md). If a site stops opening, the app retests it and switches servers when possible.
- [Check whether ChatGPT accepts your IP](../vpn/connection-checks.md). Test ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney and Mistral directly or through the connection.
- [Understand an AI service rejection](../vpn/connection-checks.md). Results distinguish country restrictions, IP rejection, human verification and service outages.
- [Find one connection for multiple AI services](../vpn/connection-checks.md). The app looks for one exit for all selected services and tries to keep its address stable.
- [Verify that a selected server hides your IP](../vpn/connection-truth.md). After manual selection the app compares direct and server IPs and reports when the result is inconclusive.
- [Test a server for games and calls](../vpn/connection-truth.md). UDP probes check whether the current server carries game and call traffic.
- [Find a server for games and calls](../vpn/connection-truth.md). Switch to the first tested server that passes UDP traffic.
- Avoid server changes during calls. During a game or call the app postpones switching to a faster server.
- [Detect an incorrect computer clock](../vpn/connection-truth.md). If checks confirm a clock error, open date and time settings and resume the search.
- [Check IP, time zone and WebRTC in the extension](../start/extension.md). Shows browser time zone and languages, checks external IP and local WebRTC addresses on click and toggles WebRTC restriction.
- [Test streaming through the current server](../vpn/network-modes.md). Downloads up to 8 MB in up to 15 seconds. Open Details to see the speed and longest pause. · `Internet → Speed and cleanliness → Check video`
- [Check any active VPN](../vpn/trust-and-checks.md). With your consent, checks visible IPv4 and IPv6 addresses, DNS and certificates. Command-line checks may run outside the VPN. · `Internet → Speed and cleanliness → Check any VPN / proxy-workbench diagnose vpn-check --yes`
- [Compare a site failure with OONI measurements](../vpn/certificate-errors.md). Open public measurements from the site check result. OONI receives the domain only if you open the link. · `Internet → Why does this site not open? → OONI`

**Proxies and free servers**

- [Connect through a purchased proxy](../proxies/own-proxies.md). Paste the provider's details and the app will try to identify the protocol if omitted.
- [Connect using a previously saved proxy](../vpn/free-servers.md). Use one or all entries from My proxies with their saved credentials.
- [Find free proxies for a site](../vpn/free-servers.md). The app checks public lists and connects through a proxy that opens the requested site.
- [Reuse previously tested proxies](../vpn/free-servers.md). Use working addresses from the previous search.
- [Copy working proxies to another app](../vpn/free-servers.md). Copy addresses and optionally include usernames and passwords for your own proxies.
- [Clear discovered free proxies](../vpn/free-servers.md). Clear the search results while keeping your own proxies.
- [Add public servers to the list](../vpn/free-servers.md). After you accept the risk the app looks for servers shared by others.
- [Remove all public servers](../vpn/free-servers.md). Remove public servers while keeping personal keys.
- [Withdraw permission to use public servers](../vpn/free-servers.md). Automatic search stops using other people's servers and proxies.

**Networks with limits**

- [Check for an allowlist on this network](../vpn/networks-with-limits.md). The test checks whether only approved websites are accessible.
- [Prepare backup servers before restrictions start](../vpn/networks-with-limits.md). The app saves working public servers in advance and refreshes the reserve.
- [Test a network using a shared task](../vpn/networks-with-limits.md). The app runs the test in the received link and prepares a reply for the sender.
- [Resume a normal connection when restrictions end](../vpn/networks-with-limits.md). When restrictions end, the app tests your sites via one server and can switch away from the chain.
- [Reduce checks on a weak connection](../vpn/network-modes.md). The app waits longer for replies, checks less often and postpones refreshing backup servers. · `Internet → All ways and settings → Choose which sites go through the connection → More settings → Weak connection`
- [Find servers on a strict network](../vpn/network-modes.md). With standard protection, the search is limited to connections that resemble web traffic on ports 443 and 80. · `Internet → All ways and settings → Choose which sites go through the connection → More settings → Strict network`

**Countries and servers**

- [Connect through a chosen country](../vpn/vpn-countries.md). Search by name or country code to find a server with a verified exit there.
- [Compare available countries by latency](../vpn/vpn-countries.md). The list distinguishes verified locations from advertised ones and shows response times.
- [Choose a country by speed](../vpn/vpn-countries.md). The search drops the country restriction and looks for a fast server.
- [Try more servers in the chosen country](../vpn/vpn-countries.md). If the first search fails, the app checks another batch of servers.
- [Open a country page with up to 50 servers](../start/choose-country.md). You see how fast each server answers and when it was checked. Change to any, give it a star, switch it off or find more without interrupting the connection.
- [Exclude countries from automatic selection](../vpn/internet-connection.md). The app skips excluded countries and switches servers if it discovers the location later.
- [Try a favourite server first](../vpn/vpn-countries.md). The star keeps the server's priority when the list refreshes.
- [Switch servers within a country](../vpn/vpn-countries.md). Choose another tested server from the current country's list.
- [Change IP by switching servers](../vpn/connection-control.md). The app selects another available server taking previous choices into account.
- [Begin with countries where ChatGPT, Claude, Gemini and Copilot open](../start/ai-services.md). When you need such a service, the app first tries the countries where it has opened lately.
- [Public report on free servers and proxies](../vpn/server-lists.md). See how long servers last, how often proxies forge sites and how often a connection works.
- [Remember server quality by hour of day](../vpn/site-fit.md). Keeps bounded local memory by hour (up to 14 days) and changes only check order without removing servers or overriding your choice, favourites, refusals or protection.
- [See how the server country was determined](../start/check-connection.md). Server details show the source of the country and the last check time when known. · `Internet → My servers / Countries`
- [Return to the previous server](../start/connect.md). For two minutes after a change you can go back. The app checks that the server answers and fits your protection. · `Internet → Return to the previous server; menu of the icon next to the clock`
- [Choose one of the last countries](../start/connect.md). The list stays on this computer and is erased with one button. · `Internet → Country → Last countries; menu of the icon next to the clock → Country`

**Phones**

- [Set up Workbench VPN on Android](../phone/phones-from-the-computer.md). The computer shows an app installation code followed by codes for your servers and available reserve.
- [Send a personal server to an iPhone](../phone/phones-from-the-computer.md). Scan a code to open a temporary page for installing a compatible app and adding the server.
- [Connect an iPhone through free servers](../phone/phones-from-the-computer.md). The phone gets a public server list that refreshes while the computer is on.
- [Set up home Wi-Fi and a proxy on an iPhone with one profile](../start/phone-iphone.md). Keep the computer on and connected to the same network. Direct fallback requires your consent. Replace or remove the profile to revoke it. Apps that ignore proxies may connect directly. · `Internet → Phone and other devices → iPhone and Apple TV → Home Wi-Fi`
- [Connect several iPhones through one computer](../phone/other-devices.md). Each additional phone gets its own code while other devices remain connected.
- [Send keys to a chosen app](../phone/phones-from-the-computer.md). The app prepares a QR code, link or file and flags incompatible servers.
- [Install the Android app by cable](../start/phone-android.md). A card leads through four steps, picks the file for the processor of the phone and installs the app.
- [Check the file before the installation by cable](../start/phone-android.md). The app compares the SHA-256 and the signature of the project. It does not install a file signed by somebody else.
- [Choose an iPhone app on the web or in Telegram](../start/iphone-telegram.md). We have no app of our own in the App Store. Install the free sing-box app and add our profile or use the built-in VPN. The page also offers Karing, Hiddify, Clash Mi and Happ. We are not responsible for third-party servers. · `Website → /iphone.html or the Telegram Mini App`
- [Add an iPhone profile that switches servers automatically](../start/iphone-auto-switch.md). The main profile includes up to 48 servers. Files are also available by country. Use iphone.json for sing-box or iphone.yaml for Clash Mi. Under “iPhone and Apple TV” you can scan the sing-box code or copy the link for a Mac. · `Website → /iphone.html → All countries`
- [Choose how groups of sites connect on iPhone](../start/iphone-auto-switch.md). In sing-box 1.14 and Clash Mi you can pick a country per site group, filter trackers or turn on double protection. Direct connections reveal your IP to those sites. Double protection suspends these exceptions. · `Website → /iphone.html → All countries → Profile with controls`
- [Check your connection from an iPhone](../start/iphone-auto-switch.md). Turn on the VPN in the app, then select “Check VPN” on the page. Cloudflare sees your IP address. The page shows the country and, on a repeat check, tells you whether your address changed. · `Website → /iphone.html → Check VPN`
- [Use the built-in iPhone VPN without the App Store](../start/iphone-built-in-vpn.md). Install the unsigned VPN Gate profile for L2TP/IPsec. Select a server and update the profile manually. Traffic may bypass the VPN if it disconnects. We are not responsible for these servers. · `Website → /iphone.html#builtin`
- [Get an iPhone profile in Telegram](../start/iphone-telegram.md). In @ProxyWorkbenchBot, choose a country and open the link or show a QR code to another device. A mini app inside Telegram shows the setup steps. · `Telegram → @ProxyWorkbenchBot → /start`
- [Add a shortcut to the iPhone or iPad Home Screen](../start/iphone-home-screen.md). The Home Screen icon opens a page where you can run a shortcut you set up. A separate app starts the VPN. You can choose to save the country and time of your last check on the device. · `Safari → /my.html → Add to Home Screen`

**Trusted networks**

- [Turn the VPN on in unfamiliar networks](../vpn/internet-connection.md). In a café, a hotel or an airport the VPN on a laptop turns itself on, and the computer says so.
- [Mark a network as mine](../vpn/internet-connection.md). One button at home or at work, and the VPN does not turn itself on in this network.
- [Turn the VPN off again at home](../vpn/internet-connection.md). A VPN that has turned itself on ends in your own network. One that you turned on stays.

**Diagnosis of the VPN**

- [Fix internet after a VPN](../start/fix-internet.md). Inspects leftover proxy, PAC, DNS, route, adapter, service and startup entries after any VPN and offers safe reversible fixes.
- [Explain a Windows VPN error code](../start/fix-internet.md). Explains common Windows VPN error codes (628, 691, 720, 789, 806, 809, 868) offline and lists what to check.
- [Spot another VPN or proxy before connecting](../vpn/network-modes.md). The app checks local settings and suggests where to look for another connection. · `Internet → Home screen before connecting`
- [Understand a certificate error](../vpn/certificate-errors.md). Suggests when to check the clock, expiry date, site name or possible certificate replacement. · `Internet → All ways and settings → Find out why a site does not open`
- [Check a server before a game](../vpn/game-mode.md). Test whether UDP gets through and how NAT maps your port. You can look for a more suitable server. · `Internet → All ways and settings → Games → Check NAT`
- [Compare ping before and after connecting](../vpn/game-mode.md). See latency, jitter and packet loss. A direct test reveals your IP and requires your permission. · `Internet → All ways and settings → Games → Measure ping`
- [Keep the same server in Game mode](../vpn/game-mode.md). Game mode keeps you on the same server. If it stops responding, you can wait, switch servers or disconnect. Drop protection stays in effect. · `Internet → All ways and settings → Games → Game mode`
- [Allow Minecraft to connect directly](../vpn/game-mode.md). Once you confirm, the game bypasses the VPN and the server sees your IP. Stronger protection takes priority. · `Internet → All ways and settings → Games → Minecraft direct rule`
- [Find a connection method for this network](../vpn/network-modes.md). With your permission, the app contacts servers and encrypted DNS directly and opens the site through the server being tested. You can use the suggestion once or forget it. · `Internet → All ways and settings → Choose which sites go through the connection → More settings → Find a way through this network`
- [Encrypt DNS queries inside the VPN](../vpn/protected-dns.md). Choose and test a DNS resolver for the VPN or restore the default. System DNS settings stay the same. · `Internet → All ways and settings → Protect site addresses (encrypted DNS)`
- [See what the app opens behind different filters](../vpn/server-lists.md). A table on the website shows six kinds of networks: free servers, a server of your own and no server at all. It is a check in a laboratory, not in a real network. · `Website → What works by operator → What opens which network`
- [Check which sites open right now](../vpn/site-fit.md). One button checks YouTube, Telegram, Instagram, ChatGPT, eight more services and your own sites. For a closed site you can look for another server, and the present connection goes on until it is found. · `Internet → What opens`
- [Learn what to repair first](../start/it-does-not-work.md). One press looks at the internet, date and time, the network, another VPN, servers, the connection, free space and the version, and gives one button for what to begin with. The report for a letter has no addresses or names. · `Internet → All ways and settings → Is everything all right?`
- [Sign in to hotel Wi-Fi in a separate window](../start/hotel-wifi.md). A separate window of Chrome, Chromium or Edge lets out only the sign-in page of this network and the check address. After the sign-in it closes by itself and the connection goes on; after ten minutes at the latest. · `Internet → All ways and settings → Is everything all right? → Sign in to hotel or cafe Wi-Fi`
- [See the programs that go past the VPN](../start/it-does-not-work.md). Shows once the names of programs of your account that have a connection past the VPN right now. No sites, no administrator password, and nothing is saved. · `Internet → All ways and settings → Is everything all right? → Programs past the VPN`
- [Learn whether the network or the servers are to blame](everyday-help.md). When no server was found, the program looks into the signed list: whether the servers answered the robots of the project. · `Internet, below “Not yet”`
- [Check whether free servers are working now](manual.en.md). The status page and /status in the Telegram bot show one of three states from GitHub robot runs, the last seven days, which services open, the newest version and troubleshooting steps. Missing data is never shown as an outage. · `Website → /status.html · Telegram bot → /status`

**Export and import of settings**

- [Import rules from SwitchyOmega, ZeroOmega and AutoProxy](../start/extension.md). Reads .bak backups and AutoProxy lists with a preview and skipped-line report without erasing existing rules.

**Countries and free servers**

- [Try a shortlist of public servers first](../vpn/server-lists.md). If you allow public servers, the app can start with locally saved servers and the signed reliable.txt list. Connection time depends on the network. · `Internet → Connect`
- [A server for what you do: video, calls, games or AI](../vpn/test-call.md). Compares the servers of the connection and takes the one that suits: a fast one for video, a steady one for calls and games, one with open services for AI. The choice stays when the server changes. · `Internet → What for`
- [A faster server when a download is slow](../vpn/test-call.md). If a download stays slow, compares your server with three spare ones and offers a faster one. Not during calls and games. Changes nothing by itself unless you allow it. · `Internet, the line below What for`

**Games and calls**

- [Decide what to do when the game server goes silent](../start/connect.md). The reason and three buttons are on the first page: switch server, keep waiting or disconnect. Until then the internet stays closed. · `Internet, while game mode is on`
- [A trial call in ten seconds](../vpn/test-call.md). Sends as much as a voice takes through the server and says whether it passes cleanly, with gaps or not at all. No real call with an account is made. · `Internet → Speed and cleanliness → Trial call`
- [Check Telegram, WhatsApp, Discord and Zoom in the window](../vpn/test-call.md). Looks whether the apps answer through your server and whether the data of calls gets through. If not, offers a server through which everything passes. · `Internet → Speed and cleanliness → Apps for calls`

<a id="simple-proxies"></a>

### Proxies

**Diagnosis of checks**

- [Explain a check stage by stage](../proxies/check-explanation.md). See at which step an attempt stopped.
- [Review results for each service](guide.md). A matrix shows successes and latency for each address and service pair.
- [Find missing and failed checks](guide.md). The table keeps problematic address and service pairs.
- [Distinguish a service outage from proxy failure](guide.md). Comparison with other services helps identify a shared outage.
- [Inspect failures for a single service](guide.md). Filter checks from all pages by outcome and failure reason.
- [Save service diagnostics as CSV](guide.md). The file contains service numbers and counts without addresses.

**Import of lists**

- [Detect protocols for addresses without a scheme](../start/check-my-list.md). The app tries HTTP, SOCKS4 and SOCKS5 for these entries.
- [Export row rejection reasons](guide.md). The CSV contains row numbers and reason codes without addresses.
- [Load addresses from a text file](../start/check-my-list.md). You can open or drop TXT and LIST files into the window.
- [Correct an address before import](guide.md). The corrected row is rechecked without changing the original file.
- [Find duplicates and errors in a file](guide.md). You can filter problematic rows by rejection reason.
- [Find a previous import report](guide.md). Find an import by list, status or batch ID.
- [Map columns during import](../proxies/proxy-sources.md). You can assign meanings to ambiguous table headings.
- [Append a file to a collection](../proxies/proxy-sources.md). New addresses are added while earlier entries stay in place.
- [Check your own password-free list](../start/check-my-list.md). Paste one address per line and check them against your site.
- [Preview a list before importing](guide.md). See usable rows, errors and duplicates in TXT, URI, CSV and JSON.
- [Replace a collection from a file](guide.md). After confirmation the list contains the imported addresses.
- [Recover addresses removed by replacement](guide.md). Addresses still in the database go into a separate private collection.

**History and comparison**

- [Find differences from a baseline proxy](guide.md). Compare latency and success rates and hide identical rows.
- [Compare two export reports](../proxies/proxy-results.md). See which figures changed between exports.
- [Compare two to five proxies](guide.md). Review recorded measurements for selected addresses side by side.
- [Download check history without addresses](guide.md). The CSV contains time, outcome, latency and error category.
- [Browse the check history of one proxy](guide.md). Review up to 200 comparable measurements filtered by outcome.
- [Compare two series of address checks](guide.md). Compare recent and earlier checks by success and latency.
- [Compare quality with the previous period](guide.md). See how many addresses recovered or stopped working.
- [Track changes for individual addresses](guide.md). Find new failures and latency increases between adjacent periods.
- [Download a summary of address changes](guide.md). The CSV contains filtered totals by group.
- [Find causes and periods of failure](guide.md). See how many addresses were affected and when failures occurred.
- [Track check quality over time](guide.md). Review the current profile and network over a day, week or 30 days.

**Sources**

- [Check whether a feed is already listed](../development/source-proposal.md). You can detect a duplicate URL without downloading the feed.
- [Draft a feed suggestion](../development/source-proposal.md). The draft includes the URL, format and feed reading results.
- [Collect addresses from 93 feeds](guide.md). All supported feeds in the built-in catalogue are enabled.
- [Collect addresses without checking them](guide.md). Unique addresses are saved for later checks.
- [Add newly published feeds](../proxies/proxy-sources.md). You can add feeds published since your installed version came out.
- [Disable public feed downloads](../start/check-my-list.md). Previously collected addresses stay available without new public downloads.
- [Preview a feed before adding it](../proxies/proxy-sources.md). You can test reachability and parsing without adding proxies to the database.
- [Remove feeds with no working addresses](../proxies/proxy-sources.md). Feeds with no working proxies among at least 20 addresses in the last export are removed.
- [Collect proxies from 13 feeds](guide.md). The quick set reduces collection time.
- [Review each feed download](../proxies/proxy-sources.md). See rejected and blocked lines and working addresses by feed.
- [Restore the built-in feed list](../proxies/proxy-sources.md). The editor is repopulated with built-in feeds.
- [Find a feed in the catalogue](../proxies/proxy-sources.md). You can search by publisher, name, format, protocol and status.
- [Choose a preset feed set](../proxies/proxy-sources.md). You can enable feeds for one protocol or purpose together.
- [See what was verified about a feed](../proxies/proxy-sources.md). You can distinguish a site response from format and freshness checks.
- [Check feed access terms](../proxies/proxy-sources.md). See the provider terms, review date and original link.
- [Choose individual feeds to collect](../proxies/proxy-sources.md). You decide which feeds supply addresses.
- [Update the built-in feed catalogue](../proxies/proxy-sources.md). The app identifies new, changed and retired entries.
- [Add your own feed by URL](../proxies/proxy-sources.md). The app will collect addresses from the specified feed.
- [Find proxy lists that stopped being updated](../proxies/proxy-sources.md). The catalog shows for how many days a list has not changed. The ones that stopped can be shown alone and switched off with one button. The program switches nothing off by itself. · `Sources → Source catalog → Switch off the ones that stopped`

**Collections**

- [Add addresses to a chosen collection](guide.md). Pasted entries are added only to the open list.
- [Save collection comparison totals](guide.md). The CSV shows matches and differences before and after searching.
- [Create a separate proxy collection](../proxies/proxy-results.md). Keep your list separate from the public database.
- [Find an address or port in a collection](guide.md). Search covers every page of the list.
- [Compare two collections](guide.md). See matches and differences by protocol, address and port.
- [Remove an address from one collection](guide.md). Other lists containing this address stay intact.
- [Check just one collection](../proxies/proxy-results.md). Only the selected list is checked.
- [Build a collection from selected rows](guide.md). Save selections across pages to a new or existing list.
- [Find unique and shared addresses](guide.md). See which entries also occur in other collections.

**Personal connections**

- [Assign an address to a browser profile](../proxies/own-proxies.md). Each profile gets a persistent local port.
- [Connect an app through your own proxy](../proxies/personal.md). A personal gateway provides a local address for using a tested proxy.
- [Reduce personal proxy traffic](../proxies/personal.md). Enable traffic savings for the gateway session.
- [Rotate your own IP on a timer](../proxies/own-proxies.md). The app cycles through your working servers.
- [Change the proxy of a browser profile](../proxies/own-proxies.md). The local port and profile accounts stay in place when switching servers.
- [Open a browser with an assigned proxy](../proxies/own-proxies.md). Chrome, Chromium or Edge opens with a separate profile folder.

**Settings of a check**

- [Retry each service check](../proxies/check-proxies-against-website.md). Set the attempt count for each service.
- [Choose how thoroughly to check proxies](../proxies/proxy-check-settings.md). Preset modes adjust check settings for the task.
- [Validate settings without sending requests](../proxies/proxy-check-settings.md). See form issues and estimated requests per address.
- [Save settings for the next check](../proxies/proxy-check-settings.md). Reuse the form settings on the next run.
- [Set the required success rate](guide.md). Each service must meet the required fraction of successful attempts.
- [Learn that the network answers for every address](../proxies/check-services.md). A Wi-Fi page, a VPN or an antivirus can answer instead of any address. The program notices it before a large check, does not trust the quick filter and says what may help. · `Scan → Find and check`
- [Choose how many proxies to find on the simple Check page](manual.en.md). Pick 20, 50 or 100 addresses next to the country without opening More settings. Export status appears inside the filters dialog. · `Check → How many to find; Proxies → Save the file`
- [Turn on the offered eco mode on a smaller computer](manual.en.md). On a smaller computer or on battery, the Check page offers in one line to lower parallel checks without switching automatically. · `Check → Turn on eco mode`

**Search for proxies**

- [Search all enabled lists](../start/find-free-proxies.md). The search covers more sources when the first results fall short.
- [Copy the addresses found](../start/find-free-proxies.md). You can paste one address per line into another app.
- [Find a set number of working addresses](../start/check-my-list.md). The search stops when it reaches your target.
- [Find proxies from selected countries](guide.md). You can select several countries or an entire region.
- [Limit latency for qualifying proxies](guide.md). Addresses above your median latency limit are filtered out.
- [Find working free proxies](../start/find-free-proxies.md). You get a list of addresses for your task.
- [Skip data centre proxies](../proxies/proxy-check-settings.md). The local provider database helps exclude hosting networks in advance.
- [Choose a proxy protocol to check](guide.md). You can limit the search to HTTP, HTTPS, SOCKS4 or SOCKS5.
- [Find proxies for data collection](../proxies/proxy-check-settings.md). The preset configures checks for a large list.
- [Find proxies for your site](../start/find-free-proxies.md). The list includes addresses that can reach your site.

**Notes and marks**

- [Fill only empty notes](../proxies/proxy-results.md). Keep existing notes when editing in bulk.
- [Review result action history](guide.md). Find recent actions by date, name and status.
- [Write a note about a proxy](guide.md). A comment stays with the address.
- [Find addresses by personal marks](guide.md). Combine favourite status, exact tag and note text.
- [Add proxies to favourites](guide.md). Mark one or several addresses as favourites.
- [Tag selected addresses](guide.md). Use your own labels to group proxies by purpose.
- [Undo an action after reviewing changes](guide.md). See affected fields and address counts before undoing an action.

**Saved views**

- [Compare two saved views](guide.md). See shared addresses, setting differences and latencies across pages.
- [Duplicate a saved view](guide.md). Edit a copy while keeping the original settings.
- [Save a view comparison as CSV](guide.md). The summary contains figures without addresses or names.
- [Delete an unused table view](guide.md). Results and collections remain intact.
- [Update a view from the current table](guide.md). Review changed filters and columns before saving.
- [Find and apply a saved view](guide.md). Find a view by name, country, tag or collection.
- [Rename a saved table view](guide.md). A new name helps locate the settings.
- [Save table filters and columns](guide.md). Save table settings under your own name.

**Providers**

- [Refresh multiple accounts together](../proxies/provider-adapters.md). Refresh only the connections you selected.
- [Review provider refresh schedules](../proxies/provider-adapters.md). See which accounts are due and when they can be refreshed.
- [Connect proxies from Proxy-Cheap](../proxies/provider-adapters.md). Import active HTTP, HTTPS and SOCKS5 entries with login details.
- [Schedule account refreshes](../proxies/provider-adapters.md). Choose a refresh interval for one connection.
- [Refresh IPRoyal Datacenter from a file](../proxies/iproyal.md). The app reads the local provider export on each refresh.
- [Connect Decodo Residential proxies](../proxies/provider-adapters.md). Import a selected login, its HTTPS gateway and traffic readings.
- [Connect Webshare Dedicated proxies](../proxies/webshare-dedicated.md). The selected dedicated plan is managed separately from the main list.
- [Review feed changes before applying them](../proxies/provider-adapters.md). See which entries will disappear and whose login details changed.
- [Refresh all overdue provider lists](../proxies/provider-adapters.md). The app selects accounts whose refresh is overdue.
- [Connect an Oxylabs dedicated list](../proxies/oxylabs.md). Import one Dedicated Datacenter Enterprise list by its ID.
- [Preview a provider list before connecting](../proxies/provider-adapters.md). Review new, changed and skipped records before importing.
- [Refresh a connected account’s proxies](../proxies/provider-adapters.md). A manual refresh retrieves the selected provider’s current list.
- [Disconnect an account and keep proxies](../proxies/personal.md). Saved proxies become manually managed entries.
- [Resume a provider download](../proxies/provider-adapters.md). Resume from a saved page after the required wait.
- [Retry failed account refreshes](../proxies/provider-adapters.md). Skip lists that already refreshed successfully.
- [Connect IPRoyal Residential proxies](../proxies/iproyal.md). Choose HTTP or SOCKS5 for subaccounts with traffic remaining.
- [Connect proxies from Proxy-Seller](../proxies/provider-adapters.md). Refresh active entries with an HTTP port through the provider API.
- [Stop a batch provider refresh](../proxies/provider-adapters.md). Stop refreshing the remaining accounts.
- [Connect your Webshare list](../proxies/provider-adapters.md). Load direct proxies from the default Webshare plan.

**Check of a purchase**

- [Assess whether a batch meets the order](../proxies/purchase-history.md). The review considers result age, failures and conflicting observations.
- [Compare usage with the order allowance](../proxies/purchase-history.md). Review recorded bytes and any excess over the stated allowance.
- [Draft a proxy provider claim](../proxies/purchase-claim.md). Order details and checks form a letter requesting review, replacement or a refund.
- [Check the exit country of purchased proxies](../proxies/purchase-history.md). The recorded exit country is compared with the expected one.
- [Track the refund deadline](../proxies/purchase-history.md). The open report shows time left to review the batch.
- [Check purchased IPs against personal exclusions](../proxies/purchase-history.md). See which endpoints match blocked IPs or networks.
- [Save a purchase report with check history](../proxies/purchase-history.md). Include the time and result of each check in JSON.
- [Check the network type of purchased proxies](../proxies/purchase-history.md). Compare the endpoint network type with the order.
- [Find purchased proxies in the public database](../proxies/purchase-history.md). Match protocol, host and port without new connections.
- [Review proxies before renewal](../proxies/purchase-history.md). Review recent successes and repeated failures for expiring entries.
- [Find proxies to recheck before the refund deadline](../proxies/purchase-history.md). Recommendations account for the refund deadline and remaining traffic.
- [Review a purchased batch of proxies](../proxies/purchase-history.md). A report by import and check dates shows working, unstable and untested entries.

**Check of a site**

- [Check for text on a page](../proxies/check-proxies-against-website.md). A marker helps distinguish the expected page from a placeholder.
- [Check your own site URL](../proxies/check-proxies-against-website.md). See which proxies reach your HTTP or HTTPS page.

**Check of your own proxies**

- [Check site status and response text](../proxies/personal.md). Require an HTTP status and a phrase in the reply through your own proxy.
- [Limit the check frequency per address](../proxies/personal.md). Skip recently checked entries for a set number of minutes.
- [Determine your proxy’s exit country](../proxies/personal.md). The app looks up the exit country locally using an HTTPS echo response.
- [Discard a saved check queue](../proxies/personal.md). Remove the remaining plan without starting requests.
- [Find gaps in check history](../proxies/personal-history.md). See typical intervals, the longest gap and gaps over an hour.
- [Review results across check profiles](../proxies/personal-history.md). See the latest result for each profile on one proxy.
- [Check whether a proxy accepts the password](../proxies/personal.md). Login failure is shown separately from site unavailability.
- [Check only new proxy entries](../proxies/personal.md). Skip every proxy that has already been tested.
- [Recheck only outdated results](../proxies/personal.md). Set a maximum age and check entries without a fresh result for the profile.
- [Find consecutive personal proxy failures](../proxies/personal-history.md). Trace failures until the next successful check.
- [Preview the check queue](../proxies/personal.md). Review addresses, planned checks and reasons for skipping entries.
- [Save a personal proxy check profile](../proxies/personal.md). Reuse the site URL and check criteria.
- [Find proxies that passed a site check](../proxies/personal.md). Select and export entries that passed the chosen profile.
- [Load saved check criteria](../proxies/personal.md). The app fills in the form and waits for you to start.
- [Keep a check queue across restarts](../proxies/personal.md). Resume checks for persistent storage after restarting the app.
- [Resume an unfinished personal proxy check](../proxies/personal.md). Return to entries left unchecked in the queue.
- [Assess personal proxy stability](../proxies/personal-history.md). See first observation, last success and success rate.
- [Select stable personal proxies](../proxies/personal.md). The filter uses the last week of history and requires recent success.
- [Check personal proxies against a site](../proxies/personal.md). Test all entries or just the selected rows.
- [Check your own proxy for forged websites](../start/check-my-list.md). A tick of its own turns this check on for proxies you have bought. Without it nothing additional goes through them.

**Results**

- [Restore previously excluded addresses](../proxies/proxy-results.md). Addresses become available for results and export again.
- [Block selected proxies](../proxies/proxy-results.md). Exclude selected addresses from further checks.
- [Cancel pending address rechecks](../proxies/proxy-results.md). Checks that have not started are removed from the queue.
- [Choose result table columns](../proxies/proxy-results.md). Keep only relevant measurements on screen.
- [Copy addresses from results](manual.en.md). Copy one page or a custom selection.
- [Inspect connection attempts for a service](guide.md). Filter the measurement’s attempts by service and outcome.
- [Hide addresses from results and exports](../proxies/proxy-results.md). Excluded rows remain in the database and collections.
- [Jump to a results page](guide.md). Go directly to a page in a large table.
- [Select matching addresses across all pages](guide.md). Act on the page, selected rows or every matching result.
- [Compare rankings across pages](guide.md). Pin one result to compare its score with another.
- [Recheck selected results](../proxies/proxy-results.md). Refresh measurements for chosen rows only.
- [Refine a selection before a batch action](guide.md). Keep or remove selections across pages by address or port.
- [Understand a proxy’s ranking](guide.md). See how quality, history and sources affect the rank.
- [Rank proxies by a chosen measure](guide.md). Sort by quality, latency, stability, survival or download speed.
- [Assess proxy stability from past results](../proxies/result-stability.md). The card explains the rating using recorded observations.
- [Browse results by freshness and status](guide.md). See fresh and expired results, errors, rule rejections and undated records.
- [View measurements for each proxy](manual.en.md). Each row shows latency, variation, success rate, speed and age.
- [Forecast when saved checks expire](guide.md). See how many results remain current in 5, 15 and 60 minutes.
- [One page from many countries](../proxies/page-from-countries.md). Compare prices and see where a page opens. Save the table as CSV or JSON.
- [Watch prices and availability](../proxies/page-from-countries.md). The app checks the page hourly, keeps the history and tells you when the page itself changes.
- [Save the found proxies as a file for your program](../proxies/export-formats.md). A ready file for 3proxy, Squid, nginx, Glider, Xray, ProxyChains, Surge, Quantumult X, Playwright, Prometheus, ZeroOmega, curl, Telegram or Markdown. You see how many proxies are in it and why the others are not. An empty file lets nothing out directly. · `Proxies → Filters and export → For another program`

**Your own proxies**

- [Add proxies with a username and password](../proxies/personal.md). Keep different logins on the same address as separate records.
- [Specify the field order in a list](../proxies/personal-import.md). Parse rows with ambiguous column headings.
- [Delete personal proxies and their passwords](../proxies/personal.md). Remove selected entries and saved passwords from storage.
- [Edit details for several proxies](../proxies/personal.md). Set the provider, note, expiry and traffic limit for several entries at once.
- [Keep proxies in an encrypted file](../proxies/personal.md). A passphrase protects addresses, notes and passwords.
- [Load a mixed list of personal proxies](../proxies/personal-import.md). Review and add a TXT, LIST, CSV, TSV or JSON file.
- [Find errors in proxy login details](../proxies/personal.md). Review duplicates, rejected rows and password conflicts before saving.
- [Import a Proxy-Seller or Proxy-Cheap export](../proxies/personal-import.md). Load active proxies from saved JSON without connecting the account.
- [Parse proxies from a provider message](../proxies/personal-import.md). The app recognises blocks with labelled host, port and login details.
- [Lock the encrypted proxy file](../proxies/personal.md). Reopening the file requires the passphrase.
- [Change the password for several proxies](../proxies/personal.md). Selected entries get a new password while keeping their usernames.
- [Remember a selection of personal proxies](../proxies/personal.md). Restore saved selections for later use.
- [Find subnets shared by providers](../proxies/personal.md). A warning identifies overlaps between suppliers.
- [Find working or expiring proxies](../proxies/personal.md). Filter personal proxies by provider, status or approaching expiry.
- [Look up personal proxy subnets and ASNs](../proxies/personal.md). See the endpoint network and its weekly success rate.
- [Store proxy passwords in the system vault](../proxies/personal.md). The system vault keeps login details between sessions.
- [Use proxies for the current session only](../proxies/personal.md). Temporary records disappear when you quit the app.
- [Delete a saved proxy selection](../proxies/personal.md). The stored selection is removed while the entries remain.

**Services**

- [Find proxies that work across several services](guide.md). One address must pass the selected service checks.
- [Find a service by check type](../proxies/check-services.md). Search by name, site, category or what the check establishes.
- [Estimate requests to selected services](../proxies/check-services.md). See requests per pass and the response size limit.
- [Check which AI services let a proxy in](../start/ai-services.md). ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney and Mistral, each on its own.
- [Check the Cloudflare diagnostics page](../proxies/check-services.md). The app looks for the IP field in the Cloudflare response.
- [Delete a custom service set](../proxies/check-services.md). Remove a custom set from the catalogue.
- [Check access to the Discord API](../proxies/check-services.md). The response must contain the Discord gateway address.
- [Check whether well-known sites open](../proxies/check-services.md). GitHub, Wikipedia, Telegram, Signal, Reddit, Instagram, TikTok, X, Bing and DuckDuckGo, each on its own.
- [Check the Google test endpoint](../proxies/check-services.md). The check expects an empty response with status 204.
- [See when a service check passes](../proxies/check-services.md). The card shows requests, success criteria and limitations.
- [Check the Microsoft sign-in service](../proxies/check-services.md). The public service description must include an authorisation endpoint.
- [Check access to the OpenAI API](../proxies/check-services.md). The expected rejection of a request without a key confirms that the API responds.
- [Apply a preset service set](../proxies/check-services.md). Use preset check criteria for a specific task.
- [Check access to the Steam store](../proxies/check-services.md). The check expects status 200 from the storefront.
- [Check YouTube connectivity](../proxies/check-services.md). A 204 response confirms access to the test endpoint without testing playback.
- [Ready checks for WhatsApp and LinkedIn](../proxies/check-services.md). Two ready checks open the home pages of WhatsApp and LinkedIn through a proxy. An opened page does not prove that calls work. · `Scan → Service catalog`

**Speed and clean address**

- [Select anonymous or elite proxies](guide.md). Exclude transparent proxies or require the elite level.
- [Show only addresses confirmed clean](../vpn/speed-and-cleanliness.md). Hide addresses with unknown or poor reputation.
- [Keep proxies reaching five megabits per second](../vpn/speed-and-cleanliness.md). The page keeps addresses reaching at least 5 Mbps.
- [Measure speed and reputation of found proxies](../vpn/speed-and-cleanliness.md). See download speed and blocklist status for addresses on the page.
- [Apply speed and reputation requirements during search](../proxies/proxy-check-settings.md). Found addresses are tested against the selected requirements.

**Comparison of providers**

- [Anonymise a provider comparison report](../proxies/provider-report.md). Share an HTML report without provider or site names.
- [Compare providers using check history](../proxies/provider-comparison.md). Compare success, latency and exit countries for two to five providers on one profile.
- [Save a provider comparison as HTML](../proxies/provider-comparison.md). Open the comparison with provider names as a separate file.
- [Estimate the cost per successful check](../proxies/provider-comparison.md). The app applies the price per gigabyte to measured response bodies.

**Countries**

- [Choose proxy country or exit country](guide.md). Match the endpoint country, exit country or either one.
- [Download a country summary](guide.md). The CSV contains only country codes and totals.
- [Filter results by country](guide.md). Keep addresses from the selected countries across pages.
- [Compare results across countries](guide.md). See fresh, expired, rejected and failed measurements by country.
- [Choose how to handle unknown countries](guide.md). Hide, include or flag unverified addresses for measurement.
- [Download country and provider databases](guide.md). Look up an address’s country and network locally.

**Filters of the results**

- [Filter results by anonymity level](../proxies/proxy-results.md). Show proxies that hide your IP or just elite proxies.
- [Find out why the export is empty](guide.md). The diagnostic shows which conditions excluded addresses.
- [Filter failures by cause](../proxies/proxy-results.md). Isolate connection, login, blocking, rate limit or server errors.
- [Find responses with a hash mismatch](../proxies/integrity.md). The filter shows checks with an unexpected SHA-256.
- [View results from one collection](../proxies/proxy-results.md). See measurements for the selected list.
- [Select proxies by network type](guide.md). Select mobile, residential, ISP or hosting addresses.
- [Filter results by success rate](../proxies/proxy-results.md). Compare selections under different success requirements.
- [Filter results by latency](../proxies/proxy-results.md). Set a limit in milliseconds or select responses under 300 ms.
- [Show proxies using a selected protocol](../proxies/proxy-results.md). Limit the table to HTTP, HTTPS, SOCKS4 or SOCKS5.
- [Find a proxy in results](../proxies/proxy-results.md). Find a row without paging through the table.
- [Find IPs confirmed clean](../proxies/proxy-results.md). See saved results with a confirmed clean IP status.
- [Find addresses with measured speed](../proxies/proxy-results.md). Keep rows with a download speed measurement.
- [Keep only stable proxies](../proxies/result-stability.md). Filter using recorded observations without new requests.
- [Limit the number of displayed results](../proxies/proxy-results.md). Keep a set number of top-ranked rows.
- [Undo result filter changes](guide.md). Return to the previous tab and page of the same snapshot.

**Progress of a check**

- [Scan addresses already collected](guide.md). Check saved addresses without downloading new feeds.
- [Estimate time remaining for a check](../proxies/proxy-check-settings.md). See the check rate, progress and estimated time left.
- [Recheck the entire database](guide.md). All addresses for the current profile are checked again.
- [Watch individual addresses being checked](../proxies/proxy-check-settings.md). The feed displays latency and status for each address.
- [Read the check log](../proxies/proxy-check-settings.md). Follow check progress through the app’s messages.
- [Recheck only passing addresses](guide.md). Refresh the working list without testing the entire database.
- [Resume interrupted feed collection](../automation/resume-collection.md). With unchanged settings completed feeds can be skipped.
- [Stop and resume a check](guide.md). Completed measurements are kept when you resume.
- [Check proxies as feeds download](guide.md). Checks begin before all feeds finish downloading.
- [Keep the working list up to date](../proxies/check-proxies-against-website.md). The app rechecks and refreshes the export at the chosen minute interval.

**Integrity of an answer**

- [Find responses differing from the reference](../proxies/integrity.md). Identify responses where the contents differ.
- [Find proxies returning the unchanged control file](../proxies/integrity.md). See proxies whose latest check matched the reference.
- [Find incomplete reference checks](../proxies/integrity.md). Find checks where integrity could not be confirmed.
- [Drop proxies that forge websites](../start/check-my-list.md). During the check a proxy shows the certificates of two well-known sites. When they are false, it goes to “Did not pass”.

**Free proxies**

- [Add a tested proxy to Telegram](../start/free-telegram-proxy.md). Open a SOCKS5 or MTProto link and confirm the address in Telegram. If it stops responding, choose the next proxy and confirm it too. · `Website → /telegram-proxy.html`
- [Download proxies for one country](../start/find-free-proxies.md). On the proxies-country page, pick a country and download a TXT file of proxies that responded at the last check. · `Website → /proxies-country.html`
- [One-click proxies for a country](../start/find-free-proxies.md). In the country table on the Internet tab, press the proxies icon or “Proxies of this country”: Proxies opens with that country selected and offers to start a search if the list is empty. On the proxies-country page, the button on a card copies that country’s ready addresses. · `Internet → Countries → Proxies of this country; Website → /proxies-country.html`

<a id="simple-gateway"></a>

### The gateway and the API

**Ports of groups**

- [Assign a separate port to a proxy group](../gateway/group-ports.md). A group serves a chosen pool or export over one HTTP and SOCKS5 port.
- [Start or stop a group port](../gateway/group-ports.md). Control availability for each group separately.
- [Filter proxies for a group port](../gateway/group-ports.md). Narrow the list by tag, country, protocol and latency.
- [Build a group from selected addresses](../gateway/group-ports.md). Only proxies selected in Results can be served on this port.

**Change of the address**

- [View refusals and exit changes](../gateway/gateway-rotation.md). Counters show each group’s activity without listing sites.
- [Change the exit immediately](../gateway/exit-rotation.md). The gateway closes old connections so clients reconnect.
- [Save exit rotation rules](../gateway/exit-rotation.md). Saved settings persist across restarts.

**Traffic of the gateway**

- [Close one gateway connection](../gateway/gateway-stats.md). Other connections remain open.
- [Inspect open gateway connections](../gateway/gateway-stats.md). Monitor the shared, personal or group listener.
- [View the most used proxies](../gateway/gateway-daily.md). Compare activity by pool proxy.
- [Inspect recent gateway requests](../gateway/gateway-daily.md). Review recent activity since the listener started.
- [Compare requests and errors over time](../gateway/gateway-daily.md). See when gateway errors increased.

**Gateway**

- [Stop or start the gateway](../gateway/gateway-recovery.md). Turn off the proxy for all clients while keeping Workbench open.
- [Share the gateway with other devices](../gateway/gateway-lan.md). A phone connects to the selected adapter with a separate password.
- [Connect apps through one address](../automation/python-requests-rotating-proxy.md). Apps use a single HTTP or SOCKS5 TCP port and the gateway picks a proxy per connection.
- [Connect Telegram through the gateway](../gateway/gateway-lan.md). A link or QR code sends the proxy settings to Telegram.
- [Pick a free port after a conflict](../gateway/gateway-recovery.md). The gateway gets a free local port for this session.
- [View gateway load](../gateway/gateway-daily.md). See the proxy count and open connections.
- [Test gateway egress with cURL](../gateway/gateway-daily.md). A generated command queries the external IP through the current port.
- [Change the local gateway password](../gateway/gateway-daily.md). The old password stops working for new connections.

<a id="simple-phone"></a>

### The Android app

**Free proxies**

- [Connect through a found free proxy](../start/find-free-proxies.md). Checks the selected proxy in full and saves it as a connection server.
- [Copy or share found free proxies](../start/find-free-proxies.md). Copies an address, link, or full list of working proxies for browsers and other apps.
- [Filter free proxies by country and type](../start/find-free-proxies.md). Limits the search and list to a chosen country and proxy type.
- [Find working free proxies from public lists](../start/find-free-proxies.md). Reads public lists and shows proxies that opened a protected page twice.
- [Recheck one found free proxy](../start/find-free-proxies.md). Tests again whether the chosen proxy works and how fast it responds.
- [Create a picture with proxy search results](../start/find-free-proxies.md). Draws a card on your phone with working proxy count, countries, and search time without addresses.
- [Read free proxies from the list checked every three hours](../start/find-free-proxies.md). Reads the GitHub-checked HTTP and SOCKS5 list first before other public lists, still rechecking every proxy on the phone.
- Leave out proxies that forge websites. The phone compares the certificates of well-known sites and leaves such proxies out.

**The reserve and difficult networks**

- [Sign in to hotel or cafe Wi-Fi](../phone/personal-vpn-android.md). Opens the network sign-in page past VPN without keeping page data while other apps stay protected.
- [Detect wrong date and open time settings](../phone/personal-vpn-android.md). Warns when a wrong phone clock breaks site security checks and opens date settings.
- [Connect from reserve in an allowed-sites network](../phone/personal-vpn-android.md). Keeps up to 100 checked servers ahead of time and tries them when only approved sites open.
- [Open closed networks page and prepare the reserve](../start/allowed-sites-only.md). Shows whether the network allows only approved sites, whether the reserve is ready, and builds the reserve with the Prepare button.

**Protection**

- [Read who sees traffic and what is safe](../start/is-it-safe.md). Explains what each server owner can see and what the app cannot promise.
- [Hide sites from the owner of a server through Cloudflare](../vpn/double-protection.md). Traffic goes through a server and then through Cloudflare: the owner does not see the sites and Cloudflare does not see your address.
- [Change the sign and name of the app](../start/phone-android.md). The home screen shows a calculator, notes, weather or a clock. Notices and the widget become neutral too.
- [Lock the app with the fingerprint or code of the phone](../start/phone-android.md). Asks for the lock of the phone at once, after one minute or after five. The connection goes on meanwhile.
- [Erase all data of the app with one button](../start/phone-android.md). Deletes connections, settings, lists and reports and closes the app, as after the installation.
- [Keep the address hidden during network and server changes](../phone/phone-networks.md). The new tunnel starts before the old one closes, and if replacement fails the previous tunnel stays blocked while the screen shows why restart was refused.
- [Recover after sleep on Android and Android TV](../start/android-tv.md). On Android 8 and later the app wakes the device less often in the background. After sleep it checks the connection and retries if needed. · `Automatic in Workbench VPN`

**Giving and receiving**

- [Accept an invitation from a relative](../phone/phone-networks.md). Shows the steps and accepts a link or QR code shared from Proxy Workbench on a computer.
- [Undo an added server](../start/family.md). The servers added last, or the new address of a shared server, can be taken back within ten minutes, even if the app was closed meanwhile. · `More → Help → Family and friends`
- [Pass finds to a computer or another phone](../start/family.md). Up to eight public servers that worked today go to your other device with a one-use code over home Wi-Fi. · `More → Help → Family and friends → Share once`
- [Open project pages for ideas and code](../phone/personal-vpn-android.md). Opens releases, source code, idea voting, translation fixes, and list submissions in your browser.
- [Open a received servers and update file](../phone/personal-vpn-android.md). Unlocks a .pwopen file, verifies its update signature, and offers to add servers or update the app.
- [Send the app installer file offline](../phone/personal-vpn-android.md). Sends the app installer file through Bluetooth, Quick Share, or a messenger.
- [Share the app and servers over Wi-Fi](../phone/personal-vpn-android.md). Opens a 15-minute QR page to transfer the app and servers over Wi-Fi or hotspot.
- [Share the app link or QR code](../phone/personal-vpn-android.md). Shows a QR code for the GitHub page and sends the link to another app.
- [Share your servers by file or codes](../phone/personal-vpn-android.md). Protects chosen servers with a one-time password in a .pwb file or QR code series.
- [Send the app and servers as files](../phone/personal-vpn-android.md). Sends the app installer offline and optionally chosen servers in a .pwb file under a one-time password.
- [Transfer your servers via QR codes](../phone/phone-servers.md). Encrypts chosen servers with a one-time password and shows them as sequential QR codes for another phone.
- [Open a received .pwopen or .pwb file](../phone/phone-servers.md). Opens .pwopen or .pwb files offline, unlocks servers, checks signatures, and offers to add them or update.
- [Open the project file or a travel kit on Android](../start/without-internet.md). Opens a .pwpack file and a ZIP kit from a computer without internet. Says whether the file is from the developers and how old the servers are, installs the newer app and adds the servers. · `More → Help → I was given a file → Open the file`
- [Move servers, stars and settings to another phone](../start/phone-android.md). A code on the screen, a file or Wi-Fi without internet, under a one-time phrase. The new phone replaces everything or adds to it.
- [Hand a TV or a TV box the right file from a phone](../start/android-tv.md). Fetches the right file of the same version once, checks its checksum and signature, and hands it over in your Wi-Fi even without internet on the TV. · `More → Share the app → GitHub does not open? → Which device is it for?`

**Connection**

- [Set up always-on VPN and connection blocking](../phone/personal-vpn-android.md). Shows steps and opens Android settings for always-on VPN and blocking connections outside it.
- [Reconnect and switch a dropped server automatically](../phone/personal-vpn-android.md). Finds a replacement and restores the connection on its own when a server drops or weakens.
- [Manage blocked internet from the notification](../phone/personal-vpn-android.md). Lets you open sites without a server or turn off VPN from the notification when servers fail.
- [Turn VPN on and off with one button](../phone/personal-vpn-android.md). Starts or stops the VPN and asks on first launch whether public servers may be used.
- [View session timer, speed graphs, and address status](../phone/personal-vpn-android.md). Shows connection time, download and upload speed graphs, and whether your address is hidden from sites.
- [Fix disabled notifications and battery limits](../phone/phone-networks.md). Warns when notifications are off or battery saving is active and opens those Android settings.
- [Toggle VPN from Android quick settings](../phone/phone-extras.md). Adds a quick-settings button to switch VPN on or off in one tap without opening the app.
- [Restore VPN after phone reboot or update](../phone/personal-vpn-android.md). Restores an active regular VPN after reboot or app update, or sends a notification with a button.
- [Control the app with TV remote or keyboard](../phone/personal-vpn-android.md). Highlights the selected item, keeps focus on screen updates, and works without a touchscreen.
- [Follow connecting in four steps](../start/phone-android.md). Shows connection progress in four steps with a server counter, leaving one main button and Other ways after a failure.
- [Pause VPN for 5, 15 or 60 minutes](../start/phone-android.md). Temporarily pauses the connection for the chosen duration and resumes automatically.
- [Add a VPN widget to the home screen](../start/phone-android.md). Shows VPN state and lets you turn it on or off from the phone home screen.
- [Choose the server for the task: video, calls, games or AI](../start/phone-android.md). Checks several servers for speed or response time and takes the one that fits without interrupting the connection.
- [Go on when a server falls silent](../phone/phone-extras.md). Notices a silent server and changes to another one in about three seconds. Waiting pages load through it.
- [Turn the VPN on by itself in a strange Wi-Fi](../start/phone-android.md). Connects in networks that you have not called home. At home it does nothing or turns off.
- [Turn the VPN off in an hour](../start/phone-android.md). The VPN turns off by itself at the time shown. You can cancel that.
- [Use Simple view on Android](../start/phone-android.md). Keeps one large button and the connection status. Tap All features to return. · `More → Phone → Phone settings → Simple view`
- [Remember a server for each network](../start/phone-android.md). The phone tries the previous server first. It remembers up to 24 networks for 30 days. Turning this setting off clears the records. · `More → Phone → Phone settings → Remember a server for each network`
- [Save mobile data](../start/phone-android.md). Automatic updates to the app and server lists wait for Wi-Fi. To check for new lists manually, tap “Update server lists now” in the phone settings. · `More → Phone → Phone settings → Save mobile data`
- [Backup download places on Android](../start/without-internet.md). Optionally looks for server lists and new versions in backup places and at your own address. Starting from the next update after 4.8.0, updates are verified with the project's dedicated key and the app certificate. The source appears on Is everything all right. · `More → For experienced people → Update → More details → Backup download places`
- [Use the app on Android 8 and 9](../phone/old-android.md). The app installs on old phones and TV boxes with Android 8.0, 8.1 and 9. That system does not tell whether the internet is closed without the VPN, so the app says so and opens the right page of the settings. · `More → Turn on automatically → Open the Android settings`
- [Go back to the previous server](../start/phone-android.md). For two minutes after you have changed the server. Checks the previous one first, then switches. · `Main page or notification → Back to the previous server`
- [Get sing-box first in the iPhone picker](../start/iphone.md). The site picker offers the auto-updating sing-box profile first, desktop folds older methods under Other ways using this computer, and the Telegram mini-app shows step progress and country latency. · `Site → Your iPhone; Phone and other devices → iPhone and Apple TV`

**Rules for sites and apps**

- [Keep selected apps outside the VPN](../phone/personal-vpn-android.md). Sends up to 50 chosen apps, such as banks, directly past VPN while others use the server.
- [Send only selected apps through VPN](../phone/personal-vpn-android.md). Sends up to 50 chosen apps through the VPN while all other apps connect directly.
- [Keep printer, TV, and home devices reachable](../phone/phone-networks.md). Sends home-network traffic past the VPN so your printer, TV, and other home devices stay reachable.
- [Let Android Auto past the VPN](../phone/phone-extras.md). Android Auto does not start in a VPN. One line lets it past, and the other apps stay protected.
- [Keep RCS chats and Wi-Fi calls while the VPN is on](../phone/phone-extras.md). The messages and calls of the phone itself go past the VPN and arrive. Browsers and messengers stay in it.
- [Decide once what goes past the VPN](../phone/phone-extras.md). After connecting, the main page asks about it once. A stronger protection takes everything back into the VPN at once.
- [Keep the bank and PayPal off strangers’ servers](../phone/phone-extras.md). Banks, payments, eBay, Etsy, Amazon Seller, Upwork and Fiverr go past strangers’ servers, so that a new country does not lock the account.
- [Find any app of the phone in the list](../phone/phone-extras.md). The list also has apps without an icon, and the search finds system apps by name.
- [Let maps and music bypass the VPN on the road](../start/phone-android.md). Review the list of apps that will see your IP address. You can turn the exceptions off. Stronger protection suspends them. · `More → Phone → Phone settings → On the road → Maps and music outside the VPN`

**Checks of the connection**

- [Check access to nine AI services](../phone/personal-vpn-android.md). Checks whether ChatGPT, Claude, Gemini, and other AI services work from your address or active server.
- [Find a server for chosen AI services](../phone/personal-vpn-android.md). Finds and connects a server that works with all AI services you marked.
- [Check if network allows only approved sites](../phone/phone-networks.md). Checks whether the current network uses a strict list allowing only approved sites.
- [Check server for calls and games](../phone/phone-extras.md). Checks connection support and delay for calls and games and offers to find another server.
- [Check VPN speed, address cleanliness, and leaks](../phone/personal-vpn-android.md). Measures speed and delay, checks server address cleanliness, and tests whether traffic leaks outside VPN.
- [View and send an app crash report](../phone/personal-vpn-android.md). Keeps the last crash report 14 days without sites or keys to copy or post on GitHub.
- [Create a picture of connection check results](../phone/personal-vpn-android.md). Draws a square or wide picture with speed and optional country without your address or provider.
- [Find out why a site fails](../phone/personal-vpn-android.md). Checks a site directly or through the server, explains why it failed, and suggests what helps.
- [Find a server for selected AI services](../phone/personal-vpn-android.md). Finds a server opening all chosen AI services, connects it, and shows status on the home screen.
- [Check VPN server address cleanliness](../phone/personal-vpn-android.md). Shows the server address country, provider, network type, and whether it appears in three blacklists.
- [Check VPN connection for traffic leaks](../phone/personal-vpn-android.md). Checks whether your real address or site lookups slip outside the VPN.
- [Measure VPN speed and connection delay](../phone/personal-vpn-android.md). Measures current server speed and delay, notes if it fits video or calls, and saves the result.
- [Find a server for calls and games](../phone/phone-extras.md). Looks for another server for calls and games when the current one cannot handle them.
- [Share a connection check result card](../phone/personal-vpn-android.md). Draws a card on your phone with speed, address cleanliness, and optional country without personal data.
- [Send a refusing site directly past VPN](../phone/phone-extras.md). Adds a site that refuses VPN to the direct-access list straight from its check screen.
- [Check what opens through the current server](../start/phone-android.md). Checks YouTube, Telegram, Instagram, ChatGPT and others through the server and offers to find another server for blocked ones.
- [Check whether everything is all right](../start/it-does-not-work.md). One button checks the phone, the network and the app and says what to repair first.
- [Share a site that does not open with the app](../start/phone-android.md). Finds out why the site does not open, or looks for a server that opens it. Takes only the name of the site from the address. · `Browser → Share → Workbench VPN`
- [See traffic for a day, a week and a month](../start/phone-android.md). Mobile data apart from Wi-Fi, for the last two months. · `More → Traffic`

**Your own servers and subscriptions**

- [Add your own server or proxy](../phone/personal-vpn-android.md). Accepts a link, seller line, or server list, checks the connection, and saves them in secure storage.
- [Add and refresh a server subscription](../phone/phone-servers.md). Downloads a server list from a link and lets you refresh it later with one tap.
- [Check a list and keep working servers](../phone/personal-vpn-android.md). Checks a pasted list before saving and lets you keep only servers that respond.
- [Open server links and files from apps](../phone/phone-servers.md). Opens server links and .pwopen or .pwb files from other apps and checks them before saving.
- [Open an OpenVPN file (.ovpn) on Android](../start/i-have-a-key.md). The app opens an .ovpn file from mail, downloads or another app, asks for the name and the password if the VPN wants them, and checks the server. · `Tap the .ovpn file → Workbench VPN, or More → My own server or proxy → Open a file`
- [Add servers from QR camera or picture](../phone/phone-servers.md). Reads a key, link, task, or QR code series with the camera or from a picture.

**Countries and free servers**

- [Choose a country or the fastest server](../phone/personal-vpn-android.md). Finds a checked server in the chosen country or automatically picks the fastest one.
- [Keep searching a country or pick nearby](../phone/personal-vpn-android.md). Checks the next batch of servers in that country or suggests recently working nearby countries.
- [Switch server in country or star favourite](../phone/personal-vpn-android.md). Switches to another server in the same country and lets you star one to try first.
- [Search countries by name, code, or city](../phone/personal-vpn-android.md). Filters the country list by name, two-letter code, common alias, or major city.
- [Sort countries in four ways](../start/choose-country.md). Orders countries by speed, name, server count or region, showing working servers, list counts and update time.
- [Open a country page with up to 20 servers](../start/choose-country.md). Shows response time and check age for a country's servers, letting you switch, star, disable or find more beside the connection.
- [Use the server list checked every three hours](../start/choose-country.md). GitHub checks open lists every three hours and publishes live servers with their real country; the phone reads it first and rechecks locally.
- [Switch to recent countries from Home](../start/choose-country.md). Shows recently used countries on Home for quick switching.
- [Do not connect through chosen countries](../start/phone-android.md). The app does not choose servers in these countries by itself. If the country becomes known only after connecting, it looks for another server at once. · `Countries → Do not connect through…`

**Language, theme and updates**

- [Check, download, and install a signed update](../phone/personal-vpn-android.md). Finds a new version, checks file integrity and developer signature, and starts Android installation.
- [Choose app language separately from your phone](../phone/personal-vpn-android.md). Switches the app between 24 languages or follows your phone language.
- [Switch dark, light, or phone theme](../phone/personal-vpn-android.md). Sets the app look to dark, light, or matching your phone theme.
- [View GPL-3.0 licence and bundled parts](licences.md). Opens the GPL-3.0 licence, source code link, and licences of bundled libraries and engine.
- [Turn automatic app updates on or off](../phone/personal-vpn-android.md). Checks GitHub for updates, downloads over Wi-Fi, verifies the signature, and installs while idle on Android 12+.
- [Use one unified layout across all pages](../start/phone-android.md). Shared spacing, cards, rows and buttons keep pages readable and easy to tap on different screen sizes.

**Help**

- [Read GPL-3.0 licence and source code](licences.md). Shows the GPL-3.0 terms, full offline licence text, and a link to this version's source on GitHub.
- [View licences of bundled libraries and engine](licences.md). Lists all bundled third-party parts with versions, offline licence texts, and links to source code.
- [Send a short network report on GitHub](../phone/personal-vpn-android.md). Opens a short choice form on GitHub for countries or methods missing from the built-in report.
- [Send a crash report on GitHub](../phone/personal-vpn-android.md). Opens the GitHub error form with app version and cleaned crash details after warning it is public.
- [View and copy the app crash report](../phone/personal-vpn-android.md). Saves crash or freeze details for 14 days without sites or addresses to read and copy.
- [Open Android notification and battery settings](../phone/personal-vpn-android.md). Warns if notifications are off or Android may stop VPN to save battery, and opens those settings.
- [Read the offline safety and risk guide](../start/is-it-safe.md). Explains offline who sees traffic, protection limits, and steps after entering a password on a public server.
- [View app version and the help hub](../phone/phone-networks.md). Shows the app and engine versions plus links to safety advice, received files, crash reports, and licences.
- [Star the project and discuss ideas](../phone/personal-vpn-android.md). Opens the GitHub project page to star or discuss ideas, warning that actions are public.
- [Send a translation fix, list, or bug](../phone/personal-vpn-android.md). Opens ready GitHub forms to fix a translation, suggest a server list, or report a problem.
- [Open releases and source code on GitHub](../phone/personal-vpn-android.md). Opens new releases or source code in your browser without a GitHub account.
- [Write to us from the app](../start/phone-android.md). The app makes a plain report without addresses and keys. You read all of it and send it yourself.
- [Find the next step in three questions without internet](../start/it-does-not-work.md). Asks what you see and which network it is, and leads to one step with a button. It works with a TV remote too. · `More → Help → Help in three questions`
- [See what happened to the VPN](../start/phone-android.md). Connections, changes of server with the reason, changes of network and pauses, without sites and addresses. Kept for up to 7 days only if you turn that on. · `More → What happened`

**Messages and the quick button**

- [Get alerts when your address becomes visible](../phone/personal-vpn-android.md). Alerts in notifications when traffic runs without a server, via WARP or home server, or stays blocked.
- Get alerts on forged sites or outage. Alerts you if the app left a forging server or your server stopped and awaits your choice.
- [Get notified when an update is ready](../phone/personal-vpn-android.md). Notifies you once per release about a found or downloaded update and opens installation on tap.
- [Get alerts after a drop or reboot](../phone/personal-vpn-android.md). Restores regular VPN after reboot or update, or shows a notification with a Connect button on failure.
- [View status and stop VPN from notification](../phone/personal-vpn-android.md). Shows a persistent notification with connection status or server number and a quick Disconnect button.
- [Control VPN with notification buttons](../start/phone-android.md). Lets you control the connection directly from the notification shade without opening the app.
- [Get a notice about your own traffic limit](../start/phone-android.md). A notice at 80 and 100 percent of a month. The app switches nothing off. · `More → Traffic → Tell me about my limit`

**Games and calls**

- [Set up games and calls over VPN](../start/phone-android.md). Shows UDP response time, finds a lower-delay server and lets only selected games use the VPN.
- [See how many packets are lost](../start/phone-android.md). A short check through the server shows the share of lost packets in one word: good, fair or poor.

**Devices at home**

- [Share the VPN with a TV, console, computer or another phone](../start/share-from-phone.md). Shows a QR code, address and port. The phone tries to resume sharing after a fault. Approve guests again if the hotspot address changes.
- [Give the VPN to a TV right from the main page](../start/tv-console-router.md). The button appears while you are connected through a server and shows when sharing is on.

<a id="simple-system"></a>

### The program itself

**Start by itself**

- [Start the app with your computer](start-and-background.md). Starts the app in the background at login without opening a browser window.
- [Recover work after sleep and network changes](start-and-background.md). Pauses jobs during sleep, merges missed runs on wake, and restores the gateway after network changes.
- [Open the app faster on a weak computer](start-and-background.md). The page with your settings appears first, while the connection, the gateway and the local API load behind it. · `Works by itself at every start`
- [Get the internet back in Windows after a power cut](../start/fix-internet.md). If the power goes out while the VPN is on, the previous proxy settings come back at the next sign-in to Windows, even if you do not open the app. The proxy of another program and your wish to let nothing past a server stay in force. · `By itself while the system proxy is on`

**Look**

- [Choose which page opens at startup](look-and-reading.md). Asks for your main goal on first launch and lets you change the start tab later.
- [Switch between simple and advanced views](look-and-reading.md). Simple view keeps only the main screens, while advanced view opens all tabs, tables, and settings.
- [Use the interface in a narrow window](look-and-reading.md). In a narrow window, adapts the menu and moves settings and filters into sliding bottom panels.
- [Switch between dark and light themes](look-and-reading.md). Switches all pages between dark and light themes and remembers your choice in the browser.
- [Choose from 24 desktop languages](look-and-reading.md). The window reads right to left in Arabic, Persian and Urdu. Some text may still appear in English. · `Language button in the desktop app`

**Demo**

- [Open the offline sample demo](look-and-reading.md). Lets you filter, sort, view history, and compare five sample checks without installing or going online.

**Easier to read**

- [Navigate the interface using the keyboard](look-and-reading.md). Lets you move across tabs, menus, lists, and dialogs with a visible outline and restored focus.
- [Disable animations using your system setting](look-and-reading.md). Turns off transitions, smooth scrolling, number motion, and chart animations when reduced motion is enabled.
- [Use the app with screen readers](look-and-reading.md). Labels dialogs, buttons and status updates and says the main thing once. NVDA and VoiceOver go the way of a connection every night.
- [Tell connection state by icon shape](../vpn/internet-connection.md). Shows connected, off, and lost states with distinct tray icon shapes rather than color alone.
- [Use the app and website with a keyboard and screen reader](look-and-reading.md). Skip link to main content, clear button labels, accessible world map popups with Escape handling, and support for reduced motion and forced colors. · `Desktop app and website`

**The icon next to the clock**

- [Monitor the app from Mac menu bar](start-and-background.md). Shows proxy count, connection status, and a control menu in the top bar while browser is closed.
- [Enable tray icon on Windows and Linux](platform-tray.md). Shows next to the clock whether the VPN is on, also when the page is closed. The app offers the icon after you connect and never turns it on by itself. · `Internet → Show the icon; How it works → The background layer → Show icon next to the clock (tray) → Apply; or --platform-tray`
- [Control internet connection from the tray](../vpn/internet-connection.md). Connect, pause, choose a country, take another or the previous server and disconnect in the menu next to the clock, in all 24 languages of the app. · `Menu of the icon next to the clock → Internet: connect / Pause / Country / Another server / Return to the previous server / Internet: disconnect`
- [Control checks and gateway from tray](platform-tray.md). Opens the interface, starts or pauses checks, starts or stops the local gateway, and quits the app.

**Tools and search**

- [Pick a task on All Tools page](all-tools.md). Lists functions available on your system grouped by task, with a separate section for experienced users.
- [Search tools by plain words or country](all-tools.md). Finds matching tools and sections by everyday words, synonyms, and country names, showing closest matches.
- [Open a tool with a return bar](all-tools.md). Opens the target section or prerequisite step, briefly enables advanced view, and keeps a return button.
- [Open next-step suggestions below simple pages](all-tools.md). Shows two matching next-step tools at the bottom of each simple page.
- [Find any section with Ctrl+K](all-tools.md). Opens keyboard search across tools, headings, guides, and About, automatically unfolding collapsed sections.

**Licences**

- [View app and bundled library licenses](licences.md). Shows the app license terms, bundled libraries in this copy, bundled list count, and source code links.
- [Open all license texts on one page](licences.md). Opens one plain-text page with every license for the app, bundled engine, and third-party libraries offline.

**Updates**

- [Update the installed app automatically](auto-update.md). Checks GitHub daily, verifies the update, backs up data, and installs it with rollback on failure.
- [Check version notices without automatic updates](version-notice.md). Without background mode, checks GitHub manually or daily, shows release notes, and lets you skip a version.
- [See what is new inside the app](about-page.md). Shows the main changes of the version with a Show button for each place, a link to the full release notes, and Tell a friend. · `Line after an update → “what is new”; or About the project → What is new`
- [Check for a staged update early](auto-update.md). Use Check now to get an available release before the 48-hour wait ends. If the program learns that a release has been withdrawn, it cancels installation. · `How it works → Updates → Check now`
- [Keep the connection during an update](auto-update.md). On Mac and Linux the new version takes over the running connection, so downloads and open pages are not cut. It is off at first. · `How it works → Updates → Keep the connection during an update`
- [Backup download places on desktop](../start/without-internet.md). Optionally looks for server lists and updates in backup places and at your own HTTPS address when GitHub does not respond. Starting from the next update after 4.8.0, updates are verified with the project's dedicated key. The source appears in Diagnostics. · `How it works → Updates → Backup download places`
- [See when an antivirus checked the release files](download-warnings.md). Before a version becomes the newest one, Microsoft Defender with fresh data looks at all of its files. A finding stops the release. The date of the check is on the download page. · `Download page → Check the file`
- [Open a new version while the old one is running](old-versions.md). The old app closes, and the new one takes its place and connects again. An AppImage and the portable kit take the data of the earlier version from the same folder, and that copy stays whole. · `Open the downloaded file of the new version`

**Finding a fault**

- [Follow the step-by-step getting started guide](when-something-breaks.md). Walks step by step through four starter tasks and moves focus straight to each needed field.
- [Read the guide, common questions, and privacy](../privacy.md). Shows the four proxy workflow steps, answers to common questions, and the built-in privacy note.
- [Open term explanations next to settings](when-something-breaks.md). The question mark button next to technical settings explains the term and opens local help.
- [Read the connection safety guide](../start/is-it-safe.md). Explains who sees traffic for each connection, what the app protects, and steps after entering a password.
- [View recent interface errors with advice](../proxies/error-messages.md). Keeps up to twenty errors for fifteen minutes without secrets, gives advice, and copies a safe report.
- [Get advice when app startup fails](doctor.md). Shows plain advice when startup fails, and offers to retry or pick a free port when busy.
- [Check installation health on help page](when-something-breaks.md). Shows version, database, current job, result freshness, and limit checks directly on the help page.
- [Inspect why no results appeared](when-something-breaks.md). Shows at which step addresses dropped, explains empty results, and suggests an action for each cause.
- [Look up an error code offline](doctor.md). Shows a plain explanation and next step for any known app error code without internet access.
- [Show a plain reason when startup fails](doctor.md). Shows a short plain reason for startup failure and a check suggestion instead of technical errors.
- [Draft a short report from an error](about-page.md). Shows version, section, and error codes without addresses or keys to copy or open on GitHub.
- [Prepare a scrubbed bug report draft](issue-report.md). Prepares a template with version, system, counts, and error codes without addresses, paths, logs, or passwords.
- [Create an anonymized provider status report](about-page.md). Builds a preset-choice report of country, provider, network, and working methods without addresses or keys.
- [Inspect recent errors and copy report](../proxies/error-messages.md). Keeps up to twenty errors for fifteen minutes in this tab with advice and scrubbed report copying.
- [Check for antivirus interference](../vpn/trust-and-checks.md). Looks for installed antivirus software and explains how to verify the file with protection on. · `Internet → Fix internet after a VPN → Inspect / proxy-workbench diagnose antivirus`

**The project on GitHub**

- [Open About dialog and ways to help](about-page.md). Shows the version, release notes, contributors, and quick links to reports, ideas, translations, lists, and sharing.
- [Share project by link, QR, and text](about-page.md). Shows the GitHub link, a QR code, and a copyable message without needing a GitHub account.
- [Pass the app to someone without internet](kits-and-safety.md). Builds a .pwopen USB file or Wi-Fi share with the app and keys when GitHub is unreachable.
- [Report provider status on GitHub](about-page.md). Builds an anonymized report of country, provider, network, and working methods for copy, file, QR, or GitHub.
- [Send a short failure report to GitHub](about-page.md). Shows version, system, and error codes without addresses or keys to copy or open a GitHub form.
- [Suggest an idea, vote, or fix translations](about-page.md). Opens GitHub discussions for ideas and a form to fix wording in the interface translations.
- [Create a shareable result picture card](../vpn/speed-and-cleanliness.md). Draws a square or wide image locally with speed or proxy count and QR code without personal addresses.
- [Get one-time star invite and update news](about-page.md). Offers a one-time GitHub star invite after successful use and shows a one-time news line after updates.
- [Write to us without a GitHub account](../start/it-does-not-work.md). A window shows the whole text before anything is sent, copies it and opens Telegram or GitHub.

**Messages**

- [Receive system notices when connection drops](../vpn/internet-connection.md). Sends system notifications while the tab is closed if connection drops, real address shows, or connection returns.
- [Receive notices when personal proxies run low](start-and-background.md). Sends a system notice when few of your personal proxies stay working and another when they recover.

**Installing, moving, removing**

- [Install the app on Windows with installer](download-warnings.md). Installs the app and built-in engine without admin rights, adds a Start Menu shortcut and terminal command. Setup speaks the language of your Windows.
- [Run the portable Windows app from folder](portable.md). Runs from an extracted folder or USB drive without installing, keeping all data and logs alongside.
- [Install the app on Mac from download](download-warnings.md). Installs the ready app on Apple or Intel Macs by dragging it into the Applications folder.
- [Run the portable AppImage file on Linux](portable.md). Runs from a single file on Linux without extra packages and keeps its profile beside it.
- [Install the app on Linux with a double click](../start/free-vpn-linux.md). A .deb file for Ubuntu, Debian, Mint, Kali and Zorin OS, an .rpm file for Fedora and openSUSE. The app appears in the menu, a new version goes over the old one, and removing it gives the proxy settings back.
- [Install Workbench VPN app on Android](../start/phone-android.md). Installs a standalone app on Android 8 and newer devices with built-in connection engine and proxy finder.
- [Move servers and settings to another computer](uninstall.md). Saves servers, subscriptions, personal proxies, and settings into a password-protected .pwopen file for another computer or Android.
- [Revert system settings and erase all data](uninstall.md). Reverts network and startup settings step by step, erases app folders and saved passwords, and quits.
- [Move Internet tab setup with one file](uninstall.md). Saves servers, subscriptions, your proxies, names, and Internet settings into a password-protected .pwopen file.
- [Install with one command](../start/mac.md). The installer selects the right file and checks its SHA-256. On Mac it extracts the ZIP. After a crash the app can restore the previous proxy for the original network service. · `Website → Download → One command`
- [Install the version made for Windows on ARM](../start/free-vpn-windows.md). Laptops with an ARM processor, such as Snapdragon, have an installer and a ZIP of their own. An x64 copy moves to them by itself with an update and keeps servers and settings. · `Download page → Windows → Installer for ARM`

**Safety of the page**

- [Verify downloaded app files without internet](kits-and-safety.md). Compares checksums of downloaded release files in the browser against the built-in list without internet.

**A full disk**

- [Keep the connection alive on full disk](when-something-breaks.md). Keeps the working connection and search running when disk fills, discards partial downloads, and stops bridging.
- [Warn about a full disk at startup](doctor.md). Detects a full disk on startup and advises freeing space or choosing another data folder.

**A kit without internet**

- [Pack the app and keys into .pwopen](kits-and-safety.md). Packs password-protected keys, verified installers, and backup servers into one .pwopen file for a USB drive.
- [Verify and open a received .pwopen file](kits-and-safety.md). Checks the password, integrity, and installers inside a received .pwopen file and adds its keys or settings.
- [Share app and keys over Wi-Fi](kits-and-safety.md). Opens a temporary local page with a QR code, public Wi-Fi warning, and resumable downloads without internet.
- [Share project link and QR with friend](about-page.md). Shows the GitHub link, QR code, and ready text without an account, plus an offline handover link.
- [Build a travel kit in one click](../start/before-a-trip.md). Choose a country, format (folder or ZIP), optional installers and iPhone profiles. The app shows the size before downloading, checks signatures and checksums, and adds a memo in your language. · `Tools → Travel kit (or proxy-workbench unblock tripkit)`
- [Open a file from a USB stick: a new version and servers without internet](../start/without-internet.md). Drop a .pwpack file or a travel kit into the window. The app says whether it is real, fresh and for which systems, then updates itself from it and adds the servers. It refuses a foreign, changed or older file. · `Internet → drop the file on the page (or Tools → Open a file from a USB stick)`

**Damaged data**

- [Set aside damaged files at startup](manual.en.md). Renames unreadable settings or database files without deleting them and starts the app with fresh files.
- [Restore computer network settings after a crash](when-something-breaks.md). Warns when computer network settings stayed changed after a crash and restores them with one click.

**Privacy**

- [Work locally without accounts or telemetry](../privacy.md). Keeps settings, history, and keys on your computer with no account, usage statistics, or automatic crash reports.
- [Remove the project link line everywhere](../development/project-sign.md). Removes the short project link line from phone pages, reports, and exported settings files.
- [View app and third-party license terms](licences.md). Displays the app license terms, third-party libraries inside this exact copy, and opens the full texts.
- [See who sees what](../start/is-it-safe.md). A living picture shows what the provider, the owner of the server and the site see in five cases.
- [See what the program contacted](what-it-asks.md). Shows an in-memory live list of host names the program itself contacted since start, with the reason, count, and whether each went directly or via VPN. · `Internet → All ways and settings → What the program contacted`

**A look from the phone**

- [Use the app on narrow phone screens](look-and-reading.md). Adapts the interface for narrow screens with bottom panels for settings and filters dismissed by swiping.
- [Find the way for your iPhone in three questions](../start/iphone.md). A page of the website asks about a computer, a key of your own and what you want to open, and shows one way.

**Copies of your data**

- [Create a local database backup](storage.md). Saves a consistent local backup copy of the database with an integrity check in the backups folder.
- [Back up and restore personal marks](when-something-breaks.md). Saves favorites, tags, and optional notes to a separate file and restores selected fields after preview.

**Removing everything**

- [Delete local results while keeping settings](guide.md). Shows file names and sizes, then deletes results, profiles, and exports while keeping settings and exclusions.
- [Revert settings and erase all data](uninstall.md). Reverts network, sharing, startup, and developer tool settings step by step, then erases app folders and passwords.

**How data is stored**

- [Review action history and undo edits](guide.md). Keeps the last fifty actions for marks, imports, exclusions, and jobs, with filtering and previewed undo.
- [Choose how private passwords are stored](storage.md). Lets you store personal proxies and passwords in system keyring, an encrypted file, or only until exit.

**Export and import of settings**

- [Export and import saved table views](settings-transfer.md). Exports results table filters and columns to a file and imports them with a preview of changes.
- [Export and import check settings file](settings-transfer.md). Saves check settings to a file, previews before-and-after changes before import, and warns about unsaved edits.

**Help**

- [Check on the website whether VPN is on](../start/check-connection.md). On one click shows country and a partially masked IP address, compares time zone and checks WebRTC; makes no requests before clicking and stores nothing.
- [Check DNS leaks and WebRTC on the website](../start/check-connection.md). Select “Run deeper check”. The browser contacts bash.ws to test DNS and stun.cloudflare.com to test WebRTC. · `Website → /vpn-check.html → Run deeper check`
- [See what works by operator](manual.en.md). The networks page shows groups with at least five contributors in the last eight weeks. Groups with fewer than twenty are marked. The table may be empty. · `Website → /networks.html`
- [Return to the page after closing the program](everyday-help.md). A tab or a bookmark says that the program is closed, tells how to open it and comes back by itself. · `An open tab or a bookmark while the program is closed`
- [Read the essential guides without internet](../start/without-internet.md). Keeps 40 essential guides in 24 languages plus two program guides in English and Russian inside the app, with search, printing and offline links. · `How it works → Guides without internet → Open the guides (or /guide/)`
- [Search guides in your own words on the site and in the bot](../start/iphone-telegram.md). The search field on the guides page searches all 24 languages in the browser and forgives one typing error and word endings. The Telegram bot answers plain-text messages with up to three guides or the help steps, and replies to private photos or voice messages that it only reads text for now. · `Website: Guides; Telegram bot: private chat`

**Language, theme and updates**

- [Protect VPN keys with the system key store](all-tools.md). Retry if unlocking fails. You can turn the lock off. Resetting it sets locked files aside and does not recover the keys. · `Internet → Lock keys with the system`

**Proxies and free servers**

- [Find stable public servers](../vpn/server-lists.md). For the shortlist servers are checked twice, also for false pages, repeats are removed, and the stability of the last 24 hours counts. · `GitHub → servers → reliable.txt`
- [A server list that does not hang on one owner](../vpn/server-lists.md). Every country starts with different machines, and one owner gets at most half of the beginning. If he stops or your network closes his port, the others are still there. Works by itself. · `Internet → Connect; the iPhone profiles; GitHub → servers`

## For experienced people

<a id="expert-vpn"></a>

### VPN and connected devices

[241 functions in this part](functions-expert.md#expert-vpn)

<a id="expert-proxies"></a>

### Proxies

[156 functions in this part](functions-expert.md#expert-proxies)

<a id="expert-gateway"></a>

### The gateway and the API

[170 functions in this part](functions-expert.md#expert-gateway)

<a id="expert-phone"></a>

### The Android app

[54 functions in this part](functions-expert.md#expert-phone)

<a id="expert-system"></a>

### The program itself

[93 functions in this part](functions-expert.md#expert-system)
