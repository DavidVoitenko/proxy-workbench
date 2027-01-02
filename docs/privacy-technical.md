# Technical privacy reference

Back to the plain-language summary: [Privacy and responsible use](privacy.md).

This page holds the complete technical inventory from the summary: every optional feature, provider adapter, CLI command, local file, external host, and non-contacted code identifier.

## Connection checks and updates in 4.5

- [Check any VPN](vpn/trust-and-checks.md) runs only with your consent. In the app, the check uses the active Workbench connection when available. Otherwise, as with `proxy-workbench diagnose vpn-check --yes`, requests follow the system route. If the VPN does not cover them, the services can see your usual address. The check asks Cloudflare (`1.1.1.1`, `2606:4700:4700::1111` and, if needed, `speed.cloudflare.com`) about the visible address. `bash.ws` and six temporary names under it help identify DNS resolvers. These services see the address used for the check. The app can retry certificate checks with the system trust store. It does not switch off the VPN to obtain a comparison. Without a previous reading, an observed address alone cannot establish a leak.
- [Site diagnosis](vpn/certificate-errors.md) can offer a link to `explorer.ooni.org` for a public domain. Only opening the link sends the domain and the browser’s visible address to OONI. The link contains no page path or query from the original site. Leave it unopened to skip this request.
- [Check video](vpn/network-modes.md) downloads a sample through the active server from `speed.cloudflare.com` or, if no data arrives, `cachefly.cachefly.net`. Both attempts share a limit of 8 MB and 15 seconds. The source sees the exit address. No streaming account or video URL is used. Start or cancel the test under Internet → Speed and cleanliness. It requires a server for all sites, with no app exceptions.
- The three optional [network modes](vpn/network-modes.md) start off. Two paths can send checks for up to eight required sites through two servers, so each site can see two exit addresses. Weak connection reduces background checks. Strict network limits the server search. Turn the modes off and reconnect to restore the usual behaviour.
- [The better way for each new site](vpn/network-modes.md#the-better-way-for-each-new-site) starts off. Once you switch it on, the app asks for the front page of a newly opened site directly and through the server. The site then sees both addresses, and your provider sees its name. Nothing from your own requests is repeated. Sites that are often blocked are asked directly only with a second consent. The list of ways stays in memory and never reaches the disk. Only the sites you exclude from the comparison are saved.
- [Ready-made site rules](program/manual.en.md#site-rules) show which sites will see your own address before you agree to direct access. With [Open a site from a country](vpn/site-country.md) (up to 20 sites and 4 countries), the server in that country can see the domain and the site sees that server’s exit address; if no working server exists there, the site stays closed instead of falling back directly or to another country. The desktop QR reader processes images and camera frames locally. The camera needs permission. Checking for another VPN, checking for antivirus software and running `proxy-workbench where` use local data.
- On Android, server memory is optional. The phone keeps a salted network fingerprint and a server fingerprint for up to 24 networks for 30 days. It needs no location permission. Turning memory off clears the entries. On the road lets listed map and music apps use your own address if protection allows it. Tasker control requires separate permission on this phone.
- [Desktop updates](program/auto-update.md) read the rollout rule from the first line of the release description in the existing `api.github.com` response for `releases/latest`. There is no separate rollout file to download. The local `update-group` file in the data folder holds one random number from 0 to 99. It never goes to GitHub. Withdrawn releases are recorded in `update-rollout.json` (up to 32 recent versions), hidden in the cached signed catalog, `update-preflight` and `pipx-update`, and blocked even if previously approved. Android and versions 4.4.0 and older do not read this marker yet. Disable automatic updates to check only by hand. A manual check skips the 48-hour wait but respects a hold when the app receives a valid rule. If GitHub only returns a redirect to the release page, the app cannot read the rule. A [signing key change](development/spare-key.md) is verified using the signed release catalog `updates.json`.

## Website in 4.6

- **VPN check** starts only when you press a button. The browser asks `www.cloudflare.com` (`/cdn-cgi/trace`) for your visible address and country and may also use `1.1.1.1` or `2606:4700:4700::1111`. It contacts `stun.cloudflare.com` for WebRTC. **Check deeper** adds a DNS check through `bash.ws` and six temporary names. These services see the address used for the request. The page does not store the result.
- **iPhone and iPad**. On `iphone.html` you can add our profile to the free sing-box app or install an unsigned VPN Gate profile in Settings. We are not responsible for the servers. The page loads no `telegram.org` script and never reads your Telegram name or phone number. Choosing a country or a profile with controls loads a list from `raw.githubusercontent.com` or `cdn.jsdelivr.net`. **Show last check** retrieves check details and the VPN Gate file from GitHub.
- **Home Screen shortcut** (`my.html`) opens a web page. The sing-box app starts the VPN, optionally through a shortcut you set up. On either page, **Check VPN** contacts `www.cloudflare.com`. Saving an offline copy keeps the page, profile selection, country, check time and public server counts on this device. Turn the option off to remove the copy.
- **Telegram proxies**. The page loads the list from GitHub. You confirm each address in Telegram. The proxy owner sees your IP address and connection time.
- **Bot @ProxyWorkbenchBot and Mini App**. The bot runs on Telegram Serverless (`tgcloud.ai`), keeps no chat log or user database, keeps rate-limit counters in cache for 60 seconds, and marks the one-time GitHub star prompt in the chat menu button. The Mini App loads the Web App script from `telegram.org`, reads server and proxy lists from `raw.githubusercontent.com`, stores favorite countries locally under `pw.favorites`, and contacts `www.cloudflare.com` (`/cdn-cgi/trace`) only when you press **Check**.
- The network table at `networks.html` reads `networks.json`. Groups appear only with at least 5 people in the last 8 weeks. GitHub reports are public.

## Local notes and optional features

With encrypted VPN DNS enabled, the VPN answers the browser check for `use-application-dns.net` locally. It does not contact that host. The iPhone profile names `www.vpngate.net` as the source of its public servers. Reading the profile makes no request to that site.

[Comparing stored DNS and HTTPS](vpn/target-health.md) sends the two selected files to the local Desktop process for an in-memory comparison. This action makes no external requests. [Offline HAR replay](proxies/owner-fetch.md) reads a verified response without contacting the service or a proxy. The in-memory transport accepts only `replay.invalid` and never resolves this name. The output can still contain private content. Keep the file in a private directory. In Desktop the selected HAR and its pins go to the local process. The browser controls the download name, permissions and conflict handling.

The separate [macOS Personal VPN app](vpn/personal-vpn-macos.md) asks macOS to store the server name and EAP username. With your consent, the app passes the password to Apple’s VPN framework when you connect. If you allow one retry, it also keeps the password in memory and may use it once after waking or reconnecting, possibly on a different network. Cancel the retry to release it. The service and resolver can observe the connection. Closing the window does not disconnect. Disconnect and remove the saved configuration separately. Signing and Gatekeeper checks can contact Apple.

[Source suggestions](development/source-proposal.md) use GitHub by default. If you enter another repository, opening a filled form sends the reviewed title, public list URL and counters to that host in the URL, which may remain in history. Workbench never sends the final submission. The repository field is cleared when you close the draft.

With an approved [jsDelivr mirror](development/asset-catalog.md), `cdn.jsdelivr.net` receives your address and the repository, commit and object paths. Approve signed data, core files and [Desktop installers](program/update-mirrors.md) separately. Resumed requests may include the number of bytes already downloaded.

When you opt in to [resuming Webshare checks](proxies/provider-allowlist.md), a private local file records the count, timestamps, settings and fingerprints of the destination and provider list. Protect it like the plan itself. The key and your approval do not carry over to the next run.

The [offline release verifier](development/signing.md) reads `https://slsa.dev/provenance/v1` as a type identifier in the attestation. It makes no request to `slsa.dev`.

[Scheduled private GitHub export](automation/export-events.md) is optional. Its local preview and workflow generator send nothing. A separately installed job sends selected, checked HTTP and SOCKS5 addresses, ports and measurement times to `api.github.com` with the job token. Anyone with repository read access can copy them. Expiration and revocation stop new uploads. History and copies remain. Never put `approval.json`, the selection file or Workbench data in the repository.

In [Android app selection](phone/personal-vpn-android.md), the names you
enter stay in memory for one session. Workbench resolves only these
installed packages. Other applications continue to use ordinary networking.

[Local API staging](automation/api.md) stores canonical credential-free addresses under
`run-inputs/` for resuming and reusing a list. A preview is read-only.
Treat this directory as private. It is not automatically cleaned up.

[Importing your Telegram HTML](gateway/telegram-profile.md) sends the selected
document to your local Desktop process for validation. No embedded script
is executed. Treat the HTML and any downloaded MTProto JSON as secrets.

[Oxylabs Enterprise](proxies/oxylabs.md) sends API login credentials over HTTPS
to `api.oxylabs.io`. Workbench retrieves the account’s list index and
the specified list by UUID. Separate HTTP proxy credentials are imported
only after approval. During a proxy check or use, those credentials can
travel unencrypted to the proxy. Use a network you trust. Disconnecting
the list leaves its existing entries available as manual proxies.

When [resuming a provider list](proxies/provider-adapters.md), the encrypted
file can contain downloaded account data, a URL digest and the server's
validator. Only the same provider request can reuse that progress.
A [mixed Telegram export](gateway/telegram-profile.md) contains readable logins,
passwords and MTProto secrets. Keep the HTML and source files private.
[Comparing recorded exchanges](proxies/owner-fetch.md) reads the approved bodies
and headers in the local session without sending another request.

When you [check a route through a personal HTTPS proxy](proxies/personal.md),
the first proxy sees your address and the second proxy's IP. The second
sees the first proxy's address and the destination. Independent checks
and schedules keep their own routes. A local gateway password is shown
once. [Saved Mac VPN connections](vpn/personal-vpn-macos.md) include names,
server addresses and login names on this Mac. Passwords are excluded.

A [recorded exchange](proxies/owner-fetch.md) contains the approved test response,
selected headers and a tunnel identifier. Keep the file private even after
redaction. [Signed invitation guides](phone/device-invite.md) are read locally.
Opening an installation link contacts its destination. In the
[Android cellular-only mode](phone/personal-vpn-android.md) the app does not
identify Wi-Fi by name. An optional pool check before connection sends
one DNS query through each server to the selected resolver. It uses
the current network and can incur mobile data charges. A [mixed pool export](proxies/personal-nodes.md) saves plaintext credentials for the selected
servers without the original destination restrictions.

[Combined update preparation](development/asset-catalog.md) reads the local plans.
Only an approved download contacts mirrors. They see your IP, object paths
and any requested byte ranges. [Comparing client versions](vpn/vpn-subscription.md)
sends the server policy and declared versions to the local Desktop session.
[Repeating a verified GET](proxies/owner-fetch.md) sends a fresh signed request
through the approved second group. The service can associate both requests.

A [mixed Scrapoxy group](automation/migration-from-scrapoxy.md) sends the selected
local files to the owner's Desktop session. An upstream without a login
still sees the destination and any unencrypted traffic. Local passwords
are required and stay on the computer. [Client requirement files](vpn/vpn-subscription.md)
include grant IDs and expiry times. Keep the files private. An optional
[Android USB check](phone/personal-vpn-android.md) uses the local ADB server.
A forward may remain if the USB connection or device identity changes.

[Private setup links](gateway/telegram-profile.md)
can use `tg://proxy` or `https://t.me/proxy`. The local importer reads
these strings as data. It never opens the links or contacts `t.me`.
Keep the input file private because it contains unencrypted secrets.

A [saved wait for matches](automation/watch-jobs.md)
stores keyed authentication codes, a journal position, deadlines and
remaining limits. It contains no addresses or API key. Resuming contacts
the local API again and can print private addresses to the terminal.

For a [signed read of your page](proxies/owner-fetch.md),
an approved second group may handle the GET if TCP to the first port
failed before CONNECT. It requires separate consent and disjoint proxy
lists. Both listeners receive a local readiness check. The page sees
the successful connection and can report its source IP if you opt in.

An [MTProto export](gateway/telegram-profile.md) puts the selected server secrets
into unencrypted links and QR codes. The normal export makes no network requests. With
`--check-mtproto --confirm --confirm-network`, Workbench resolves the
selected hostnames and contacts each approved proxy directly. The proxy
sees the client IP and may forward the initial handshake to Telegram.
No Telegram account, phone number or chat data is used.
A [local port from a pinned subscription](proxies/personal-nodes.md) requires two
separately approved direct downloads. The publisher sees both requests.
The list is not saved by this mode. The temporary application password is
separate from the server credentials.

[Telegram export](gateway/telegram-profile.md) can write usernames and passwords from your encrypted file into unencrypted HTML, links and QR codes. The [personal node TUN file](proxies/personal-nodes.md) can also contain secrets. Choose a private download location, avoid shared screenshots and delete copies when finished.

The [home gateway files](development/vpn-linux-tun.md)
include the LAN address, approved IP and MAC addresses and exit details.
Keep them private. [WebRTC samples](vpn/vpn-leaks.md)
can identify a network. Protect the file and remove it when finished.
A [direct PAC rule](gateway/corporate-pac.md) can expose your own
address to the destination and the name to your resolver. Review each
exception before enabling it.

[MCP private search](automation/mcp-status.md) lets a local agent request checks of
the configured collection under approved rules and limits. [Crawlee](automation/crawlee.md)
uses the selected personal port. The target and proxy can record these
requests. Review the permitted names, credentials and traffic budget.

The [Windows tunnel service](development/vpn-windows-service.md) uses a separately
installed private profile for all users. Protect the original and the
administrator's copy. Disconnection can allow direct traffic. The
[peer-family endpoint](proxies/personal-history.md) reads the TCP peer address
and returns only its IP family. A [delivery session file](proxies/owner-fetch.md)
contains a private key for reading the latest result. Keep it out of logs
and backups. [Browser Use](automation/mcp-status.md) receives the approved destination
and local port. The Desktop token stays in the parent process.

When you [show private nodes in Results](proxies/personal-nodes.md), the current
Desktop session retains row outcomes and a binding to the local file.
The public selection and export exclude these rows. Clear the results
after use. Optional [Linux tunnel recovery](development/vpn-linux-tun.md) may reconnect
using another network. [Saved DNS comparisons](vpn/target-health.md) stay
local. The [Playwright MCP check](automation/mcp-status.md) starts a separate local
client, which receives the approved browser address and destination.
Desktop session credentials remain with Workbench.

[Personal TLS node links](proxies/personal-nodes.md) and exported profiles contain
credentials. The optional subscription download sends one direct request
to your approved host. Protect both the URL file and downloaded snapshot.
The node and target can log the checks. The panel reports row numbers,
protocols and results. The [saved SSH list](gateway/ssh-port.md) stores profile
bindings and check metadata locally. A [Windows Kerberos port](gateway/corporate-pac.md)
can identify your signed-in account to the approved corporate proxy.
`proxy.corp.example` is a placeholder for the server approved by your
organization. Check its exact name and service principal before signing in.
A [direct control](vpn/target-health.md) reveals your direct IP. This includes
an optional recovery check with `--confirm-recovery`. The status check
sends one GET to your approved service. The URL can remain in shell history. A
[diagnostic HAR](proxies/owner-fetch.md) can retain the explicitly approved
test JSON and selected headers. Treat exported files as private.

The optional [exit family comparison](proxies/personal-history.md) reads the IP
from your own HTTPS service in the two existing responses. It keeps the IP
family and a run-specific local route tag. It does not store the returned
IP or body in the pair history. [Comparing saved jobs](vpn/target-health.md)
does not issue new requests. A [Playwright export check](automation/mcp-status.md)
uses real Chrome and contacts the explicitly approved page through a
metered personal port. Never share the session input or export.

When [running a local API server](automation/change-monitor.md) with `--compose-server`,
Docker processes the complete approved HTML. It receives no Workbench access
token or provider credentials. The isolated project has no external network
or published ports. Preparing the images separately can contact the listed
registries. Keep your Docker host private and remove a stranded project after
an abnormal exit.

The [monitor setup](automation/change-monitor.md) checks your approved pages and
saves their URLs locally. It rejects `changedetection.io` share imports.
Keep the datastore private. After you unpause a watch, its own scheduler
contacts the site. [Comparing two groups](proxies/owner-fetch.md) sends two
separately approved requests that may use different exits. HAR files
exclude response bodies. A [Mihomo startup file](vpn/vpn-subscription.md)
contains a secret link. Its provider requests updates directly from
the configured private HTTPS listener. Revocation does not erase the
downloaded file or the client cache.

The optional blocklist command contacts `adguardteam.github.io` only with
`domain-blocklist preset --download`. This is a direct HTTPS request and the
list provider can see your network address. The family invitation and
printed guide can link to `sing-box.sagernet.org`, `hiddify.com` or
`github.com` for client installation. Opening a link contacts the publisher
from your browser and can disclose your IP address. The page uses fixed
installation URLs without the private invitation or subscription token.
`service.example` is a placeholder for your own server,
never a preconfigured observer. Network observations require explicit consent.
Browser and desktop requests can each disclose their IP to your observer.
The recent error list stays in the current tab for up to 15 minutes.

## Local files and optional features

The [IPv6 site and echo checkpoint](proxies/personal-history.md) contains local
measurement progress and input fingerprints. Protect it like the source
list. The optional [failure HAR](proxies/owner-fetch.md) records the response stage
and retry timing. The [update receipt](development/update-preflight.md) includes
salted fingerprints of profile revisions and private collection IDs
along with collection counts. These are local records.

The optional [direct body measurement](vpn/target-health.md) resolves the first
service and `example.com`, opens TCP to `1.1.1.1:443` and sends a direct HTTPS
GET to the approved service. The URL may remain in your shell history.
Workbench retains the count, limit and read state without the body.

With `route_headers:true` and a receipt, the [signed fetch](proxies/owner-fetch.md)
can return the proxy address and, with separate permission, the IP seen
by your service in the local HTTP response headers. Keep HTTP logs and
traces private. The receipt can retain the proxy address in memory for
up to 120 seconds. Reporting a matched test response sends the one-use
receipt or delivery identifiers to Desktop only. The report contains
neither the response body nor the expected digest.

For a saved signed GET, enabling `PROXY_WORKBENCH_FETCH_EXIT_IP=1` and
requesting `--remember-exit-ip` makes the address reported by the service
available in memory for a 120-second session lookup. `--include-exit-ip`
prints it. The address stays out of the HAR and session file.
With `PROXY_WORKBENCH_FETCH_ROUTE_FEEDBACK=1` and upstream lookup enabled,
an explicit refusal report can pause the proxy for that service for
15 minutes. Desktop checks a keyed digest of the pair held in memory. The ordinary signed service pause also applies.

With `PROXY_WORKBENCH_FETCH_UPSTREAM=1`, a caller authorized to look up a
[private delivery](proxies/owner-fetch.md) with the session and delivery ID can also
request the proxy protocol, host, port and ID for up to 120 seconds.
Share the session only with callers you trust with this information.
Credentials and the proxy address stay out of the HAR. The optional `owner-har --include-upstream` lookup prints the address to the terminal.

**Optional proxy network check.** Under Gateway, **Check my IP** sends
a direct request to `api64.ipify.org` after confirmation and then sends
the observed address to `proxycheck.io`. **Show measured exits** reads
local results only. Confirming one selected exit sends that one measured
IP to `proxycheck.io` directly. Both services can see your network address
and may log requests. No API key, account details, proxy URLs or browser
history are sent. There is no background polling. Do not confirm either
action if this disclosure is unsuitable. The [one-hour pause](vpn/connection-review.md)
applies to public gateways and group ports sharing this data folder, including
after an app restart. `.exit-pauses` holds two private copies of salted IP hashes and timestamps.
The next pause write removes expired entries. Treat these hashes as sensitive.

On macOS, **Check GitHub once** uses the GitHub release API to compare
a verified local catalog and DMG with the published metadata. It shares
the daily request limit and does not enable scheduled checks.

For one explicit Webshare replacement, the CLI reads the plan, access
and remaining balance. Only `--webshare-submit` sends the actual change.
The provider receives the selected address. The action consumes a slot
and changes the proxy list. The local status log retains the request
reference and evidence for reconciliation. The zero extra charge is an
estimate based on the included allowance, not a quoted price.

A protected personal port returns a fresh password to its opening tab
once. It does not expose the upstream login. Exported VPN profiles can
contain plaintext credentials. Preparing macOS service files verifies
local bytes. It neither contacts a provider nor starts the tunnel.

In Desktop, optional daily signed catalog checks contact the GitHub API
and GitHub release storage. The check retrieves metadata and the signed
catalog. Downloading an installer requires separate confirmation. The
private WireGuard panel shares the chosen path and destination with the
local Desktop process. The temporary password is shown only in the opening
tab and disappears on reload.

On Linux the optional [USB modem port](gateway/trusted-networks.md) sends
authenticated client traffic to one approved HTTPS service over the selected
mobile link. The carrier can see the server address and TLS hostname. The
service sees the public exit used by that carrier. Use a private input pipe
and a different temporary password for each port. Keep TLS verification on.

The separate [temporary SSH server](gateway/ssh-port.md) command transfers a
pinned Linux archive, temporary credentials and one approved service
destination to the owner's server. It starts a foreground process and
opens two encrypted inputs and an HTTPS subscription listener there.
The local CLI verifies the subscription directly and can check both
nodes with additional consent. Treat the client files and QR code as
credentials. Copies may survive the end of the session.

[Exit trust](vpn/vpn-policy.md) and [HAR journal review](proxies/owner-fetch.md)
read selected files in the local Desktop process. Neither sends probes
or publishes files. The `api.example.test` placeholder is never queried.
Use your own data. For a phone port check, the
original tab may keep an encrypted report in its browser history until
the short-lived recovery window ends. The server can invalidate the key
earlier. Reloading a page does not renew authorization.

The optional `ssh-port` command starts the local OpenSSH client only after
confirmation. Your SSH server sees your connection and the pinned service.
The destination sees the server address. The local process list can include
the login, file paths and destination. Keep the client identity and the
temporary SOCKS5 password private.

An approved one-time Desktop control resolves the selected target and `example.com`,
opens a TCP connection to `1.1.1.1:443` and requests the chosen HTTPS target
outside the proxy. This exposes your direct address. Preview is local.
A temporary CONNECT router accepts connections from local processes.
Direct routes contact only the address and port you approved.

With `PROXY_WORKBENCH_FETCH_EXIT_TAG=1` and signed GET feedback enabled,
a receipt request can include a two-minute tag derived from the IP reported
by your service. It can link responses from the same listener and shared
IP during that window. It does not independently verify the address or
identify a unique proxy. No tag is sent to the service.

The optional signed GET feedback mode keeps up to 32 receipt hashes for two minutes in memory. An accepted report stores only the service pause deadline under the existing origin hash. It does not send the report to the site.

An explicit Webshare replacement preview contacts the selected plan through the connected account. The provider receives the selected address and a dry-run request. No replacement is submitted. The ordinary local review stays offline.

Maintainers can opt into release report lookups ([download warnings](program/download-warnings.md)).
This sends package SHA-256 digests and an API key to `www.virustotal.com`.
The site sees the caller's IP address. The offline mode reads local JSON
only. Neither mode uploads binaries.

The [verified fixture journal](proxies/owner-fetch.md) can retain up to 32 copies
of a known test JSON response and its approved headers in Desktop memory.
This needs the separate `PROXY_WORKBENCH_FETCH_HAR_MONITOR_FIXTURE=1`
setting and the exact test digest. Use synthetic test data only. Other
authorized clients of that group can export the journal. A saved HAR
remains on disk after the application closes.

The optional [USB proxy on Android](phone/personal-vpn-android.md) uses one
authorized service and mobile data. ADB debugging grants access to the
trusted computer. Remove its specific port forward after the session.
Stop the proxy on the phone too. Disconnecting USB alone need not stop it.

With `PROXY_WORKBENCH_FETCH_HAR_MONITOR=1` and HAR enabled, an
[explicit Desktop journal](proxies/owner-fetch.md)
retains up to 100 diagnostic entries in memory for the approved scope.
Each append requires consent. Clients authorized for that group can
export or clear the same history. Timestamps, outcome, duration, size
and an opaque scope tag may identify activity. No bodies, addresses or
credentials are stored in it. Closing Desktop clears the journal, not
exported files. Keep exports private.

A [multi-job snapshot](automation/watch-jobs.md) can
return several lists of private addresses at once. Protect the output
and keep it out of shared terminal or automation logs.

The optional `/api/fetch` HAR contains one request summary. It uses
`owner.invalid` in place of the real URL. No request goes to that name.
The original signed GET still goes to your approved service. Keep the
returned HAR private. Its timing, status and byte counts can reveal
activity.

Resuming Webshare from an encrypted vault checks the saved pages against
the provider. A resumed page can require another download. Reviewing
possible replacements in Desktop records manual decisions locally and
never sends a replacement request.

A Windows update handoff requires an encrypted recovery point. The
local Desktop receives the passphrase to create and check the backup.
It does not save that passphrase. Back up excluded vaults separately.

`wireguard-port` passes your reviewed configuration to a local copy of the
pinned core through stdin. The original file stays on disk. Keep the port
password private. The core can exchange traffic with your selected peer.
An application using its own DNS can still disclose hostnames. A DIRECT
exception in a device file exposes the network address of the client to
the selected site.

With `--at`, the core opens a local Unix control socket inside a private
directory (mode 0700). It has no separate password. Use scheduled changes
only if you trust other processes running under the same account. There
is no TCP control listener.

The optional update mirror command contacts only the selected cloud
buckets. Windows may contact certificate services during Authenticode
verification. A provider replacement review reads local evidence only.

The optional WhatsApp command uses a locally installed, digest-pinned
`facebook/whatsapp_proxy` image. Starting the container allows it to
contact WhatsApp and exposes chat and media ports on one private host
address. Its local HTML guide renders without downloading scripts.
Opening the setup link can disclose that address to `wa.me` (or `signal.tube` for a Signal proxy).

For public OCI images, `--public-bearer` allows a scoped pull challenge
at `registry-1.docker.io` with `auth.docker.io`, or at `ghcr.io` with
its own token endpoint. The additional `--docker-storage` permission
allows a single verified blob transfer from `production.cloudfront.docker.com`.
The storage request receives no registry authorization header. These
requests use the selected private gateway. The remote services can see
the repository or object requested and the connecting IP address.

`har-export` uses `trace.invalid` as a placeholder in local files. It never
resolves or contacts that name. Review exported traces before sharing them.

When you confirm attachments for a device invitation, the first person
who activates it can see the screenshots. The app removes source filenames
and image metadata when preparing the copies. Visible information such as
names, addresses and QR codes remains in the image. Printing alone does
not attach images. Revocation cannot retract copies already received.

With `--public-dns`, the CI listener resolves approved names on the runner.
Its system resolver can see those names. Verifying a DMG with the separate
macOS signature action can cause the operating system to contact Apple.
Registering a temporary WireGuard profile shares the configuration with
local NetworkManager. Connecting it can change system routing and DNS.

When you choose a trusted file, the browser sends its SHA-256 and size
to the local application. The selected file stays in the browser. The
extension import file contains loopback ports and country filters. Only
an explicit opt-in adds a known exit IP and its measurement time. The
extension stores imported groups in the browser profile and changes
only that profile's proxy setting when you enable it.

The workload generator rejects metadata and internal service endpoints
as proxies. The following entries are local validation rules. It makes
no requests to them.

`147.75.207.207`, `168.63.129.16`, `host.docker.internal`, `instance-data.ec2.internal`, `kubernetes.default`, `kubernetes.default.svc`, `kubernetes.default.svc.cluster.local`, `metadata.azure.com`, `metadata.azure.internal`, `metadata.goog`, `metadata.google.internal`, `metadata.hetzner.cloud`, `metadata.oraclecloud.com`, `metadata.packet.net`, `metadata.platformequinix.com`, `metadata.tencentyun.com`.

The desktop writes its loopback port and an instance identifier to the
local file `gui-address.json`. A managed workspace upgrade checks that file
and leaves it behind. The new instance writes its own discovery record.
The next start uses the recorded port again if it is free.

A guest key grants read-only access to the selected public lists. Keep
the one-time key file private and revoke the key when it is no longer
needed. The optional timed trial export contains exact UTC timestamps.
The standard export omits them. A device ledger records all clients of
a listener under its assigned device alias.

On a supported Mac the optional local model receives a known error code,
a category and a language only after you request an explanation. The
model does not receive raw targets, proxy addresses, credentials or logs.
The ordinary saved evidence remains available without the model.

### Local gateway cache and diagnostics

The optional [HTTP asset cache](proxies/http-asset-cache.md) applies to one confirmed private connection and the HTTP origins you specify. Other local clients able to use that listener can receive the same public files. Offline replay stops new upstream connections on this listener. It keeps eligible responses in memory only until expiry, eviction or shutdown. Closing the listener clears the cache. The addresses `static.example.invalid` and `assets.example.invalid` are input examples. Workbench does not contact them automatically. The recovery test uses `fixture.invalid` as a label on a fixed loopback test server.

[Dashboard widgets](automation/dashboard-widgets.md) can read a chosen metrics port on this machine. A generated README example contains `img.shields.io` inside a code block. Workbench never contacts that service. Publishing a working image link can cause readers to send requests to that service. Review any public endpoint before sharing. [Exit region estimates](gateway/exit-regions.md) use packaged reference data.

### Browser checks, reports and workspace files

`browser-check` uses installed Playwright and a new browser context for each
local port you explicitly select. Run it only on an HTTPS page you own. The
page and any allowed same-origin resources can see those requests. Do not
put sensitive information in command arguments. The readiness check can
also run page JavaScript. Review the [limitations](proxies/browser-check.md).

The optional evidence self-check uses `synth.invalid` as a synthetic label.
No DNS request or connection is made by this diagnostic. The [encrypted workspace](program/workspace-transfer.md) can contain collection membership, view
labels, settings and the entire sealed personal vault. The vault keeps its
own password. After an interruption, a short-lived description of the old
[subscription](vpn/vpn-wake.md) remains in memory for review. The previous
link is revoked. No replacement is issued automatically.

## What connects and how to opt out

| Action | Destination and controls |
| --- | --- |
| Direct installation check | Only `doctor --check-internet` requests `https://www.google.com/generate_204` directly. DNS can see the host, and `www.google.com` sees the connection IP. No account data, cookies or reports are sent. Omit the flag for offline use. The separate device route check reads local routes only after confirmation and makes no network requests. |
| [Don’t connect through…](vpn/internet-connection.md) | Only while countries are on this list: after connecting the app asks `1.1.1.1` in which country it sees the server, and once in each network directly which address it sees. The app keeps the country of the server and no address. |
| [Block ads and trackers](vpn/internet-connection.md) | Only after you turn the switch on: `adguardteam.github.io` (GitHub Pages) gives the public list of names, again once in 7 days while you are connected and through the connection when there is one. Without a connection GitHub sees your address. Nothing about you or your sites is sent. |
| [VPN for the whole home](start/home-gateway.md) | With `PW_VPN_BLOCK_ADS=yes` the same list, and with `PW_VPN_KIDS` the list of sites for adults from `raw.githubusercontent.com`, both only through the VPN and again after 7 days. Which way each device went stays in the memory of the container for ten minutes: its address, the way and the time, no sites. |
| [Updates](program/auto-update.md) | Shortly after a start, if the last question is more than an hour old, and then once a day the app asks `api.github.com` for the newest release. If that fails, it asks `github.com`. After a failed attempt it asks again an hour later. For a new version the installed app downloads `SHA256SUMS` and the file for your system from `github.com`, which leads to `release-assets.githubusercontent.com` or `objects.githubusercontent.com`. GitHub sees your IP address, or that of your connection while it is on, the name of the app and the file. No version, identifier or data of yours is sent. The app does not go around a connection that is broken at the moment. Turn it off with **Auto-update** behind the gear or `PROXY_WORKBENCH_UPDATES=off`. The source folder does not ask by itself. In Docker only `serve` asks, once a day, and writes to its log. |
| Links to GitHub | Links to the project, a release, the discussions and the forms open `github.com` in your browser. Two forms open filled in, after you have read the text: the [report of a problem](program/about-page.md) and the [report about your operator](program/about-page.md). GitHub receives that text as soon as the page opens. The longer draft under **How it works → Report a problem** stays on this device. |
| [It did not work? Write to us](program/about-page.md#report-a-problem) | Shows the full text before anything leaves the device. **Only copy** makes no connection. When a project mailbox is configured, **Write an e-mail** comes first: it copies the full text and opens a `mailto:` draft in your mail app with the version, system and report text (shortened if needed to fit the link). If you send that e-mail, our mailbox sees your e-mail address and what you wrote. **Copy and open Telegram** opens `t.me` and **Copy and open GitHub** opens `github.com` with plain links that contain no report text, version or note. The app sends nothing by itself. You decide whether to paste and send. |
| [One page from different countries](proxies/page-from-countries.md) | The site address is looked up by your computer. The page is opened through free proxies of the countries you choose: their owners see the site, and over HTTP the whole page. A watched page, its last checks and prices stay in the local database until you press **Stop watching**. Notices go only where you have turned them on: this computer, your webhook on this computer, or your own Telegram bot through `api.telegram.org`. A notice holds the number of the watched page, not its address or price. |
| [Browser launcher](gateway/launch-local.md) | The launcher checks one local port before starting a supported browser with a separate temporary profile. The browser may make background requests or ignore its proxy flag. |
| Developer tools | `dev-clients` uses `workbench.invalid` only to query Git’s local proxy configuration. It does not resolve that example name. With an explicit `check --url`, curl, Git or npm can contact your selected destination via the local gateway. Use a URL without credentials. |
| Private router subscription | `router-profile --serve-https` opens a temporary HTTPS listener at your selected private address. One specified router IP with the link may read a password-free personal profile, including endpoint addresses and any exported rules. Keep `subscription.txt` private. Stop the foreground command or revoke refresh to stop delivery. Downloaded copies remain on the router. |
| IPRoyal Residential | On preview or refresh, the API token goes to `resi-api.iproyal.com` over HTTPS. Returned sub-user credentials are stored after approval. Subsequent HTTP or SOCKS5 connections to `geo.iproyal.com` can expose the proxy credentials on the network. No top-ups or account changes are made at the provider. |
| IPRoyal Datacenter | The optional adapter reads the selected private file in `private-imports`. The source contains plaintext credentials even with an encrypted destination. Disabling scheduled refresh stops automatic reads. Disconnecting leaves the export and imported entries in place. No dashboard request is made. |
| Compose converters | With `change-monitor --compose-worker`, Workbench uses the local Docker socket and sends the checked HTML to the approved image. The worker runs with networking and container logging disabled. The host Docker daemon is trusted. Stop the foreground command to stop the check. |
| Decodo Residential | Preview, manual refresh and optional scheduled refresh send the API key only to `api.decodo.com` for the active account list. A second request to that host checks the public gateway without the key or cookies. The encrypted file can store a byte offset, size, ETag, numeric IDs, keyed username digests and selected usage for a [resumable read](proxies/provider-adapters.md). The next request can include the offset and ETag. Selection uses the username locally. The proxy password stays local during sync. Only a separate proxy connection sends proxy credentials to `gate.decodo.com` over TLS. The private index records the last reported usage and limit. Disconnect to stop refreshes and remove the API credential. Previously imported proxy credentials remain until you delete the personal entry. |
| Proxy-Seller | The optional active-list request sends your API key as part of the HTTPS path to `proxy-seller.com`. This server may log the key. Workbench disables redirects and system proxies for the request. The key goes into the selected store only after confirmation. Turn off hourly sync or disconnect under **Sources**. A saved JSON import makes no provider request. |
| Webshare IP authorization | `provider-allowlist --watch-ip` sends authenticated read requests to `proxy.webshare.io` to check your plan, IP authorizations and current external IP. Stop the process to stop polling. A private draft can contain IP addresses and the plan ID. Only a separate `--apply` with confirmation can change an authorization. |
| Private HTTPS check | A five-minute link uses your explicitly configured HTTPS listener. The receiving browser contacts that server when it loads the page. Confirming sends a one-time ticket and challenge to that same server. It sees the connection IP. The owner sees status and elapsed time. The check stores no IP address or device ID. |
| Webshare Dedicated | Preview, refresh and optional scheduled reads send the API key in an HTTPS header and the plan ID in the path or query to `proxy.webshare.io` to check the plan, configuration and direct list. Workbench ignores download links and stores no download token. Turn off the schedule to pause reads. Disconnect Webshare Dedicated under **Sources** to remove its key and plan ID. Imported logins remain. |
| Webshare | When you explicitly connect, refresh or enable hourly sync, the app sends your API key only to `proxy.webshare.io` to read the direct proxy list. Disconnect under **Sources** to stop sync and remove the saved key. No provider is connected initially. |
| Proxy-Cheap | Preview, manual refresh and optional hourly sync read your active list from `api.proxy-cheap.com` using the API key and secret. Disconnect the account in **Sources** to stop sync. Importing an existing Proxy-Cheap or Proxy-Seller JSON file does not use a provider API. Keep the original file private. |
| Collect, preview a remote list or refresh a feed | List hosts see your IP and request. After a collection that has read lists from GitHub, the app takes one more file from `raw.githubusercontent.com` at most once a day: the table of our project with the days when lists last changed. Nothing about you or your lists is sent. A collection with its own limits does not ask for it. Select feeds in **Sources**. For local inputs, disable downloads or use `--no-sources`. This still permits proxy checks against saved addresses. |
| Check a proxy or use the gateway | The app connects to the proxy. The destination receives the request through it, including the path and configured headers. Choose your targets before starting. The default URL is `https://example.com/`. For proxies that pass an HTTPS target, it also checks TLS certificates (TLS handshake only, no page is opened) of two randomly chosen sites from `www.wikipedia.org`, `www.mozilla.org`, `github.com` and `store.steampowered.com`. This runs for the public collection (including a list pasted under **Sources** with `--no-sources`), in `test`, and in **My proxies**. Use `--no-check-certificates` or clear **Check certificates of other sites** in **Scan** to switch it off; in **My proxies** it runs only when you tick it; separate saved collections are skipped by default unless `--check-certificates` is given. It is also skipped under `--max-requests`, `--check-bundle`, `--region-preset`, private search, robots policy or a manually pinned CA. The gateway forwards requests from connected clients. Use `--no-gateway` to leave it off. Before a check of 20 addresses or more with the quick check on, the app also tries `192.0.2.1`, `198.51.100.1` and `203.0.113.1`. They are reserved for documentation and belong to nobody: an answer means that the network answers in their place. |
| [Exit sampling](gateway/exit-audit.md) | Only `exit-sample --confirm-owner` contacts your own HTTPS echo every 20 seconds via one local port. The service sees the exit address. Both reports contain times, countries and run-local numbers for changed exits. They omit IP addresses and the echo URL. |
| Optional anonymity, DNSBL and speed checks | A judge such as `azenv.net` sees a direct request from your IP and requests through proxies. DNSBL sends reversed proxy IPs to your resolver for selected zones such as `zen.spamhaus.org` and `bl.spamcop.net`. Speed tests can use `speed.cloudflare.com`. Clear the judge and speed URLs and turn DNSBL off. Check presets before starting. |
| Direct diagnostics | Only run `diagnose control` if you want to resolve `example.com`, open a TCP connection to `1.1.1.1` on port 443 (`1.1.1.1:443`) and probe any supplied targets directly. |
| Manual downloads | Source updates use `raw.githubusercontent.com` or your `PROXY_WORKBENCH_SOURCES_URL`. Country and network databases come from `download.db-ip.com`. Lookups then run locally. Skip these updates to avoid the downloads. |
| External clients | Imported Clash and sing-box configurations can test `www.gstatic.com` periodically. Inspect the URL test before importing. The gateway examples contact `api.ipify.org` only if you run them. |

**Is the connection keeping up?** During a search for proxies the app opens empty connections to `1.1.1.1`, `1.0.0.1`, `8.8.8.8` and `8.8.4.4` and closes them at once, to see whether your internet connection keeps up. It sends nothing over them, and never does this with the site you typed.

**Bundled destinations.** The desktop, CLI and local API use the sources and targets selected for the job. A fresh installation collects from the 93 supported feeds that are on, including possible mirrors. The hosts below belong to them. Deselect unwanted feeds before starting. Your resolver may see the requested names.

- [Collectable feeds](../proxy_workbench/source-catalog.json) and [legacy lists](../proxy_workbench/sources.json) — `advanced.name`, `api.openproxylist.xyz`, `api.proxynova.com`, `api.proxyscrape.com`, `cdn.jsdelivr.net`, `codeberg.org`, `databay.com`, `free-proxy-list.net`, `gitea.com`, `gitlab.com`, `huggingface.co`, `justfreeproxies.com`, `list.proxylistplus.com`, `marcosbl.com`, `myproxychecker.com`, `proxy-list.org`, `proxylist.geonode.com`, `proxyspace.pro`, `publicvpnlist.com`, `raw.githubusercontent.com`, `rootjazz.com`, `roundproxies.com`, `spys.me`, `www.freeproxy.world`, `www.kaggle.com`, `www.kuaidaili.com`, `www.proxynova.com`, `www.sslproxies.org`, `www.us-proxy.org`.
- [Service presets](../proxy_workbench/data/service_sets.json) and [probe examples](../proxy_workbench/proxies/checks/probes.py) — `api.anthropic.com`, `api.mistral.ai`, `api.openai.com`, `chat.deepseek.com`, `chat.mistral.ai`, `chatgpt.com`, `claude.ai`, `copilot.microsoft.com`, `discord.com`, `duckduckgo.com`, `example.com`, `gemini.google.com`, `github.com`, `grok.com`, `login.microsoftonline.com`, `signal.org`, `store.steampowered.com`, `telegram.org`, `www.bing.com`, `www.cloudflare.com`, `www.google.com`, `www.iana.org`, `www.instagram.com`, `www.linkedin.com`, `www.midjourney.com`, `www.perplexity.ai`, `www.reddit.com`, `www.tiktok.com`, `www.whatsapp.com`, `www.wikipedia.org`, `www.youtube.com`, `x.com`. Remove unwanted targets before running a check. AI services are asked without an account, a key or a proof of being human. The preset file also names pages with their published countries and terms, which the app never opens by itself: `help.openai.com`, `legal.mistral.ai`, `support.google.com`, `support.microsoft.com`, `www.anthropic.com`.

**Destinations from your data.** Your lists, imported profiles, settings, API requests, refreshed catalogs, redirects and gateway clients can select other hosts. Review sources and targets before running or scheduling a job. Entering a check URL does not start a check. Previewing a remote list contacts its server.

**Links and examples.** The `db-ip.com` link opens in your browser when clicked. Additional terms and documentation links in the source catalog include `check.torproject.org`, `core.telegram.org`, `decodo.com`, `docs.brightdata.com`, `helpcenter.soax.com`, `hide.mn`, `iproyal.com`, `metrics.torproject.org`, `oxylabs.io`, `premproxy.com`, `proxy-daily.com`, `proxy-free.com`, `proxy11.com`, `px6.net`, `socks5proxies.com`, `spys.one`, `wiki.metacubex.one`, `www.freeproxylists.net`, `www.proxy-list.download`, `www.proxyrack.com`, `www.webshare.io`, `www.wireguard.com`. Leave the links unopened to avoid those browser requests. The service definitions cite `learn.microsoft.com` and `partner.steamgames.com` as references only.

The signing test uses `agent.example.test` and `service.example.test` as fictional identities. The editor uses `provider.invalid` for a template preview. The PAC and private account examples use `proxy.example` as a placeholder. Importing local PAC rules reads the files you select without fetching the PAC or executing its JavaScript. Displaying these examples does not send requests.

Placeholders and CLI examples use `example.org`. Substitute your own target before running an example. The gallery demo names `api.qa.example.invalid`, `cdn.qa.example.invalid`, `docs.qa.example.invalid` and `status.qa.example.invalid` are fictional. Viewing the gallery starts no checks.

[Web Bot Auth](automation/web-bot-auth.md) is optional. Its signed requests expose a
stable public key identifier and directory URL to the destination. The
private key stays local. Do not share private PEM files or live signatures.

## What stays on the device

**[One invitation](program/about-page.md).** `project-sign.json` in the data folder counts the connections and searches that helped, up to the only invitation to star the project. Then the counters are deleted. The file also names the version that this folder saw last. It is never sent, and the names of the contributors come with the app.

The optional [purchase timeline](proxies/purchase-history.md) gives exact check times and status codes. Review the file before sharing it. Country comparisons store only labels and the outcome of the comparison. The exit IP is omitted.

The offline reference test uses `fixture.invalid` only as a label inside an in-memory HTTP transport. Neither DNS nor a remote service receives a request. The private history export can reveal patterns of activity through counts, month and observation order even though it omits addresses, URLs and credentials. Keep the directory private.

Encrypted view import sends the selected file and passphrase to the authenticated local desktop process. The preview shows names and proposed changes. Close it to clear both inputs. A selected domain blocklist stays local. A running private gateway uses its approved snapshot until stopped. The CA bundle is written only on explicit request. Review the certificate fingerprint before using it with a client.

Private schedules run only after confirmation and use the selected accounts and profile until removed or the application exits. Scheduled requests disclose the same data to the selected proxy and site as manual checks. A regional QA check contacts your explicit HTTPS echo.

**Regional checks.** The opt-in `--trace-redirects` flag includes relative
paths for redirects of the main page. Paths can identify a customer or a
private page even after removing query strings. Keep the report private.
The renewal reminder reads only local expiration and check records. Displayed
counts are cleared when you leave Sources.

**[Regional redirect review](proxies/redirect-report.md).** A saved HAR can contain cookies, passwords, authorization headers and response bodies. When you compare files, the browser sends their full text to the authenticated Workbench process on this computer. The comparison runs in memory and does not replay requests. Domain filters apply after the transfer. Remove sensitive data from a copy before selecting it. The JSON omits recorded URLs and headers but keeps your region labels. Editing inputs removes the previous download button. Clearing the panel leaves original files and downloaded copies on disk.

**[Test my providers](proxies/provider-trial-ui.md).** Previewing the plan sends no site requests. Confirming it sends HTTPS requests through your selected personal proxies and records observations in private history. Providers may charge for traffic. The preview covers response bodies only. It excludes requests, headers and transport overhead. Trial traffic is recorded separately and does not reduce the gateway budget. Closing the panel leaves checks running. If the screen times out, check **Last comparison** before starting again. Use **Stop check** to stop the run.

The optional [exit profile](proxies/provider-trial-ui.md) uses the single HTTPS
echo already requested by the trial. A per-trial comparison key is discarded
at completion. Only aggregate counts go into the trial report. The anonymous
HTML omits the provider names, site and time window. Prices and other
aggregates can still be identifying.

[Network summaries](vpn/network-overlap.md) use saved checks without contacting providers. Reports can reveal provider labels, autonomous system numbers and activity counts. Review them before sharing.

Active group ports on `127.0.0.1` accept requests from other programs on this device. Stop them after use. The optional MCP process exposes aggregate counters to its client. The export-events command only delivers a summary with `--send` to an explicitly configured loopback webhook. The client or webhook can forward information elsewhere. Review its settings before enabling it.

The optional encrypted file `personal.pwv` keeps addresses, metadata and secrets together. Once unlocked, they are available to the running app and its local tabs until you lock the file or quit. Store a backup separately. The app cannot recover a forgotten passphrase.

**Show local client apps** requests a one-time match on each refresh
between active loopback connections and the current user's local processes.
Only a short name is displayed. The name is absent from gateway counters,
logs and exports. The lookup runs locally and is off by default.

While a relay is active, its listener keeps the destination host, port,
transport, counters and a random identifier in memory. Only the authenticated
desktop view requests these details. The view clears when hidden. The
private gateway also records session totals and a digest of a valid
provider label in the selected store. These totals exclude destinations,
paths and passwords. The invoice amount stays in the browser unless
you save a report. See [retention and coverage](proxies/provider-usage.md).

The optional private gateway accepts connections from any program on this computer without a password. It binds to a temporary port on `127.0.0.1` for one selected login. Closing a tab leaves it running. Use **Stop private gateway** or quit the app. A browser session belongs to one tab. Other programs on the same computer can imitate a browser, so only run Workbench on a trusted device.

Find the data folder with `proxy-workbench --print-paths`. The main database (`proxies.sqlite3`) contains addresses, profiles, jobs and observations. Settings, input files, logs, notes, reports, exports and backups may contain sensitive details. Review them before sharing. `gateway-password.json` holds the password of the rotating gateway: only your account can read it, and no export takes it along. Browser storage remembers interface preferences.

**My proxies** accepts up to 1,000 lines per import. Session entries live in memory until the app exits. Persistent entries use `personal.sqlite3` for addresses and metadata and the OS vault for credentials. A check sends credentials to the selected proxy. **Confirming an export with credentials creates a plaintext file.** Keep it private. Protect LAN gateway QR codes like passwords.

`clear-data --yes` removes the main database, runtime reports and exports. It leaves settings, the denylist, personal entries, annotations, backups, browser storage and downloaded copies. Remove personal entries in **My proxies**.

Template definitions are stored in `export-templates.json`. The optional pool monitor keeps its last state in `pool-alerts.json` and coordinates access using `pool-alerts.lock`. Only an explicitly configured local handler receives alerts. The optional n8n nodes read aggregate counters from loopback. Separate permissions can submit checks and expose selected private addresses in the workflow history. Review storage and access before enabling them.

By default the optional `vpn --download` installer contacts `github.com` and one approved release host, `release-assets.githubusercontent.com` or `objects.githubusercontent.com`. If you explicitly select mirrors with `--mirror`, your chosen bucket and archive path can be sent to `storage.googleapis.com` (GCS) or `s3.amazonaws.com` (S3). Use a local archive to stay offline. The VPN setup preview does not enable a host tunnel. The isolated Linux lab changes guest networking only. A separate experimental system proxy can change host HTTP and HTTPS settings after confirmation. Issuing a same-machine subscription starts a local listener on `127.0.0.1` only after confirmation. The URL grants access to the profile, including passwords when explicitly selected. Keep it private. Revoking a grant cannot erase files already downloaded. See [local subscriptions](vpn/vpn-subscription.md).


A phone check link is separate from a profile invitation. Do not share either publicly. The link can remain in your clipboard or messaging history. The HTTPS check expires automatically and is invalidated on a reported network change. Clear the clipboard after use.

The `reference-store` command keeps sizes and hashes of the selected static files and hashes of their origin and paths in the data directory. It adds no requests. The local `oci-cache` stores entire image layers. It does not inspect layer contents for secrets. Anyone able to reach its enabled loopback port can read the approved images.

With consent, the group observer holds destination names in the current tab.
Downloaded rules can disclose private hostnames. Keep them private. Network
trust reads an operator-supplied local snapshot manually or when explicitly enabled.

`oci-cache pull` contacts the HTTPS registry you select through the chosen
private gateway. The registry sees the repository name and requested digests.
Use local import to stay offline. A one-shot UDP measurement sends a random
marker through a selected personal SOCKS5 exit to the owner's configured
server. Importing a note sends no traffic.

## Open internet

Each address is contacted only after you press the matching button, except for updates, the lists of servers on the phone, the daily look at the reserve, and what you have set to start by itself, such as the VPN in a strange Wi-Fi or a new address by the clock. If you closed the app or turned off the computer without disconnecting, the next start connects the same way as the last time. Your key, password and subscription address never go to the project.

| What you turn on | Who sees your IP address |
| --- | --- |
| Connect with a key | The server from the key. Its owner also sees which sites you open and can read pages without HTTPS. |
| First connection | The Windows, Mac and Linux downloads have the component inside, so nobody sees a request for it. With pip, Docker or a source folder, on a computer with another kind of processor, or after an antivirus has removed it, the app downloads it, about 20 MB: from `github.com`, or a copy from `downloads.sourceforge.net` if GitHub does not answer. You can take it from a file instead. If the network blocks the site of the component or of a server list, the app tries the bypass without a server and asks encrypted DNS for the address of that site: Cloudflare (`1.1.1.1`, `1.0.0.1`), Google (`8.8.8.8`, `8.8.4.4`), Quad9 (`9.9.9.9`, `149.112.112.112`), AdGuard (`94.140.14.140`, `94.140.14.141`) or DNS.SB (`185.222.222.222`, `45.11.45.11`), on IPv6 networks `2606:4700:4700::1111`, `2001:4860:4860::8888`, `2a10:50c0::1:ff` and `2a09::`. It does not wait long for a silent one and asks the next. Only if none of them answers, it asks the DNS of your network. |
| Check of a connection | `www.gstatic.com` and the sites you named under “Which sites must open?”, through the connection. For an AI service, the addresses of its rule in the list of service presets and `www.cloudflare.com`, which names the country of the exit. **Check from here** asks the same directly, so the services see your real address. While you use the connection, the server that would take over gets the question to `www.gstatic.com` once a minute as well. |
| Protection while connected | Every seven minutes from two to four well-known sites, chosen by chance, through the connection: `www.wikipedia.org`, `www.mozilla.org`, `www.microsoft.com`, `www.apple.com`, `github.com`, `www.debian.org`, `www.python.org`, `letsencrypt.org`, `archive.org`, `www.eff.org`, `www.cloudflare.com`, `www.gnu.org`. If you have chosen sites that must open, one of them is asked too; if only listed sites go through the connection, sites from your list are asked instead. They see the server, not you. `1.1.1.1` (or `www.cloudflare.com`) is asked which address it sees, directly and through the server, and once more directly if a server seems to forge sites. It sees your real address. The names of pages that were stopped stay in memory until you disconnect. |
| "Why does this site not open?" and "Open a site without a server" | The site you typed, the one it leads to, and encrypted DNS at the addresses from the row “First connection”, or the DNS of your network if none of them answers. If nothing else answers, and in the check whether only approved sites open, also the sites of the network check in the row “Connect” without a key. They see your real address, so with **Always hide my address** or a stronger protection the app asks you first. |
| Names of strangers’ servers | Some servers in public lists have a name instead of an address. Before one of them is used, the app asks encrypted DNS at the addresses from the row “First connection” where the name leads, or the DNS of your network if none of them answers. A name that leads into a private network, such as yours at home, is not used. |
| Encrypted DNS | The service you choose: `cloudflare-dns.com`, `dns.google`, `dns.quad9.net`, `dns10.quad9.net`, `dns.adguard-dns.com`, `unfiltered.adguard-dns.com`, `dns.nextdns.io`, `doh.dns.sb`, `protective.joindns4.eu`, `unfiltered.joindns4.eu`. It sees the names you look up. A profile for an iPhone also holds addresses of these services: `1.1.1.1`, `1.0.0.1`, `8.8.8.8`, `8.8.4.4`, `9.9.9.9`, `149.112.112.112`, `94.140.14.14`, `94.140.15.15`, `2606:4700:4700::1111`, `2606:4700:4700::1001`, `2001:4860:4860::8888`, `2001:4860:4860::8844`, `2620:fe::fe`, `2620:fe::9`, `2a10:50c0::ad1:ff`, `2a10:50c0::ad2:ff`. |
| Telegram | `web.telegram.org` and its numbered subdomains. If they do not answer, the servers of Telegram in the networks it publishes, such as `149.154.160.0/20` and `91.105.192.0/23`. |
| Tor | After your yes, for the download of 19 to 34 MB: `dist.torproject.org`, `archive.torproject.org`, or the mirrors `tor.eff.org` and `mirrors.mit.edu`. The app gets it in advance, while you are connected or your network is open, and asks for bridges for the country in which Cloudflare sees you. When the turn of Tor comes, the Tor network or the bridges. A bridge has an address of its own or stands behind an ordinary site or a content network such as CDN77. The app first looks which of them answer. Asking for a bridge contacts `bridges.torproject.org`, if needed through `www.cdn77.com` or `cdn.zk.mk`, which pass the request on to `1723079976.rsc.cdn77.org`. The Tor Browser button can open the mirror `tor.eff.org`. |
| Helping Tor users | `snowflake-broker.torproject.net`, `snowflake.torproject.net`, the STUN servers set in the Snowflake program, and the people you help. |
| Psiphon | The servers of the Psiphon network from the configuration file you added. |
| Cloudflare WARP | `api.cloudflareclient.com`, only after you accept Cloudflare’s terms, in the search of the button as well. When WARP works alone, Cloudflare knows your real address. Then the WARP servers: `engage.cloudflareclient.com` and addresses in `162.159.192.0/24` and `162.159.193.0/24`. |
| [“Sealed” protection](vpn/double-protection.md), on the computer and on Android | The lists of public servers, if you agreed to them, or your own server, and Cloudflare WARP, only after you accept Cloudflare’s terms. During a search possible first servers are asked directly. A new registration at `api.cloudflareclient.com` goes only through a server, and so does all your traffic. The first server sees your address and an encrypted stream to Cloudflare, not the sites. Cloudflare sees the sites and the address of the first server, not yours. If you registered WARP on this device without a server before, Cloudflare saw your address then. The app offers to replace that registration through a server. |
| A Hysteria 2 key with a meeting point | The meeting point and the STUN servers named in the key. If it names no STUN server: `stun.nextcloud.com`, `stun.sip.us` and `global.stun.twilio.com`. |
| DNS tunnel | The DNS servers of your system, `1.1.1.1`, `8.8.8.8`, `9.9.9.9`, `77.88.8.8` and `common.dot.dns.yandex.net`. They also see the domain of your tunnel. |
| Public servers | After your consent, during a search, and also when you open the list of countries, at most once in six hours, or in half an hour when most lists did not answer. The hosts of the lists, `raw.githubusercontent.com`, `raw.githack.com`, `gitlab.com`, `codeberg.org` and `cdn.jsdelivr.net`, and when a network closes these, their copies at `cdn.statically.io`, `fastly.jsdelivr.net`, `gcore.jsdelivr.net` and `testingcf.jsdelivr.net`. With the same consent and from the same hosts, at most once in three hours, the app also reads `opens.json` (on mirrors together with `manifest.txt` and `manifest.sig`), keeps it in `unblock/opens.json` and ignores it after 24 hours. With **Always hide my address** or a stronger protection, and without a connection, the page of countries asks you before it reads them. Then strangers’ servers: their owners see which sites you open. |
| [Double protection](vpn/double-protection.md) | The same lists. The first server sees your address and the address of the second one, not the sites. The second server sees the sites and the address of the first one, not yours. During a search servers of the lists are asked directly, usually about 50 and at most 240, for `www.gstatic.com` and `1.1.1.1`, and possible second servers only through them: for the sites you named or the usual ones, and for `1.1.1.1`, which tells the address and the country that sites see. The application keeps the country, not the addresses. So that no server that knows your address becomes the second one later, it also keeps salted hashes of the public servers that were asked from this computer (the last 6,000) and of the signs of those that carried a connection alone (30 days). They stay on this computer in `unblock/met.json`. |
| Free proxies: find, check and connect | The lists that are on under **Sources**, from your real address. Then strangers’ proxies: the app opens the sites you need through them. Their owners see which sites you open and can read and change pages without HTTPS. |
| Your own proxy | The proxy you pasted. Its owner sees the same as the owner of a key. The check opens `www.gstatic.com` and `1.1.1.1` through it. When you switch on the check by the clock or give profiles their own addresses and no proxy answers, the app opens an empty connection to one of these two from your real address, to see whether there is internet at all. The browser windows it opens for profiles keep their accounts on this computer in `unblock/browsers`. |
| “Connect” without a key | First a look at your network from your real address: `example.com`, `github.com`, `www.wikipedia.org`, `1.1.1.1` and `8.8.8.8` (on IPv6 networks `2606:4700:4700::1111` and `2001:4860:4860::8888`), and three sites that networks with a list of approved sites leave open. The time zone of the computer chooses them: `aparat.com`, `bale.ai`, `digikala.com`, or `kbzbank.com`, `ayabank.com`, `www.kbzpay.com`, or everywhere else `ya.ru`, `vk.com`, `max.ru`. If that is unclear, also `www.iana.org`, `www.debian.org`, `www.openstreetmap.org` and `9.9.9.9`, and if nothing opens, the DNS of your network is asked for a random name under `github.io`. After a press in vain the app looks again when you join another network, for half an hour. Where the network wants a sign-in first, it asks `example.com` and the DNS of the network every ten seconds in that time whether that is done. Then the sites you named, or `www.wikipedia.org`, `www.youtube.com`, `telegram.org`, `www.bbc.com` and `www.gstatic.com`. If one of these five refuses everybody, `www.mozilla.org`, `signal.org` or `github.com` takes its place. Wikipedia turns away programs that do not say who they are, so every address of `wikipedia.org` is told the name `ProxyWorkbench` and the address of the project page on GitHub, directly and through a server. The other sites of these checks do not get them. Through servers of strangers also `www.cloudflare.com`, because many sites stand behind that company and it refuses some servers. `1.1.1.1` is also asked which address it sees, directly and through the server, to tell you whether yours is hidden. With **Always hide my address** it is asked through every server that may be used, before that server gets your traffic. Strangers’ servers and proxies are used only if you agreed. |
| “Speed and cleanliness” | After you press it. Through the connection, or without one from your real address: `speed.cloudflare.com` sends and takes up to 25 MB of random data; `1.1.1.1` names the address that sites see; Team Cymru (`origin.asn.cymru.com`, `origin6.asn.cymru.com`, `asn.cymru.com`) says whose network it is; the lists DroneBL (`dnsbl.dronebl.org`), SpamCop (`bl.spamcop.net`), blocklist.de (`bl.blocklist.de`) and the Tor Project (`dnsel.torproject.org`) say whether they hold it. `1.1.1.1` asks the lists and Team Cymru, or `dns.google` when it is silent. `proxycheck.io` gets the address that is checked and says whether it is a home address. `bash.ws` sees which DNS service looks up names of sites. While connected, the app asks `1.1.1.1` once more for your real address to compare; about that address it asks only for the network, without its last part. The browser of the page asks `stun.cloudflare.com` which address it gives away to sites. Your addresses stay in memory until the next check and are not written to the disk. |
| “Share the result” | Nobody. Your computer draws the picture, and it stays in that window until you copy, save or send it yourself. It has measured numbers and, if you do not mind, the country of the server. Your address, provider, city and sites are not on it. Everyone who sees it will know that you use a VPN or proxies. |
| Checking found proxies | After you press it, or after a search with “Only fast” or “Only clean”. The app connects to each proxy directly, so the proxy sees your address, as in an ordinary check. Through it: up to 1 MB from `speed.cloudflare.com`, and the question to `1.1.1.1`, or to `speed.cloudflare.com` if the proxy refuses it, which address sites see. That address is then looked up in the lists of DroneBL, SpamCop, blocklist.de and the Tor Project. Speed and sign are kept for a day in `unblock/checked.json` in your data folder. |
| Every connection through a server | `1.1.1.1` is asked which address it sees, once directly from your real address for each network and once through each new server. Without this the page would not say that your address is hidden. `stun.cloudflare.com`, `stun.l.google.com` and `stun.nextcloud.com` get a small question through the server, to find out whether games and calls get through. They see the address of the server. |
| [“What for”, the trial call and a slow download](vpn/test-call.md) | Only through your servers and never past them, so the address of the server is seen. “Video”: up to 1 MB through each of five servers from `speed.cloudflare.com`, or from `cachefly.cachefly.net` when that is closed. “Calls” and “Games”: short questions to `stun.cloudflare.com` and `stun.l.google.com`. “AI”: the pages of the services themselves. The trial call, after you press it: one or two questions to the same STUN servers for each channel, and the stream itself goes between two channels of the app through your servers. When a download stays slow for 20 seconds: up to 0.5 MB through your server and through each of three spare ones from `speed.cloudflare.com` or `cachefly.cachefly.net`. |
| When no server answers | `www.wikipedia.org`, `www.gstatic.com` and `1.1.1.1`, from your real address: what time it is, because a wrong clock looks like a broken connection. |
| [The VPN in unfamiliar networks](vpn/internet-connection.md#turn-the-vpn-on-in-unfamiliar-networks) | Only after you turn it on. In a network that you have not marked, `example.com` from your real address and without encryption: whether the network wants a sign-in first. Then the same as “Connect”. |
| Reserve for restricted networks | After the same agreement, the servers of strangers that came with the app, if no list can be downloaded, and once a day while the app runs: the hosts of the public lists, and then every server in the lists for such networks, to see which are alive. Turn off servers of other people to stop it. |
| The Android app | After you press the button, the same looks at the network, `www.gstatic.com` through the server, and the question to `1.1.1.1` which address it sees, directly and through the server. When `1.1.1.1` is silent for two seconds, `www.iana.org` and, without two servers in a row, `stun.cloudflare.com` and `stun.l.google.com` (UDP) are asked directly for the address of the phone. Your own address stays in the part of the app that asks. When only `github.com`, `8.8.8.8` or none of these answers, it looks further, to learn whether the network opens only approved sites: `www.iana.org`, `www.debian.org`, `www.openstreetmap.org`, `9.9.9.9`, `www.google.com`, `www.microsoft.com`, `www.apple.com`, and in two countries three everyday sites of that country (`aparat.com`, `bale.ai` and `digikala.com`, or `kbzbank.com`, `ayabank.com` and `www.kbzpay.com`). It asks for names at `1.1.1.1`, `8.8.8.8` and `9.9.9.9`, and when these are silent at `1.0.0.1`, `8.8.4.4` and `149.112.112.112` of the same companies and at `94.140.14.140` and `94.140.14.141` of AdGuard. After your consent to servers of other people: the servers that came with the app, the hosts of the public lists and also their copies at `fastly.jsdelivr.net`, `gcore.jsdelivr.net`, `testingcf.jsdelivr.net` and `cdn.statically.io` when it connects or when you open the list of countries, then a few servers of every country to measure them, only on a network without a data limit. Where lists for networks with approved sites exist, it also tests their servers, up to 60 of them every third day when the phone has only mobile data. While all sites go through a server, `stun.cloudflare.com` and `stun.l.google.com` get a few small questions through that server, never past it, to learn whether calls get through. While a stranger's server carries your traffic, a new list comes through that server, about once a day, and every third day with mobile data. For a search and for the reserve the app asks the hosts of the lists directly. While you are connected, the list of countries and a search for one country go through the server in use first. The phone remembers the country of a server that you have used, and no address. After a crash the Android app keeps a text about it on the phone for 14 days: the versions of the app and of Android, the model, and where in the program it happened. It leaves out sites, servers and addresses, and nothing sends it. When you check AI services: `api.openai.com`, `chatgpt.com`, `claude.ai`, `api.anthropic.com`, `gemini.google.com`, `copilot.microsoft.com`, `grok.com`, `www.perplexity.ai`, `chat.deepseek.com`, `www.midjourney.com`, `api.mistral.ai`, `chat.mistral.ai` and `www.cloudflare.com`, which names the country, all without an account or a key. Through a server they see its address, without one yours. When you look for a server with which the ones you chose work, those are asked through every server that answers, and so are the main pages of the sites that you have named as ones that must open. Through every free server that answers the app opens `www.wikipedia.org`, `www.youtube.com`, `telegram.org` and `www.bbc.com`, to see whether blocked sites open; they see the address of that server. When a network wants a sign-in on its own page and you tap **Sign in**, the app opens `connectivitycheck.gstatic.com` and that page from your real address, past the VPN. |
| Server lists in advance, on Android | Only after your consent to servers of other people and while the screen is on: the hosts of the public lists, when yours are older than a day, or than three days with mobile data. With mobile data it is one short list. On Wi-Fi without a data limit the app then asks a few servers of every country how fast they answer. While you are connected, the lists come through the server in use, and directly only if that fails. With **Always hide my address** or a stronger protection they come only through the connection, and no servers are tested. |
| “What opens” in the Android app | Only after you press **Check what opens**: the main pages of `youtube.com`, `instagram.com`, `tiktok.com`, `facebook.com`, `x.com`, `web.telegram.org`, `web.whatsapp.com` and `discord.com`, the AI services from the row “The Android app” and the sites that you have named as ones that must open. Nobody signs in. Through a server they see its address, without one yours. With **Always hide my address** or a stronger protection the app asks you first. |
| “What for” and “Games and calls” in the Android app | Only through the servers that are compared, never past them. For video: up to 1 MB through each of at most five servers at a time from `speed.cloudflare.com`, or from `cachefly.cachefly.net` when that is closed. For calls and games: small questions to `stun.cloudflare.com` and `stun.l.google.com`. They see the address of the server. |
| “Share the VPN” in the Android app | The server in use. Its owner sees which sites the other devices open, as he does with yours. Only devices that you have allowed get through, and what comes to the phone goes only through the server. A program that ignores the proxy goes past the phone, as before. The page with the steps comes from your phone over the Wi-Fi or the hotspot. |
| What goes past the VPN in the Android app | Android Auto, the messages and calls of the phone itself, and with a stranger’s server the sites of banks, payments and seller accounts. They see your usual address, and your provider sees them. By itself only with **Only blocked ones**, otherwise after your yes. [When exactly](phone/phone-extras.md#android-auto-messages-and-wi-fi-calls). The app reads the names of the installed apps for its list. They stay on the phone. |
| “Move to another phone” in the Android app | Nobody. Your servers and settings go from phone to phone as codes on the screen, as a file that you hand over yourself, or over the Wi-Fi. The file is locked with the one-time phrase. |
| “Is everything all right” in the Android app | After you press **Check**: the look at the network from the row “The Android app”, from your real address. With **Always hide my address** or a stronger protection it is left out. The report stays on the phone until you copy it yourself. |
| “Speed and address” in the Android app | Only after you press **Check**, and through your connection. Speed: `speed.cloudflare.com`, or `cachefly.cachefly.net` when that is closed, up to 25 MB of test data. Clean address: `1.1.1.1`, `check.torproject.org`, `proxycheck.io` and `api.ipquery.io` learn the address of the server, and the black lists `dnsbl.dronebl.org`, `bl.spamcop.net` and `psbl.surriel.com` are asked about it through `1.1.1.1`, `8.8.8.8` or `9.9.9.9`. Leaks: `1.1.1.1` and `2606:4700:4700::1111` are asked with and without the server which address they see, and so are the test names `o-o.myaddr.l.google.com` and `whoami.ds.akahelp.net`, without the server at the DNS of your network. Without a server your own address goes to none of the services that judge addresses. The phone keeps the last result, its time and the country, no address. Nothing is sent to the project. |
| Free proxies in the Android app | Only after you press **Find proxies** or **Check again**, and only while that page is open. The lists come from `raw.githubusercontent.com`, `cdn.jsdelivr.net`, `fastly.jsdelivr.net`, `gcore.jsdelivr.net`, `myproxychecker.com`, `justfreeproxies.com`, `marcosbl.com`. Then the app connects to addresses from these lists and opens `www.gstatic.com`, `www.cloudflare.com` and, when that is silent, `1.1.1.1` through them. Through those that answer it also compares the certificates of `www.wikipedia.org`, `www.mozilla.org`, `github.com` and `store.steampowered.com`, without opening their pages: a proxy that forges these sites is left out. While you are connected through a server, everything goes through it. Otherwise the lists and the proxies see your real address, and the app says so before the first search. With **Always hide my address** nothing is asked without a server. What was found stays in memory until the app ends. |
| WARP on Android | Only after you have accepted the terms of Cloudflare on the page **WARP**. `api.cloudflareclient.com` gets a new public key of this phone, the time when you accepted, and fixed words instead of a model and a serial number: no name, no e-mail address. Then the phone sends greetings to several addresses in `162.159.192.0/24` and `162.159.193.0/24`, on several ports. While WARP works alone, Cloudflare sees your address and which sites you open, and may tell the address to the sites that it serves. The registration stays sealed on the phone. **Stop using WARP** deletes it there and here. Do that before **Delete all servers**, which removes it only here. |
| Tor on Android | Only after you have said yes to it. The app asks the Tor Project (`bridges.torproject.org`) which bridges pass in the country of your mobile network, at most once a day, and the network sees only `www.cdn77.com` or `cdn.zk.mk` at the delivery network CDN77. It tries your own bridges, those from this answer and the public ones of Tor Browser. To find a volunteer for a video call it asks a meeting point through CDN77 (`app.datapacket.com`, `cdn.kde.org`, `www.phpmyadmin.net`, `www.datapacket.com`) or through the page cache of Google (`www.google.com`), and public STUN servers such as `stun.epygi.com` tell which address the call would come from. A bridge or the volunteer sees your address and that you use Tor, but not which sites you open. The last station sees the sites and not your address. The program keeps its directory and your bridges in the private folder of the app; bridges of your own are sealed. **Delete all servers** removes all of it. |
| What passed in a network, on Android | Nothing is sent. The phone remembers the way, the kind of server and the time under a number made from the operator or the router and a secret of this phone, for at most 24 networks and a month. Nobody can read from it where the phone was. |
| “What happened” and “Traffic” in the Android app | Nothing is sent. “What happened” holds the time, what the VPN did, the reason and a country, and no site, address or name of a server or network. It lives until the app closes. Only with **Keep for 7 days** is it written on the phone, and while the app has a neutral sign and name it is not kept at all. “Traffic” holds sums for each of the last 62 days, mobile data apart from Wi-Fi. |
| Countries that are left out, in the Android app | Only if you have left some out: during a search `1.1.1.1` is asked through every server that answers, your own ones too, which country it sees there. It sees the address of that server and not yours. |
| A site that you share with the Android app | Nobody before you choose what to do. Only the name of the site goes on: to the check of one site, or through the servers that are compared, which have to open its main page. The whole address is used only after **This is a list of servers**. |
| “Share the result” in the Android app | Nobody. The phone draws the picture, and it goes only to the app that you choose, to your gallery or to the clipboard. It has measured numbers and, if you do not mind, the country of the server, and no address, provider, city or site. Everyone who sees it will know that you use a VPN or proxies. |
| Updates of the Android app | `github.com` and its file host `release-assets.githubusercontent.com`, once a day and when you open the app, at most once an hour: which version is the newest, then the file and its list of checksums. Through your server while you are connected, otherwise from your real address. Nothing about you or the phone is sent. With **Always hide my address** it asks by itself only through a working server, and on the **Update** page it asks you first when there is no connection. Turn it off with **More → Update → Update automatically**. If you have entered another download address, that host is asked too. |
| The project page of the Android app | Nothing by itself. A row that you tap opens `github.com` in your browser, or in the app that you choose. The address of the form for a report or an error holds the text that you have just read, and that of **Report a problem** only the word Android and the version of the app. GitHub receives it as soon as the page opens. To ask for a star once, the app keeps on the phone how many connections have helped, up to three. When you have answered or seen the request, the number is deleted, and only a note stays that you have been asked. The time zone of the phone decides whether it asks at all, and nobody learns it. |
| Double protection in the Android app | With **Double** protection it asks `1.1.1.1` which address and country it sees through every first server and every pair that answers, and directly if the search includes your own server or the active pair ends at your own server. In that case Cloudflare can link your address to the addresses seen through the servers. For the names of first servers it asks `9.9.9.9` and `149.112.112.112`, and the resolver of your network when these are silent. The address of the second server and the names of sites come from `1.1.1.1` and `8.8.8.8` through the servers. During a pair search it contacts second servers through the first ones. It may have tested the same server directly before. The phone keeps short identifiers for up to 4,000 recently tested servers and 1,000 servers used for traffic. Clearing all servers clears these records. A direct site check in **Double** or **Always hide my address** mode requires your permission each time. |
| Protection from bad servers in the Android app | Only through a free server of strangers, so all of them see its address. Once after the connection: `www.youtube.com`, `discord.com` and `www.instagram.com`. While you use it, every 5 to 10 minutes: `www.wikipedia.org`, `www.apple.com`, `github.com`, `www.mozilla.org`, `www.microsoft.com` and `www.cloudflare.com` for their certificates, without opening a page. While none of them answers, up to three times, half a minute apart. When a certificate looks false, another server of the list may be asked for the same site. When a page without encryption is stopped, the app asks the same site whether it has an encrypted one. The phone keeps parts of hashes of the addresses of servers that showed false certificates, and on which day it recognised which of these six sites. |
| Finding a working CDN address | `www.cloudflare.com`, `api.fastly.com` or `api.gcore.com` for the published ranges, then addresses of that network. |
| Your own server | The server, over SSH, and the site you name as its cover. If you name none, the app opens six large sites from your network and takes one that suits: `ubuntu.com`, `www.bing.com`, `www.lg.com`, `www.samsung.com`, `www.sony.com`, `www.yahoo.com`. The server downloads the component from `github.com`. |
| Step-by-step helper for networks where only approved sites open | From this computer: the addresses of the network check in the row “Connect” without a key, your server, and up to 24 approved sites, one of which becomes its cover. From a device that answers a task: the server in the task, `ya.ru`, `vk.com`, `max.ru`, `ozon.ru`, `github.com`, `www.wikipedia.org`, `1.1.1.1`, `8.8.8.8` and `9.9.9.9`. |
| A new address for your cloud server | Your provider: `api.hetzner.cloud`, `api.digitalocean.com`, `api.vultr.com`, `api.scaleway.com` or `lightsail.<region>.amazonaws.com`. |
| A new address of a mobile proxy or modem | The link you saved, or the modem itself, and `api64.ipify.org`, which names the address that sites see. |
| Sharing your internet, [exit through your home](start/home-exit.md) and [home computer by invitation](start/home-pc-remote.md) | Your router, which opens a port. Then `stun.cloudflare.com`, to learn the address of your home. The cover site `www.samsung.com`, which answers strangers in place of the app. Your guests see your address too. Only if you choose the way through a [meeting point](start/home-exit.md): `realm.hy2.io` or the one you enter, `stun.cloudflare.com` and `stun.nextcloud.com` instead of the router and the cover site. They learn your address and the addresses of your guests, and the meeting point also when each of them connects. None of them carries the traffic. |
| A phone, a console or a TV through this computer | The same as this computer. The phone asks only `captive.apple.com` directly, whether the Wi-Fi has internet. If the computer does not answer, the phone opens sites directly. Until you turn this off, the computer keeps the home network addresses of the devices you allowed. |
| [Any TV or console through this computer](start/tv-through-computer.md) | After **Find devices at home** the app asks the devices in your home network; this question does not leave it. From then on everything that the device opens goes through the same VPN as that of the computer. The app sees when the device has last received an answer and does not write down what it opened. The home network addresses of the chosen devices are kept on the computer. |
| Apps for a phone | `itunes.apple.com` checks whether an app is available in your country. Buttons open `apps.apple.com` or `play.google.com`. |
| Backup download places | Off at first. When GitHub does not respond or does not give the file, `raw.githubusercontent.com`, `cdn.jsdelivr.net`, `proxyworkbench.com` and the address that you entered are asked about an update. On Android the address that you entered is asked at every check for an update. With this setting, server lists are also looked for on `proxyworkbench.com` and at your address. |
| [Travel kit](start/before-a-trip.md) | After **Show size and contents** and **Build travel kit**: the sites with lists from the row “Public servers”, and `github.com` with its file host if you add installers. |
| App and keys without internet | People on the same Wi-Fi who have the code. If you add the app for another computer: `github.com` or a mirror you choose, such as `archive.org`. |
| What works with other operators | `raw.githubusercontent.com` or `proxyworkbench.com`, to read the summary. |
| The [browser extension](start/extension.md) | With free proxies it reads the checked list from `raw.githubusercontent.com`, or from `raw.githack.com` and `cdn.jsdelivr.net` when GitHub does not answer: after you press **Connect** or **Refresh list**, and again when the proxy in use falls silent and the list is older than half an hour. It opens `www.gstatic.com` through up to 12 proxies of strangers, and once a minute through the one in use. Their owners see your address and which sites you open. With your own proxy or the gateway of this computer it reads no list and opens only `www.gstatic.com` through it in the same way. Pressing the optional IP check under **What sites can see** requests `api64.ipify.org` (which may go directly when only one site or tab is routed) and inspects local WebRTC addresses only, without external STUN/TURN servers. Settings, the login of your proxy and the list stay in the browser. |
| The website of the project | GitHub hosts it at `proxyworkbench.com` and sees your address. The old address `davidvoitenko.github.io` leads there. The pages have no counters. The page with the live servers also reads `raw.githubusercontent.com`, or `cdn.jsdelivr.net` and `raw.githack.com` when that does not answer. The **Is VPN on?** page sends nothing on open and only after pressing **Check** asks `www.cloudflare.com` (`/cdn-cgi/trace`) and `stun.cloudflare.com` directly from your browser; the project stores and receives nothing. |

**The operator report is never sent automatically.** It has no addresses, keys, names or exact time. You see the whole text first. The GitHub form is public and shows your account. A file or QR code does not.

**What happens to a report on GitHub.** The report of the app and the short form **Works or not in my network** become a public page with your GitHub name. Every Monday the project counts these pages for the table [Where it works](../README.md). The table holds a country, mobile or home internet, two numbers and what helped, and only when at least five people stand behind a number. No name and no link gets into it. If you delete the text of your page, the next count leaves it out, but GitHub shows the old text under **edited** until you delete that version there as well. The title stays, and the title of a report of the app names your operator. Only the owner of the project can remove the whole page: [ask for it privately](../SECURITY.md). Copies that others have made remain, and so do the e-mails that GitHub sends to people who follow the project.

**Where the numbers on the live page come from.** The charts and counts on the [live servers page](pages/servers.html) and in the `servers` branch come from our own checks on GitHub every three hours (`history.json`: up to 90 days, under 200 KB, including a recheck of up to 300 random servers from the previous list) and from the voluntary public GitHub reports above once at least five people stand behind a number. The app itself sends nothing about its users and counts nobody.

**Sharing your internet:** what your guests do looks like your own activity to sites and to your provider. **A server rented inside a country** can usually be traced to the person who pays for it.

**What worked in your network** is remembered in the app’s data folder: the kinds of servers and their ports that answered, the way of sending, the kind of bridge, an address of WARP. The network has no name there, only a code that cannot be turned back. None of it is sent.

**Servers for the sites you need** are remembered there too: for each site in “Which sites must open?” up to 12 servers that have opened it in the last 14 days. A site that leaves your list is forgotten at once. **Networks that you have marked as yours** are kept as a salted print of the router, with a number and the day. The app does not read the name of the Wi-Fi and stores no address of the router. None of it is sent, and **Remove everything from this computer** deletes it.

Keys and subscriptions are stored in the app’s data folder, readable only by your account on this computer. They are not encrypted there.

### Other apps on the phone do not get into our VPN

Some VPN apps keep a proxy without a password on the phone, and every other app there can use it. Workbench VPN has no such door: sites go only through the tunnel of Android. **Share the VPN** listens on the address of the phone in the Wi-Fi, refuses the phone itself and lets in only the devices you have allowed. A [test](https://github.com/DavidVoitenko/proxy-workbench/blob/main/tests/android/test_android_doors.py) checks every new version: a new door without a guard does not pass. That a VPN is on cannot be hidden, Android tells it to apps.

### Other new connections

`tools check-proxy` sends one credential-free request to the `http://HOST:PORT` proxy you pass to detect HTTP 407 NTLM or Negotiate without asking for or storing Windows passwords. `tools run --watch` starts a local `127.0.0.1` proxy that records host names, byte counts and timestamps in memory only without decrypting TLS. The standalone [proxy checker](proxies/proxy-checker.md) connects to supplied proxies against your chosen URL (default `https://example.com/`), plus certificate checks when enabled. [Source discovery](proxies/source-discovery.md) and [polite collection](proxies/polite-collection.md) fetch only selected feed URLs and same-host `robots.txt`. The local [Home Assistant app](start/home-assistant-vpn.md) downloads the VPN component from `github.com` when started and forwards only requests sent to its local port through your VLESS server.

Export to antidetect browsers can talk to the program on this computer or to its service: `dolphin-anty-api.com`, `app.octobrowser.net` and its mirrors `app.octobrowser-mirror1.com`, `app.octobrowser-mirror1.net`, `app.octobrowser-mirror1.org`. It sends the proxies you selected, with passwords if you allowed that. ProxyBroker commands can ask `httpbin.org` or `proxyjudge.us` which headers a proxy adds.

On-demand voice-call checks (`calls`) probe signaling endpoints `g.whatsapp.net`, `zoom.us`, `us02web.zoom.us` (alongside existing Telegram, Discord and WhatsApp hosts) through the active VPN server only, without accounts. On-demand CapCut and video service checks (`media` and `must_open`) visit `capcut.com`, `www.capcut.com`, `m.youtube.com`, `netflix.com`, `www.netflix.com`, `disneyplus.com`, `www.disneyplus.com`, `primevideo.com`, `www.primevideo.com`, `twitch.tv`, `www.twitch.tv`, `vimeo.com`, `www.vimeo.com` through the connected server when requested. The `places` command queries `overpass-api.de` on demand for OpenStreetMap places.

### Names in the code that are not contacted

References to documentation: `habr.com`, `docs.dolphin-anty.com`, `git.zx2c4.com`, `openwrt.org`, `docs.dolphin-anty-cdn.com`, `docs.incogniton.com`, `docs.octobrowser.net`, `docs.undetectable.io`, `gologin.com`, `help.adspower.com`, `localapi-doc-en.adspower.com`, `help.kameleo.io`, `multilogin.com`, `support.morelogin.com`, `guide.morelogin.com`, `adguard-dns.io`, `developers.cloudflare.com`, `developer.android.com`, `developers.google.com`, `dns.sb`, `quad9.net`, `www.joindns4.eu`, `ooni.org`, `iptoasn.com`, `www.bamsoftware.com`, `www.happ.su`, `docs.v2raytun.com`. `schemas.xmlsoap.org` is an identifier in messages to your router. `opendatacommons.org` is the ODbL-1.0 licence link, and `api.w.org` is a WordPress REST relation identifier.

To recognise a provider’s "access denied" page, the app compares its text with these names: `10.10`, `blackhole.beeline.ru`, `block.ip.center.rt.ru`, `block.mgts.ru`, `block.rt.ru`, `blocked.akado.ru`, `blocked.mgts.ru`, `blocked.mts.ru`, `blocked.netbynet.ru`, `blocked.tinkoff.ru`, `blockpage.xl.co.id`, `erblock.crimea.com`, `forbidden.yota.ru`, `fz139.ttk.ru`, `internet-positif.org`, `internetpositif.uzone.id`, `lamanlabuh.aduankonten.id`, `lawfilter.ertelecom.ru`, `lighthouse.du.ae`, `m.megafonpro.ru`, `mercusuar.uzone.id`, `reestr.mitc.uz`, `site-blocked.ru`, `t2blocked.com`, `unblock.mts.ru`, `warning.rt.ru`, `eais.rkn.gov.ru`, `internet.ir`, `internet.mts.by`, `internetbaik.telkomsel.com`, `peyvandha.ir`, `proxy.etisalat.ae`, `subblock.mts.ru`, `trustpositif.kominfo.go.id`, `www.a1.by`, `www.ufanet.ru`. Answers of DNS are compared with `10.10.34.34`, `10.10.34.35`, `10.10.34.36` and `d0::11`.

Windows itself asks `dns.msftncsi.com`, `www.msftncsi.com` and `www.msftconnecttest.com` whether there is a network. `yandex.ru`, `gosuslugi.ru`, `rutube.ru`, `185.15.59.224` and `140.82.121.4` belong to a scan that the app does not start. `www.lg.com`, `www.sony.com` and `www.debian.org` are possible cover sites that it does not use. `checkip.amazonaws.com`, `ifconfig.me` and `ipify.org` are left out of the lists of approved sites. The names in `proxy_workbench/unblock/diagnosis/blocked_sites.py` decide which of the sites you open take the way without a server.
