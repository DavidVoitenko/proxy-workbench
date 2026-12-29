---
title: "All 1,390 functions"
---

<!-- Generated. Edit packaging/functions/*.json and run python packaging/functions/build.py -->

# All functions

[Русский](functions.ru.md)

Version 4.6.0 includes 1,390 functions. Everyday tasks come first, followed by advanced tools.

- For everybody: [VPN and connected devices](#simple-vpn) · [Proxies](#simple-proxies) · [The gateway and the API](#simple-gateway) · [The Android app](#simple-phone) · [The program itself](#simple-system)
- For experienced people: [VPN and connected devices](#expert-vpn) · [Proxies](#expert-proxies) · [The gateway and the API](#expert-gateway) · [The Android app](#expert-phone) · [The program itself](#expert-system)

## For everybody

<a id="simple-vpn"></a>

### VPN and connected devices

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
- [Go online through your home while travelling](../start/home-exit.md). The app checks whether your home can be reached from outside, explains the reason in plain words, opens a port, gives each of your devices a QR code and shows which of them are online. · `Internet → All ways and settings → For experienced people → Exit through your home while travelling → Check my home network`

**Access for others**

- [Use a friend's internet connection](../vpn/access-for-others.md). Paste an invitation to connect through someone you trust.
- [Share your internet with family or friends](../vpn/access-for-others.md). Guests can go online through your computer using your IP while it is on.
- [Grant access for a limited time](uninstall.md). Access expires automatically after one, seven or thirty days.
- [Limit guest count and traffic](../vpn/access-for-others.md). Set a guest count and a daily data allowance before sharing.
- [Check data usage by guest](../vpn/access-for-others.md). The guest list shows how much data each person has used.
- [Revoke one guest's invitation](../vpn/access-for-others.md). The selected guest loses access while everyone else can stay connected.
- [Replace a revoked guest invitation](../vpn/access-for-others.md). Give a freed place to another person with a new invitation.
- [Stop sharing internet with guests](../vpn/access-for-others.md). End access for all invited guests at once.
- [Share a server with someone close to you](../start/family.md). Share the link or QR code privately. On the computer and on Android you can review what will be added and undo it within ten minutes. · `Internet → All ways and settings → Family and friends`
- [Invite family members individually](../start/family.md). Share your connection first. Each guest has separate limits and an expiry date. The last change of limits can be taken back. · `Internet → All ways and settings → Family and friends → Give a server or send a replacement`
- [Prepare a request for help](../start/family.md). Review a short report without addresses or keys and choose who to share it with. · `Internet → All ways and settings → Family and friends → Ask for help`
- [Share results over home Wi-Fi](../start/family.md). Two devices, for example a phone and a computer, pass each other servers that worked today. The exchange by code stays in the home network, outside the VPN, and needs your consent. · `Internet → All ways and settings → Family and friends → Share finds on home Wi-Fi`
- [Move everyone to a new server address at once](../start/family.md). One signed message changes the address for all guests. It holds no keys, and only those with access can open it. No new invitations are needed, and the old address can be brought back. · `Internet → All ways and settings → Family and friends → Give a server or send a replacement → Make a message with the new address`
- [See guests and limits on a phone or tablet](../start/family.md). A page opened with a code shows one device in the home network the traffic, term and limits of the guests. Limits can be changed and brought back. The page has no keys. · `Internet → All ways and settings → Family and friends → Give a server or send a replacement → Show the guests on a phone or tablet`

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

**Connection**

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
- [Connect only the browser with the extension](../start/extension.md). One button in Chrome, Edge, Brave, Opera or Firefox: a checked free proxy, your own proxy or your gateway. For a computer on which programs cannot be installed. A ready archive is on the website.
- [Go on when a server falls silent](../start/connect.md). Notices the silence and changes to another server of the list in about four seconds.
- [A spare server at hand](../vpn/internet-connection.md). When the server falls silent, the app changes in about three seconds to a spare one that is known to work.
- [Only this site or tab in the browser extension](../start/extension.md). Routes only the current site (or a single tab in Firefox) through the proxy, warning that other traffic goes directly.
- [Quick site groups in the browser extension](../start/extension.md). Adds preset domain groups for video, AI services and social media in one click.
- Stay on a working public server without jumping. When a connection moves to another public server, it stays there while that server works. It returns only to your own server, a favourite, a pair with one of them or an order you set yourself.
- [Show one connection button](look-and-reading.md). Simple view keeps safety warnings visible. Choose Full view to bring the settings back. · `Internet → Simple view`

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
- [Get notified when the connection drops](../vpn/internet-connection.md). The computer reports connection loss and recovery even when the page is closed.
- [Block ads and tracking](../vpn/internet-connection.md). While connected the app blocks requests to domains on a blocklist.
- [Save your server's data allowance](../vpn/connection-rules.md). The app can use a direct bypass when the site needs no server.
- [Block internet access while searching for a server](../vpn/connection-truth.md). With permanent IP hiding enabled the browser stays offline even if no server is found.
- [Hide your IP from torrent peers](../vpn/connection-truth.md). For one session the app requires a personal server, whole-computer VPN and a kill switch.
- [Keep work sites on another VPN](../vpn/connection-truth.md). When another VPN is detected, exclude work sites from the browser proxy.
- [Check for partial protection after restart](../vpn/connection-truth.md). A notification warns when only the browser reconnected and whole-computer protection still needs approval.
- [Assign different exit countries to websites](../vpn/site-country.md). Choose up to four countries for up to 20 sites and their subdomains. If you also pin a server for a site, both rules must select the same available server or the site will stay closed. · `Internet → All ways and settings → Which sites go through the connection → Open a site from a country`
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
- [Check a server before a game](../vpn/game-mode.md). Test whether UDP gets through and how NAT maps your port. You can look for a more suitable server. · `Internet → Games → Check NAT`
- [Compare ping before and after connecting](../vpn/game-mode.md). See latency, jitter and packet loss. A direct test reveals your IP and requires your permission. · `Internet → Games → Measure ping`
- [Keep the same server in Game mode](../vpn/game-mode.md). Game mode keeps you on the same server. If it stops responding, you can wait, switch servers or disconnect. Drop protection stays in effect. · `Internet → Games → Game mode`
- [Allow Minecraft to connect directly](../vpn/game-mode.md). Once you confirm, the game bypasses the VPN and the server sees your IP. Stronger protection takes priority. · `Internet → Games → Minecraft direct rule`
- [Find a connection method for this network](../vpn/network-modes.md). With your permission, the app contacts servers and encrypted DNS directly and opens the site through the server being tested. You can use the suggestion once or forget it. · `Internet → All ways and settings → Choose which sites go through the connection → More settings → Find a way through this network`
- [Encrypt DNS queries inside the VPN](../vpn/protected-dns.md). Choose and test a DNS resolver for the VPN or restore the default. System DNS settings stay the same. · `Internet → All ways and settings → Protect site addresses (encrypted DNS)`

**Export and import of settings**

- [Import rules from SwitchyOmega, ZeroOmega and AutoProxy](../start/extension.md). Reads .bak backups and AutoProxy lists with a preview and skipped-line report without erasing existing rules.

**Countries and free servers**

- [Try a shortlist of public servers first](../vpn/server-lists.md). If you allow public servers, the app can start with locally saved servers and the signed reliable.txt list. Connection time depends on the network. · `Internet → Connect`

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
- [Recover after sleep on Android and Android TV](../start/android-tv.md). On Android 10 and later the app wakes the device less often in the background. After sleep it checks the connection and retries if needed. · `Automatic in Workbench VPN`

**Giving and receiving**

- [Accept an invitation from a relative](../phone/phone-networks.md). Shows the steps and accepts a link or QR code shared from Proxy Workbench on a computer.
- [Undo an added server](../start/family.md). The servers added last, or the new address of a shared server, can be taken back within ten minutes. · `More → Help → Family and friends`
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
- [Move servers, stars and settings to another phone](../start/phone-android.md). A code on the screen, a file or Wi-Fi without internet, under a one-time phrase. The new phone replaces everything or adds to it.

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

**Your own servers and subscriptions**

- [Add your own server or proxy](../phone/personal-vpn-android.md). Accepts a link, seller line, or server list, checks the connection, and saves them in secure storage.
- [Add and refresh a server subscription](../phone/phone-servers.md). Downloads a server list from a link and lets you refresh it later with one tap.
- [Check a list and keep working servers](../phone/personal-vpn-android.md). Checks a pasted list before saving and lets you keep only servers that respond.
- [Open server links and files from apps](../phone/phone-servers.md). Opens server links and .pwopen or .pwb files from other apps and checks them before saving.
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

**Messages and the quick button**

- [Get alerts when your address becomes visible](../phone/personal-vpn-android.md). Alerts in notifications when traffic runs without a server, via WARP or home server, or stays blocked.
- Get alerts on forged sites or outage. Alerts you if the app left a forging server or your server stopped and awaits your choice.
- [Get notified when an update is ready](../phone/personal-vpn-android.md). Notifies you once per release about a found or downloaded update and opens installation on tap.
- [Get alerts after a drop or reboot](../phone/personal-vpn-android.md). Restores regular VPN after reboot or update, or shows a notification with a Connect button on failure.
- [View status and stop VPN from notification](../phone/personal-vpn-android.md). Shows a persistent notification with connection status or server number and a quick Disconnect button.
- [Control VPN with notification buttons](../start/phone-android.md). Lets you control the connection directly from the notification shade without opening the app.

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
- [Use the app with screen readers](look-and-reading.md). Labels dialogs, icon buttons, and status updates without re-reading the whole results table on changes.
- [Tell connection state by icon shape](../vpn/internet-connection.md). Shows connected, off, and lost states with distinct tray icon shapes rather than color alone.
- [Use the app and website with a keyboard and screen reader](look-and-reading.md). Skip link to main content, clear button labels, accessible world map popups with Escape handling, and support for reduced motion and forced colors. · `Desktop app and website`

**The icon next to the clock**

- [Monitor the app from Mac menu bar](start-and-background.md). Shows proxy count, connection status, and a control menu in the top bar while browser is closed.
- [Enable tray icon on Windows and Linux](platform-tray.md). Shows a status icon and menu in the tray, falling back to a minimized window if blocked.
- [Control internet connection from the tray](../vpn/internet-connection.md). Lets you connect, switch servers, disconnect, and turn off the system proxy without opening the browser.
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
- [Check for a staged update early](auto-update.md). Use Check now to get an available release before the 48-hour wait ends. If the program learns that a release has been withdrawn, it cancels installation. · `How it works → Updates → Check now`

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

- [Install the app on Windows with installer](download-warnings.md). Installs the app and built-in engine without admin rights, adds a Start Menu shortcut and terminal command.
- [Run the portable Windows app from folder](portable.md). Runs from an extracted folder or USB drive without installing, keeping all data and logs alongside.
- [Install the app on Mac from download](download-warnings.md). Installs the ready app on Apple or Intel Macs by dragging it into the Applications folder.
- [Run the portable AppImage file on Linux](portable.md). Runs from a single file on Linux without extra packages and keeps its profile beside it.
- [Install Workbench VPN app on Android](../start/phone-android.md). Installs a standalone app on Android 10 and newer devices with built-in connection engine and proxy finder.
- [Move servers and settings to another computer](uninstall.md). Saves servers, subscriptions, personal proxies, and settings into a password-protected .pwopen file for another computer or Android.
- [Revert system settings and erase all data](uninstall.md). Reverts network and startup settings step by step, erases app folders and saved passwords, and quits.
- [Move Internet tab setup with one file](uninstall.md). Saves servers, subscriptions, your proxies, names, and Internet settings into a password-protected .pwopen file.
- [Install with one command](../start/mac.md). The installer selects the right file and checks its SHA-256. On Mac it extracts the ZIP. After a crash the app can restore the previous proxy for the original network service. · `Website → Download → One command`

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

**Damaged data**

- [Set aside damaged files at startup](manual.en.md). Renames unreadable settings or database files without deleting them and starts the app with fresh files.
- [Restore computer network settings after a crash](when-something-breaks.md). Warns when computer network settings stayed changed after a crash and restores them with one click.

**Privacy**

- [Work locally without accounts or telemetry](../privacy.md). Keeps settings, history, and keys on your computer with no account, usage statistics, or automatic crash reports.
- [Remove the project link line everywhere](../development/project-sign.md). Removes the short project link line from phone pages, reports, and exported settings files.
- [View app and third-party license terms](licences.md). Displays the app license terms, third-party libraries inside this exact copy, and opens the full texts.
- [See who sees what](../start/is-it-safe.md). A living picture shows what the provider, the owner of the server and the site see in five cases.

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

**Language, theme and updates**

- [Protect VPN keys with the system key store](all-tools.md). Retry if unlocking fails. You can turn the lock off. Resetting it sets locked files aside and does not recover the keys. · `Internet → Lock keys with the system`

**Proxies and free servers**

- [Find stable public servers](../vpn/server-lists.md). The shortlist uses repeat checks and 24 hours of stability data to filter out duplicates and misleading results. · `GitHub → servers → reliable.txt`

## For experienced people

<a id="expert-vpn"></a>

### VPN and connected devices

**Double protection**

- [Choose where your own server sits in the pair](../vpn/double-protection.md). Use your own server as the first hop or the exit.
- [Use only servers with a checked identity](../vpn/double-protection.md). Skips servers in whose place somebody on the way could answer.
- [Add your proxy after double protection](../vpn/double-protection.md). Apps you point to a separate local port send TCP traffic through two VPN servers followed by an HTTP or SOCKS5 proxy. · `python -m proxy_workbench.unblock.ways.chain`

**Diagnosis of the VPN**

- [Find routing conflicts on the computer](../vpn/vpn-conflicts.md). Read the current IPv4 and IPv6 routes and see explanations of possible conflicts.
- [Check a saved routing table](../vpn/vpn-conflicts.md). Analyse a saved export from another system and compare planned ports with Workbench settings.
- [Check local port protection on Windows](../gateway/vpn-port-windows.md). The test checks ownership and access controls on the two ports of a temporary VPN core.
- [Run your own VPN measurement service](../vpn/vpn-leaks.md). Your own HTTPS server can observe IP addresses and read DNS reports for connection comparisons.
- [Compare measurements before and after connecting](../vpn/vpn-leaks.md). Use your own measurement service to compare IPv4, IPv6 and DNS before and after VPN activation.
- [Run a paired system VPN test](../vpn/vpn-leaks.md). Tie two measurements to one system VPN profile and approve them together.
- [Check for leaks in saved measurements](../vpn/vpn-leaks.md). Compare two connection snapshots with the expected addresses and DNS settings.
- [Compare WebRTC addresses before and after VPN](../vpn/vpn-leaks.md). See whether the addresses visible to the browser changed in the same tab.
- [Check the browser tab's time zone](../vpn/vpn-leaks.md). The comparison checks the expected time zone and current UTC offset.
- [Review VPN test coverage by operating system](../development/vpn-platform-evidence.md). Review a measurement file for missing, stale or failed tests.
- [Test a tunnel inside a virtual machine](../development/vpn-lab-desktop.md). On an Apple silicon Mac, start a test Linux tunnel and switch profiles without changing Mac routes.
- [Recover a test tunnel after a failure](../development/vpn-lab-desktop.md). If the VM is lost, restore the last profile manually or allow one automatic restart.
- [Configure WSL 2 and Docker alongside a VPN](../start/fix-internet.md). Reversibly enables dnsTunneling and autoProxy in ~/.wslconfig and creates a separate docker-proxy.list for docker run --env-file.
- [Switch server for one site](../vpn/site-fit.md). Checks the site through the current server, remembers refusals (403, 429 or a robot check) for 10 minutes and switches only to a server that opens all required sites without weakening protection.
- [Find out what is slow: site, server or network](../vpn/site-fit.md). Sends one short request to the site and one to a reference address through the current server (no direct path) and returns site, server, network, ok or unknown with timing and byte count.
- [Check connectivity for calls](../vpn/site-fit.md). Test UDP and access to Telegram, WhatsApp, Discord and Zoom endpoints without placing a call. · `python -m proxy_workbench.unblock.service calls all`
- [Check CapCut templates and video pages](../vpn/site-fit.md). Use media capcut to check access to templates or media video to check video pages. Test playback separately. · `python -m proxy_workbench.unblock.service media capcut`
- [Pin a server to a site or AI service](../vpn/site-fit.md). If the server goes offline, wait, pick a replacement or remove the pin. A country rule must select the same server. · `python -m proxy_workbench.unblock.service pin list`

**Trusted networks**

- [Mark a network as trusted](../gateway/trusted-networks.md). Store whether VPN use is optional or recommended for selected destinations on a known network.
- [Monitor changes to the computer's network](../gateway/trusted-networks.md). On supported systems the app tracks Wi-Fi changes, loss of connectivity and sign-in requirements.
- [Pause a personal gateway on network changes](../gateway/trusted-networks.md). When the network changes, the app pauses the port tied to that network.
- [Choose a separate exit for each network](../gateway/trusted-networks.md). When a known network returns, the personal gateway can reuse its assigned proxy.
- [Pause the gateway on your home network](../gateway/trusted-networks.md). Pause on your home network while allowing the gateway on other selected networks.
- [Tie a port to a Wi-Fi access point](../gateway/trusted-networks.md). On Linux, restrict a personal port to one unfamiliar access point and allow it to resume on return.
- [Restrict a port to one mobile connection](../gateway/trusted-networks.md). On Linux, tie a personal port to a mobile connection with separate approval for automatic return.
- [Run checks only on a trusted network](../gateway/trusted-networks.md). Limit a personal check schedule to the currently verified network.
- [Check USB modem routes on Linux](../phone/usb-modems.md). Monitor route bindings for up to four mobile connections without sending website requests.

**Devices at home**

- [Share the connection on a password-protected local proxy](../vpn/linux-server.md). Home devices can use a proxy on your chosen port with a username and password.
- [Run a home VPN in Docker](../automation/docker.md). The container gives home devices one password-protected HTTP and SOCKS5 address.
- [Limit the size of an OpenClash profile](../gateway/router-profile.md). Set a limit on the number of personal exits and the router file size.
- [Export personal proxies for HomeProxy](../gateway/router-profile.md). Prepare links for import into HomeProxy on OpenWrt.
- [Prepare links for Passwall2](../gateway/router-profile.md). Transfer compatible personal proxies into Passwall2 using a link file.
- [Prepare router settings for Podkop](../gateway/router-profile.md). Save a selected personal exit as JSON for Podkop.
- [Let only your own devices use the VPN of the home](../start/home-gateway.md). You list the addresses of the devices that may use the gateway. It refuses the others.
- [Let a chosen device of the home go directly](../start/home-gateway.md). The device uses the gateway and still goes online without the VPN.
- [Prefer servers that carry games and voice for the home](../start/home-gateway.md). The gateway first takes servers that carry UDP.
- [Take the quickest server for games](../start/home-gateway.md). Of the servers that carry UDP the gateway keeps the one with the lowest delay.
- [Prepare an offline router file for your own server](../start/home-router.md). Checks a personal WireGuard file (or a VLESS link for OpenClash) offline and saves the file with steps and undo instructions for six router families.
- [Build a local Home Assistant VPN proxy app](../start/home-assistant-vpn.md). Prepares a local Home Assistant add-on folder for /local_apps with manual boot, 24-language (plus zh-Hant) option and port translations, and a password-protected HTTP/SOCKS5 proxy over your VLESS key.
- [Run a home web gateway on Mac or Windows](../start/home-gateway.md). The IPv4 gateway handles HTTP and HTTPS with a visible site name for devices you select. · `python -m proxy_workbench.vpn.home.desktop gateway --host HOST --device IP --port PORT --ipv4-only`
- [Set just the DNS address on a TV](../start/home-gateway.md). Selected sites need a visible host name at the start of the HTTPS connection. This mode requires your permission to send all other sites and their DNS requests through the router outside the VPN. · `python -m proxy_workbench.vpn.home.desktop tv --host HOST --device IP --port PORT --site SITE --router-dns DNS --allow-direct`
- [Measure overnight traffic by device](../start/home-gateway.md). Opt in to count data sent and received between midnight and 6 am. The gateway keeps the totals in memory only. · `python -m proxy_workbench.vpn.home.desktop gateway --host HOST --device IP --port PORT --ipv4-only --night`
- [Control the VPN on an OpenWrt router](../start/openwrt-vpn.md). The separate luci-app-proxy-workbench package adds a connection button, country selection and a kill switch to LuCI. · `LuCI → Services → Proxy Workbench VPN`
- [Connect to a home gaming PC](../start/home-pc-remote.md). Create a one-use invitation for the Moonlight or Steam Link ports. The home computer must be reachable from outside your network. · `proxy-workbench peers preview --preset moonlight`
- [Invite a friend to your Minecraft server](../start/minecraft-with-friend.md). Share the Java or Bedrock game port with a one-use invitation. You can revoke access later. · `proxy-workbench peers preview --preset minecraft_java`
- [Prepare a WireGuard profile for an exit through your home](../start/home-exit.md). Prepare an invitation for your device. Your provider’s NAT may prevent incoming connections to the home computer. · `proxy-workbench peers preview --preset home_exit`

**Access for others**

- [Preview ports opened for sharing](../vpn/access-for-others.md). Review the ports needed on the computer and router before starting.
- [Help others reach Tor](../vpn/access-for-others.md). Snowflake on your computer acts as a relay for people with restricted access.
- [Limit Snowflake relay usage](../vpn/access-for-others.md). Set a maximum user count, a daily data allowance and operating hours.
- [Pause relaying on battery or metered connections](../vpn/access-for-others.md). Prevent Snowflake from running on battery power or metered connections.

**Protected DNS**

- [Find reachable DNS servers](../vpn/protected-dns.md). Check which resolvers for the chosen region respond from your network.
- [Choose a resolver and DNS setup method](../vpn/protected-dns.md). Choose a resolver and a setup method supported by the system.
- [Restore previous DNS settings](../vpn/protected-dns.md). The app restores the previous DNS settings or explains how to remove the system profile.

**Games and calls**

- [Test UDP through your own proxy](../vpn/vpn-devices.md). The test sends a UDP probe through the selected SOCKS proxy to your test server.
- [Import your own UDP test result](../vpn/vpn-devices.md). Fill in a measurement template and record the result separately from automatic checks.
- [Export proxies with verified UDP support](../vpn/vpn-devices.md). Save working exits as SOCKS links or a UDP-only Clash profile.
- [Restrict UDP to one address and port](../vpn/vpn-devices.md). The Clash profile allows UDP only to the specified service on the server.
- [Connect an app without SOCKS support](../vpn/vpn-devices.md). Assign a local UDP port to forward packets to one selected service.

**Keys and subscriptions**

- [Import servers from other apps](../vpn/keys-and-subscriptions.md). Extract supported servers from Clash, sing-box, Xray and Shadowsocks files.
- [Add a WireGuard or AmneziaWG profile](../vpn/keys-and-subscriptions.md). Read tunnel settings from a configuration file.
- [Inspect server settings and errors](../vpn/keys-and-subscriptions.md). The card shows the address, connection type, security, visible host name and failure reason.
- [Find another address for the same server](../vpn/keys-and-subscriptions.md). For a compatible key behind a CDN, test alternative addresses and select one that works.

**The VPN component**

- [Download a verified Mihomo release](../development/vpn-distribution.md). The package for this system is checked by size and checksum before installation.
- [Choose a download mirror for Mihomo](../development/vpn-distribution.md). Choose the order of supported download sources in case the main one is unavailable.
- [Choose a build for an older processor](../development/vpn-distribution.md). The AVX2 check helps choose between the standard and compatible x86-64 builds.
- [Verify installed VPN component files](../development/vpn-distribution.md). Check the current and rollback versions without starting a tunnel.
- [Repair a damaged component from an archive](../development/vpn-distribution.md). Restore the selected version from a matching local package.
- [Roll back to an earlier Mihomo release](../development/vpn-distribution.md). Restore the saved release if it is still allowed and passes verification.
- [Migrate Mihomo from Intel to Apple silicon](../development/vpn-distribution.md). On a new Mac, replace the saved Intel build with a local ARM archive.

**Ways around blocks**

- [Give an app a local bypass proxy](../vpn/ways-around-blocks.md). Use the selected bypass method in one app via a local proxy.
- [Connect through an installed copy of Tor](../vpn/ways-around-blocks.md). The app starts Tor on the computer and lets you choose an exit country.
- [Connect to Tor through bridges](../vpn/ways-around-blocks.md). If direct access is blocked, supply your own bridge addresses one per line.
- [Remove a Cloudflare WARP registration](uninstall.md). The command unregisters this computer from WARP.
- [Connect using your Psiphon client](../vpn/ways-around-blocks.md). Run the client with your configuration file and choose an exit country.
- [Get DNS tunnel setup instructions](../vpn/ways-around-blocks.md). Get setup steps for the domain and server based on the details you enter.
- [Find DNS resolvers for a tunnel](../vpn/ways-around-blocks.md). The test finds resolvers that work with the specified tunnel domain.
- [Connect through a DNS tunnel](../vpn/ways-around-blocks.md). The dnstt client carries data in DNS queries to your domain.
- [Route a connection through a call relay](../vpn/ways-around-blocks.md). Your TURN server can relay UDP traffic on networks that allow calls.
- [Request a new Tor circuit](../vpn/ways-around-blocks.md). A running Tor client will switch circuits and may get a different exit IP.
- [Request bridges from the Tor Project](../vpn/ways-around-blocks.md). Fetch and save bridge recommendations for a country for the next Tor launch.

**Passing on without internet**

- [Package a VPN component for another computer](../vpn/pass-on-in-detail.md). Include Mihomo for a chosen operating system and processor in a transfer file.
- [Reassemble keys from a QR code series](../vpn/pass-on-in-detail.md). The command reads the scanned lines and reconstructs the transferred set.
- [Set an expiry for importing shared keys](../vpn/pass-on-in-detail.md). After the deadline, the app skips the packaged keys while previously imported keys keep working.

**Connection**

- [Install the connection component from a file](../vpn/connection-control.md). A Mihomo archive or a compatible .pwopen file works when downloads are blocked.
- [Try VPN with a timed disconnect](../vpn/linux-server.md). The trial connection ends automatically after the specified number of minutes.
- [Connect a Linux server through systemd](../vpn/linux-server.md). The command prints a service definition for starting the VPN at Linux boot.
- [Control the connection from another terminal](../vpn/connection-control.md). Check status and end a connection started in another window or the desktop app.

**Subscriptions of devices**

- [Create a local client subscription](../development/vpn-preview.ru.md) (in Russian). An app on this computer can fetch a profile from a link valid for one minute to one day.
- [Replace an interrupted subscription after sleep](../vpn/keys-and-subscriptions.md). Review saved settings and issue a new local link to replace the closed one.
- [Name a device in the subscription list](../phone/device-invite.md). A private name helps the owner distinguish different devices' links.
- [Change an active subscription's lifetime](../development/vpn-preview.ru.md) (in Russian). Reset the validity period without replacing the link.
- [Revoke one or all subscriptions](../development/vpn-preview.ru.md) (in Russian). Future downloads stop while users keep profiles they already received.
- [Review subscription downloads and refusals](../vpn/vpn-grants.md). The log shows successful device requests and denied attempts.
- [Find devices with no recent refresh](../vpn/vpn-grants.md). The report identifies subscriptions without a recent successful download.
- [Shorten several link lifetimes together](../vpn/vpn-grants.md). Select several devices and set an earlier common expiry time.
- [Revoke access for selected devices](../vpn/vpn-grants.md). Revoke a subset of links together, including ones close to expiry.
- [Limit device port usage time](../vpn/vpn-grants.md). Set days, hours and a minute allowance per time window for a personal port.
- [Require a compatible VPN client version](../vpn/vpn-subscription.md). Suspend profile delivery when the client version is unknown or incompatible.
- [Verify the installed client core](../vpn/vpn-subscription.md). Compare a local program with the expected version and record the result for the device.
- [Compare client versions with server requirements](../vpn/vpn-subscription.md). For active subscriptions, check Mihomo and sing-box versions manually or from a file.
- [Compare a downloaded profile with the delivered file](../vpn/vpn-subscription.md). Check whether a local file matches the last profile sent in full.
- [Check profile transfers to multiple devices](../vpn/vpn-subscription.md). See which devices were sent a complete profile and which requests were rejected.
- [Recheck the original subscription proxies](../vpn/vpn-personal.md). Return to the original entries and recheck them before the test results expire.
- [Track subscription check deadlines](../vpn/vpn-personal.md). See whether scheduled tests will recheck the proxies in time.
- [Assign regional DNS to several subscriptions](../vpn/vpn-subscription.md). Selected local clients receive tested DNS settings on their next profile refresh.
- [Verify delivery of profiles with updated DNS](../vpn/vpn-subscription.md). Receipts show which devices are still awaiting a complete file transfer from the server.
- [Update subscriptions using regional rules](../vpn/vpn-subscription.md). Compare changes across a group of links before applying a signed regional package.
- [Verify delivery of signed rules](../vpn/vpn-subscription.md). See which clients have already been sent a profile with the approved rules.
- [Check remaining device time and traffic](../vpn/vpn-grants.md). The panel shows each device's remaining allowance and warns when it runs out.
- [Check activation on a recipient's device](../phone/device-invite.md). The owner can see whether the recipient activated the invitation and verified the profile.
- [Change subscription contents and refresh interval](../vpn/vpn-share-tls.md). Choose servers and a refresh interval of one to twenty-four hours without replacing the link.

**Rules of the connection**

- [Configure a proxy only in selected apps](../vpn/linux-server.md). One local port accepts HTTP and SOCKS5 without changing other apps' settings.
- [Keep inbound ports reachable on Linux](../vpn/linux-server.md). With the kill switch on, SSH and selected TCP services can still reply.
- [Choose the fastest server](../vpn/connection-rules.md). The app compares server response times and selects a fast one.
- [Try servers in order](../vpn/connection-rules.md). The app uses the first working server in the list.
- [Spread connections across servers](../vpn/connection-rules.md). Several available servers handle connections at the same time.
- [Build a chain of servers](../vpn/connection-rules.md). Choose two servers on the page or a longer chain in the terminal.
- [Apply a preset list of apps](../gateway/app-routes.md). Add browser, game, messaging or torrent client names to the routing rules.
- [Block selected apps in a profile](../gateway/app-routes.md). The Mihomo profile rejects connections from programs with the specified executable names.
- [Test a program's HTTPS request on Mac](../gateway/app-routes.md). Send an approved request through a personal exit under the saved app rules.
- [Run a reviewed request sequence on Mac](../gateway/app-routes.md). Selected requests from a verified plan run in the order you specify.
- [Test a Python route on Windows](../gateway/app-routes-windows.md). A Python child process makes one HTTPS request using the chosen profile.
- [Name the programs for the VPN in the terminal](../start/whole-computer.md). The command unblock up with --only-app turns the VPN on for the named programs only.

**Invitations of devices**

- [Issue a single-use HTTPS invitation](../phone/device-invite.md). A link or QR code lets one device activate a subscription on the permitted network.
- [Set a device traffic allowance](../phone/device-invite.md). The limit counts traffic through a linked personal port for a single exit.
- [Print an invitation guide](../phone/device-invite.md). Choose the recipient's language and platform and save the guide through the print dialog.
- [Add your screenshots to a guide](../phone/device-invite.md). Attach screenshots to the printed guide or show them on the recipient's phone.
- [Replace a lost device](../phone/device-replacement.md). The owner revokes the old link and issues an invitation retaining the remaining time and limits.
- [Test HTTPS connectivity from a phone](../development/vpn-preview.ru.md) (in Russian). A temporary link tests access to the server without granting a profile.
- [Compare port reachability from a phone](../vpn/vpn-share-tls.md). Test up to three ports on one server over multiple attempts.
- [Save phone connectivity test history](../vpn/vpn-share-tls.md). Save a JSON report with an optional local receipt for future verification.
- [Compare saved HTTPS tests](../vpn/vpn-share-tls.md). Saved reports show where port connectivity was gained or lost.
- [Set up automatic exit updates in Mihomo](../phone/device-invite.md). The recipient can download a YAML file with an exit update link for a compatible client.

**Check of the connection**

- [Test site access from the terminal](../vpn/connection-checks.md). One command checks a list of websites and AI services without signing in.
- [See what works on a carrier](../vpn/connection-checks.md). The summary shows which methods succeeded more often on the selected network.
- [Prepare a network report](../vpn/connection-checks.md). Review and save a summary of successful methods without addresses or keys.
- [Share a network test result](../vpn/connection-checks.md). Show the reviewed text as a QR code or pass it to a GitHub form.

**Check of VPN rules**

- [Validate an access policy file](../vpn/vpn-policy.md). Find errors in application and destination rules before connecting.
- [See which rule applies to a site](../vpn/vpn-policy.md). See matching rules and sensitive site restrictions without contacting the destination.
- [Simulate an app's access to a destination](../vpn/vpn-policy.md). Test an app, exit and DNS answer together without making a network request.
- [Compare exit trust using saved measurements](../vpn/vpn-policy.md). Compare local measurements against a reference and see rejection reasons for each exit.
- [Recheck an earlier exit assessment](../vpn/vpn-policy.md). Reproduce an earlier result from the source files and see what changed since then.
- [Recheck an exported profile against policy](../vpn/vpn-policy.md). The comparison helps decide whether to keep, replace or stop using an exported profile.
- [Delete saved profile fingerprints](../vpn/vpn-policy.md). Clear the local record of confirmed profiles without deleting the profile files.
- [Save a profile for one approved destination](../vpn/vpn-policy.md). Create a profile that lets one app use only the reviewed route to the selected destination.

**Proxies and free servers**

- [Find out why a proxy fails](manual.en.md). The check distinguishes unreachable proxies, login failures and provider restrictions.
- [Verify the advertised proxy country](manual.en.md). The check flags a difference between the advertised country and the one sites see.
- [Find free proxies in a specific country](../vpn/free-servers.md). Set a country code and the number of addresses to look for.
- [Keep discovered proxies as a fallback](../vpn/free-servers.md). Your own addresses take priority and discovered proxies serve as a backup.
- [Restore previously removed public servers](../vpn/free-servers.md). A new search can include previously removed public servers again.
- [Assign an address to a browser profile](../vpn/free-servers.md). Assign each of up to twenty local ports to one fixed server without automatic substitution.
- [Open a separate browser profile through a proxy](../vpn/free-servers.md). A supported browser starts with separate profile data and the assigned proxy address.
- [Change servers while keeping the browser profile](../vpn/free-servers.md). The port and browser profile data stay the same when the server changes.
- [Check your proxies on a schedule](../proxies/own-proxies.md). The app repeats checks at the selected interval while it is running.
- [Get alerts when working proxies run low](../proxies/own-proxies.md). Get a desktop notification when the working proxy count falls below your threshold.
- [Prepare a connection for browser import](../vpn/free-servers.md). Create a file to import the local port or selected HTTP and SOCKS5 proxies into a browser with profiles.

**VPN profiles**

- [Check readiness for VPN setup](../development/vpn-readiness.md). The report shows component status, available checks and missing evidence.
- [Validate a personal VPN configuration](../development/vpn-preview.ru.md) (in Russian). Check the configuration of selected personal proxies without starting a system tunnel.
- [Rank and shortlist tested exits](../development/vpn-preview.ru.md) (in Russian). Keep a chosen number of top-performing exits from comparable checks.
- [Check compatibility with profile formats](../development/vpn-preview.ru.md) (in Russian). See which personal proxies each format supports before saving.
- [Save a VPN profile for a device](../development/vpn-preview.ru.md) (in Russian). Create a Clash profile, a sing-box fragment or a link list from selected proxies.
- [Open a password-protected personal port](../development/vpn-preview.ru.md) (in Russian). A local app can use the selected personal proxy through a private port with a temporary password.
- [Export a route through two HTTPS proxies](../vpn/vpn-devices.md). Save a Mihomo profile that routes one HTTPS service you own on port 443 through two proxies in a specified order.
- [Restrict a device profile to selected sites](../phone/device-rules.md). The Clash or sing-box profile permits only approved destinations.
- [Exclude a domain and its www address](../gateway/country-routes.md). Add both names to the profile's direct connection list.
- [Select direct connections by website country](../gateway/country-routes.md). Filter your site list by country and add the selected domains as exceptions.
- [Save and reopen a routing draft](../gateway/country-routes.md). A saved draft lets you return to your routes and exceptions later.
- [Build an app-based VPN profile](../gateway/app-routes.md). A Mihomo profile can specify allowed program names and rules for other apps.
- [Test application rules on a Mac](../gateway/app-routes.md). The test checks whether the installed Mihomo can distinguish applications on this Mac.
- [Save a default-route TUN profile](../development/vpn-preview.ru.md) (in Russian). Prepare a profile for the selected system that routes traffic through a personal HTTPS proxy.
- [Route selected addresses through a tunnel](../development/vpn-preview.ru.md) (in Russian). Include specific IPv4 destinations and DNS interception settings in a TUN profile.
- [Enable TCP over IPv6 in a profile](../development/vpn-preview.ru.md) (in Russian). Use a verified HTTPS proxy for TCP connections to IPv6 addresses.

**Your own server**

- [Create an SSH key for the server](../vpn/linux-server.md). Get a public key for the hosting order and a command for the hosting console.
- [Verify the server fingerprint before setup](../vpn/server-care.md). Compare the fingerprint with the hosting provider's records before installing.
- [Preview changes to the server](../vpn/server-care.md). Review planned changes on the remote computer before confirming.
- [Set up your server over SSH](../vpn/server-care.md). The app sets up VLESS Reality on Debian or Ubuntu with your chosen cover site.
- [Add a second entry using Hysteria 2](../vpn/server-care.md). The same server offers a second connection method over UDP.
- [Set up access through your domain](../vpn/server-care.md). For a domain behind a CDN the app adds a VLESS entry over WebSocket.
- [Check your own server](../vpn/server-care.md). Check whether the VPN installed on the server responds.
- [Remove the VPN from a rented server](../vpn/server-care.md). The app removes the components it installed while the server rental continues.
- [Set up your own IKEv2 server for Apple devices](../start/iphone-own-server.md). Use the terminal to review the plan, install strongSwan, issue a profile for iPhone, iPad, Mac or Apple TV and revoke access. Under “iPhone and Apple TV”, select “Built-in VPN” to transfer a profile with a single-use QR code valid for five minutes. · `proxy-workbench unblock ikev2 --help`
- [Share access through a private Telegram bot](../start/iphone-telegram.md). Run the bot separately on your computer and send a single-use invitation. Access is time-limited. The /stop command ends delivery to that chat. · `python -m proxy_workbench.integrations.telegram_bot --help`
- [Set up three ways to reach your server](../start/own-server.md). You need the source code and Go. The preview contacts the cover site directly. Installation over SSH starts only after you confirm. · `Internet → All ways and settings → For experienced people → Set up my own server → Installation method → Your own server with three entrances`
- [Rotate your server’s connection details](../start/own-server.md). Try the new connections before using finish to keep them or rollback to restore the old ones. Enable updates separately with updates-on. · `python -m proxy_workbench.unblock.servers.strong rotate --help`

**Networks with limits**

- [Set up an entry server inside the country](../vpn/networks-with-limits.md). The wizard links a local entry server to your server abroad for use on an allowlisted network.
- [Check whether an entry address is reachable](../vpn/networks-with-limits.md). Before setup, check whether the network allows the chosen address.
- [Replace a blocked entry address](../vpn/networks-with-limits.md). If the address fails, repeat the check using another address or provider.
- [Track spending on entry servers](../vpn/networks-with-limits.md). The wizard totals the rental costs you enter across attempts.
- [Test access from another network](../vpn/networks-with-limits.md). Send a test task to a phone or another person and import the reply into the wizard.
- [Test both servers together](../vpn/networks-with-limits.md). The wizard tests the full path and helps identify which server stopped responding.

**System tunnels**

- [Prepare a profile for the Windows service](../development/vpn-windows-service.md). Check the profile and build before handing files to the administrator for installation.
- [Control an installed Windows tunnel](../development/vpn-windows-service.md). Start or stop a configured service and check its status from the panel.
- [Compare Windows routes with a VPN profile](../development/vpn-windows-status.md). Compare the local adapter and routes with an exported Windows profile.
- [Check selected destination routes on Windows](../development/vpn-windows-status.md). Check which of the specified IPv4 destinations use the tunnel.
- [Prepare a VPN service for macOS](../development/vpn-macos-service.md). The command checks the profile and prepares launchd files for administrator installation.
- [Check an installed tunnel on a Mac](../development/vpn-macos-status.md). Monitor the tunnel after an administrator starts or stops it.
- [Prepare a Mac tunnel startup command](../development/vpn-macos-service.md). Prepare a start or stop command for the signed helper for an administrator to review.
- [Restrict new connections with the PF firewall](../development/vpn-macos-service.md). Prepare a manual filter for new outbound connections while a Mac tunnel is active.
- [Prepare Linux firewall rules](../development/vpn-linux-tun.md). Prepare traffic restrictions for a TUN profile and a dedicated service account.
- [Prepare a Linux boot-time network block](../development/vpn-linux-tun.md). The systemd files let protection start before network setup while keeping tunnel startup manual.
- [Configure tunnel recovery after network changes](../development/vpn-linux-tun.md). Configure a running Linux service to reconnect while its firewall remains active.
- [Delay VPN recovery until network sign-in](../development/vpn-linux-tun.md). If NetworkManager reports limited connectivity, the firewall remains closed.
- [Control an installed Linux tunnel](../development/vpn-linux-tun.md). Start or stop the tunnel while keeping direct internet access blocked.
- [Release the traffic block on Linux](../development/vpn-linux-tun.md). After stopping the tunnel, separately restore direct network access.
- [Connect a home network through a Linux gateway](../development/vpn-linux-tun.md). A dedicated gateway forwards approved wired devices through the system tunnel.
- [Verify Linux protection against a firewall snapshot](../development/vpn-linux-status.md). Check the services and a recent firewall snapshot supplied by an administrator.
- [Track VPN recovery after Wi-Fi loss](../development/vpn-linux-status.md). Check whether the tunnel recovered within the time limit and protection was verified.
- [Connect a saved system VPN profile](../gateway/host-vpn.md). Select a saved system profile by ID and control the session started by Workbench.
- [Open the verified Mac IKEv2 app](../vpn/personal-vpn-macos.md). The command checks the publisher of the separate app used to connect to a personal IKEv2 server.

**Change of the IP address**

- [Change a mobile proxy IP by link](../vpn/change-ip.md). The app stores the provider's rotation link and waits the selected interval between requests.
- [Forget the IP rotation link](../vpn/change-ip.md). The saved provider link is removed from the computer.
- [Reconnect a modem, phone or router](../vpn/change-ip.md). See whether reconnecting a supported device changed its external IP address.
- [Preview the impact of reconnecting a modem](../vpn/change-ip.md). Before disconnecting, see whether the main internet connection will be interrupted.
- [List your cloud servers](../vpn/change-ip.md). Use the provider's inventory to select a server and its address.
- [Preview cloud IP replacement costs](../vpn/change-ip.md). Review known costs and warnings about interruptions or address removal.
- [Change your cloud server's IP](../vpn/change-ip.md). Request a new address from Hetzner, DigitalOcean, Vultr, Scaleway or Lightsail.
- [Keep the old cloud IP](../vpn/change-ip.md). Where supported, keep the old address alongside the new one for a possible extra charge.
- [Finish an interrupted IP change](../vpn/change-ip.md). Review unfinished operations and complete an address change with the provider.
- [Remove saved cloud access credentials](../vpn/change-ip.md). The selected provider's access key is removed from the system credential store.
- [Save access to a cloud provider](../vpn/change-ip.md). The system credential store lets you reuse provider access without entering a key for each IP change.
- [Dismiss an unfinished IP change record](../vpn/change-ip.md). If an IP change cannot be completed, dismiss the record without starting another provider operation.

**Countries and servers**

- [Rotate servers at a set interval](../vpn/linux-server.md). Servers rotate in sequence at the interval you set in minutes.

**Phones**

- [Install encrypted DNS on an iPhone](../phone/phones-from-the-computer.md). The command creates a temporary page with a DNS profile for installation in Safari.
- [Find an app for your keys and region](../phone/phones-from-the-computer.md). Recommendations account for server compatibility and the iPhone's App Store country.
- [Send a subscription URL to a phone](../phone/phones-from-the-computer.md). A compatible phone app can refresh servers directly from the provider.
- [Send a group of servers to a phone](../phone/phones-from-the-computer.md). Send personal servers, tested public addresses, proxies or the reserve for restricted networks.
- [Test an Android mobile proxy over USB](../phone/personal-vpn-android.md). Test your HTTPS service through a phone using temporary USB port forwarding.
- [Transfer an encrypted server list to Android](../development/vpn-preview.ru.md) (in Russian). Transfer selected tested Trojan servers to Workbench VPN in a password-protected file.

**Your own servers and subscriptions**

- [Review encryption settings when adding a server](../vpn/encryption.md). The program reads REALITY and ShadowTLS v3 settings, imports supported NaiveProxy options and flags weak protection. Connection support depends on the VPN engine. · `Internet → My servers`
- [Use a random device ID for one subscription](../vpn/vpn-subscription.md). Allow refresh to send an ID for this subscription. Use rotate to change it or forget to clear the ID and your consent. · `python -m proxy_workbench.unblock.nodes.subscription_device refresh ID`

**Access for guests**

- [Set up a shared team server on Linux](../vpn/linux-server.md). A separate server provides a shared IPv4 address for up to ten people with up to three devices each. · `python -m proxy_workbench.unblock.servers.team --help`
- [Revoke a team member’s access in one step](../start/small-team.md). Use bind to link access to a name. Review the list with leave and confirm revocation. · `python -m proxy_workbench.unblock.servers.team --data DIR leave NAME`

<a id="expert-proxies"></a>

### Proxies

**Diagnosis of checks**

- [Save a check explanation as HTML](../proxies/check-explanation.md). Read and print the report without opening the app.
- [Compare two saved checks](../proxies/check-explanation.md). Identify changed stages using two JSON files.
- [Inspect connection details through a proxy](../proxies/check-explanation.md). Saved evidence shows SOCKS5 or CONNECT negotiation and the TLS stage.
- [Export results for every threshold](guide.md). Compare matching counts across thresholds in a CSV file.
- [Test the effect of another success threshold](guide.md). Recalculate outcomes from saved attempts without new requests.
- [Compare proxy lists from GitHub](../proxies/proxy-sources.md). Run the check to generate proxy-lists.json with response and tampering counts for each list. The proxies-lists page only shows published results. · `python packaging/fresh_proxy_lists.py --engine BINARY --out-dir DIR`
- [Compare search results across countries](../proxies/page-from-countries.md). Compare search snippets and prompts to verify you are human. The check respects robots.txt by default. · `proxy-workbench page-from-countries --url URL --ads --search QUERY`
- [Compare site response times by country](../proxies/page-from-countries.md). The program takes several measurements and reports the median adjusted for proxy latency. · `proxy-workbench page-from-countries --url URL --speed`
- [Check your site as a VPN visitor](../proxies/page-from-countries.md). Check for loops that keep asking visitors to verify they are human. Add --direct only if you want to compare with a request outside the VPN. · `proxy-workbench page-from-countries --url URL --owner-vpn`
- [Check your IP against DNS blocklists](../proxies/page-from-countries.md). Check your currently visible address or specify another public address with --ip. · `proxy-workbench page-from-countries --blacklist`
- [Prepare a report for a proxy provider](../proxies/own-proxies.md). Save the results in a single local HTML file. Proxy addresses appear in a check report only if you choose to include them. · `python -m proxy_workbench.proxies.providers.seller_report --input data.json --output report.html`
- [Export places from OpenStreetMap](../automation/osm-places.md). Choose an area and category. The program limits the query size and includes the source and licence in CSV or JSON output. · `proxy-workbench places --help`
- [Find a site’s public data feeds](../automation/polite-data.md). The command checks robots.txt and looks for an API, RSS feeds and a sitemap. Request signing is optional. · `proxy-workbench polite-check --help`

**Home IP of Webshare**

- [Review an interrupted home IP addition](../proxies/provider-allowlist.md). Find out whether the provider added the address.
- [Verify your home IP with Webshare](../proxies/provider-allowlist.md). Compare the current public address with the active authorisation.
- [Reconcile an interrupted IP move](../proxies/provider-allowlist.md). Check the old and new authorisations after a lost response.
- [Revoke the home address plan](../proxies/provider-allowlist.md). Withdraw local approval for future moves.
- [Keep matching checks across restarts](../proxies/provider-allowlist.md). Continue collecting matches after a pause while retaining earlier checks.
- [Wait for a stable home address](../proxies/provider-allowlist.md). Set how many consecutive matching checks are required before a move.
- [Move access between home IPs](../proxies/provider-allowlist.md). The authorisation follows approved changes of home network.
- [Pause home access moves](../proxies/provider-allowlist.md). Automatic moves stop until resumed.
- [Plan authorised home addresses](../proxies/provider-allowlist.md). Specify your home IPs, authorisation and plan expiry in advance.
- [Retry verification after connection loss](../proxies/provider-allowlist.md). Set the retry count and interval.

**Import of lists**

- [Import proxies from a Clash configuration](../proxies/proxy-sources.md). Supported addresses from the Clash file are added to the collection.
- [Test a file without saving to the database](guide.md). A one-off test leaves the permanent database unchanged.
- [Output only addresses that passed](guide.md). Working addresses can be passed to another program from the terminal.
- [Import proxies from a sing-box configuration](../proxies/proxy-sources.md). Supported addresses from the sing-box file are added to the collection.

**History and comparison**

- [Compare proxy quality by network](guide.md). The summary compares networks by autonomous system number.

**Sources**

- [Review a feed bundle offline](../proxies/source-bundle.md). See formats, hosts and duplicate counts before downloading.
- [Convert a bundle into a feed list](../proxies/source-bundle.md). You get a JSON file for the --sources option.
- [Attach local feed check totals](../development/source-proposal.md). Only figures from the source-sample report enter the draft.
- [Choose another project for a suggestion](../development/source-proposal.md). You can prepare a suggestion for your GitHub or Gitea repository.
- [Reuse a saved sample in a suggestion](../development/source-proposal.md). You can resume the check or use the saved counts.
- [Check a sample from a new feed](../development/source-proposal.md). You can check up to 50 addresses already in your collection.
- [Assess a saved feed before enabling it](../development/source-assessment.md). See how many addresses are known and how they performed.
- [Set a collection budget](guide.md). You can cap total bytes and requests across feeds.
- [Compare feed yields](guide.md). See which feeds supply more usable addresses.
- [Investigate a decline in feed quality](../development/source-assessment.md). Saved reports help trace changes over time.
- [Compare multiple proxy files](../development/source-assessment.md). The report shows overlaps and each list’s contribution.
- [Limit each feed download](guide.md). You can cap file size, line length, addresses and redirects.
- [Test a feed on a local server](../proxies/proxy-sources.md). You can allow a local feed address for your test service.
- [Collect proxies from a feed bundle](../proxies/source-bundle.md). A prepared file specifies the feeds for one run.
- [Collect addresses across Geonode pages](guide.md). The collector reads successive API response pages.
- [Prioritise the most productive feeds](guide.md). Priority reflects unique matches per second of download time.
- [Compare proxy survival across feeds](guide.md). See how many addresses still work after 5, 15 and 60 minutes.
- [Set a feed timeout](guide.md). Each attempt to read a slow feed has a time limit.
- [Compare two feed suppliers](../proxies/proxy-sources.md). You can assess both suppliers using the same sample.
- [Extract proxies from a page or CSV](guide.md). The app finds IP and port pairs in text or tables.
- [Evaluate new open proxy lists as disabled proposals](../proxies/source-discovery.md). Evaluates candidate lists for license, alive count and forgeries and saves them disabled in source-proposals.json.
- [Collect source lists politely](../proxies/polite-collection.md). Enforces per-host spacing, concurrency caps, Retry-After, robots.txt and Crawl-delay without bypassing blocks.

**Collections**

- [Top up a collection to a target size](guide.md). Collection ends once the list reaches the desired size.

**Personal connections**

- [Restrict domains on the personal gateway](../proxies/personal.md). A reviewed blocklist applies until the gateway stops.
- [Bind a private port to a device](../proxies/personal.md). Track usage separately for a device grant.
- [Protect a personal port with a temporary password](../proxies/proxy-check-settings.md). Local apps need the issued password for HTTP or SOCKS5.
- [Test UDP through a personal SOCKS5 proxy](../proxies/personal.md). A signed echo reply confirms communication with the selected service.
- [Extend a verified UDP session](../proxies/personal.md). A repeat check extends use of the same local port.

**Settings of a check**

- [Adapt timeouts to recent responses](guide.md). Successful replies help shorten the timeout for each target.
- [Choose preset request headers](guide.md). The profile sets the client name and accepted response formats.
- [Set an overall check budget](guide.md). Limit a run by requests, time and bytes.
- [Limit the response size read](../proxies/proxy-check-settings.md). Set a byte limit for each response.
- [Confirm success with an extra check](guide.md). Each URL is checked again after a successful series.
- [Stop futile checks early](guide.md). Checks stop once the address can no longer reach the required success rate.
- [Limit the load on one host](guide.md). Limit concurrent checks per host and set a delay between them.
- [Screen out unreachable addresses before testing](../proxies/proxy-check-settings.md). Set the number of simultaneous preliminary connections.
- [Limit the check request rate](guide.md). Set the number of new requests per second.
- [Simulate attempt outcomes before starting](../proxies/proxy-check-settings.md). See which failures still allow an address to pass.
- [Set connection and response timeouts](../proxies/proxy-check-settings.md). Set separate time limits for connecting and completing the request.
- [Limit concurrent checks](guide.md). Reduce the load on the computer and network.

**Search in a collection**

- [Compare several search criteria offline](../proxies/quick-find.md). One file defines several searches against saved results.
- [Find fresh addresses without new requests](../proxies/quick-find.md). The search uses only saved successful checks.
- [Resume a saved search plan](../proxies/quick-find.md). The app resumes the saved check queue.
- [Find matching addresses with a saved profile](../proxies/quick-find.md). Searching a private collection leaves the gateway list unchanged.
- [Continue searching after a shortfall](../proxies/quick-find.md). The next batch starts beyond the completed queue.
- [Prepare a queue for a future check](../proxies/quick-find.md). Save a plan before contacting any proxies.
- [Approve a search with regional limits](../proxies/signed-find.md). Review signed regional limits and approve the plan before starting.
- [Recover a lost start response](../proxies/signed-find.md). Retrieve the confirmation outcome without starting another job.
- [Inspect a saved search plan](../proxies/quick-find.md). Review criteria and queue without starting checks.
- [Find addresses with time left](../proxies/quick-find.md). You can set the minimum remaining lifetime of a result.

**Search for proxies**

- [Cancel remaining requests when the goal is met](guide.md). The check ends without waiting for outstanding responses.
- [Count distinct exit IPs](guide.md). Proxies with the same confirmed exit count once.
- [Find distinct IPs across ports](guide.md). Several ports on one IP count as a single match.

**Trial of providers**

- [Save anonymised trial results](../proxies/provider-trial-ui.md). Anonymised data is available as HTML or JSON.
- [Compare actual trial costs](../proxies/provider-cost.md). Compare billing data with measured trial results locally.
- [Save trial timestamps for invoice checks](../proxies/provider-trial-ui.md). The JSON includes the start and end of the trial in UTC.
- [Estimate the cost of a trial series](../proxies/provider-trial-ui.md). Use tariffs to compare measured response costs by service.
- [Check trial exits against local rules](../proxies/provider-trial-ui.md). Identify distinct exits matching local blocklist entries.
- [Compare counts of distinct exit IPs](../proxies/provider-trial-ui.md). See which providers reuse the same exit within a trial.
- [Test providers under matching conditions](../proxies/provider-trial-ui.md). Test one HTTPS profile on equal numbers of entries from each provider.
- [Estimate usage before a provider trial](../proxies/provider-trial-ui.md). Review request count, byte limit and eligible equal sample before starting.
- [Compare the same proxies on multiple services](../proxies/provider-trial-ui.md). Reuse the same sample for two to four profiles.
- [Compare tariffs using trial results](../proxies/provider-cost.md). Estimate different plan costs using the same observations.

**Check of a purchase**

- [Audit a provider report against contract terms](../proxies/provider-audit.md). A local report assesses fulfilment of purchase terms from the sample.
- [Cross-check the network type in two databases](../proxies/purchase-history.md). See discrepancies between local data sources.
- [Audit itemised usage against a contract](../proxies/provider-audit.md). CSV usage details supplement the comparison of terms, counters and charges.

**Check of a site**

- [Apply a check bundle](../proxies/check-bundle.md). Check a site against a set of prepared rules.
- [Check the size of a returned page](guide.md). Responses outside the size limits fail the check.
- [Run checks from a configuration file](guide.md). One file specifies sites and success criteria for repeated runs.
- [Convert a check bundle to configuration](../proxies/check-bundle.md). You get a file for reuse with --config.
- [Reject pages containing unwanted text](guide.md). Filter out maintenance notices even with status 200.
- [Verify a site response by SHA-256](guide.md). A hash mismatch reveals a change to the content.
- [Check a site without downloading its body](guide.md). A HEAD request fetches the response headers.
- [Set site request headers](guide.md). Test a response using chosen permitted HTTP headers.
- [Check JSON field values](guide.md). Rules check the presence, type and value of nested fields.
- [Review a check bundle offline](../proxies/check-bundle.md). Review targets and restrict allowed hosts before starting.
- [Specify accepted site status codes](../proxies/check-proxies-against-website.md). You can accept individual HTTP codes or a range.
- [Verify the response content type](guide.md). Detect an HTML page returned in place of expected JSON.

**Check of your own proxies**

- [Check access through two proxies](../proxies/personal.md). One request to your HTTPS service tests a route through HTTPS and HTTP proxies.
- [Keep a port for a verified chain](../proxies/personal.md). An app can reach one verified service through both proxies.
- [Check your own proxy list with one command](../proxies/proxy-checker.md). Checks pasted or file proxy lists for alive addresses, country, speed and site forgery, excluding forged proxies from alive output.

**Checks of IPv4 and IPv6**

- [Check one site over IPv4 and IPv6](../proxies/personal-history.md). Test both addresses of one HTTPS domain through selected proxies.
- [Save a selection for IPv4 and IPv6](../proxies/personal-history.md). Save selected proxies from the IP family comparison as TXT.
- [Compare two IPv6 check runs](../proxies/personal-history.md). See regressions and recoveries for each pair of checks.
- [Compare saved IPv4 and IPv6 checks](../proxies/personal-history.md). See which IP family passed for each entry.
- [Choose how recent IPv6 exit evidence must be](../proxies/personal-history.md). Filter using the last one or two measurements over a day or week.
- [Match IPv6 site and exit histories](../proxies/personal-history.md). Compare saved checks of two profiles within one period.
- [Export an IPv4 and IPv6 comparison](../proxies/personal-history.md). A local JSON file contains the comparison results.
- [Select proxies passing both IPv6 checks](../proxies/personal-history.md). Select entries reaching the site with a confirmed IPv6 exit.
- [Check both a site and an IPv6 exit](../proxies/personal-history.md). Test site reachability and the address seen by the echo service separately.
- [Check a domain at a specified IPv6 address](../proxies/personal-history.md). Set a destination IP while preserving the HTTPS hostname.
- [Repeat one measurement in an IPv6 pair](../proxies/personal-history.md). Recheck the site or echo separately for a selected row.
- [Finish an interrupted paired IPv6 check](../proxies/personal-history.md). Restore rows and send only missing requests.
- [Select proxies by exit history](../proxies/personal-history.md). Select IPv6-only exits or exits observed on both IP families.
- [Download selected IPv6 proxies](../proxies/personal-history.md). Pass the selected proxy addresses to an app in a TXT file.

**Your own proxies**

- [Limit proxies from the same subnet](../proxies/personal.md). Keep a limited number per IPv4 /24 or IPv6 /64 subnet.

**Services**

- [Save your own set of services](../proxies/check-services.md). Copies of the check rules are saved with the set.
- [Set required and optional services](../proxies/check-services.md). You can require all or a set number of optional services to pass.
- [Update checks in a saved set](../proxies/check-services.md). Review changes against current catalogue definitions before updating.

**Speed and clean address**

- [Check whether a proxy exposes your IP](guide.md). An echo service returns the visible address and headers to assess anonymity.
- [Check IP addresses against DNS blocklists](guide.md). See whether an IP appears in the selected DNSBL zones.
- [Block individual addresses and subnets](guide.md). Local rules exclude IPs, networks and specific proxies from collection, checks and exports.
- [Exclude addresses with unknown reputation](guide.md). Strict checking excludes addresses with inconclusive DNSBL results from exports.
- [Limit speed test traffic and duration](../proxies/speed-test.md). Set maximum bytes and seconds per address.
- [Measure download speed using your own file](../proxies/speed-test.md). Compare proxy throughput using the same file.

**Comparison of providers**

- [Export provider measurements as JSON](../proxies/provider-report.md). Reuse the saved measurements to audit purchase terms.
- [Compare failure causes across providers](../proxies/provider-report.md). The report separates proxy, site and network errors.
- [Compare equal samples from a shared period](../proxies/provider-report.md). Use equal numbers of comparable provider checks for each profile.
- [Compare providers by sample size](../proxies/provider-report.md). Select up to ten profiles and a measurement count for each pair.

**Countries**

- [Exclude proxies from specific countries](../proxies/proxy-check-settings.md). List countries to keep out of the selection.
- [Use a local country database](../proxies/proxy-check-settings.md). Use your own GeoIP file for country lookups.

**Integrity of an answer**

- [Check a folder of responses against a reference](../proxies/integrity-batch.md). Compare saved responses offline, including compressed samples.
- [Compare a response with a local file](../proxies/integrity.md). A size or hash mismatch reveals a difference from the original file.
- [Use two references by default](../proxies/integrity.md). New personal checks for the server will compare both files.
- [Locate differences in saved files](../proxies/integrity.md). The report shows sizes, hashes and the first differing offset.
- [Remove a page reference](../proxies/integrity.md). Stop automatic comparison for one path while keeping the others.
- [Build rules for multiple files](../proxies/integrity.md). One profile combines up to eight URL and file pairs.
- [Update several site references together](../proxies/integrity.md). Preview a list of local files and apply it in one operation.
- [Check text and JavaScript together](../proxies/integrity.md). Each of the two site files gets its own verdict.
- [Build a check rule from a file](../proxies/integrity.md). Turn a reference copy into site check settings.
- [Remember a reference for a page](../proxies/integrity.md). Later checks of the exact URL compare the file automatically.
- [Prepare control files for your site](../proxies/integrity.md). The archive contains text and JavaScript with known contents.
- [Undo the last reference update](../proxies/integrity.md). Restore the previous references for one site.

**Results**

- Take the found proxies to Squid. A ready example turns the export into settings of Squid.
- Make a Markdown table of the found proxies. A ready example turns the export into a table for a page or notes.
- [Export proxies for Playwright, Prometheus, Surge, 3proxy and nginx](../proxies/export-formats.md). Exports checked proxies in five additional formats, failing closed when no live addresses remain.
- [Write working proxies to CSV or TSV on a schedule](../proxies/scheduled-export.md). Atomically updates the configured CSV or TSV table file when the export job runs.
- [Run an allowlisted local command after export](../proxies/scheduled-export.md). Runs one pre-approved local command after export without a shell and without network data in arguments.

<a id="expert-gateway"></a>

### The gateway and the API

**Access to the API**

- [Suspend an API key](../automation/api-access.md). Resume access without issuing another key.
- [Issue a temporary read subscription](../automation/api-access.md). A subscription grants limited read access until expiry.
- [Issue a restricted API key](guide.md). Limit operations, collections and lifetime.
- [Edit an API key description](../automation/api-access.md). Update a key’s name and purpose.
- [Rotate an active key secret](guide.md). Issue a new secret for the same key.
- [Revoke a key permanently](guide.md). End access while preserving its audit record.
- [Revoke a subscription before expiry](../automation/api-access.md). End access for one subscriber.
- [Inspect API keys and permissions](guide.md). Inspect key details without exposing secrets.
- [Review the key activity log](../automation/api-access.md). Administrators can review access changes.
- [Delete a revoked key record](../automation/api-access.md). Remove a revoked key from the list.
- [Use a work account for API access](../start/small-team.md). A Caddy and oauth2-proxy example shows how to require OIDC sign-in before requests reach the HTTP API. · `examples/team-oidc/compose.oidc.yml`

**Jobs over the API**

- [Quick-test one proxy via API](../automation/api-jobs.md). Create a job for one proxy.
- [Start collection and checks via API](../automation/api.md). Check stored addresses or collect new ones as checks run.
- [Find a job and inspect progress](../automation/api.md). Read status, scope and progress for one job.
- [Cancel a job through the API](../automation/api.md). Stop a specified check from a script.
- [Retry refusals after a service outage](../proxies/outage-retry.md). Review and retry only the approved part of a queue.
- [Retry a job with its original settings](../automation/api.md). The retry gets its own job ID.
- [Remeasure selected results](../automation/api-jobs.md). Retest without reusing fresh measurements.
- [Queue address collection](../automation/api-jobs.md). Collect candidates as a separate job.
- [Pause and resume a job](../automation/api.md). Resume within the original scope.
- [Check specified addresses via API](../automation/api.md). Test selected proxies in a background job.
- [Continue an approved private search](../automation/api.md). Review unfinished work and approve another pass.
- [Preview a private search plan](../automation/api.md). Preview a search from local measurements without starting it.
- [Watch several jobs for changes](../automation/api.md). Wait for changes and read a combined summary.
- [Control several jobs at once](../automation/api.md). Pause, resume or cancel selected jobs.
- [Read results before a job ends](../automation/api.md). Receive committed measurements in completion order.
- [Read job or service events](../automation/api-jobs.md). Track a single job or the whole service.

**Sources over the API**

- [Refresh a source through the API](../automation/api-sources.md). Submit a refresh and track its progress.
- [Configure a custom source through the API](../automation/api-sources.md). Add a source and update its settings.
- [Suspend or re-enable a source](../automation/api-sources.md). Keep the source settings while it is disabled.
- [Check source catalog support](../automation/api-sources.md). Identify supported catalog entries.
- [Inspect configured source origins](../automation/api-sources.md). Read details of each configured source.
- [Compare source contributions](../automation/api-sources.md). See overlap, unique contributions and cost.
- [Compare two suppliers on equal terms](../automation/api-sources.md). Evaluate two suppliers using the same criteria.
- [Compare sources across time periods](../automation/api-sources.md). Track how the same sources perform over time.
- [Preview a source refresh](../automation/api-sources.md). Inspect planned requests before downloading.

**Collections over the API**

- [Import proxies into a collection](../automation/api.md). Add prepared entries to the specified list.
- [Replace all collection members](../automation/api-pools.md). Replace the entire list in one request.
- [Find fresh matches without retesting](../automation/api.md). Retrieve saved matches from a private collection.
- [Merge two collections](../automation/api-pools.md). Add the second collection’s members to the first.
- [List accessible collections through the API](../automation/api.md). Clients see only lists within their scope.
- [Preview an import without writing data](../automation/api.md). Find errors before modifying the list.
- [Inspect and edit collection membership](../automation/api-pools.md). Add or remove addresses in the selected list alone.
- [Create or rename a collection](../automation/api-pools.md). Prepare a separate proxy list from a script.
- [Compare selections in one collection](../automation/api.md). Compare multiple filters in one request.
- [Archive a collection](../automation/api.md). Membership survives archival.

**Plans of groups**

- [Apply a group port plan](../gateway/group-plan.md). Create stopped groups and update approved rules together.
- [Validate group definitions in CI](../gateway/group-plan.md). Strict mode treats warnings as errors.
- [Save group settings to a file](../gateway/group-plan.md). Export all groups or select by name and tag.
- [Compare a plan with existing groups](../gateway/group-plan.md). See which ports and rules would change.

**Ports of groups**

- [Export ports for an HTTP client](../gateway/group-csv.md). Choose CSV columns manually or from a sample header.
- [Serve proxies that passed a site check](../gateway/group-ports.md). The group uses saved results for the selected target.
- [Set a group traffic allowance](../gateway/traffic-budget.md). Count both directions against a daily, monthly or lifetime limit.
- [Export group ports to the browser extension](../gateway/browser-groups.md). Move selected ports into Chrome or Firefox with a file.

**Rules of access**

- [Restore group rules from backup](../gateway/route-policy.md). A verified backup restores the previous restrictions.
- [Run a CI command through a group](../proxies/allowlist-from-usage.md). A trusted command uses a controlled set of destinations.
- [Extract destination rules from a PAC](../gateway/route-policy.md). Compare PAC decisions with the group and save supported rules.
- [Combine routes on one CONNECT port](../gateway/route-policy.md). Clients without PAC can route by HTTPS destination.
- [Undo the latest policy restriction](../proxies/allowlist-from-usage.md). Review and restore previous permissions.
- [Transfer client routes as JSON](../gateway/route-policy.md). Save and reload the client route list.
- [Transfer access rules by file](../gateway/route-policy.md). Export a group policy and apply it to another port.
- [Route local devices directly](../gateway/route-policy.md). Prepare proxy exceptions for specific local devices.
- [Test a policy decision for a site](../gateway/route-policy.md). Preview the decision without contacting the site.
- [Validate a policy file before import](../gateway/route-policy.md). Catch JSON policy errors before changing a group.
- [Allow or deny group destinations](../gateway/route-policy.md). Rules restrict access by domain, IP or network.
- [Route sites to different group ports](../gateway/route-policy.md). The first match selects a group, a block or a direct route.
- [Clear a group’s destination rules](../gateway/gateway-daily.md). Remove the saved destination policy from the port.
- [Build a PAC from client routes](../gateway/route-policy.md). Generate a browser configuration file after reviewing a route.
- [Build an allowlist from a log](../proxies/allowlist-from-usage.md). Use logged requests to keep only needed destinations.
- [Narrow group rules from a log](../proxies/allowlist-from-usage.md). Review and apply a narrower list to a stopped group.

**Profiles over the API**

- [Archive a check profile](../automation/api-jobs.md). Remove the profile from the active list.
- [List target presets](../automation/api-jobs.md). Select a preset service set for testing.
- [Inspect check profile versions](../automation/api-jobs.md). Retrieve settings for a particular revision.
- [Validate profile settings](../automation/api-jobs.md). Check a profile against current rules.
- [Clone a profile for another check](../automation/api-jobs.md). Edit a copy independently of its source.
- [Save a check profile revision](../automation/api-jobs.md). Store new settings under a separate version number.

**Pools over the API**

- [Enable automatic pool maintenance](../automation/api-pools.md). Start or pause maintenance of the target proxy count.
- [Diagnose a pool shortage](../automation/api-pools.md). See the shortfall and next attempt.
- [Read pool membership via API](../automation/api-pools.md). Retrieve the selected pool’s members.
- [Reserve proxies for a fixed period](../automation/api-pools.md). Temporarily reserve a bounded number of pool members.
- [Configure pool size and reserve](../automation/api-pools.md). Create a named pool and adjust its refill policy.
- [Release reserved proxies early](../automation/api-pools.md). Free reserved addresses on request.
- [Retest a pool collection via API](../automation/api-pools.md). Submit a new measurement job.
- [Refill a pool from its collection](../automation/api-pools.md). Select available collection members for the pool.
- [Extend a proxy reservation](../automation/api-pools.md). Keep an existing lease for longer.
- [Report proxy usage feedback](../automation/api-pools.md). Feedback applies to one target without changing global reputation.

**Schedules over the API**

- [Temporarily disable scheduled checks](../automation/api-jobs.md). Pause scheduled runs without deleting settings.
- [Configure check schedules via API](../automation/api-jobs.md). Create a schedule and edit its settings.
- [Review scheduled run counters](../automation/api-jobs.md). Read totals from recent scheduled runs.
- [Delete a schedule via API](../automation/api-jobs.md). Remove an obsolete schedule from a script.
- [Find the next check time](../automation/api-jobs.md). The response accounts for time zone and run window.

**Results over the API**

- [Request an explicit result selection](../automation/api-results.md). Restrict the response to an explicit selection.
- [Filter and sort paged results](../automation/api.md). Read large result lists one page at a time.
- [Read measurement history for a result](../automation/api-results.md). Track changes for one proxy over time.
- [Get top proxies via API](../automation/api-results.md). Retrieve the highest-ranked entries in a selection.
- [Get a random eligible proxy](../automation/api-results.md). Request a random sample within an allowed scope.
- [Look up why a proxy qualified](../automation/api.md). The result card includes a verdict and result age.

**Your own IPv6 network**

- [Encrypt the IPv6 proxy connection](../gateway/gateway-sessions.md). Prepare the server files for TLS connections.
- [Choose how to handle IPv4-only sites](../gateway/gateway-sessions.md). Block access or allow a direct connection from the server address.
- [Configure address rotation within a prefix](../gateway/gateway-sessions.md). Choose random, rotating or session-based addresses.
- [Prepare IPv6 proxy installation and rollback](../gateway/ipv6-prefix.md). Generate files for a Linux server with a dedicated prefix.
- [Get an IPv6 proxy connection string](../gateway/ipv6-prefix.md). Build a personal proxy entry with a session name from a saved plan.
- [Review the IPv6 setup plan](../gateway/ipv6-prefix.md). Review proposed server changes before creating files.

**Sessions**

- [Choose anonymity for one client](../gateway/gateway-sessions.md). An app requests anonymous or elite proxies.
- [Select a bound pool by login](../gateway/gateway-sessions.md). A client names an existing gateway binding.
- [Set a client latency limit](../gateway/gateway-sessions.md). Only proxies within the latency limit qualify.
- [Pin a proxy to a session](../automation/python-requests-rotating-proxy.md). Connections with the same session name reuse an available exit.
- [Request a protocol through the login](../gateway/gateway-sessions.md). A client selects its upstream protocol independently.
- [Set the proxy session lifetime](../gateway/gateway-sessions.md). Set how many minutes an exit stays tied to a session name.
- [Set countries in the client login](../gateway/gateway-sessions.md). An app can request proxies from selected countries.

**Change of the address**

- [Refresh a mobile proxy address manually](../gateway/gateway-rotation.md). Call the stored rotation link on demand.
- [Finish an interrupted cloud IP change](../gateway/gateway-rotation.md). Resume the operation with the selected provider.
- [Set the fallback order for proxy groups](../gateway/exit-rotation.md). Choose when to try personal, paid and public addresses.
- [Replace a cloud server IP](../gateway/gateway-rotation.md). Request a new address after confirmation and optionally keep the old one.
- [Request a new IP from a provider](../gateway/exit-rotation.md). The gateway calls the mobile provider’s rotation URL with a cooldown.
- [Rotate exits at a set interval](../gateway/exit-rotation.md). A timer changes exits even without a refusal.
- [Find cloud server addresses](../gateway/gateway-rotation.md). Find servers on Hetzner, DigitalOcean, Vultr, Lightsail or Scaleway.
- [Find an alternative address behind a CDN](../gateway/gateway-rotation.md). Check for an alternative address for a saved connection.
- [Find interrupted address changes](../gateway/gateway-rotation.md). List incomplete operations and dismiss a record.
- [Configure an address change link](../gateway/gateway-rotation.md). Save the request method and cooldown for a provider URL or forget it.
- [Reconnect an Android mobile data link](../gateway/gateway-rotation.md). A USB phone reconnects to the network via ADB.
- [Cap daily paid traffic](../gateway/exit-rotation.md). The gateway stops using paid exits when the UTC daily allowance runs out.
- [Restrict rotation to selected sites](../gateway/exit-rotation.md). Automatic switching applies only to listed hosts.
- [Cap daily paid connections](../gateway/exit-rotation.md). Set the daily number of connections through paid proxies in UTC.
- [Delay reuse of an exit](../gateway/exit-rotation.md). The site avoids the previous exit for a set time.
- [Reconnect a modem and compare IPs](../gateway/gateway-rotation.md). Check for an address change via ModemManager, HiLink or ZTE.
- [Reconnect a modem through a router](../gateway/gateway-rotation.md). Request a reconnection on Keenetic or OpenWrt.
- [Load custom exit lists](../gateway/exit-rotation.md). The gateway reads personal and paid proxies with credentials from files.
- [Connect a cloud provider account](../gateway/gateway-rotation.md). Store or remove cloud access in the system keyring.
- [Switch proxies on HTTP status](../gateway/exit-rotation.md). Choose plain HTTP status codes that trigger a change.
- [Switch proxies on matching page text](../gateway/exit-rotation.md). The gateway recognises a specified refusal message on an HTTP page.
- [Switch proxy after a connection failure](../gateway/exit-rotation.md). The gateway looks for a different exit for the next connection.
- [Preview a modem reconnection](../gateway/gateway-rotation.md). See which connections may be interrupted.
- [Preview the cost of changing a cloud IP](../gateway/gateway-rotation.md). Review changes and available pricing before approval.
- [Retry a safe request through another proxy](../gateway/gateway-rotation.md). Retries body-free GET, HEAD and OPTIONS on disconnect, 403, 407, 429 and 503 before response bytes leave; off by default.

**Traffic of the gateway**

- [Preview a route on a live port](../gateway/gateway-stats.md). See how the active group would handle a destination.
- [Inspect client destination formats](../gateway/gateway-daily.md). Counters separate names, IPv4 and IPv6 by protocol.
- [Count saved paid proxy traffic](../gateway/gateway-rotation.md). Counts bytes and requests handled by free exits instead of the paid tier without storing sites or addresses.
- [Keep images, video and fonts off paid proxies](../gateway/media-budget.md). Keeps HTTP media suffixes and exact media_domains off the paid rotation tier; off by default.

**Gateway**

- [Choose the proxy rotation order](guide.md). New connections use proxies sequentially or at random.
- [Set the gateway address and port](guide.md). Select the interface and port used by clients.
- [Filter the gateway proxy list](guide.md). Only exported proxies matching country, protocol and latency qualify.
- [Limit concurrent connections per proxy](../gateway/gateway-daily.md). The gateway skips a busy address at the connection limit.
- [Get a Python connection example](../gateway/gateway-daily.md). The HTTPX snippet uses the current gateway address.
- [Save the gateway as a Clash profile](../gateway/gateway-recovery.md). The profile points Clash at the local gateway.
- [Save a local gateway PAC](../gateway/gateway-recovery.md). The browser gets a file pointing to the local port.
- [Gateway client examples in Java, C#, PHP and Puppeteer](../gateway/gateway-clients.md). Minimal Java, C#, PHP and Puppeteer examples connecting to 127.0.0.1:8899 via environment variables.
- [Run your own WhatsApp or Signal proxy](../gateway/whatsapp-proxy.md). Review the plan, start a proxy in Docker and stop it on your own Linux server. · `proxy-workbench chat-proxy --help`
- [Collect data through the local gateway](../automation/data-collection-tools.md). Five examples show how to route requests from Python, Node.js, Go and R through the gateway. · `Guides → Five more open-source data collection tools via the local gateway`
- [Import an example workflow into n8n](../automation/n8n-proxy-workflow.md). Download the JSON file from the guide, import it into n8n in three steps, set the page URL and port in the Settings node; an empty pool or refusal stops the run with a visible error. · `docs/automation/n8n-proxy-workflow.json`

**Gateway over the API**

- [Store gateway settings through the API](../automation/api-access.md). Save limits and timeouts with revision checking.
- [Save a port-to-pool binding](../automation/api-access.md). Record a pool choice without starting a listener.
- [Read the configured gateway address](../automation/api-access.md). Read the configured host and port.

**Export over the API**

- [Prepare an export in the background](../automation/api-results.md). Create an export and monitor its status.
- [Check export compatibility with a client](../automation/api-results.md). See unusable entries and reasons for exclusion.
- [Download a prepared file via API](../automation/api-results.md). Retrieve a selected file from an authorised export.

**The API service**

- [Check remaining queue capacity](../automation/api.md). A script sees how many jobs can still be submitted.
- [Check server readiness](../automation/api-access.md). Monitoring distinguishes a live process from a ready service.
- [Read the app and API versions](guide.md). Clients can check versions before connecting.
- [Discover supported features](../automation/api-access.md). The installation reports available features and network limits.
- [Check API status and accessible pools](guide.md). One request returns the version, queue and permitted pools.

**USB modems**

- [Limit total traffic across modems](../gateway/trusted-networks.md). Several ports can share one byte allowance.
- [Open a temporary modem diagnostic port](../gateway/trusted-networks.md). Limit the duration and bytes of a CONNECT test.
- [Open a port per modem](../phone/usb-modems.md). Test an owned HTTPS service through multiple USB connections at once.
- [Inspect active Linux USB modems](../gateway/trusted-networks.md). Select a mobile profile for inspection.
- [Check modem routes before startup](../phone/usb-modems.md). Check interface binding without opening listeners.
- [Review a modem log offline](../phone/usb-modems.md). Summarise activity in a group session.
- [Monitor the mobile profile and SIM](../phone/usb-modems.md). Keep the modem group tied to the reviewed profile and SIM.
- [Save a modem activity log](../phone/usb-modems.md). Save a validated event stream for later review.

<a id="expert-phone"></a>

### The Android app

**Protection**

- [Choose countries for first and second servers](../phone/personal-vpn-android.md). Lets you pick separate countries for the first and second servers in a chain.
- [Connect for now through one server](../phone/personal-vpn-android.md). Lets you use one server when no pair is found and search for a pair later.
- [Find another server pair for double protection](../phone/personal-vpn-android.md). Looks for a new server pair and keeps the current one if none is found.
- [Choose your server position in a pair](../phone/personal-vpn-android.md). Sets whether your own server works as the first or second server in the chain.
- [Turn on double protection through two servers](../phone/personal-vpn-android.md). Sends traffic via two countries: the first server cannot see sites, the second cannot see your address.
- [Hide your address and block unserved traffic](../phone/personal-vpn-android.md). Blocks internet access until a working server is confirmed to hide your address.
- [Ask before switching to a public server](../phone/personal-vpn-android.md). Waits for your permission before switching to a free public server when yours fails.
- [Block unencrypted pages and mail on public servers](../phone/personal-vpn-android.md). Blocks unencrypted pages and mail on public servers and lets you allow them until disconnect.
- [Leave a public server that forges sites](../phone/personal-vpn-android.md). Periodically checks the authenticity of six sites on a public server and leaves if forgery appears.
- [View what is verified in this connection](../phone/personal-vpn-android.md). Shows timed checks for your visible address, site authenticity, unencrypted-page blocking, and Android settings.
- [Use only servers with a checked identity](../vpn/double-protection.md). Skips servers in whose place somebody on the way could answer.

**The reserve and difficult networks**

- [Test and enable blocking bypass without servers](../phone/phone-networks.md). Tests YouTube, Discord, and Instagram directly and turns on bypass without a server or hiding your address.
- [Connect through Tor in a restricted network](../phone/personal-vpn-android.md). Routes traffic through three Tor volunteer relays using bridges when ordinary servers do not respond.
- [Add your own bridges for Tor](../phone/personal-vpn-android.md). Saves your own Tor bridge lines and tries them before public ones.
- [Connect through Cloudflare WARP with masking](../phone/personal-vpn-android.md). Registers your phone with Cloudflare WARP after you accept its terms and connects with masking.
- [Leave WARP and delete your phone registration](../phone/personal-vpn-android.md). Withdraws consent for WARP and deletes your phone registration from Cloudflare.
- [Check an entry server from a task](../phone/personal-vpn-android.md). Tests a task address on mobile data without VPN and creates a reply without your address.

**A pool of your own servers**

- [Check your server set without starting VPN](../phone/personal-vpn-android.md). Checks site address lookups through each server in your set so you can pick a working one.
- [Connect to your server set and switch](../phone/personal-vpn-android.md). Keeps the connection under strict site-lookup checks and lets you switch servers without dropping VPN.
- [Reorder, remove a server, or delete set](../phone/personal-vpn-android.md). Moves a server first, removes it, or erases the whole server set and its encryption key.
- [Load your own server set from file](../phone/personal-vpn-android.md). Loads 1 to 8 servers from a .pwb or .txt file and stores them encrypted.
- [Configure backup, mobile data, and set apps](../phone/personal-vpn-android.md). Enables backup server switching, mobile-data-only mode, or limiting the session to 1 to 8 apps.
- [Start a mobile proxy over USB](../phone/personal-vpn-android.md). Starts a USB proxy with data and time caps to test your own site over mobile data.
- [Limit traffic and time for USB proxy](../phone/personal-vpn-android.md). Caps a USB proxy session up to 8 MB and 5 minutes, showing usage and saving remaining quota.
- [Connect to your set with backup failover](../phone/personal-vpn-android.md). Connects a server with 15-minute checks, blocks traffic until verified, and can fail over to backup servers.
- [Delete your saved server set and key](../phone/personal-vpn-android.md). Erases all saved servers in your set and their encryption key from the phone.
- [Reorder or remove a server from set](../phone/personal-vpn-android.md). Moves a chosen server to the top of your set or removes it and its password.
- [Limit your server set to mobile data](../phone/personal-vpn-android.md). Pauses the connection while blocking traffic on Wi-Fi and resumes it when mobile data returns.
- [Choose apps for one server-set session](../phone/personal-vpn-android.md). Sends 1 to 8 chosen apps through your set for one session while others connect directly.
- [Switch set server without dropping VPN](../phone/personal-vpn-android.md). Switches the active server or retries it without disconnecting VPN, with an option to cancel.

**Giving and receiving**

- [Check an address on mobile data](../phone/personal-vpn-android.md). Checks an address from a computer task link or QR code and prepares a text or QR reply.

**Rules for sites and apps**

- [Block ads and tracking while VPN runs](../phone/phone-extras.md). Blocks connections to a built-in list of ad and tracking addresses without downloading anything.
- [Set sites the server must open](../phone/phone-extras.md). Remembers up to four sites and chooses only a server through which all of them open.
- [Choose all sites or only blocked ones](../phone/personal-vpn-android.md). Switches between sending all sites or only blocked sites through the server.
- [List sites that always go through VPN](../phone/phone-networks.md). Adds your own sites that always open through VPN in blocked-sites-only mode.
- [List sites that open directly without VPN](../phone/phone-extras.md). Opens chosen sites like banks or shops past VPN while always-hide-address mode is off.
- [Turn fast QUIC mode on or off](../phone/phone-networks.md). Switches a mode where video starts sooner, though sites without a server may open less often.
- [Block ads and tracking over VPN](../phone/phone-extras.md). Blocks apps using VPN from reaching a built-in list of ad and tracking addresses without downloads.
- [Set required sites for server choice](../phone/phone-extras.md). Lets you list up to four sites so only a server opening all of them is chosen.
- [Change the list of apps without a leak](../phone/phone-extras.md). The new connection takes the apps over from the old one, so nothing goes out directly in between.

**Checks of the connection**

- [Compose a report on what works](../phone/personal-vpn-android.md). Prepares a list of working methods without your addresses or names to review and send.
- [Test opening blocked sites without servers](../phone/personal-vpn-android.md). Tests whether YouTube, Discord, and Instagram open directly without a server and lets you enable that mode.

**Your own servers and subscriptions**

- [Check all saved servers at once](../phone/phone-servers.md). Tests all saved servers in turn and shows the delay or failure next to each one.
- [Delete one saved server or the list](../phone/phone-servers.md). Removes one server or erases all saved servers, the subscription link, and the phone encryption key.
- [Load WireGuard or AmneziaWG settings from file](../phone/phone-servers.md). Reads a WireGuard or AmneziaWG .conf file or pasted text and adds its servers.
- [Pin one server or restore automatic choice](../phone/phone-servers.md). Locks the connection to one chosen server or switches back to picking the best automatically.
- [Remove all non-working saved servers at once](../phone/phone-servers.md). Removes servers from the list that failed to respond during the last full check.
- [Allow or disallow free public servers](../phone/phone-servers.md). Lets you allow or forbid finding and using free public servers at any time.

**Language, theme and updates**

- [Configure automatic updates and backup mirror](../phone/personal-vpn-android.md). Turns daily update checks on or off and sets a backup secure download address.
- [Set a backup mirror for app updates](../phone/personal-vpn-android.md). Sets a backup address or GitLab mirror when GitHub is blocked while still checking update signatures.

**Help**

- [Create an anonymous report on your network](../phone/personal-vpn-android.md). Builds a text with country, carrier, and working methods without addresses or keys to copy or share.

**Countries and free servers**

- [Take a list from a mirror only with the signature of the project](../vpn/server-lists.md). When GitHub is closed, the list comes from a mirror. A list of somebody else or a changed one is refused.

**Connection**

- [Change the address every 10, 30 or 60 minutes](../start/phone-android.md). The app looks for another server by itself and changes only when it answers already.
- [Control the VPN from Tasker](../start/phone-android.md). Allow Tasker on this phone to start and stop the VPN using a code. Tasker cannot disconnect the VPN while stronger protection is active. You can revoke access in the phone settings. · `More → Phone → Phone settings → Allow Tasker to control the VPN`

<a id="expert-system"></a>

### The program itself

**Start by itself**

- [Start the local gateway at system login](windows-login.md). On Windows and Linux, starts the proxy gateway at background login for this computer only.
- [Control the running app from command line](start-and-background.md). A second launch opens the existing window, while commands check status, quit, or start in background.
- [View background mode status and journal](start-and-background.md). Shows data and log folders, power and network status, and recent background mode events.

**Look**

- [Choose the terminal output language](../proxies/error-messages.md). Switches command-line messages and help between Russian and English via system language or environment variable.
- [Enable tab completion in your shell](../automation/completion.md). Outputs a Tab completion script for popular shells, optionally including public profile and group names.

**The icon next to the clock**

- [Set a custom system tray icon](platform-tray.md). Displays your chosen image file instead of the built-in icon in Windows or Linux system tray.

**Updates**

- [Verify downloaded release files without internet](start-and-background.md). Computes SHA-256 of chosen files in the browser and compares names and sums with built-in lists offline.
- [Verify release authenticity and sums in terminal](../development/signing.md). Verifies release files against GitHub build proofs, checksum lists, and file lists, either online or offline.
- [Check and download updates via signed catalog](../development/update-preflight.md). Verifies the update catalog signature locally or on GitHub and downloads the verified installer.
- [Install a verified update with encrypted rollback](../development/update-preflight.md). Verifies the OS installer signature, creates an encrypted recovery point, launches installation, and supports restoring data.
- [Download signed updates from custom mirrors](start-and-background.md). Downloads and resumes a signed catalog and installer from approved mirrors and prepares them for desktop verification.
- [Upgrade a portable build keeping previous copy](portable.md). Installs a signed Windows or Linux portable upgrade beside the old copy with profile backup and rollback.
- [Update a pipx install from offline mirror](pipx-update.md). Builds a second isolated pipx environment from signed offline packages and switches the launcher with rollback.
- [Verify a Desktop update key transition](../development/spare-key.md). The previous signer authorizes a change for one release. Verifying the catalog leaves the pinned key in place.
- [Hand the running VPN engine to an update](auto-update.md). On Mac and Linux you can enable handover during an update for compatible connections. It is off by default. · `Update action self-keep-connection`

**Finding a fault**

- [Inspect check losses and save diagnostics](when-something-breaks.md). Shows where addresses dropped, checks installation health, and saves a scrubbed editable diagnostic file locally.
- [Check installation and database upgrade via command](doctor.md). Checks dependencies, permissions, database, and ports offline, rehearses database upgrades, and optionally checks direct internet access.
- [Check direct internet access by command](doctor.md). Makes one explicit direct network request bypassing proxies to check whether your internet connection works.
- [Plan and rehearse a database upgrade](doctor.md). Estimates steps and space to upgrade a stopped database and can rehearse it on a temporary copy.
- [Check installation, Python, database, and ports](doctor.md). Checks Python, packages, data folder permissions and free space, database integrity, and local ports offline.
- [Find conflicts in local port settings](../gateway/port-diagnostics.md). Compares interface, API, and gateway ports with saved group settings without scanning other programs.
- [Explain a failure with local AI](../development/local-explanation.md). Asks a local Apple or Ollama model to explain a known error code without sending addresses.
- [Review local check failures over time](../vpn/target-health.md). Groups failed checks by reason and compares job histories, address types, and direct control checks.
- [Preview, edit, and save diagnostic bundle](when-something-breaks.md). Builds a summary with versions, stages, and sample rows, masks secrets, allows edits, and saves locally.
- [Try the program with real servers](../development/ci-checks.md). A nightly check on GitHub connects, breaks the connection, starts the VPN in Docker and counts what has worked.

**The project on GitHub**

- [Prepare a detailed bug report draft](issue-report.md). Creates an editable template with reproduction steps and a scrubbed run summary to copy into GitHub.
- [Suggest a public proxy or VPN list](../development/source-proposal.md). Checks duplicates, previews and optionally samples fifty addresses, then prepares an issue for GitHub or Gitea.
- [Toggle the project link line in exports](../development/project-sign.md). Turns the single project link line on or off in exported settings, reports, and shared pages.

**Messages**

- [Set up alerts for checks and pools](start-and-background.md). Alerts in the interface and system notices on finish, failure, working proxy drops, and missed schedules.
- [Watch pool health via terminal and webhook](../gateway/pool-alerts.md). Watches the active pool and schedules in the background and sends local webhooks or system notifications.

**Installing, moving, removing**

- [Run the Windows bundle with embedded Python](../development/windows-embedded.md). Standalone Windows bundle with embedded Python that runs from a folder without an installer or downloads.
- [Install the app via pip or pipx](manual.en.md). Installs the command line and local web interface into Python 3.11 or newer, optionally with tray support.
- [Launch the app directly from source folder](manual.en.md). Creates a local Python environment, checks needed packages, and launches the app via your system script.
- [Run in Docker as VPN or gateway](../automation/docker.md). Runs the Docker image as a home VPN proxy or a check, API, and rotating gateway stack.
- [Enable portable mode and choose data folder](portable.md). Stores data beside the app, adopts an older profile, or redirects all data to a chosen folder.
- [Build and install an offline kit](../proxies/offline-kit.md). Packages and verifies connection engine archives and Python packages for installing on a computer without internet.
- [Prepare packages for WinGet, Scoop, and Homebrew](../development/package-managers.md). Generates and verifies release package files for WinGet, Scoop, and Homebrew using verified checksums.
- [Move old data folder on first upgrade](kits-and-safety.md). Moves an older data folder with a backup on first launch and can preview the plan beforehand.
- [Move workspace and vault by encrypted archive](workspace-transfer.md). Packs workspace settings, lists, views, and vault into encrypted .pwbws, restores to a new folder, and verifies.
- [Preview moving data from older versions](kits-and-safety.md). Finds data folders from earlier versions and prints a move plan without changing any files.
- [Copy data folder to an empty folder](storage.md). After preview, copies database, settings, views, exclusions, and text lists into a new empty folder with verification.
- [Move settings between Windows and Linux portables](portable.md). Exports and imports a settings plan before launch to move between portable Windows and Linux builds.
- [Back up, upgrade, and verify portable builds](portable.md). Backs up, upgrades beside the old folder with rollback, and verifies signed Windows or Linux portable builds.
- [Run and carry the app on USB](portable.md). Keeps data, cache, and logs beside the app in portable mode with safe exit and path inspection.
- [Verify one offline pack for four systems](../start/without-internet.md). Check the size and signatures of a .pwpack file with Windows, Mac, Linux and Android installers. The separate server test runs outside the VPN only with your permission. · `python -m proxy_workbench.delivery.offline_pack verify one.pwpack --public-key-file publisher.pub`
- [Allow a backup download source](../start/without-internet.md). If backup addresses are configured, the command tries them after the main source only with your permission. The download goes outside the Workbench VPN. · `python -m proxy_workbench.delivery.offline_pack fetch-list --output fresh.txt --allow-network --allow-backup`

**Safety of the page**

- [Issue the first administrator API key](guide.md). Creates the first administrator key for API access and displays its secret value only once.
- [Issue an API key with chosen rights](guide.md). Creates an API key with chosen read, write, or admin rights and a set expiry date.
- [Rotate, revoke, and review API keys](guide.md). Lets you replace the secret, disable or revoke an API key, and view actions without showing secrets.
- [Protect the local page from other sites](kits-and-safety.md). Accepts requests only from this computer and checks the request source and one-time tab token.

**Access for guests**

- [Issue a read-only guest API key](../gateway/team-access.md). Writes a private read-only API key for chosen public lists and pools with limits and expiry.
- [List and revoke guest access keys](../gateway/team-access.md). Shows issued guest keys and statuses without secrets and revokes a chosen key without touching owner keys.
- [Preview guest key scope and rights](../gateway/team-access.md). Shows the chosen public lists and pools, read rights, and confirmation code without changing the database.

**A full disk**

- [Check free space before large writes](storage.md). Checks free disk space before restores, archiving, upgrades, or updates and stops safely if space is low.

**A kit without internet**

- [Build and receive an offline family kit](../phone/family-kit.md). Bundles the Android app, engines, encrypted profile, and printable sheet with a QR code for offline handover.
- [Prepare, sign, and install Android kit](../phone/mobile-kit.md). Creates and verifies an offline Android app folder with license and digital signature, installing over USB.
- [Build and install offline engine kit](../proxies/offline-kit.md). Packages and verifies official connection engine archives by SHA-256 and installs the engine without internet.
- [Create and verify offline delivery folder](../proxies/offline-kit.md). Bundles a verified installer or portable build, engine archives, and bilingual guide with SHA-256 checks.
- [Sign and verify offline delivery folder](../proxies/offline-kit.md). Creates and verifies a separate digital signature for an offline delivery folder using the sender's public key.
- [Create and verify offline Python packages kit](../proxies/offline-kit.md). Collects local Python packages, records their checksums, and verifies the bundle before installing offline.

**Damaged data**

- [Rebind password links after database restore](when-something-breaks.md). Checks and updates stored secret links in a restored database when vault identifiers have changed.
- [Roll back a database upgrade from backup](when-something-breaks.md). Restores a pre-upgrade database backup into a new empty folder after preview without touching current data.
- [Find leftovers from interrupted writes and crashes](doctor.md). Scans a data folder read-only for crash leftovers, temporary files, and interrupted updates with recovery advice.
- [Restore data from pre-update recovery point](../development/update-preflight.md). Verifies, compares, and restores into a separate folder the encrypted backup made before a desktop update.
- [Recover addresses removed during earlier import](when-something-breaks.md). Copies addresses removed by an earlier import into a new private list if still in the database.

**Privacy**

- [Block accidental password leaks in exports](storage.md). Scans database backups, settings exports, and diagnostics for passwords, tokens, and keys, blocking writes or masking them.
- [List the services the app can contact](../vpn/trust-and-checks.md). Lists built-in addresses and the purpose of each request offline. · `proxy-workbench where`

**A look from the phone**

- [Let a phone pick its subscription country](../phone/phone-control.md). Gives a phone five-minute QR access to pick a verified subscription country or return to yours.
- [Allow phone revocation or withdraw phone access](../phone/phone-control.md). Lets a phone end its subscription early, or lets you cancel temporary phone access without ending it.
- [Let a phone pause and resume port](../phone/phone-control.md). Lets a phone pause and resume its dedicated gateway port via one-time QR while keeping limits.
- [Let a phone stop and start port](../phone/phone-control.md). Lets a phone stop and restart its reserved gateway port via one-time QR while keeping all restrictions.
- [Let phone view subscription expiry and usage](../phone/phone-control.md). Issues a five-minute QR code so an active phone can view its subscription expiry and counted traffic.

**Copies of your data**

- [Restore a database into a new folder](storage.md). Previews and verifies SHA-256, then restores a chosen or earlier good backup into a new empty folder.
- [Verify and compare local database backups](storage.md). Verifies SHA-256 of all backups and compares dates, versions, lists, entries, profiles, and schedules.
- [Verify a restored database against its backup](storage.md). Re-checks that a restored database matches the backup structure, entries, and counts if the reply was lost.

**How data is stored**

- [Configure reversible check history archiving](../development/orphans.md). Moves finished checks older than ninety days into a separate archive after preview, with compaction and undo.
- [Review database copies from history splits](../development/retention-year.md). Verifies saved history recovery copies and estimates disk space used on stopped copies without deleting files.
- [Remove old checks and compact database](../development/retention-year.md). After preview, deletes checks older than a chosen age and expired results, with optional database compaction.
- [Archive unlisted failing addresses each week](../development/orphans.md). Archives failing addresses missing from public lists once or weekly, with preview, journal, and undo.

**Export and import of settings**

- [Encrypt, decrypt, and merge .pwsettings files](settings-transfer.md). Encrypts and decrypts settings or views as .pwsettings, screens out passwords, and merges views from two computers.
- [Import views from encrypted .pwsettings file](settings-transfer.md). Decrypts a .pwsettings file with a password, previews entries, and adds chosen views without changing existing ones.
- [Match transferred limits to local logins](../automation/workspace-plan.md). Matches transferred schedule and traffic-limit templates to local provider logins after a side-by-side review.
- [Export and restore a workspace plan](../automation/workspace-plan.md). Exports sources, profiles, pools, schedules, and rules to a file and builds a new folder after preview.

**Tools and search**

- [Turn a proxy on for developer tools with one command](../automation/developer-tools.md). The command names every settings file, asks first and writes the address of your VPN or gateway for git, npm, pip, Docker, VS Code and others.
- [Give the developer tools their old settings back](../automation/developer-tools.md). Removes only what the program has added: your comments, other lines and your own changes stay.
- [Check that the port of the developer tools is running](../automation/developer-tools.md). Shows the tools that are set and warns when the port is closed and they would be left without internet.
- [Start one program through the proxy](../automation/developer-tools.md). Codex, Claude Code, docker or git get the proxy variables for this start only, no file is changed.
- [Print Docker daemon and Compose VPN setup](../automation/docker.md). Prints Docker daemon (docker pull) setup, container-via-VPN Compose and undo steps without editing system files.
- [Inspect proxy layers and configure WinHTTP](../automation/shells-winhttp-excel.md). Explains WinINet, WinHTTP, PowerShell and Mac terminal proxy layers and configures WinHTTP only with consent and offline undo.
- [Diagnose HTTP 407 NTLM and Negotiate corporate proxies](../automation/windows-proxy-407.md). Detects NTLM and Negotiate in HTTP 407 responses without asking for or storing Windows passwords and explains next steps.
- [See which hosts a single command contacts](../automation/watch-ai-traffic.md). Shows only host names, byte counts and timestamps for one command without TLS decryption or saved content; off by default.
- [Set a proxy for Android emulators only](../automation/android-emulator.md). Configures a proxy for Android emulators only via 10.0.2.2 with saved previous value and offline undo.
- [Examples for Playwright, Selenium, Scrapy, GitHub Actions and list API](../automation/browsers-and-scrapers.md). Ready examples for authenticated proxies, a local HTTP bridge for SOCKS5, multi-country checks and the keyless free proxy list.
