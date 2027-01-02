---
title: "714 functions for experienced people"
---

<!-- Generated. Edit packaging/functions/*.json and run python packaging/functions/build.py -->

# Functions for experienced people

[Русский](functions-expert.ru.md)

These are the advanced tools of version 4.7.0: 714 functions. The everyday ones are on the page [All functions](functions.md).

- [VPN and connected devices](#expert-vpn) · [Proxies](#expert-proxies) · [The gateway and the API](#expert-gateway) · [The Android app](#expert-phone) · [The program itself](#expert-system)

<a id="expert-vpn"></a>

## VPN and connected devices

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
- [Switch server for one site](../vpn/site-fit.md). Checks the site through the current server, remembers refusals (403, 429 or a robot check) for 10 minutes and switches only to a server that opens all required sites without weakening protection. · `Internet → All ways and settings → What opens and what is wrong with a site`
- [Find out who is to blame: the site, the server or your internet](../vpn/site-fit.md). One short question to the site and one to a reference address through your server. The app names the reason in words and offers the step that helps. · `Internet → All ways and settings → What opens and what is wrong with a site`
- [Check connectivity for calls](../vpn/site-fit.md). Test UDP and access to Telegram, WhatsApp, Discord and Zoom endpoints without placing a call. · `proxy-workbench unblock calls all`
- [Check CapCut templates and video pages](../vpn/site-fit.md). Opens the page with CapCut templates and pages of video services through your server. No video is played. · `Internet → All ways and settings → What opens and what is wrong with a site → Video services`
- [Pin a server to a site or AI service](../vpn/site-fit.md). The site opens only through the chosen server. When the server has gone, the site is closed and the app asks: wait, change the server or remove the pin. · `Internet → All ways and settings → What opens and what is wrong with a site`
- [Check what gets past the VPN when the connection breaks](../start/it-does-not-work.md). After a warning it closes the way to the servers for ten seconds and tries to get out directly over IPv4, IPv6 and DNS. It says whether an attempt got out and which setting closes that. Settings and servers stay as they are. · `Internet → All ways and settings → Is everything all right? → Check what happens when the connection breaks`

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
- [Control the VPN on an OpenWrt router](../start/openwrt-vpn.md). The separate luci-app-proxy-workbench package for OpenWrt 24.10 and 25.12 adds a connection button, country selection and a kill switch to LuCI. · `LuCI → Services → Proxy Workbench VPN`
- [Connect an OpenWrt router to your own server](../start/openwrt-vpn.md). Paste the link on the page of the router. It is checked and stored only there. Free servers stand in for yours only if you allow it. · `LuCI → Services → Proxy Workbench VPN → Your own server`
- [Choose which devices at home go around the VPN of the router](../start/openwrt-vpn.md). Every device on the page of the router has the choice “Through the VPN” or “Directly”. By default the whole home uses the VPN. · `LuCI → Services → Proxy Workbench VPN → Devices at home`
- [Keep opened ports of the router reachable while the VPN is on](../start/openwrt-vpn.md). Answers to connections from outside leave the way the request came. Everything else still goes through the VPN. · `LuCI → Services → Proxy Workbench VPN → Ports opened on this router`
- [Connect to a home gaming PC](../start/home-pc-remote.md). Create a one-use invitation for the Moonlight or Steam Link ports. The home computer must be reachable from outside your network. · `proxy-workbench peers preview --preset moonlight`
- [Open a port by invitation from the terminal](../start/home-pc-remote.md). The command open keeps the access open until Ctrl+C, join opens an invitation on the other computer. The commands and the window see the same invitations. · `proxy-workbench unblock door open minecraft_java --hours 6`
- [Invite a friend to your Minecraft server](../start/minecraft-with-friend.md). Share the Java or Bedrock game port with a one-use invitation. You can revoke access later. · `proxy-workbench peers preview --preset minecraft_java`
- [Prepare a WireGuard profile for an exit through your home](../start/home-exit.md). Prepare an invitation for your device. Your provider’s NAT may prevent incoming connections to the home computer. · `proxy-workbench peers preview --preset home_exit`

**Access for others**

- [Preview ports opened for sharing](../vpn/access-for-others.md). Review the ports needed on the computer and router before starting. · `Internet → All ways and settings → With other people → Share internet with someone close → See what will change`
- [Help others reach Tor](../vpn/access-for-others.md). Snowflake on your computer acts as a relay for people with restricted access. · `Internet → All ways and settings → With other people → Help people you do not know → See what will change → Start helping`
- [Limit Snowflake relay usage](../vpn/access-for-others.md). Set a maximum user count, a daily data allowance and operating hours. · `Internet → All ways and settings → With other people → Help people you do not know → People at the same time`
- [Pause relaying on battery or metered connections](../vpn/access-for-others.md). Prevent Snowflake from running on battery power or metered connections. · `Internet → All ways and settings → With other people → Help people you do not know → Also on battery`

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
- [Connect to a TrustTunnel, ShadowQUIC or Sudoku server](../start/i-have-a-key.md). The program reads tt:// links and these three kinds of servers in Clash and Mihomo files. · `Internet → I have my own proxy`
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

## Proxies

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
- [Get the file for your program with a command or through the API](../proxies/export-formats.md). The command get with the key of a program, for example squid or playwright, prints the same file that the window saves. The simple API and API v1 give it too.
- [Write working proxies to CSV or TSV on a schedule](../proxies/scheduled-export.md). Atomically updates the configured CSV or TSV table file when the export job runs.
- [Run an allowlisted local command after export](../proxies/scheduled-export.md). Runs one pre-approved local command after export without a shell and without network data in arguments.

<a id="expert-gateway"></a>

## The gateway and the API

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
- [Filter /v1/results/top and /random by country and protocol](../automation/api-results.md). Both endpoints accept country and protocol, and after the first admin key the API key form defaults to read-only permissions with a curl example. · `API Keys; GET /v1/results/top?country=CC&protocol=socks5`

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

## The Android app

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

## The program itself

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
- [Build a release file yourself and compare it](../development/repeat-build.md). The command builds the source archive, Python package, extension or AppImage from the public code and compares it with the published file. If something differs, it names the files inside. GitHub can do the same in your copy of the project. · `python packaging/repeat_build.py build wheel --into mine, then compare; on GitHub: Actions → Repeat the build`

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
- [Verify one offline pack for four systems](../start/without-internet.md). Check the size and signatures of a .pwpack file with Windows, Mac, Linux and Android installers. The separate server test runs outside the VPN only with your permission. · `python -m proxy_workbench.delivery.offline_pack verify one.pwpack`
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
