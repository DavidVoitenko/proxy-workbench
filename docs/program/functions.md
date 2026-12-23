<!-- Generated. Edit packaging/functions/*.json and run python packaging/functions/build.py -->

# All functions

[Русский](functions.ru.md)

1155 functions of version 4.0.0, taken from its code. First those for everybody, then those for experienced people.

- For everybody: [The VPN on the computer](#simple-vpn) · [Proxies](#simple-proxies) · [The gateway and the API](#simple-gateway) · [The Android app](#simple-phone) · [The program itself](#simple-system)
- For experienced people: [The VPN on the computer](#expert-vpn) · [Proxies](#expert-proxies) · [The gateway and the API](#expert-gateway) · [The Android app](#expert-phone) · [The program itself](#expert-system)

## For everybody

<a id="simple-vpn"></a>

### The VPN on the computer

**Double protection**

- [Find a server pair in different countries](../vpn/double-protection.md). The app looks for two servers with no apparent common owner and tests the route through both.
- [Choose entry and exit countries](../vpn/double-protection.md). Set the first server's country and the country that websites see.
- [Switch to another server pair](../vpn/double-protection.md). The app takes a tested backup pair or searches for a new one.
- [Maintain double protection after a failure](../vpn/double-protection.md). If a pair fails, the app seeks a replacement without dropping to a single server on its own.
- [Require Tor for the connection](../vpn/double-protection.md). If Tor stops, the connection stays closed until Tor returns.

**Devices at home**

- [Connect a TV or console through the computer](../phone/other-devices.md). Use the proxy address and port for videos and downloads while games may connect directly.
- [Find connection options for a TV without proxy settings](../phone/other-devices.md). The guide explains when screen mirroring or a router can help, including options for Xbox.
- [Approve access for a new device](../phone/other-devices.md). Check the device address, approve or decline its request and reconsider a previous denial.
- [See which devices use the connection](../phone/other-devices.md). The list shows allowed devices, their addresses and connection status.
- [Disconnect one home device](../phone/other-devices.md). Revoke one device's access while keeping other devices connected.
- [Stop sharing with all home devices](../phone/other-devices.md). The app closes the sharing port and forgets approved devices.
- [Save WireGuard settings for a router](../phone/other-devices.md). Turn a compatible personal key into a router file for home use without the computer.
- [Prepare a server list for OpenClash](../phone/other-devices.md). The file includes compatible working servers so the router can switch between them.

**Access for others**

- [Use a friend's internet connection](../vpn/access-for-others.md). Paste an invitation to connect through someone you trust.
- [Share your internet with family or friends](../vpn/access-for-others.md). Guests can go online through your computer using your IP while it is on.
- [Grant access for a limited time](uninstall.md). Access expires automatically after one, seven or thirty days.
- [Limit guest count and traffic](../vpn/access-for-others.md). Set a guest count and a daily data allowance before sharing.
- [Check data usage by guest](../vpn/access-for-others.md). The guest list shows how much data each person has used.
- [Revoke one guest's invitation](../vpn/access-for-others.md). The selected guest loses access while everyone else can stay connected.
- [Replace a revoked guest invitation](../vpn/access-for-others.md). Give a freed place to another person with a new invitation.
- [Stop sharing internet with guests](../vpn/access-for-others.md). End access for all invited guests at once.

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

**Ways around blocks**

- Open a website without a server. The app tries to get past name-based filtering while leaving your IP visible.
- Connect Telegram without your own server. A local proxy link provides access to Telegram while the app runs.
- Get a Cloudflare WARP key. After you accept the terms the app registers your computer, finds a working WARP endpoint and saves the key.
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
- [Reconnect when the network changes](../vpn/connection-control.md). After a network change the app looks for a working connection again.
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

**Countries and servers**

- [Connect through a chosen country](../vpn/vpn-countries.md). Search by name or country code to find a server with a verified exit there.
- [Compare available countries by latency](../vpn/vpn-countries.md). The list distinguishes verified locations from advertised ones and shows response times.
- [Choose a country by speed](../vpn/vpn-countries.md). The search drops the country restriction and looks for a fast server.
- [Try more servers in the chosen country](../vpn/vpn-countries.md). If the first search fails, the app checks another batch of servers.
- [Exclude countries from automatic selection](../vpn/internet-connection.md). The app skips excluded countries and switches servers if it discovers the location later.
- [Try a favourite server first](../vpn/vpn-countries.md). The star keeps the server's priority when the list refreshes.
- [Switch servers within a country](../vpn/vpn-countries.md). Choose another tested server from the current country's list.
- [Change IP by switching servers](../vpn/connection-control.md). The app selects another available server taking previous choices into account.

**Phones**

- Set up Workbench VPN on Android. The computer shows an app installation code followed by codes for your servers and available reserve.
- Send a personal server to an iPhone. Scan a code to open a temporary page for installing a compatible app and adding the server.
- Connect an iPhone through free servers. The phone gets a public server list that refreshes while the computer is on.
- [Connect an iPhone without installing an app](../phone/other-devices.md). On the same Wi-Fi network the phone uses the connected computer's proxy.
- [Connect several iPhones through one computer](../phone/other-devices.md). Each additional phone gets its own code while other devices remain connected.
- Send keys to a chosen app. The app prepares a QR code, link or file and flags incompatible servers.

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
- Map columns during import. You can assign meanings to ambiguous table headings.
- Append a file to a collection. New addresses are added while earlier entries stay in place.
- [Check your own password-free list](../start/check-my-list.md). Paste one address per line and check them against your site.
- [Preview a list before importing](guide.md). See usable rows, errors and duplicates in TXT, URI, CSV and JSON.
- [Replace a collection from a file](guide.md). After confirmation the list contains the imported addresses.
- [Recover addresses removed by replacement](guide.md). Addresses still in the database go into a separate private collection.

**History and comparison**

- [Find differences from a baseline proxy](guide.md). Compare latency and success rates and hide identical rows.
- Compare two export reports. See which figures changed between exports.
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
- [Collect addresses from 112 feeds](guide.md). All supported feeds in the built-in catalogue are enabled.
- [Collect addresses without checking them](guide.md). Unique addresses are saved for later checks.
- Add newly published feeds. You can add feeds published since your installed version came out.
- [Disable public feed downloads](../start/check-my-list.md). Previously collected addresses stay available without new public downloads.
- Preview a feed before adding it. You can test reachability and parsing without adding proxies to the database.
- Remove feeds with no working addresses. Feeds with no working proxies among at least 20 addresses in the last export are removed.
- [Collect proxies from 13 feeds](guide.md). The quick set reduces collection time.
- Review each feed download. See rejected and blocked lines and working addresses by feed.
- Restore the built-in feed list. The editor is repopulated with built-in feeds.
- Find a feed in the catalogue. You can search by publisher, name, format, protocol and status.
- Choose a preset feed set. You can enable feeds for one protocol or purpose together.
- See what was verified about a feed. You can distinguish a site response from format and freshness checks.
- Check feed access terms. See the provider terms, review date and original link.
- Choose individual feeds to collect. You decide which feeds supply addresses.
- Update the built-in feed catalogue. The app identifies new, changed and retired entries.
- Add your own feed by URL. The app will collect addresses from the specified feed.

**Collections**

- [Add addresses to a chosen collection](guide.md). Pasted entries are added only to the open list.
- [Save collection comparison totals](guide.md). The CSV shows matches and differences before and after searching.
- Create a separate proxy collection. Keep your list separate from the public database.
- [Find an address or port in a collection](guide.md). Search covers every page of the list.
- [Compare two collections](guide.md). See matches and differences by protocol, address and port.
- [Remove an address from one collection](guide.md). Other lists containing this address stay intact.
- Check just one collection. Only the selected list is checked.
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

- Fill only empty notes. Keep existing notes when editing in bulk.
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

**Results**

- Restore previously excluded addresses. Addresses become available for results and export again.
- Block selected proxies. Exclude selected addresses from further checks.
- Cancel pending address rechecks. Checks that have not started are removed from the queue.
- Choose result table columns. Keep only relevant measurements on screen.
- [Copy addresses from results](manual.en.md). Copy one page or a custom selection.
- [Inspect connection attempts for a service](guide.md). Filter the measurement’s attempts by service and outcome.
- Hide addresses from results and exports. Excluded rows remain in the database and collections.
- [Jump to a results page](guide.md). Go directly to a page in a large table.
- [Select matching addresses across all pages](guide.md). Act on the page, selected rows or every matching result.
- [Compare rankings across pages](guide.md). Pin one result to compare its score with another.
- Recheck selected results. Refresh measurements for chosen rows only.
- [Refine a selection before a batch action](guide.md). Keep or remove selections across pages by address or port.
- [Understand a proxy’s ranking](guide.md). See how quality, history and sources affect the rank.
- [Rank proxies by a chosen measure](guide.md). Sort by quality, latency, stability, survival or download speed.
- [Assess proxy stability from past results](../proxies/result-stability.md). The card explains the rating using recorded observations.
- [Browse results by freshness and status](guide.md). See fresh and expired results, errors, rule rejections and undated records.
- [View measurements for each proxy](manual.en.md). Each row shows latency, variation, success rate, speed and age.
- [Forecast when saved checks expire](guide.md). See how many results remain current in 5, 15 and 60 minutes.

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
- Find a service by check type. Search by name, site, category or what the check establishes.
- Estimate requests to selected services. See requests per pass and the response size limit.
- [Check which AI services let a proxy in](../start/ai-services.md). ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney and Mistral, each on its own.
- Check the Cloudflare diagnostics page. The app looks for the IP field in the Cloudflare response.
- Delete a custom service set. Remove a custom set from the catalogue.
- Check access to the Discord API. The response must contain the Discord gateway address.
- Check whether well-known sites open. GitHub, Wikipedia, Telegram, Signal, Reddit, Instagram, TikTok, X, Bing and DuckDuckGo, each on its own.
- Check the Google test endpoint. The check expects an empty response with status 204.
- See when a service check passes. The card shows requests, success criteria and limitations.
- Check the Microsoft sign-in service. The public service description must include an authorisation endpoint.
- Check access to the OpenAI API. The expected rejection of a request without a key confirms that the API responds.
- Apply a preset service set. Use preset check criteria for a specific task.
- Check access to the Steam store. The check expects status 200 from the storefront.
- Check YouTube connectivity. A 204 response confirms access to the test endpoint without testing playback.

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

- Filter results by anonymity level. Show proxies that hide your IP or just elite proxies.
- [Find out why the export is empty](guide.md). The diagnostic shows which conditions excluded addresses.
- Filter failures by cause. Isolate connection, login, blocking, rate limit or server errors.
- [Find responses with a hash mismatch](../proxies/integrity.md). The filter shows checks with an unexpected SHA-256.
- View results from one collection. See measurements for the selected list.
- [Select proxies by network type](guide.md). Select mobile, residential, ISP or hosting addresses.
- Filter results by success rate. Compare selections under different success requirements.
- Filter results by latency. Set a limit in milliseconds or select responses under 300 ms.
- Show proxies using a selected protocol. Limit the table to HTTP, HTTPS, SOCKS4 or SOCKS5.
- Find a proxy in results. Find a row without paging through the table.
- Find IPs confirmed clean. See saved results with a confirmed clean IP status.
- Find addresses with measured speed. Keep rows with a download speed measurement.
- [Keep only stable proxies](../proxies/result-stability.md). Filter using recorded observations without new requests.
- Limit the number of displayed results. Keep a set number of top-ranked rows.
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

<a id="simple-gateway"></a>

### The gateway and the API

**Ports of groups**

- [Assign a separate port to a proxy group](../gateway/group-ports.md). A group serves a chosen pool or export over one HTTP and SOCKS5 port.
- [Start or stop a group port](../gateway/group-ports.md). Control availability for each group separately.
- [Filter proxies for a group port](../gateway/group-ports.md). Narrow the list by tag, country, protocol and latency.
- [Build a group from selected addresses](../gateway/group-ports.md). Only proxies selected in Results can be served on this port.

**Change of the address**

- View refusals and exit changes. Counters show each group’s activity without listing sites.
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

- [Connect through a found free proxy](../phone/personal-vpn-android.md). Checks a selected proxy in full and saves it as a connection server.
- [Copy or share found free proxies](../phone/personal-vpn-android.md). Copies an address, link, or the full list of working proxies for browsers and other apps.
- [Filter free proxies by country and type](../phone/personal-vpn-android.md). Restricts the search and displayed list to a chosen country and HTTP or SOCKS5 protocol.
- [Find working free proxies from public lists](../phone/personal-vpn-android.md). Reads public lists and displays proxies that opened a protected page twice.
- [Recheck one found free proxy](../phone/personal-vpn-android.md). Retests availability and response time for one selected proxy.
- [Filter free proxies by country and protocol](../phone/personal-vpn-android.md). Filters the free proxy search and list by a chosen country and HTTP or SOCKS5 protocol.
- [Recheck a selected free proxy](../phone/personal-vpn-android.md). Tests one previously found proxy again to check whether it still answers and refresh its latency.

**The reserve and difficult networks**

- [Sign in to hotel or cafe Wi-Fi past VPN](../phone/personal-vpn-android.md). Opens the network sign-in page inside the app without keeping cookies or exposing other apps.
- [Detect wrong device clock and open date settings](../phone/personal-vpn-android.md). Reports that a wrong phone clock breaks certificate checks and opens date settings.
- [Connect from reserve in an allowed-sites-only network](../phone/personal-vpn-android.md). Keeps up to 100 working servers ahead of time and tries them automatically when only approved sites open.

**Protection**

- [Read who sees traffic and what is safe](../start/is-it-safe.md). Explains what each server type owner can see and what the app cannot guarantee.

**Giving and receiving**

- Accept an invitation from a relative with computer. Shows the setup steps and accepts an invite link or QR code shared from Proxy Workbench on a computer.
- [Open a received bundle with servers and update](../phone/personal-vpn-android.md). Unlocks a `.pwopen` bundle, verifies the APK signature inside, and offers to add servers or install an update.
- [Send the app APK file without internet](../phone/personal-vpn-android.md). Shares the installed APK file through Bluetooth, Quick Share, or a messenger.
- [Share the app and servers over local Wi-Fi](../phone/personal-vpn-android.md). Starts a temporary 15-minute local page with a QR code to transfer the app and servers over Wi-Fi or hotspot.
- [Share own servers password-protected by file or codes](../phone/personal-vpn-android.md). Seals selected own servers with a new one-time password into a `.pwb` file or a series of QR codes.
- [Send app APK and servers as files offline](../phone/personal-vpn-android.md). Shares the installed APK via Bluetooth, Quick Share, or messenger and optionally encrypts selected own servers into a password-protected .pwb file.
- Transfer own servers via QR code series. Encrypts selected own servers with a one-time password and displays them as one or more sequential QR codes for another phone to scan.
- Open a received .pwopen or .pwb handoff file. Opens a .pwopen or .pwb file offline, unlocks password-protected servers, verifies any bundled APK signature, and offers to add servers or install an update.

**Connection**

- [Set up always-on VPN and block without VPN](../phone/personal-vpn-android.md). Shows the steps and opens Android settings for always-on VPN and blocking connections outside it.
- [Automatically reconnect and switch a dropped server](../phone/personal-vpn-android.md). Automatically finds a replacement and restores the connection when a server drops or degrades.
- [Manage closed internet from notification on server loss](../phone/personal-vpn-android.md). Lets you open sites without a server or disconnect from the notification when all servers fail.
- [Turn VPN on and off with one button](../phone/personal-vpn-android.md). Starts finding a working connection or stops the active VPN; asks about public servers on first tap.
- [View session timer, traffic graphs, and address status](../phone/personal-vpn-android.md). Displays session duration, download and upload graphs, and whether sites see your address.
- Fix disabled notifications and battery restrictions. Warns when notifications are off or battery optimization is active and opens the matching Android settings.
- [Restore VPN after phone reboot or app update](../phone/personal-vpn-android.md). Automatically restores an active open-mode VPN after reboot or app update, or posts a notification with a Connect button.

**Rules for sites and apps**

- [Exclude selected apps such as banks from VPN](../phone/personal-vpn-android.md). Routes up to 50 selected apps directly past the VPN while all other apps stay covered.
- Keep home printer, TV, and router reachable. Routes local network addresses past the VPN so home devices stay reachable.

**Checks of the connection**

- [Check whether nine AI services accept current address](../phone/personal-vpn-android.md). Checks ChatGPT, Claude, Gemini, and other AI services from your address or through the active server.
- [Find a server that works with chosen AI services](../phone/personal-vpn-android.md). Finds and connects a server accepted by all AI services you selected.
- Check whether network allows only approved sites. Tests whether the current network restricts traffic to an approved allowlist of sites.
- [Check VPN speed, address cleanliness, and leaks](../phone/personal-vpn-android.md). Measures speed and latency, inspects exit address cleanliness, and checks for IPv4, IPv6, and DNS leaks.
- [View and report an app crash log](../phone/personal-vpn-android.md). Keeps the last crash trace without sites or keys for 14 days so you can copy it or open a GitHub issue.
- [Diagnose why a site fails and open it](../phone/personal-vpn-android.md). Tests a site through the server or directly, names the failure reason, and offers the action that helps.
- [Check access to nine AI services](../phone/personal-vpn-android.md). Checks whether ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney, and Mistral accept the current IP or refuse it.
- [Find a server for selected AI services](../phone/personal-vpn-android.md). Finds and connects to a server accepted by all marked AI services and displays their status on the home screen.
- [Check VPN server IP address cleanliness](../phone/personal-vpn-android.md). Shows how sites see the server IP: country, provider, network type, VPN/proxy/Tor status, and presence in three blacklists.
- [Check VPN connection for traffic leaks](../phone/personal-vpn-android.md). Checks whether real IPv4, IPv6, or DNS queries leak past the VPN and whether Android routes all public traffic into it.
- [Measure VPN download, upload, and delay](../phone/personal-vpn-android.md). Measures download, upload in Mbit/s, and latency through the active connection, explains what it is enough for, and saves the server's speed.

**Your own servers and subscriptions**

- [Add your own server or proxy by link](../phone/personal-vpn-android.md). Accepts a link, seller proxy line, or server list, tests connectivity, and saves entries in encrypted storage.
- Import and refresh a server subscription link. Downloads a server list from an `https://` subscription link and lets you refresh it later with one tap.
- [Test an imported list and keep working servers](../phone/personal-vpn-android.md). Tests an imported list before saving and lets you keep only the servers that respond.
- Open server links and files from other apps. Accepts server links and `.pwopen` or `.pwb` files via tap or Share menu and opens a review screen before saving.
- Add servers via QR camera, image, or series. Scans a key, link, task, or encrypted QR code series with the camera or from a saved image.

**Countries and free servers**

- [Choose a connection country or fastest server](../phone/personal-vpn-android.md). Finds a verified server in the chosen country or automatically picks the fastest one.
- [Keep searching a country or pick nearby one](../phone/personal-vpn-android.md). Tests the next batch of servers in the chosen country or offers recently working nearby countries.
- [Switch server in a country or star favourite](../phone/personal-vpn-android.md). Switches to another found server in the same country and stars one to try it first.
- [Search countries by name, code, or city](../phone/personal-vpn-android.md). Filters the country list by name, two-letter code, common alias, or major city.

**Language, theme and updates**

- [Check, download, and install a signed update](../phone/personal-vpn-android.md). Checks for a newer release, verifies its checksum and developer signature, and installs the APK.
- [Choose app language separately from phone language](../phone/personal-vpn-android.md). Switches the app interface between 18 languages or follows the phone system language.
- [Switch between dark, light, or phone theme](../phone/personal-vpn-android.md). Sets the app interface to dark, light, or following the device theme.
- [View GPL-3.0 licence and embedded third-party notices](licences.md). Opens the GPL-3.0 licence text, source link, and licences of embedded libraries and Mihomo.
- [Enable or disable automatic app updates](../phone/personal-vpn-android.md). Checks GitHub daily and on startup, downloads over Wi-Fi, verifies signature and SHA-256, and installs while idle on Android 12+.
- [Choose app interface language](../phone/personal-vpn-android.md). Switches the app language independently of the phone across 18 languages or follows the phone language.

**Help**

- [Read GPL-3.0 licence and open app source](licences.md). Shows the GPL-3.0 terms, full offline licence text, and a link to the app's source tree on GitHub.
- [View licences of bundled libraries and Mihomo](licences.md). Lists all third-party components bundled in the APK with versions, full offline licence texts, and source links.
- [View and copy local app crash report](../phone/personal-vpn-android.md). Saves Java, core, native crash, or ANR details locally for 14 days without sites or addresses, prompting on next launch and in Help so you can read and copy them.
- [Open Android notification and battery settings](../phone/personal-vpn-android.md). Alerts when notifications are off or battery optimization can kill the VPN and opens the exact Android settings pages.
- [Read built-in safety and risk guide](../start/is-it-safe.md). Explains offline who sees traffic for each connection type, what is protected, what is not, and five recovery steps if credentials were entered via a stranger's server.
- View app version and help hub. Displays the installed Workbench VPN and Mihomo versions and groups links to safety advice, received files, entry checks, crash reports, and licences.

**Messages and the quick button**

- [Get notified when IP becomes visible or blocked](../phone/personal-vpn-android.md). Alerts in the notification shade on fallback without a server, via WARP/home address, or when traffic is held closed, with quick actions to Disconnect, Open without a server, or Connect.
- [Receive notification when an update is ready](../phone/personal-vpn-android.md). Notifies once per release when an update is found on mobile data or downloaded and opens installation on tap.
- [Receive alerts when VPN stops or after reboot](../phone/personal-vpn-android.md). Restores open VPN after phone reboot or app update, or posts a high-priority notification when VPN stops unexpectedly with a Connect action where allowed.
- [View VPN status and disconnect from notification](../phone/personal-vpn-android.md). Displays a persistent notification with current VPN status or pool server number and a one-tap Disconnect button.

<a id="simple-system"></a>

### The program itself

**Start by itself**

- Start the app at system login. Starts the background host without opening a browser via the Windows Run key, macOS LaunchAgent, or Linux XDG entry.
- Handle computer sleep and network changes. Marks active jobs suspended on sleep, coalesces missed schedules on wake, and recovers the gateway when the network changes.

**Look**

- Choose the page opened at startup. Asks on first launch whether to open blocked sites or find proxies, and lets you change the start tab later.
- Switch between simple and advanced views. Simple view keeps main screens minimal, while advanced mode reveals all tabs, tables, and detailed controls.
- Use the narrow window sheet layout. Below 768 pixels wide, adapts navigation and moves settings and filters into dismissible bottom sheets.
- Switch between dark and light themes. Switches all pages between the default dark theme and light theme and remembers the choice in the browser.
- Choose one of twelve interface languages. Switches the interface, error messages, and tray menu to one of 12 languages.

**Demo**

- Explore the offline demo with sample data. Lets you filter, sort, inspect history, and compare five synthetic checks without installing the app or making network requests.

**Easier to read**

- Navigate the interface by keyboard. Supports full keyboard control across tabs, menus, lists, and dialogs with a visible focus ring and focus restoration.
- Disable animations via system motion preference. Turns off transitions, smooth scrolling, number animations, and sparkline motion when prefers-reduced-motion is set.
- Use the interface with a screen reader. Labels dialogs, icon controls, and status regions while keeping background results table updates quiet.
- [Tell connection state by tray icon shape](../vpn/internet-connection.md). Shows connected, off, and lost states by distinct icon shapes in the menu bar and tray rather than colour alone.

**The icon next to the clock**

- Use the macOS menu bar item. Displays proxy counts, connection status, and a control menu in the top bar while the browser tab is closed.
- [Enable the Windows and Linux tray icon](platform-tray.md). Shows a system tray icon with status tinting and menu, falling back to a minimized status window if Explorer rejects the icon.
- [Control internet connection from the tray](../vpn/internet-connection.md). Lets you connect, switch to another server, disconnect, and turn off the system proxy without opening the browser.
- [Control scans and gateway from the tray](platform-tray.md). Opens the web UI, pauses or starts a scan, starts or pauses the local gateway, and quits the app.

**Tools and search**

- [Browse tasks on the All Tools page](all-tools.md). Lists features available on your system grouped by user goals, with a separate section for expert tools.
- [Search tools by plain words or country](all-tools.md). Matches tool tiles and sections by plain words, synonyms, and country names, falling back to closest matches.
- [Jump to a tool with hints and return bar](all-tools.md). Opens the target control or prerequisite step, temporarily borrows advanced mode when needed, and shows a return bar.
- [Open Try More suggestions under simple pages](all-tools.md). Shows two related next-step tool tiles at the bottom of each simple page.
- [Find any tool or section with Ctrl+K](all-tools.md). Opens a keyboard-navigable search dialog across tools, headings, guides, and About, revealing collapsed sections.

**Licences**

- [View app and bundled component licenses](licences.md). Displays the MIT and Android GPL-3.0 terms, third-party packages inside this copy, bundled list count, and source links.
- [Open all license texts on one page](licences.md). Opens a single plain-text document with the full license texts of the app, Mihomo, and third-party libraries offline.

**Updates**

- [Automatically update the installed app](auto-update.md). Checks GitHub daily, downloads and verifies the release via SHA256SUMS, backs up data, and installs on quit or on click with rollback on failure.
- [Check GitHub release notices without self-update](version-notice.md). When running without the desktop host, checks GitHub releases manually or daily, shows notes, and lets you skip a version.

**Finding a fault**

- Follow the interactive getting started guide. Walks step by step through four starter tasks and jumps focus directly to each relevant control.
- [Read the workflow guide, FAQ, and privacy note](../privacy.md). Explains the four-step proxy workflow, answers common questions, and opens the bundled privacy document.
- Open inline glossary explanations next to settings. The '?' button next to anonymity, judge, DNSBL, PAC, and session controls explains the term and links to local help.
- [Read the “How safe is it?” safety guide](../start/is-it-safe.md). Explains who sees traffic for each connection type, what the app protects, its limits, and recovery steps after entering a password.
- [Inspect recent interface errors with advice](../proxies/error-messages.md). Keeps up to 20 recent errors for 15 minutes without secrets, suggests next steps, and copies a safe JSON summary.
- [Get safe advice on startup error or busy port](doctor.md). Shows fixed startup advice in the console or native dialog on launch failure, and offers retry or a free port on port conflict.
- Check current installation health in UI. Displays version, database schema, scope, job, freshness and limit checks on the help page.
- Inspect check funnel and zero results. Shows at which stage addresses were lost, names the zero-result cause and suggests an action per reason.
- [Look up an error code offline](doctor.md). Prints a plain explanation and next step for any known terminal, API or startup error code offline.
- [Show plain advice when startup fails](doctor.md). Prints a short plain cause and matching doctor command in the terminal or a native alert instead of a traceback.
- [Draft a short report from failure](about-page.md). Shows the exact short text with version, area and error codes without addresses or keys to copy or open on GitHub.
- [Prepare a redacted bug report draft](issue-report.md). Builds a bug report template with version, OS, run counts and error codes without addresses, paths, logs or passwords.
- [Create an anonymized operator working report](about-page.md). Builds a closed-list report of country, operator, network type and working methods without addresses or keys for text, file, QR or GitHub.
- [Inspect recent UI errors and copy](../proxies/error-messages.md). Keeps up to 20 recent errors for 15 minutes in the current tab with translated guidance and scrubbed JSON copy.

**The project on GitHub**

- [Open the About the project dialog](about-page.md). Shows the version, release notes link, contributors, and actions to star, share, report, suggest ideas, translate, or submit lists.
- [Share the project via link, QR, and text](about-page.md). Displays the GitHub link, QR code, and copyable share message without requiring a GitHub account.
- Hand off the app without internet access. Packages the app and selected keys into a .pwopen file for a USB stick or shares over Wi-Fi when GitHub is blocked.
- [Report what works with your ISP on GitHub](about-page.md). Builds a redacted report of country, ISP, network type, and working methods for copy, file save, QR code, or GitHub form.
- [Send a short failure report to GitHub](about-page.md). Previews the exact redacted text (version, OS, Python, area, error codes) to copy or open in a prefilled GitHub issue form.
- [Suggest an idea, vote, or fix a translation](about-page.md). Opens GitHub Discussions for ideas and the translation fix form; a local coverage script verifies dictionary edits.
- [Generate a shareable result picture card](../vpn/speed-and-cleanliness.md). Draws a local 1080x1080 or 1200x630 PNG card with speed or proxy count, QR code, and editable text without personal addresses.
- [See one-time star invite and post-update news](about-page.md). Offers a single GitHub star invitation after repeated successful use and shows a one-time “What is new” banner after an update.

**Messages**

- [Receive OS notices when connection drops](../vpn/internet-connection.md). Sends native OS notifications while the tab is closed if the connection drops, leaks your IP, or reconnects.
- Receive OS notices when personal proxies drop. Sends an OS notification when too few of your personal proxies remain working and another when they recover.

**Installing, moving, removing**

- [Install the app on Windows with Setup](download-warnings.md). Installs the GUI, CLI, and bundled Mihomo without admin rights, adding a Start Menu shortcut and optional PATH entry.
- [Run the Windows portable ZIP from a folder](portable.md). Runs from an extracted folder or USB drive without installation, keeping data, cache, and logs alongside the executables.
- [Install the app on macOS from DMG or ZIP](download-warnings.md). Installs the self-contained Proxy Workbench.app for Apple Silicon (arm64) or Intel (x86_64) into Applications.
- [Run the portable AppImage on Linux](portable.md). Runs from a single executable on Linux x86_64 or ARM64 without installing dependencies, storing its profile in a sibling .profile folder.
- [Install Workbench VPN APK on Android](../start/phone-android.md). Installs the standalone Android 10+ app for phones, tablets, Android TV, and Chromebooks with built-in Mihomo and free proxy finder.
- [Move servers and settings to another computer](uninstall.md). Exports servers, subscriptions, personal proxies, and settings into an encrypted workbench-*.pwopen file for another computer or Android.
- [Undo system changes and erase all app data](uninstall.md). Reverts network, DNS, sharing, and login settings with re-verification, erases app folders and keyring passwords, and exits.
- [Move Internet setup with one file](uninstall.md). Saves servers, subscriptions, My proxies, names and Internet settings into a password-protected .pwopen file for a new computer.

**Safety of the page**

- Verify downloaded app files offline. Checks SHA-256 hashes of downloaded release files in the browser against the built-in checksum list offline.

**A full disk**

- Keep active connection on full disk. Keeps a working connection and search running when disk writes fail, discards partial core files and halts volunteer bridging.
- [Report a full disk on startup](doctor.md). Detects ENOSPC, EDQUOT and SQLITE_FULL at startup and displays STARTUP_DISK_FULL with recovery advice.

**A kit without internet**

- Build a .pwopen file with app. Packages password-protected keys, verified Windows, Mac or Android installers and reserve servers into one file for USB transfer.
- Check and open a received .pwopen. Verifies the passphrase, integrity and installer provenance of a received .pwopen file and imports its keys or settings.
- Share app and keys over Wi-Fi. Starts a temporary local HTTPS page with a QR code, public-network warning and resumable downloads without internet.
- [Share project link and QR code](about-page.md). Displays the GitHub link, QR code and ready message without a GitHub account, plus a link to offline handover.

**Damaged data**

- [Set aside damaged files at startup](manual.en.md). Renames unreadable settings or SQLite database files to *.damaged-<timestamp> without deleting them so the app can start.
- Restore computer network settings after crash. Displays a warning when computer network settings were not restored after a failure and restores them in one click.

**Privacy**

- [Work locally without account or telemetry](../privacy.md). Keeps settings, history and keys on this computer with no account, usage statistics or automatic crash reports.
- [Turn off project address line everywhere](../development/project-sign.md). Removes the short GitHub attribution line from phone pages, HTML reports and config comments.
- [View app and third-party licenses](licences.md). Lists MIT and GPL-3.0 terms, third-party components in this exact copy and full license texts at /licences.txt.

**A look from the phone**

- Use the interface on narrow screens. Adapts the local interface below 768 px with swipe-to-dismiss bottom sheets for settings and filters and compact cards.

**Copies of your data**

- [Create a local database backup](storage.md). Writes a consistent SQLite snapshot via the Backup API with a manifest and SHA-256 digest under backups/.
- Back up and restore personal marks. Exports favorites, tags and optional notes to a separate JSON excluded from DB backups and restores selected fields after preview.

**Removing everything**

- [Delete local results while keeping settings](guide.md). Previews files and byte sizes, then deletes the results database, profiles and exports while keeping settings and denylist.
- [Revert settings and erase all data](uninstall.md). Reverts and re-verifies network, sharing, DNS, login and developer settings step by step, then erases app folders and keyring passwords.

**How data is stored**

- [Review action history and undo edits](guide.md). Keeps the last 50 local actions (favorites, tags, notes, imports, exclusions, jobs) with search, filters and previewed undo.
- [Choose private password storage mode](storage.md). Lets you store private proxies and passwords in the OS keyring, an encrypted personal.pwv file or session memory only.

**Export and import of settings**

- [Export and import saved table views](settings-transfer.md). Exports Results table filters and columns to JSON and imports them with a preview of additions and skips.
- [Export and import check settings JSON](settings-transfer.md). Exports check settings to JSON and shows a before/after diff table before importing, warning about unsaved form edits.

## For experienced people

<a id="expert-vpn"></a>

### The VPN on the computer

**Double protection**

- [Choose where your own server sits in the pair](../vpn/double-protection.md). Use your own server as the first hop or the exit.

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

- Give an app a local bypass proxy. Use the selected bypass method in one app via a local proxy.
- Connect through an installed copy of Tor. The app starts Tor on the computer and lets you choose an exit country.
- Connect to Tor through bridges. If direct access is blocked, supply your own bridge addresses one per line.
- [Remove a Cloudflare WARP registration](uninstall.md). The command unregisters this computer from WARP.
- Connect using your Psiphon client. Run the client with your configuration file and choose an exit country.
- Get DNS tunnel setup instructions. Get setup steps for the domain and server based on the details you enter.
- Find DNS resolvers for a tunnel. The test finds resolvers that work with the specified tunnel domain.
- Connect through a DNS tunnel. The dnstt client carries data in DNS queries to your domain.
- Route a connection through a call relay. Your TURN server can relay UDP traffic on networks that allow calls.
- Request a new Tor circuit. A running Tor client will switch circuits and may get a different exit IP.
- Request bridges from the Tor Project. Fetch and save bridge recommendations for a country for the next Tor launch.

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

- [Create a local client subscription](../development/vpn-preview.ru.md). An app on this computer can fetch a profile from a link valid for one minute to one day.
- [Replace an interrupted subscription after sleep](../vpn/keys-and-subscriptions.md). Review saved settings and issue a new local link to replace the closed one.
- [Name a device in the subscription list](../phone/device-invite.md). A private name helps the owner distinguish different devices' links.
- [Change an active subscription's lifetime](../development/vpn-preview.ru.md). Reset the validity period without replacing the link.
- [Revoke one or all subscriptions](../development/vpn-preview.ru.md). Future downloads stop while users keep profiles they already received.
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

**Invitations of devices**

- [Issue a single-use HTTPS invitation](../phone/device-invite.md). A link or QR code lets one device activate a subscription on the permitted network.
- [Set a device traffic allowance](../phone/device-invite.md). The limit counts traffic through a linked personal port for a single exit.
- [Print an invitation guide](../phone/device-invite.md). Choose the recipient's language and platform and save the guide through the print dialog.
- [Add your screenshots to a guide](../phone/device-invite.md). Attach screenshots to the printed guide or show them on the recipient's phone.
- [Replace a lost device](../phone/device-replacement.md). The owner revokes the old link and issues an invitation retaining the remaining time and limits.
- [Test HTTPS connectivity from a phone](../development/vpn-preview.ru.md). A temporary link tests access to the server without granting a profile.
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
- [Validate a personal VPN configuration](../development/vpn-preview.ru.md). Check the configuration of selected personal proxies without starting a system tunnel.
- [Rank and shortlist tested exits](../development/vpn-preview.ru.md). Keep a chosen number of top-performing exits from comparable checks.
- [Check compatibility with profile formats](../development/vpn-preview.ru.md). See which personal proxies each format supports before saving.
- [Save a VPN profile for a device](../development/vpn-preview.ru.md). Create a Clash profile, a sing-box fragment or a link list from selected proxies.
- [Open a password-protected personal port](../development/vpn-preview.ru.md). A local app can use the selected personal proxy through a private port with a temporary password.
- [Export a route through two HTTPS proxies](../vpn/vpn-devices.md). Save a Mihomo profile that routes one HTTPS service you own on port 443 through two proxies in a specified order.
- [Restrict a device profile to selected sites](../phone/device-rules.md). The Clash or sing-box profile permits only approved destinations.
- [Assign different exit countries to websites](../gateway/country-routes.md). Pin each domain to a verified exit in the desired country.
- [Exclude a domain and its www address](../gateway/country-routes.md). Add both names to the profile's direct connection list.
- [Select direct connections by website country](../gateway/country-routes.md). Filter your site list by country and add the selected domains as exceptions.
- [Save and reopen a routing draft](../gateway/country-routes.md). A saved draft lets you return to your routes and exceptions later.
- [Build an app-based VPN profile](../gateway/app-routes.md). A Mihomo profile can specify allowed program names and rules for other apps.
- [Test application rules on a Mac](../gateway/app-routes.md). The test checks whether the installed Mihomo can distinguish applications on this Mac.
- [Save a default-route TUN profile](../development/vpn-preview.ru.md). Prepare a profile for the selected system that routes traffic through a personal HTTPS proxy.
- [Route selected addresses through a tunnel](../development/vpn-preview.ru.md). Include specific IPv4 destinations and DNS interception settings in a TUN profile.
- [Enable TCP over IPv6 in a profile](../development/vpn-preview.ru.md). Use a verified HTTPS proxy for TCP connections to IPv6 addresses.

**Your own server**

- [Create an SSH key for the server](../vpn/linux-server.md). Get a public key for the hosting order and a command for the hosting console.
- [Verify the server fingerprint before setup](../vpn/server-care.md). Compare the fingerprint with the hosting provider's records before installing.
- [Preview changes to the server](../vpn/server-care.md). Review planned changes on the remote computer before confirming.
- [Set up your server over SSH](../vpn/server-care.md). The app sets up VLESS Reality on Debian or Ubuntu with your chosen cover site.
- [Add a second entry using Hysteria 2](../vpn/server-care.md). The same server offers a second connection method over UDP.
- [Set up access through your domain](../vpn/server-care.md). For a domain behind a CDN the app adds a VLESS entry over WebSocket.
- [Check your own server](../vpn/server-care.md). Check whether the VPN installed on the server responds.
- [Remove the VPN from a rented server](../vpn/server-care.md). The app removes the components it installed while the server rental continues.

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

- Install encrypted DNS on an iPhone. The command creates a temporary page with a DNS profile for installation in Safari.
- Find an app for your keys and region. Recommendations account for server compatibility and the iPhone's App Store country.
- Send a subscription URL to a phone. A compatible phone app can refresh servers directly from the provider.
- Send a group of servers to a phone. Send personal servers, tested public addresses, proxies or the reserve for restricted networks.
- [Test an Android mobile proxy over USB](../phone/personal-vpn-android.md). Test your HTTPS service through a phone using temporary USB port forwarding.
- [Transfer an encrypted server list to Android](../development/vpn-preview.ru.md). Transfer selected tested Trojan servers to Workbench VPN in a password-protected file.

<a id="expert-proxies"></a>

### Proxies

**Diagnosis of checks**

- [Save a check explanation as HTML](../proxies/check-explanation.md). Read and print the report without opening the app.
- [Compare two saved checks](../proxies/check-explanation.md). Identify changed stages using two JSON files.
- [Inspect connection details through a proxy](../proxies/check-explanation.md). Saved evidence shows SOCKS5 or CONNECT negotiation and the TLS stage.
- [Export results for every threshold](guide.md). Compare matching counts across thresholds in a CSV file.
- [Test the effect of another success threshold](guide.md). Recalculate outcomes from saved attempts without new requests.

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

- Import proxies from a Clash configuration. Supported addresses from the Clash file are added to the collection.
- [Test a file without saving to the database](guide.md). A one-off test leaves the permanent database unchanged.
- [Output only addresses that passed](guide.md). Working addresses can be passed to another program from the terminal.
- Import proxies from a sing-box configuration. Supported addresses from the sing-box file are added to the collection.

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
- Test a feed on a local server. You can allow a local feed address for your test service.
- [Collect proxies from a feed bundle](../proxies/source-bundle.md). A prepared file specifies the feeds for one run.
- [Collect addresses across Geonode pages](guide.md). The collector reads successive API response pages.
- [Prioritise the most productive feeds](guide.md). Priority reflects unique matches per second of download time.
- [Compare proxy survival across feeds](guide.md). See how many addresses still work after 5, 15 and 60 minutes.
- [Set a feed timeout](guide.md). Each attempt to read a slow feed has a time limit.
- Compare two feed suppliers. You can assess both suppliers using the same sample.
- [Extract proxies from a page or CSV](guide.md). The app finds IP and port pairs in text or tables.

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

- Save your own set of services. Copies of the check rules are saved with the set.
- Set required and optional services. You can require all or a set number of optional services to pass.
- Update checks in a saved set. Review changes against current catalogue definitions before updating.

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

- Refresh a mobile proxy address manually. Call the stored rotation link on demand.
- Finish an interrupted cloud IP change. Resume the operation with the selected provider.
- [Set the fallback order for proxy groups](../gateway/exit-rotation.md). Choose when to try personal, paid and public addresses.
- Replace a cloud server IP. Request a new address after confirmation and optionally keep the old one.
- [Request a new IP from a provider](../gateway/exit-rotation.md). The gateway calls the mobile provider’s rotation URL with a cooldown.
- [Rotate exits at a set interval](../gateway/exit-rotation.md). A timer changes exits even without a refusal.
- Find cloud server addresses. Find servers on Hetzner, DigitalOcean, Vultr, Lightsail or Scaleway.
- Find an alternative address behind a CDN. Check for an alternative address for a saved connection.
- Find interrupted address changes. List incomplete operations and dismiss a record.
- Configure an address change link. Save the request method and cooldown for a provider URL or forget it.
- Reconnect an Android mobile data link. A USB phone reconnects to the network via ADB.
- [Cap daily paid traffic](../gateway/exit-rotation.md). The gateway stops using paid exits when the UTC daily allowance runs out.
- [Restrict rotation to selected sites](../gateway/exit-rotation.md). Automatic switching applies only to listed hosts.
- [Cap daily paid connections](../gateway/exit-rotation.md). Set the daily number of connections through paid proxies in UTC.
- [Delay reuse of an exit](../gateway/exit-rotation.md). The site avoids the previous exit for a set time.
- Reconnect a modem and compare IPs. Check for an address change via ModemManager, HiLink or ZTE.
- Reconnect a modem through a router. Request a reconnection on Keenetic or OpenWrt.
- [Load custom exit lists](../gateway/exit-rotation.md). The gateway reads personal and paid proxies with credentials from files.
- Connect a cloud provider account. Store or remove cloud access in the system keyring.
- [Switch proxies on HTTP status](../gateway/exit-rotation.md). Choose plain HTTP status codes that trigger a change.
- [Switch proxies on matching page text](../gateway/exit-rotation.md). The gateway recognises a specified refusal message on an HTTP page.
- [Switch proxy after a connection failure](../gateway/exit-rotation.md). The gateway looks for a different exit for the next connection.
- Preview a modem reconnection. See which connections may be interrupted.
- Preview the cost of changing a cloud IP. Review changes and available pricing before approval.

**Traffic of the gateway**

- [Preview a route on a live port](../gateway/gateway-stats.md). See how the active group would handle a destination.
- [Inspect client destination formats](../gateway/gateway-daily.md). Counters separate names, IPv4 and IPv6 by protocol.

**Gateway**

- [Choose the proxy rotation order](guide.md). New connections use proxies sequentially or at random.
- [Set the gateway address and port](guide.md). Select the interface and port used by clients.
- [Filter the gateway proxy list](guide.md). Only exported proxies matching country, protocol and latency qualify.
- [Limit concurrent connections per proxy](../gateway/gateway-daily.md). The gateway skips a busy address at the connection limit.
- [Get a Python connection example](../gateway/gateway-daily.md). The HTTPX snippet uses the current gateway address.
- [Save the gateway as a Clash profile](../gateway/gateway-recovery.md). The profile points Clash at the local gateway.
- [Save a local gateway PAC](../gateway/gateway-recovery.md). The browser gets a file pointing to the local port.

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

**The reserve and difficult networks**

- Test and turn on serverless blocking bypass. Checks YouTube, Discord, and Instagram directly and turns on hostname bypass without hiding your address.
- [Run an entry-server check task from desktop](../phone/personal-vpn-android.md). Opens a pwb-entry:// task link or QR code, tests the requested address over mobile data without VPN, and produces a shareable text or QR answer without your IP.

**Protection**

- [Always hide your address and block unserved traffic](../phone/personal-vpn-android.md). Blocks internet access whenever no working server is confirmed to hide your address.

**A pool of your own servers**

- [Check pool servers DNS without turning on VPN](../phone/personal-vpn-android.md). Sends a TCP DNS query through each pool server and lets you preselect a working one before connecting.
- [Connect to Trojan pool and switch servers](../phone/personal-vpn-android.md). Maintains a pool connection with strict DNS checking and lets you switch servers without dropping the VPN.
- [Reorder, remove a server, or delete the pool](../phone/personal-vpn-android.md). Moves a server first, removes it from the pool, or erases the whole pool and its encryption key.
- [Import an encrypted or plain Trojan server pool](../phone/personal-vpn-android.md). Loads 1 to 8 private Trojan/TLS servers from a `.pwb` or `.txt` file and stores them with an Android Keystore key.
- [Configure backup, mobile-only, and split apps for pool](../phone/personal-vpn-android.md). Enables fallback through other pool servers, mobile-data-only mode, or limiting the session to 1–8 apps.
- [Run a mobile proxy over USB for computer](../phone/personal-vpn-android.md). Starts a loopback proxy with traffic and time caps to test your HTTPS service over mobile data via ADB.
- [Set traffic and time limits for USB proxy](../phone/personal-vpn-android.md). Caps a USB proxy session to 1–8192 KiB and 1–300 seconds, displays byte counters, and keeps remaining quota when resuming after a network drop.
- [Connect to pool with DNS check and failover](../phone/personal-vpn-android.md). Connects the chosen Trojan server with strict TCP DNS checks every 15 minutes, traffic blocking until verified, and optional failover across the pool.
- [Delete saved pool and Keystore encryption key](../phone/personal-vpn-android.md). Erases all saved pool servers and their Android Keystore encryption key from the phone.
- [Reorder or remove a server from pool](../phone/personal-vpn-android.md). Moves a selected server to the top of the saved pool or removes it and its password from the phone.
- [Import a private Trojan server pool file](../phone/personal-vpn-android.md). Imports 1 to 8 Trojan/TLS servers from an encrypted .pwb or plain .txt file, sets your public IPv4 DNS resolver, and stores the pool encrypted in Keystore.
- [Restrict pool VPN to mobile data only](../phone/personal-vpn-android.md). Pauses the pool tunnel while blocking covered traffic on every Wi-Fi network and resumes after DNS verification when cellular data returns.
- [Choose specific apps for one pool session](../phone/personal-vpn-android.md). Routes only 1 to 8 specified app package names through the private pool for one session while other traffic uses ordinary networking.
- [Switch pool server without disconnecting VPN](../phone/personal-vpn-android.md). Switches to another pool server or retries the current one without dropping the VPN interface, with an option to cancel the switch.

**Giving and receiving**

- [Check an address on mobile data by task](../phone/personal-vpn-android.md). Runs a check from a desktop wizard `pwb-entry://` task and outputs an answer as text or a QR code.

**Rules for sites and apps**

- [Choose all sites or only blocked sites through VPN](../phone/personal-vpn-android.md). Switches between routing all traffic or only blocked sites through the server.
- List sites that always go through the server. Adds custom domains that always go through the VPN when using blocked-sites-only mode.
- Enable or disable QUIC (UDP 443) traffic. Allows or blocks UDP 443 traffic for faster video start or more reliable serverless access.

**Checks of the connection**

- [Compose and share a report of what works](../phone/personal-vpn-android.md). Builds a text summary without addresses or keys listing what worked for your carrier, ready to inspect and share manually.
- [Test opening blocked sites without a server](../phone/personal-vpn-android.md). Tests whether YouTube, Discord, and Instagram open directly using local bypass without a server and lets you enable that mode.

**Your own servers and subscriptions**

- Test all saved servers for response at once. Tests all saved servers and displays latency or failure status next to each entry.
- Delete one saved server or clear all servers. Removes one selected server or clears all saved servers, the subscription URL, and the Android Keystore key.
- Import WireGuard or AmneziaWG configuration from file. Parses WireGuard and AmneziaWG `.conf` files or pasted text and adds the peers as servers.
- Pin one saved server or restore automatic choice. Pins the connection to a single saved server or switches back to automatic best-server selection.
- Remove all non-working saved servers at once. Removes all servers that failed to respond during the last full check.
- Allow or disallow free public servers in settings. Turns consent for finding and using free public servers on or off at any time.

**Language, theme and updates**

- [Configure automatic updates and custom download mirror](../phone/personal-vpn-android.md). Turns daily automatic update checks on or off and configures an alternative HTTPS download mirror.
- [Set a custom mirror URL for updates](../phone/personal-vpn-android.md). Configures a fallback HTTPS folder or GitLab mirror when GitHub is blocked while still enforcing the developers' APK signature.

**Help**

- [Compose an anonymous network field report](../phone/personal-vpn-android.md). Builds a plain-text report with country, operator, and working methods without IPs or keys so you can inspect, copy, share, or open it on GitHub.

<a id="expert-system"></a>

### The program itself

**Start by itself**

- [Start the local gateway at login](windows-login.md). On Windows and Linux, starts the proxy gateway on 127.0.0.1 during background login without LAN access.
- Control the running instance from CLI. A second launch opens the existing window, and flags query status, quit the app, or start it in the background.
- View background layer status and journal. Shows the PID, data and log paths, power and network state, and recent events of the background host.

**Look**

- [Choose the terminal output language](../proxies/error-messages.md). Sets CLI messages and help to Russian or English using the system locale or an environment variable.
- [Enable shell tab completion for CLI](../automation/completion.md). Outputs a static Tab completion script for Bash, Zsh, Fish, and PowerShell, optionally with public profile and group names.

**The icon next to the clock**

- [Use a custom tray icon file](platform-tray.md). Loads a user-supplied image file instead of the packaged icon for the Windows or Linux system tray.

**Updates**

- Verify downloaded release files offline. Hashes selected files in the browser with SHA-256 and compares names and digests against bundled release lists offline.
- [Verify release provenance and checksums via CLI](../development/signing.md). Verifies release files using GitHub SLSA attestations online or offline, checksum lists, and asset inventories.
- [Check and download updates via signed catalog](../development/update-preflight.md). Verifies an Ed25519-signed updates.json catalog locally or from GitHub Releases and downloads the attested installer.
- [Install a signed update with encrypted rollback](../development/update-preflight.md). Verifies macOS or Windows signatures, creates an encrypted recovery point, hands off installation, and supports restoring the backup.
- Fetch signed updates from custom mirrors. Downloads and resumes a signed catalog and installer from approved HTTPS, S3, GCS, or jsDelivr mirrors and stages them for Desktop.
- [Upgrade a portable build keeping previous copy](portable.md). Upgrades a signed Windows portable kit or Linux AppImage side by side with a profile backup and rollback support.
- [Update a pipx install from an offline mirror](pipx-update.md). Builds a second isolated pipx environment from a signed offline wheel mirror and switches the launcher symlink with rollback.

**Finding a fault**

- Inspect loss funnel and save diagnostic bundle. Shows where addresses dropped by stage and installation health, and saves a redacted, editable diagnostic.json locally.
- [Check installation and database migration with doctor](doctor.md). Checks dependencies, resources, permissions, database, and ports offline, rehearses migrations, and runs an optional direct HTTPS probe.
- [Check direct internet access by command](doctor.md). Makes one explicit direct HTTPS request to www.google.com/generate_204 bypassing proxies to verify connectivity.
- [Plan and rehearse a database upgrade](doctor.md). Previews upgrade steps and space for a stopped database and can rehearse migration on a disposable copy.
- [Check installation, Python, database and ports](doctor.md). Checks Python version, dependencies, resources, data folder space and permissions, SQLite integrity and local ports offline.
- [Check conflicts in local port assignments](../gateway/port-diagnostics.md). Compares requested UI, API and gateway ports against saved group ports and markers without probing other processes.
- [Explain a failure with local AI](../development/local-explanation.md). Asks on-device Apple FoundationModels or a local running Ollama model to explain a known failure code without sending addresses.
- [Review local check failures over time](../vpn/target-health.md). Groups failed attempts by cause and compares job histories, IPv4/IPv6 families and direct control checks.
- Preview, edit and save diagnostic bundle. Builds a JSON bundle with versions, funnel counters and sample rows, scrubs secrets to "***", allows line removal and saves locally.

**The project on GitHub**

- [Prepare a detailed bug report draft](issue-report.md). Creates an editable template with reproduction steps and a redacted last-run summary to copy into a blank GitHub issue.
- [Suggest a public proxy or VPN list](../development/source-proposal.md). Checks for catalog duplicates, runs a bounded preview and optional 50-entry sample, and prepares an issue for GitHub or Gitea.
- [Toggle the project address sign in exports](../development/project-sign.md). Controls whether a single project URL line is included in exported configs, reports, and shared pages (off by default in restricted time zones and UTC).

**Messages**

- Configure browser alerts for scans and pools. Notifies in-app and via browser notifications on completion, failure, count or pass-rate drops below threshold, and missed schedules.
- [Watch pool health from CLI with webhook and notices](../gateway/pool-alerts.md). Runs a standalone watcher over the active publication and schedules, delivering local loopback webhooks and native OS alerts.

**Installing, moving, removing**

- [Run Windows ZIP with embedded Python](../development/windows-embedded.md). Standalone offline Windows x64 bundle built on official embeddable CPython without PyInstaller, installer, or first-run downloads.
- [Install the Python package via pip or pipx](manual.en.md). Installs the CLI and local browser UI into a Python 3.11+ venv or pipx environment (with optional .[tray] extra).
- [Launch the app directly from source checkout](manual.en.md). Creates a .venv, checks dependencies, and launches the app with the OS launcher script in the repository root.
- [Run in Docker for home VPN or gateway](../automation/docker.md). Runs the container image either as a home VPN proxy (compose.vpn.yml) or as a scan, API, and rotating gateway stack (compose.yml).
- [Enable portable mode and choose data folder](portable.md). Writes a portable marker beside the program, adopts an older profile, or redirects all data to a chosen directory.
- [Build and install an offline kit without internet](../proxies/offline-kit.md). Creates and verifies offline Mihomo core kits (including compatible CPU builds) and locked Python wheelhouses with a local PEP 503 index.
- [Prepare and validate WinGet, Scoop, and Homebrew packages](../development/package-managers.md). Generates and validates release manifests for WinGet, Scoop, and Homebrew Cask against verified checksums and attestations.
- Migrate legacy data folder on installed build. Moves a legacy data folder with a backup on first launch of an installed build and can preview the migration plan first.
- [Move workspace and vault via archive](workspace-transfer.md). Packs settings, collections, saved views and the sealed personal.pwv vault into an encrypted .pwbws archive, restores to a new folder and verifies it.
- Preview migration from legacy data folders. Finds data folders from earlier versions and prints a read-only migration plan without modifying files.
- [Copy data folder to empty folder](storage.md). Previews and copies the database, settings, saved views, denylist and staged TXT inputs into a new empty folder with a verified backup.
- [Transfer settings between portable OS builds](portable.md). Exports and imports a portable build's workspace plan before normal startup to move between Windows portable ZIP and Linux AppImage.
- [Back up, upgrade and verify portable](portable.md). Backs up, upgrades side-by-side with rollback and verifies a signed Windows portable kit or Linux AppImage without system Python.
- [Run and carry app on USB](portable.md). Keeps data, cache and logs beside the program in portable mode with safe --quit shutdown and --print-paths inspection.

**Safety of the page**

- [Issue the first administrator API key](guide.md). Creates the first administrator key for /v1 API access and shows its secret once.
- [Issue an API key with chosen rights](guide.md). Creates a Bearer key for /v1 with selected read, write or admin rights and an expiry.
- [Rotate, revoke and audit API keys](guide.md). Lets you rotate, disable or revoke an API key and review key operations without exposing secrets.
- Protect the local page from other sites. Accepts requests only from 127.0.0.1 and checks Host, Origin, Fetch Metadata, CSP and a per-tab token without cookies.

**Access for guests**

- [Issue a read-only guest key](../gateway/team-access.md). Writes a scoped read-only API v1 key for chosen public collections and pools with rate limits and expiry into a private file.
- [List and revoke guest access keys](../gateway/team-access.md). Lists issued guest keys and their states without secrets and revokes a chosen key without affecting owner keys.
- [Preview guest key scope and rights](../gateway/team-access.md). Shows the chosen public collections and pools, read permissions and confirmation token without modifying the database.

**A full disk**

- [Check free space before heavy writes](storage.md). Checks free disk space before restore, archiving, migration, updates or core unpacking and stops safely when space is low.

**A kit without internet**

- [Build and receive a family kit](../phone/family-kit.md). Combines an APK kit, core kit, encrypted profile and printable HTML or PDF sheet with a QR receipt for offline handover.
- [Prepare, sign and install APK kit](../phone/mobile-kit.md). Creates and verifies an offline Android APK folder with license and optional Ed25519 signature, and installs it over USB with Android SDK.
- [Create, verify and install core kit](../proxies/offline-kit.md). Packages and verifies official Mihomo archives (including compatible x86-64 builds) against bundled hashes and installs offline.
- [Create and verify offline delivery folder](../proxies/offline-kit.md). Bundles a verified app package or portable ZIP, pinned core archives and bilingual instructions with SHA-256 verification.
- [Sign and verify delivery with Ed25519](../proxies/offline-kit.md). Creates and verifies a detached Ed25519 signature over an offline delivery folder using an external sender public key.
- [Create and verify Python wheels kit](../proxies/offline-kit.md). Selects matching local wheels for requirements.txt, writes a hash-pinned requirements.lock and verifies them before offline pip install.

**Damaged data**

- Rebind secret references after restore. Checks and rebinds stored secret references in a restored database when vault identifiers changed.
- Roll back a database migration backup. Restores a pre-migration database backup into a new empty folder after preview without overwriting current data.
- [Find leftovers from interrupted writes](doctor.md). Scans a data folder read-only for stale SQLite journals, temp files, interrupted updates and proxy journals with advice per type.
- [Restore data from pre-update backup](../development/update-preflight.md). Verifies, compares and restores into a separate folder the encrypted recovery point taken before a signed Desktop update.
- Recover addresses removed during an import. Copies addresses removed by an earlier import into a new private collection if they still exist in the local database.

**Privacy**

- [Screen backups and transfers for credentials](storage.md). Screens database backups, settings transfers and diagnostic bundles for recognizable passwords, tokens and keys before writing.

**A look from the phone**

- [Let phone choose its subscription country](../phone/phone-control.md). Lets an activated phone pick a verified country for its refreshable subscription or revert to the owner's selection via a 5-minute QR.
- [Allow phone revocation or withdraw access](../phone/phone-control.md). Lets the phone permanently revoke its subscription early, or lets the owner withdraw the temporary phone permission without ending the subscription.
- [Let phone pause and resume port](../phone/phone-control.md). Lets the phone pause and resume its dedicated metered gateway port via a one-time QR while preserving limits.
- [Let phone stop and start port](../phone/phone-control.md). Lets the phone stop TCP listening and start it again on its reserved metered port while keeping all restrictions.
- [Let phone view subscription expiry and traffic](../phone/phone-control.md). Issues a 5-minute one-time QR so an activated phone can view its subscription expiry and measured gateway traffic.

**Copies of your data**

- [Restore a database into new folder](storage.md). Previews and restores a chosen, last-good or before-date backup into a new empty folder without touching the active workspace.
- [Verify and compare local database backups](storage.md). Checks manifests and SHA-256 of all local backups and compares dates, schema versions and counts of lists, entries, profiles and schedules.
- [Verify an existing restored database](storage.md). Confirms that a restored database matches the selected backup's schema, rows and counters if the restore reply was lost.

**How data is stored**

- [Configure reversible check history archiving](../development/orphans.md). Moves completed measurements older than 90 days into a separate archive with preview, active DB compaction and batch undo.
- [Review pre-partition history recovery snapshots](../development/retention-year.md). Verifies saved history recovery points and estimates retained storage on stopped copies without deleting files.
- [Trim old measurements and compact database](../development/retention-year.md). Previews and deletes measurements older than a set age and expired results (or only unreferenced archived rows) with optional SQLite compaction.
- [Configure weekly archiving of unlisted addresses](../development/orphans.md). Archives public addresses absent from feeds and failing checks once or weekly, with preview, journal and batch undo.

**Export and import of settings**

- [Encrypt, decrypt and merge settings files](settings-transfer.md). Encrypts and decrypts settings or saved-view exports as .pwsettings with secret screening and merges views from two computers.
- [Import views from encrypted .pwsettings file](settings-transfer.md). Decrypts a .pwsettings file with a passphrase, previews entries and selectively adds saved views without changing existing ones.
- [Bind transferred account limits to logins](../automation/workspace-plan.md). Matches transferred provider schedule and traffic-limit templates to local system-store logins after a side-by-side comparison.
- [Export and restore declarative workspace plan](../automation/workspace-plan.md). Exports sources, profiles, pools, schedules and group rules to JSON or YAML and builds a new isolated data folder after preview.
