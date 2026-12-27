# Device subscriptions

<a id="subscription-device"></a>
## A random ID for one incoming subscription

For a list you receive, use `proxy-workbench unblock list` to find its ID. Connect through a server in all-sites mode. Replace `ID` below with the subscription ID. Run only the action you need.

- `python -m proxy_workbench.unblock.nodes.subscription_device refresh ID` updates that list. If the provider asks for a device ID, check the host before agreeing. By default no number is sent. Declining may leave the list out of date.
- `python -m proxy_workbench.unblock.nodes.subscription_device rotate ID` changes the random number. Refresh again to use it.
- `python -m proxy_workbench.unblock.nodes.subscription_device forget ID` removes the local number and permission. The provider may still have the previous value.

Для входящей подписки найдите её номер в `proxy-workbench unblock list`. Подключитесь через сервер для всех сайтов. В командах выше замените `ID` номером подписки. Команда `refresh` обновит список. Если служба запросит номер устройства, проверьте адрес. Без вашего согласия номер не уйдёт, и список может не обновиться. Команда `rotate` заменит случайный номер только для этой подписки. После неё повторите `refresh`. Команда `forget` удалит номер и согласие на компьютере. Копия старого номера может остаться у службы.

## Profiles you share

The default endpoint is local. For a separate, explicitly enabled HTTPS
listener and one-time QR invitation see [Private network sharing](vpn-share-tls.md).
It does not expose the desktop or control API.

`proxy_workbench.vpn.sharing.server.Subscriptions` delivers one owner-approved
profile per device URL. It combines
[device grants](vpn-grants.md), the [personal pool](vpn-personal.md) and the
[device exports](vpn-devices.md). Ordinary issues use `127.0.0.1`.
Invitations use only the separately configured HTTPS listener. The
subscription server does not resolve names or change routes.

To compare each original exit’s check deadline with the next approved
personal timer, open [Track check deadlines](vpn-personal.md#track-check-deadlines)
on the device card. This view also leads to the matching schedule, including
an inactive file plan after you issue a new link. A timer cannot renew a
device grant.

To compare releases on several devices before a change, use the
[offline subscription check](#compare-core-versions-for-all-active-subscriptions-offline).

## Deliver a measured regional DNS revision to local Mihomo

For several existing links, see [one review for multiple subscriptions](#approve-one-dns-revision-for-several-local-subscriptions).
For sing-box, see [the separate consent for the client and CA](#deliver-a-measured-regional-dns-revision-to-local-sing-box).

Use one **local Clash subscription** on the same computer as Desktop and
your loopback DoT or DoH server. Enable VPN preview in Desktop. The
binding step uses the authenticated owner API. HTTPS invitations, country
routes, multiple exits and other formats are excluded.

1. [Apply the signed revision in Desktop](dns-lab.md#apply-a-signed-revision-in-desktop).
   Use a credential-free Clash export of exactly one checked file-vault
   account with the same site rules as the subscription. Confirm that
   Mihomo already trusts the approved CA. Check the signed warning, key
   fingerprint, loopback address, transport, CA and Desktop binding. Choose
   **Measure and apply DNS**. Continue only after a successful measurement
   and publication. Keep the approved inputs and all four output files intact.
2. Use an existing local link for this account or issue one in VPN setup.
   Keep the URL private. Before the first binding this is an ordinary link
   without regional DNS. Wait to import it until step 3 succeeds.
3. In the same unlocked session, POST JSON to `/api/personal/vpn-preview`
   with the Desktop session's `X-Workbench-Token`. Send `{"action":"status"}`
   first. Use the full `devices.served[].grant.id` and current
   `delivery.revision` (use JSON `null` if returned). Confirm this specific
   grant and substitute the five values from the reviewed `region` result
   of `region-apply`. Use the **Desktop** binding, which may differ from
   the source selection binding.

```json
{
  "action": "subscription-dns",
  "id": "<full grant ID>",
  "delivery_revision": null,
  "confirm": true,
  "approval": {
    "country": "DE",
    "revision": 7,
    "publisher_sha256": "<publisher fingerprint>",
    "release_sha256": "<signed file digest>",
    "binding_sha256": "<Desktop binding>"
  }
}
```

Check the returned `id`, `dns_revision` and `transport`. Refresh the same
URL in Mihomo. The profile keeps the grant's existing credential decision
and site rules. The DNS block uses only the measured local resolver.
Workbench never starts Mihomo, changes system DNS or installs trust.
Mihomo uses its own trust store. The CA digest protects the Workbench
inputs and does not pin the live TLS peer inside Mihomo.

By default, for a newer signed revision from the same publisher and country, repeat
the Desktop refresh and step 3 for each bound link, or use the batch request below. A catalog update alone
grants no consent. You can also [follow measured updates](#follow-signed-regional-updates).
Every GET, including a conditional GET, rechecks the
current signed file and saved pair. During an update, on expiry or after a
file change the server returns an empty `503` instead of sending a stale
or DNS-free profile. Cached files already on the client remain there.
Check the files and complete the new review before retrying. An interrupted
link cannot be restored from the ordinary subscription journal. After
locking the vault or restarting, measure a fresh revision and issue a new
link. Revoke a bound link to end delivery.

## Deliver a measured regional DNS revision to local sing-box

Use a **local sing-box subscription** on the Desktop computer that runs
your trusted loopback DoT or DoH service. A phone would resolve loopback
to itself. This workflow excludes HTTPS invitations, country routes and
multiple exits.

1. Complete [the same Desktop measurement](#deliver-a-measured-regional-dns-revision-to-local-mihomo)
   with the credential-free Clash input for your one checked account. Desktop
   publishes the same four files for both clients. Keep the files intact.
2. In **VPN setup**, choose the matching local **sing-box** grant or issue
   one with the same account and site rules. Keep the URL private. Before
   binding, the URL serves the ordinary profile without regional DNS.
3. Use the authenticated `subscription-dns` request above with the sing-box
   grant ID and current delivery revision. Replace its `approval` object with
   the following fields. Copy the six regional values from `region-apply`
   after checking them. Set `client_version` to your installed core's exact
   release, from 1.12.0 through 1.15.0. This declaration lets Workbench
   check the profile format. Workbench does not run or inspect your client.

```json
{
  "country": "DE",
  "revision": 7,
  "publisher_sha256": "<publisher fingerprint>",
  "release_sha256": "<signed file digest>",
  "binding_sha256": "<Desktop binding>",
  "ca_sha256": "<reviewed CA file digest>",
  "client_version": "1.14.9"
}
```

By confirming, you authorize embedding the public CA certificates in
this profile for the DNS server's TLS connection. No system trust or
DNS settings change. The profile uses only that resolver for internal
DNS and outbound hostnames. The selector, credentials decision, UDP
rejection and site rules stay unchanged.

Check `dns_revision` and `dns_client_version` on the grant in the owner
status response. Refresh the same URL in your client. For a newer signed
revision, repeat the measurement. Repeat the grant approval with the new
digests unless you have opted in to [follow measured updates](#follow-signed-regional-updates).
During the change even a conditional GET returns an empty `503` until
approval succeeds. A stale approval cannot resume delivery. Revoke the
grant to stop future downloads. Remove any saved client copies separately.
After a vault lock or restart, measure again and issue a new link.

## Approve one DNS revision for several local subscriptions

Use this when two or more local clients share one measured DNS service,
checked account and set of site rules. Keep a separate URL for each
client. All clients must run on the Desktop computer because the measured
server listens on loopback. HTTPS invitations and country routes are
excluded. For one link, keep using `subscription-dns` above.

### Use the Desktop panel

1. [Measure and apply the signed revision](dns-lab.md#apply-a-signed-revision-in-desktop).
   Keep the vault unlocked. Open **Sources → VPN setup → Device access**.
   With at least two active local Clash or sing-box links for a single
   exit each, choose **Review regional DNS for local subscriptions**.
2. Match the country, revision, DoT or DoH transport and four SHA-256
   fingerprints with your approved publication. Check the nickname, last
   eight characters of the grant ID, format and credential decision for
   each intended link. Choose 2–32 subscriptions with the same site rules
   as the measured profile. A link already using this revision needs no
   further approval and drops out of the list.
3. For each sing-box subscription enter the exact installed core version
   within the displayed range. Check its box to approve embedding the
   public CA. Editing the version clears that approval. For each Clash
   link confirm that Mihomo already trusts the CA. Choose **Apply DNS to
   selected subscriptions** and confirm the list. Workbench checks every
   profile and the signed revision before changing the group together.
4. Refresh the original links in the local clients.
   Choose **Check DNS profile delivery**. Repeat the check after any
   missing updates. Only full responses since assignment count. A 304
   alone leaves the file unsent. Verify import in each client separately.

### Reopen a DNS delivery receipt

After closing the panel or reloading the page, open **Sources → VPN setup
→ Device access → View DNS delivery receipts**. Use the same button to
pick up assignments made in another tab. Find the country, revision,
transport and device suffixes, then choose **Check DNS profile delivery**.
The check includes files sent while the panel was closed. Reopening and
checking never reapply DNS or ask a device to refresh. For a newer
publication check its own receipt. Each check reads current results.

For partial delivery choose **Review unfinished rows** on the receipt.
This also works immediately after approval. It shows only current links
that still need a full file. For each listed client, match the suffix and
format before refreshing the original subscription in the app. Let an
in-progress request finish first. Review a refusal before retrying.
Choose **Review unfinished rows** again to see who still needs an update.
If the list is empty, compare the sent count with the group size.
An expired or revoked link or a superseded revision can leave a shortfall.
Use **Check DNS profile delivery** to identify those links.

**Forget this receipt** asks for confirmation. It ends this check in all
tabs, including outstanding waits. The DNS settings and links remain
active. Keep the original URLs private.

The listener keeps up to 32 recent group receipts in memory, newest
first. A receipt also disappears when an ended device's report is
evicted. Closing the listener, locking the vault, restarting Desktop
or a delivery interruption that replaces the listener clears the list.
After a vault lock or restart, measure again and issue fresh links.
Bound links are excluded from automatic restoration.

### Use the authenticated owner API

1. Complete [Desktop measurement](#deliver-a-measured-regional-dns-revision-to-local-mihomo)
   once. Check the warning, signature fingerprint, resolver, TLS trust and
   Desktop binding for the new revision. Copy the five common approval
   values from the successful `region-apply` result.
2. Request `{"action":"status"}` from the authenticated owner endpoint
   `/api/personal/vpn-preview`. Review each intended entry in
   `devices.served`. Copy its full `grant.id`, `kind` as `format`, and
   `credentials`. That flag must match the existing decision and cannot
   change it. Include 2–32 distinct, active links. For each sing-box link,
   check the installed version and authorize embedding the exact public CA
   as [described above](#deliver-a-measured-regional-dns-revision-to-local-sing-box).
   Mihomo must already trust the CA.
   To recover the measured values, send `subscription-dns-review` with
   just `action` and the current `delivery_revision` to this endpoint.
   It returns `approval`, `transport`, `ca_sha256`, candidate grant `ids`
   and `sing_box` version limits. This read makes no DNS requests, opens
   no proxy credentials and grants no consent. Site rules and complete
   profile compatibility are checked when you submit the selection.
3. POST the following JSON to the same endpoint with `X-Workbench-Token`.
   Use the current `delivery.revision`, including `null` if returned.
   Confirm each selected link and the whole list.

```json
{
  "action": "subscription-dns-batch",
  "observe": true,
  "delivery_revision": null,
  "confirm": true,
  "approval": {
    "country": "DE",
    "revision": 8,
    "publisher_sha256": "<publisher fingerprint>",
    "release_sha256": "<signed file digest>",
    "binding_sha256": "<Desktop binding>"
  },
  "devices": [
    {"id": "<Mihomo grant ID>", "format": "clash", "credentials": false, "confirm": true},
    {"id": "<sing-box grant ID>", "format": "sing-box", "credentials": false, "confirm": true,
     "client_version": "1.14.9", "ca_sha256": "<reviewed CA file digest>"}
  ]
}
```

Check `ids` in request order, `dns_revision` and `transport`. A stale
consent, duplicate, revoked grant or incompatible profile prevents the
whole batch from changing. Review status again and submit only the links
that still need the revision. Unselected links keep their own approvals.

Clients pick up the change independently on their next GET to the original
URL. The approval sends no telemetry and makes no DNS queries. It cannot
confirm that a client imported the profile. A newer release needs fresh
measurement and approval. Previously bound links awaiting review return
an empty `503` even with a matching ETag. Revoking one link returns an
empty `404` on its next GET and leaves the other approvals intact.

### Check delivery of the approved DNS revision

With `"observe": true`, use the **`wait` object** in the approval response.
Omitting the flag keeps the original response. The server takes the
starting counters when it switches the selected profiles to the new
revision. This includes a GET that starts before the approval response
reaches you and excludes one already in progress at the switch.

To recover the same request, POST `{"action":"subscription-dns-receipts",
"delivery_revision":null}` to the authenticated owner endpoint. Use the
current delivery revision in place of `null` when present. Each entry in
`receipts` contains `country`, `transport` and the original `wait`. Keep
these requests in memory. They are absent from ordinary status responses.
To forget just one group, send `subscription-dns-forget` with the same
`delivery_revision`, its exact `dns_batch` from `wait` and `"confirm":true`.
The response is `{"forgotten":true}`. An old request cannot clear a
new receipt. A forgotten or evicted request fails with `plan_changed`.

Refresh each local subscription. POST the saved object itself to
`/api/personal/vpn-preview` with the same owner's `X-Workbench-Token`.
Its shape is shown below. Keep the values from your response.

```json
{
  "action": "wait-profiles",
  "dns_revision": 8,
  "dns_batch": "<batch proof from the approval response>",
  "devices": [
    {"id": "<Mihomo grant ID>", "revision": 2, "after": 4},
    {"id": "<sing-box grant ID>", "revision": 1, "after": 0}
  ],
  "timeout": 3
}
```

`dns_revision` names the signed release. Each device has its own profile
`revision` and starting request counter `after`. The proof binds those
values and the ordered list to this session. You can change `timeout`
to 0–10 whole seconds for the group. Zero reads once. For `busy` or
pending devices, repeat the saved request with the same counters.

Check the returned `dns_revision` and compare `counts.full` with
`counts.total`. When equal, every selected URL had a complete HTTP 200
write of the approved profile. A 304 or broken write alone leaves
`full` empty. A later 304 preserves a previous complete write. Check
[per-device results](#watch-several-device-refreshes-together) to find
missing writes. A replaced, expired or changed DNS publication makes
the old observation `superseded`. Revoked and expired grants also lose
their writes from the count. Repeat measurement and approval for a new
release. Verify import in each app separately.

### Follow up on partial delivery

For an immediate snapshot, POST the following to the authenticated owner
endpoint. Take `dns_batch` from the receipt's `wait` and use the current
`delivery_revision`. The listener uses the original checkpoints. It accepts
no device list, URL or replacement counters.

```json
{
  "action": "subscription-dns-remaining",
  "delivery_revision": null,
  "dns_batch": "<batch proof from the receipt>"
}
```

Check `dns_revision`. Each row in `devices` gives the grant `id`, `format`,
`result` and suggested `next` step in the original order. Only active,
current links without a full write appear, even if only one remains.

| Result | Next | Owner action |
| --- | --- | --- |
| `waiting`, `not_modified`, `write_failed` | `refresh` | Refresh that subscription in its app. For a repeated HTTP 304, request a full download from the original URL. |
| `started` | `wait` | Let the current request finish, then check again. |
| `refused` | `review` | Review the subscription and resolve the refusal before retrying. |

Repeat the same request after client updates or a `busy` response.
A complete group has `counts.full` equal to `counts.total`.
`counts.excluded` gives separate totals for any `superseded`, `revoked`,
`expired` or `access_conflict` results. These links receive no refresh
instruction. Use the full receipt check to see their IDs. The snapshot
never contacts clients, reads passwords, reapplies DNS or rotates links.
Verify import separately.

Run `python -m unittest -v tests.base.test_delivery233 tests.sites.regions.test_dns232 tests.vpn.sharing.test_subscription231 tests.sites.regions.test_dns230`
for the offline owner API and loopback delivery checks. With Playwright
and local Chrome installed, set `PROXY_WORKBENCH_TEST_CHROME=1` to include
the Desktop flow against a loopback DoH fixture.

### Repeat the two-client test

On macOS, set `PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE` to the local archive
listed in [the core manifest](../../proxy_workbench/vpn-cores.json).
Set `PROXY_WORKBENCH_TEST_SING_BOX` to a local executable and
`PROXY_WORKBENCH_TEST_SING_BOX_SHA256` and
`PROXY_WORKBENCH_TEST_SING_BOX_VERSION` to its verified digest and release.
Run `python -m unittest -v tests.vpn.test_dns218`. Without these inputs the
corresponding client checks are omitted.

The test uses the owner API, two subscription URLs and temporary DoT and
DoH servers. Both cores check the downloaded bytes. For live DNS requests
in the macOS sandbox, sing-box uses the downloaded file unchanged. Mihomo
uses the same DNS block with a temporary CA and a local authenticated
controller added for the test. The test refreshes the URLs explicitly.
It does not exercise a client's background schedule.

## Follow signed regional updates

Enable VPN preview in Desktop and prepare a separate link for each client.

| Link | What can change | Before you enable updates |
| --- | --- | --- |
| Activated HTTPS, full Clash or sing-box profile | Additional site rejections, narrower TCP destination ports and exit protocols | [Limit access to specific sites](#limit-a-device-to-approved-sites), use [HTTPS activation](#refresh-an-activated-device) and agree on the [rule positions](../proxies/region-presets.md#subscription-restrictions). All exits must already use HTTPS. |
| Local Clash or sing-box with a site list | The same restrictions on the existing local profile | Use a signed package with [allowed exit protocols](../proxies/region-presets.md#limit-exit-protocols) and a local link with approved sites and no regional DNS binding. |
| Local Clash or sing-box with regional DNS | Measured loopback DoT or DoH service | Complete [DNS measurement and link approval](#approve-one-dns-revision-for-several-local-subscriptions) for the installed revision, including each client's CA decision. |

Use a full profile in a client that retains its rules. A Mihomo provider
only refreshes exits. Links that have already sent a provider startup file,
fixed country routes and links pinned to exact profile bytes are excluded.
Use fresh links for those workflows. Local resolver addresses and CA files
never go to an HTTPS device. All links selected together for signed
site rules must have the same sites and actions in the same order.

1. In the scan form open **Signed regional presets**. Enter the country
   and trusted publisher key or use the configured `region-publisher.pub`.
   [Install or preview the signed package](../proxies/region-presets.md#import-a-signed-regional-update-in-desktop).
   Check the [TCP destination ports](../proxies/region-presets.md#limit-tcp-destination-ports)
   next to the blocked site positions. An empty port list blocks all TCP
   destinations. An empty protocol list stops profile delivery entirely.
   Review its warning, validity, revision, publisher fingerprint and file digest.
2. Select **Choose subscriptions**. Match names, ID endings, formats and
   credential decisions. Select 1–32 intended links. Choose **Review selected
   subscriptions**. Compare the blocked positions against the original site
   list. Compare **Selected exit protocols** with **Allowed exit protocols**.
   For example, a local link with both HTTP and HTTPS exits cannot accept
   an HTTPS-only list. If any exit is excluded, confirmation is unavailable
   for the selection. No link changes. For local DNS compare the profile,
   transport, CA and binding with the Desktop measurement. Changing the
   selection clears this review.
3. Choose **Enable signed updates** and confirm the group. Cancel to leave
   all links unchanged. The owner action checks the entire group before
   enabling updates. A later invitation or newly issued link needs its own
   approval. To stop updates, **revoke** the link in VPN setup. Removing
   a signed restriction cannot reopen a site. A local link enrolled in
   signed rules cannot be restored from an interruption record. Issue a
   fresh link and review the signed rules again after an interruption.
4. Before a Desktop installation, choose [Review signed file](../proxies/region-presets.md#import-a-signed-regional-update-in-desktop)
   to check the impact on all active subscriptions following signed updates.
   The preview compares regional policy only. It cannot confirm delivery,
   remaining quota or successful client import. Installation does not grant
   consent to any new links. Keep the same country, publisher and data
   directory. The [local watcher](../proxies/region-presets.md#automatic-local-updates)
   can also install releases without a Desktop preview.
   For DNS, also [measure and apply each revision](dns-lab.md#apply-a-signed-revision-in-desktop).
   The same unlocked account, local profile name, client version and CA
   must remain approved. DNS can switch between measured DoT and DoH.
   The watcher never measures a resolver or changes system DNS.
5. Refresh each original URL in its client or wait for the next client
   request. Check the rules or resolver in the imported profile. No
   telemetry or client import confirmation goes to the publisher.
   Each client fetches independently. A saved copy can outlive revocation.
   To see the latest prepared revision for each link in Desktop, preview
   the country again and select **Choose subscriptions**. You can also
   [apply an installed revision to a group](#compare-and-apply-an-installed-revision)
   before anyone refreshes. For signed rules,
   [check direct downloads](#check-downloads-with-signed-rules) for the group.

A matching tag returns an empty `304` only after all checks. A new accepted
release changes the tag even if profile bytes are identical. An expired,
missing or altered release, key change, missing country, unsupported rule
change or missing DNS approval produces an empty `503` without a tag.
Check the installation and approvals before retrying. While the listener
is running it refuses earlier observed revisions and other bytes at the
same revision, even if a newer file disappears. Signed rules cannot remove
a block or widen a port or protocol list accepted for the reviewed group.
If a new release excludes any selected protocol, the server refuses the
whole profile with an empty `503`. It keeps the selection and credentials
unchanged. Even that refused refresh retains the stricter protocol list
for the group, including devices that skipped the release. A client may
keep using an earlier download. Remove that copy on the device if needed.
For these rules, a wildcard `If-None-Match: *` requests a fresh body.
Only the current ETag can produce a `304`. To change the original
policy or CA, revoke and issue fresh links. The usual [revocation and
session limits](#when-a-subscription-ends) apply.

### Compare and apply an installed revision

After **Install package**, stay in **Signed regional presets**. After
a watcher update, open **Preview preset** for the approved country with no
file selected. If the country has disappeared, open another installed
country to see the affected links. They cannot switch countries.

1. Select **Choose subscriptions**. Under **Compare approved subscriptions**,
   select links by name, ID ending, format and credential choice. New links
   have a separate first-time review. Select **Compare approved subscriptions**.
2. Check each link’s previous revision and the result for this release.
   - **Ready** means this group can adopt the revision when all selected
     links qualify. Links with signed rules show the group’s accepted blocks and the
     proposed positions in the original site list, numbered from 1. If ports
     or protocols are restricted, compare the current and proposed lists. Include
     every active link in the same group when adding a restriction.
     Separately approved groups can keep their previous settings.
   - **Already on revision** means the link needs no change. This can
     happen when a client has refreshed since installation.
   - If the panel reports a problem, the group action is unavailable.
     Check publisher trust, access, client version and the signed rules.
     Removed blocks cannot be accepted. For local DNS compare the old
     and proposed profile and transport, the CA and the measured binding.
     [Measure and apply the new revision](dns-lab.md#apply-a-signed-revision-in-desktop)
     using the original account, profile and CA, then review again.
3. Choose **Apply … to the selected group** and confirm the list and
   file digest. Changing the selection clears the review. If the package,
   link or approval changes, repeat the comparison. A refusal leaves the
   entire group untouched. A successful action updates only links that
   need the new revision. Refresh the original URLs on your devices.

The comparison and confirmation work offline. Neither retrieves a profile,
makes a DNS query nor proves delivery, quota or import. The existing
automatic update approval still applies on each client request, including
after cancellation. To end that approval, revoke the link. To decline
the package itself, cancel **before installation**.

### Check downloads with signed rules

1. After enabling signed rules or applying a revision, select **Check
   downloads with signed rules**. To return later in the same Desktop session,
   preview the installed country, click **Choose subscriptions** and select
   the links under **Compare approved subscriptions**. You can check downloads
   without applying the revision again. Only selected site-rule subscriptions
   for that country appear. DNS Lab has its own [group check](#approve-one-dns-revision-for-several-local-subscriptions).
2. Match each ID ending and format to your selection. The header counts links
   with a direct request and links with a complete profile sent for the
   installed revision and current settings. Each link counts at most once.
   A request in progress, a refusal, an interrupted response or an empty
   HTTP 304 cannot prove the server sent a complete profile. You can still
   see the last complete transfer alongside a later attempt. Invitation page
   checks, startup files, previews and profile assignments do not count.
3. Refresh the original subscription in the app, then use the same button
   again. For a paused link, resolve the displayed restriction first. A
   blocked exit protocol can prevent the entire download. Revoked or expired
   links no longer count as successful transfers. A new package requires a fresh
   country preview. Changes to a link’s profile settings require a fresh
   full download even within the same regional revision.

The report reads local records on demand and never contacts a client or
publisher. A complete transfer means the server finished writing the HTTP
200 body. Verify receipt, import and use in the app itself. Closing the session
clears the records.

**Loopback example.** Three approved links move from DE revision 8 to 9.
The new rules block site positions 1 and 3, allow only destination port 443
and require HTTPS exits. Applying the revision shows zero complete transfers.
Download one activated profile and one local profile, then recheck the
local link with its current ETag. The report shows two complete transfers
and two links with direct requests. The local row also shows HTTP 304. Revoking the
activated link and checking again leaves one complete transfer. Run
`PROXY_WORKBENCH_TEST_CHROME=1 python -m unittest -v tests.vpn.sharing.test_region_receipts183`
with Playwright and Chrome installed to repeat this example using disposable
links, a temporary signing key and loopback servers.

### Review from the owner API

Use `/api/personal/vpn-preview` with the authenticated Desktop token.
Read `delivery.revision` and the full grant IDs from `{"action":"status"}`.
Use the installed country's revision and whole-file SHA-256. An empty
`public_key` requires the separately provisioned publisher key.

```json
{
  "action": "subscription-region-review",
  "delivery_revision": null,
  "country": "DE",
  "public_key": "",
  "revision": 7,
  "digest": "<file SHA-256>",
  "ids": ["<first grant ID>", "<second grant ID>"]
}
```

Check `publisher_sha256` and each entry of `devices`. When the package
specifies `rules.allowed_protocols`, check it against each link's
`exit_protocols`. A mismatch returns `can_follow: false`, a paused
row and no approval digest. To approve a compatible group, repeat
the request with `action` set to `subscription-region-follow`, add
`"confirm":true` and copy `preview_sha256` from the review. The proof
binds the ordered grants, client decisions, revision and file to this
listener. A stale plan requires a new review. The authenticated status
includes `grant.region_updates` (`rules` or `dns`), `grant.region_country`
and `grant.region_revision`. That revision tracks assignment or preparation
of a newer file. Check [full writes](#check-which-file-was-sent) separately.

For links that already follow updates, use the same request shape with
`action` set to `subscription-region-compare`. Supply the installed release
and 1–32 distinct, ordered IDs. Each row of `devices` includes the previous
`revision` and `status` of `ready`, `current` or `paused`. For signed rules compare
`accepted` with `rules.block` and `accepted_protocols` with `rules.allowed_protocols`
when present. A `protocols` refusal means an original exit is excluded.
A `port_https` refusal means a nonempty destination port list requires all
exits to use HTTPS. For DNS compare `profile` and
`transport` with `dns_lab`. A paused row includes `reason`, for example
`measure` for missing or stale DNS approval, or `group` for an incomplete
selection that would change shared restrictions.

Only `can_advance: true` returns an approval digest. Repeat the ordered
request with `action` set to `subscription-region-advance`, `confirm` set to
`true` and that `preview_sha256`. Check the returned `revision`, selected
`ids` and the subset `advanced`. On a stale review, read status and compare
again. A first-time approval proof cannot authorize this action.

For the group download report, use that same review request with
`action` set to `subscription-region-receipts`. Send only IDs already
approved for signed site rules for this country and publisher. The read
requires the current file digest, revision and delivery session. It neither
advances the group nor issues a profile. Check the returned country,
revision, digest and publisher fingerprint. Rows in `devices` preserve
request order and expose only the ID ending (`id_suffix`), format and
these observations.

- `status` is `ready`, `current`, `paused`, `expired` or `revoked`.
  `revision` is the link’s regional assignment. A paused link includes a
  `reason` as in comparison.
- `result` is `waiting`, `started`, `refused`, `write_failed`, `not_modified`
  or `sent`. A non-null `attempt` contains the last direct request number
  and time (`number` and `at`, Unix seconds). Request numbers are per link
  and can include earlier revisions.
- Count only non-null `full` entries as complete transfers. Each records the
  request number and time of the last matching body write. For example,
  `result` can be `not_modified` with `attempt.number` 3 and `full.number` 2.
  A 304 alone leaves `full` null. Ended links have no current receipt.
  Recent ended links can be rechecked while retained in this session’s
  bounded history. If the selection or package is stale, refresh the list
  and repeat the review.

For a local package upload, the authenticated `preview` action at
`/api/region-options` returns `subscription_impact`. Each row includes
`id_suffix`, `format`, `mode`, `country`, `revision` and `status`.
Status is `restrict` with additional one-based positions in `added`,
`unchanged` for the group’s existing restrictions, `measure` with the
required DNS `transport`, or `paused` with a `reason`. The installation
request uses the returned `preview_sha256`. Repeat the preview on
`plan_changed`, including after a revocation or a newer group restriction.

Run `python -m unittest -v tests.sites.regions.test_region155 tests.sites.regions.test_region157 tests.vpn.sharing.test_region163 tests.sites.regions.test_region_protocols181` using the optional
[local client test inputs](#repeat-the-two-client-test). Set
`PROXY_WORKBENCH_TEST_CHROME=1` for the owner panel. The tests use temporary
keys, local HTTPS activation and loopback DNS.

## Refresh an activated device

1. In **Sources → VPN setup**, choose your own checked HTTPS proxies.
   Choose **sing-box**, **Clash** or **Base64**. Use
   [Invite a device via HTTPS](vpn-share-tls.md#invite-one-device) once
   per device. Scan the QR, activate and import the URL as a remote
   subscription. A downloaded file alone cannot refresh. Choose a lifetime
   longer than the planned refresh interval.
2. Open **Sources → Device subscription updates**. Match the device by
   its eight-character ID ending. The panel lists activated subscriptions
   in this session. Pending invitations and loopback URLs are excluded.
   Plain URI lists appear without an editor.
3. Expand **Edit subscription**. Match the ten-character exit codes in
   VPN setup. Select at least one original exit and set the number to include.
   To keep a fixed subset, match the number of checked boxes. To update
   membership automatically, specify a smaller number. For example, check
   three exits and enter two to send the best two on each request.
4. Choose a suggested interval from 1 through 24 whole hours. Select
   **Save for the next update** and confirm the device and exits. The
   default is one hour. Workbench sends the new suggestion on the next
   successful response. To pick it up sooner, refresh the subscription
   in the client. The client decides when to request the URL.
5. Select **Refresh devices** on the desktop to read the latest server
   results. The UTC snapshot distinguishes a full profile write, an
   unchanged reply, a temporary failure and an interrupted write. It
   shows the latest successful response and its exits separately from
   the latest full write. A browser check can also request this URL.
   The server cannot tell whether an app imported or used the file.
   For the last complete write of each file, [compare the settings revision in VPN setup](#check-which-file-was-sent).

If Desktop is busy, **Refresh devices**, **VPN setup** and **Check activation**
retry the local status read up to three times while the view stays open
and visible. These reads never fetch the subscription URL or repeat a
save, issue or revocation. If the panel still reports a conflict, wait for
the check to finish and refresh the list. If a save could not be confirmed,
check the current settings for that ID before making another change.

The new settings belong to that activated URL in this session. They
preserve the grant, original approvals, expiry, format, credential
decision, limits and site rules. Country routes require the entire
original mapping. You can still change their interval and core requirements. A different or rotated
account requires a new invitation. A replacement device gets a fresh
invitation with the original approved set. To end access use **Revoke**
in VPN setup. Removing a checkbox only changes future profile contents.
Copies and credentials already downloaded can still work.

Automatic selection uses the existing **My proxies** results for the same
check profile. Higher success rate wins, followed by lower average latency.
Every original account must remain eligible, including unchecked ones.
The server never runs probes on demand or adds another account from the
pool. Incomparable check histories can prevent saving a ranked selection.
Repeat the same checks in **My proxies** or choose a fixed subset.

## Check which file was sent

Open **Sources → VPN setup → Refresh**. Under **Device access**, match
the ending of the activated device ID. Check **Active settings** and
**Profile outside the invitation page**. After an edit, refresh the remote
subscription in the app and select **Refresh** again in VPN setup.

- A full write shows its local time, settings revision and exit codes.
  For example, a write at r2 with active settings r3 means the server
  has yet to send the whole profile with r3. Check the exit codes against
  VPN setup. Automatic ranking can change the exits between requests
  within one revision.
- A request in progress, refusal, interrupted response or **HTTP 304**
  leaves the last complete write in place. The request has its own time
  and revision. A change to the suggested interval can produce a 304
  with the new interval and no file. A client with a valid cached copy
  may already have the right bytes.
- The invitation page check and the Mihomo startup YAML have separate
  entries when requested. The startup file contains a private provider
  link. Look for a subsequent profile request to check the exit list.
  Workbench uses the request headers to separate these files. It cannot
  identify the requester or confirm receipt, import or connection.
  Check those on the device.

After **Replace a lost or retired device**, choose **Check file delivery**
beside the new device ID. This reads the new link's status without clearing
the invitation or consuming a download. If activation is pending, ask the
recipient to activate it and check again. The new link starts with no
deliveries, even for an identical selection. After leaving the replacement
panel, use **VPN setup** with the new ID.

The authenticated Desktop status response includes `devices.served[].handoff`
only for activated links in this session. It carries the active settings
revision and up to four entries under `files` for `profile`, `page_profile`,
`startup` and `page_startup`. Each entry tracks the latest attempt and
its last complete write in `full`. A missing entry or null `full` means
no complete write for that variant. The summary stays in memory. Reading
it sends no request to the phone or to the exits.

### Compare a saved profile with the last full file

Use this check when you have the original subscription file saved on the
client device. Bring a private copy to the Desktop computer. Keep it
out of shared folders and messages because it may contain credentials.
The check works for activated HTTPS links in this session, including
Clash, sing-box, plain links and Base64 lists.

1. In **Sources → VPN setup → Device access**, match the device name,
   ID ending and format. Choose **Check activation** beside that ID.
   Open **Compare saved profile**. Check the settings revision and the
   ordinary profile request number shown as `#`.
2. If there is no full file for the active revision, request a complete
   download in the client and check activation again. A page check,
   Mihomo startup YAML, HTTP 304 or interrupted write cannot supply a
   file for comparison. These requests leave any earlier complete file
   for the same revision available.
3. Choose **Compare with a local file** and select the unedited download
   (nonempty, up to 1 MiB). Desktop compares it immediately. Preserve
   line endings, whitespace and Base64 encoding. An app may rewrite
   files on import, so an exported configuration can differ.
4. A match means the selected bytes match the displayed full write.
   It cannot establish who saved the file, which device received it,
   whether it was imported or whether a connection succeeded. Verify
   those details in the client. If the bytes differ, check the device,
   revision and original download before importing.
5. If another full profile was sent, even with the same settings, or
   access changed, refresh VPN setup and review the current entry.
   If no answer arrived, select the file again. Checking a copy neither
   downloads another profile nor consumes a subscription use.

The browser uses Web Crypto to calculate SHA-256. It sends the digest
and the selected delivery identifiers to the authenticated Desktop
handler on loopback. The file, its name and its path stay in the browser.
The check stores no copy, returns no digest and contacts no device or
exit. Desktop keeps the digest of the last complete profile in memory
for that live link. Close the comparison to clear its result.

For an owner API check, POST JSON to `/api/personal/vpn-preview` in the
same authenticated session. Include `"action":"subscription-file-check"`,
the full grant `id`, current `delivery_revision` (including JSON `null`),
`revision` and `number` from `profile_refresh.full`, and `sha256` as 64
lowercase hex digits calculated locally. Keep this value private.
A successful response contains `id`, `revision`, `number` and the Boolean
`matches`. Missing or superseded writes, inactive links and stale
requests return an error without a verdict.

## Watch one refresh after a core or profile change

Use a separate activated HTTPS link for each client. Save the new settings
or [verify the installed release](#verify-a-core-upgrade-on-the-same-https-link).
Before asking the app to refresh, read the authenticated Desktop
`status` response from `/api/personal/vpn-preview`. Match the full grant ID
in `devices.served` and record its `profile_refresh.revision` and
`profile_refresh.number`. The counter advances at the start of an ordinary
profile request. It excludes invitation page checks, startup YAML and other
links. The **Last request #** in Device subscription updates counts more
types of requests and cannot serve as this checkpoint.

Refresh the saved subscription on the device. Read status again. For the
same revision, a `full.number` **greater than the checkpoint** means the
server wrote the entire new profile. Check `full.members` against the exit
endings you approved. A later conditional check can leave this write in
place. Read `client.status` for the version declaration. A full write with
`compatible` passed the requested core checks at delivery. With `pinned`
set, it also matched the locally verified profile and release. A blank
client or status `off` gives no version assurance.

The authenticated Desktop owner can also send the following JSON to
`POST /api/personal/vpn-preview`. Use the actual grant ID, revision and
counter from the owner status. No device token is needed.

```json
{"action":"wait-profile","id":"<grant id>","revision":1,"after":4,"timeout":5}
```

Use whole seconds from 0 to 10. Zero returns immediately. At most four
HTTP requests can wait together. The owner can revoke a link during the
wait. On a network change, restart or revision conflict, read owner
status again before waiting. Do not treat a timeout or a 304 as evidence
of a new file. No request to a device is made by this action.

The in-process owner can wait on the same live service. In this example
`device` is the matching served entry recorded before the refresh. Run
the wait outside Desktop request and listener locks.

```python
checkpoint = device["profile_refresh"]
reply = preview.subscriptions.wait_for_profile(
    device["grant"]["id"], revision=checkpoint["revision"],
    after=checkpoint["number"], timeout=15,
)
```

The method reads local state only. It returns on a completed attempt,
a full write, link termination or timeout. Use 0 through 30 seconds.
The default of zero reads once. Store access has its own busy timeout.
With `after`, the method excludes earlier writes from `full` as well as
earlier attempts from `result`. Omitting it includes the current revision
since activation. A request already in progress at the checkpoint cannot
qualify. A second wait for that same refresh should use the same checkpoint.

| Latest result | Meaning |
| --- | --- |
| `waiting` or `started` | No qualifying request yet, or the request is still in progress. |
| `sent` | The server finished writing the ordinary profile. |
| `not_modified` | HTTP 304 sent no file. Check `full` separately for a complete write since the checkpoint. |
| `write_failed` | The write was interrupted. Refresh again on the device. |
| `refused` | Check `http` and `reason`. A 503 with `core_profile` can require reviewing the changed selection or executable again. |
| `expired`, `revoked` or `access_conflict` | The grant ended or is unavailable. No full write is reported. |

A changed revision or a counter ahead of this link raises `plan_changed`.
Read fresh status. Retry a `busy` read after the current operation.
Pending invitations, loopback HTTP and unavailable sessions raise
`not_active`. Revoking the last device can close the service. An existing
wait can still report revocation, but a new session has no history of it.

This reports server writes only. Anyone holding the URL could have made
the request. Verify import, exit membership and connectivity inside the
client. Workbench makes no call to the device or its exits and spends no
download use for the observation.

For an offline check run `python -m unittest -v tests.vpn.test_snapshot227`.
Use the [local client inputs](#repeat-the-two-client-test) to include
both core checks on macOS. One isolated Mihomo process uses a one-second
timer, temporary CA and authenticated controller. It keeps the previous
exits during a pin conflict and loads the new selection from the same URL
after approval. The sing-box check validates the downloaded bytes offline
and tests refusal after executable replacement. It does not exercise a
sing-box background timer.

## Watch several device refreshes together

In Desktop, open **VPN setup** after the links have been activated.
When at least two activated links are available, select 2–32 devices
under **Check profile updates for selected devices**. Refresh the
subscriptions on those devices, then press the check button. Desktop
waits up to three seconds for the selected devices together. The count
covers full writes since the panel loaded. Press the button again to
continue with those same starting counters. Refreshing the entire panel
starts a new observation. An HTTP 304 alone does not count as a file.
You can still revoke a link while waiting.

After replacing devices or upgrading their cores, activate each new HTTPS
invitation and finish any settings changes. Before asking the apps to
refresh, read `{"action":"status"}` from the authenticated Desktop endpoint
`/api/personal/vpn-preview`. Select 2–32 distinct entries in `devices.served`
with a `profile_refresh` checkpoint. For each, copy the full `grant.id`,
`profile_refresh.revision` and `profile_refresh.number` as `after`. A new
invitation has its own ID and counter even if its exits stayed the same.

POST this JSON to the same endpoint with the Desktop session's
`X-Workbench-Token`. Never supply a device URL or invitation token.

```json
{
  "action": "wait-profiles",
  "devices": [
    {"id": "<first grant ID>", "revision": 2, "after": 4},
    {"id": "<replacement grant ID>", "revision": 0, "after": 0}
  ],
  "timeout": 5
}
```

Choose 0 through 10 whole seconds for the **entire list**. Zero reads
once. Each batch uses one of the four shared `wait-profile` and
`wait-profiles` request slots. You can revoke devices during the wait.
It ends when every link has a qualifying full write, a completed attempt
or an end result, or when the common deadline arrives. The server
rechecks earlier results while other links are pending.

- `devices` follows request order. Match each `id` and use the
  [single-device results](#watch-one-refresh-after-a-core-or-profile-change).
  A `superseded` row means the settings changed. Read a fresh checkpoint.
  That row and ended links such as `expired` and `revoked` have no `full`.
- `counts.total` gives the list size. `counts.pending` counts links still
  waiting or in progress without a qualifying write. Keep the original
  checkpoints to continue watching those refreshes.
- `counts.by_result` groups the latest results. `counts.full` independently
  counts devices with a complete write after the checkpoint at the requested
  revision. A subsequent 304 can leave that write visible. A 304 alone or
  an interrupted body cannot add to this count. Verify import on each device.

Duplicate IDs and malformed fields invalidate the request. Unknown links
and pending invitations return `not_active`. Local HTTP subscriptions
require the [saved DNS batch request](#check-delivery-of-the-approved-dns-revision).
They return `not_active` in an ordinary HTTPS batch.
A future revision or counter on a live link returns `plan_changed`.
Read status again after a session or network change. Retry a `busy`
request with the same checkpoints. Monitoring consumes no downloads
and contacts neither the devices nor the exits.

Run `python -m unittest -v tests.project.test_delivery228` for the offline
Desktop and loopback HTTPS checks.

## Refresh a remote profile in sing-box for Android

1. Install [sing-box for Android (SFA)](https://sing-box.sagernet.org/en/docs/clients/android/).
   For a first check, issue a [private HTTPS invitation](vpn-share-tls.md#invite-one-device)
   for **sing-box** and two checked HTTPS exits. Keep Desktop running.
   The phone must already trust the listener's certificate issuer. Stop if
   the browser or app reports a certificate error.
2. Scan the invitation QR with the phone camera. On the page, choose
   **Android**, then **Activate invitation → Check subscription → Open in
   sing-box**. Confirm the app, profile name **Proxy Workbench** and
   server address.
3. In **New Profile**, check **Remote**. For scheduled downloads, enable
   **Auto Update** and set the interval in minutes in SFA. Tap **Create**.
   The app downloads its own copy after the page check.
4. [Save just one of the original exits](#refresh-an-activated-device).
   In SFA, tap **Update** beside **Remote Configuration** in **Edit
   Profile** or wait for the next scheduled download. Check the saved
   profile and the latest request in Desktop.
5. To stop future downloads, revoke the device in **VPN setup**. Remove
   the saved profile in SFA separately. A failed update can leave the last
   downloaded configuration on the phone.

**Check freshness before a scheduled download.** Workbench requires a
[successful check less than 15 minutes old](vpn-personal.md#eligibility-and-invalidation)
for every initially approved exit, including any removed from later
profiles. A phone refresh does not run those checks. Compare the next
attempts under [Track check deadlines](vpn-personal.md#track-check-deadlines).
Even a 15-minute timer can leave a gap. A late or failed
[Desktop check](../proxies/personal-schedule.md#in-the-desktop-app) can therefore
cause a 404 even before the subscription deadline. If this happens,
repeat the checks and issue a new invitation.

### What the Android test covered

The official [SFA 1.14.10 ARM64 release](https://github.com/SagerNet/sing-box/releases/tag/v1.14.10)
ran in ReDroid 13 with no external network. ZXing decoded the invitation
from a rendered QR image. Android WebView loaded the real invitation page
over private HTTPS and passed its import link to SFA. The app saved the
exact JSON sent by Workbench, first with two synthetic HTTPS exits and
then with one at the same URL. A second manual update sent no
`If-None-Match` and received another 200. The interval shown in the app
stayed at 60 minutes when the server suggested four hours.

In a separate run, **Auto Update** was set to SFA's 15-minute minimum.
With SFA open, the app fetched the same URL about 15 minutes after import
and saved the one-exit file. The test refreshed both synthetic check
results after nine minutes. It left the client timer and clocks unchanged.

A further run used the [owner-approved 10-minute timer](vpn-personal.md#recheck-only-during-this-links-lifetime)
instead of supplying fresh results manually. Both scheduled checks ran
against a simulated HTTPS transport. SFA requested the link after 900.515
seconds and received HTTP 200. Its saved file changed from two exits
(806 bytes) to one (516 bytes), byte for byte identical to the new profile.
Neither scheduler was advanced by the test. This run used the normal
owner status read again after a temporary `409 busy`. It never repeated
the approval.

After revocation, with the HTTPS listener still running, SFA displayed
**HTTP 404 Not Found** and retained the one-exit file.
The [sing-box export](vpn-devices.md#formats-and-compatibility) contains
no TUN inbound.

Run `python -m unittest -v tests.native.test_subscription244` to repeat the
server checks over loopback HTTPS. This command does not run Android.

## Check an import in Hiddify

For the Android app, see [Import and refresh a Base64 subscription](../phone/hiddify-android.md).

After adding the remote URL, check the exit names or addresses inside the
app. Save a smaller selection in **Device subscription updates**. Refresh
the saved subscription in Hiddify, then check both the new exit list and a
higher **Last request #** on the desktop. If the number stays unchanged,
the client may be showing a saved copy. Reopening an existing profile can
leave that copy intact. A one-hour interval in the profile is a suggestion.

The `profile` command of [Hiddify Core 6.1.0](https://github.com/hiddify/hiddify-core/releases) prints the private URL and can end
without an error on a refused import. Repeating it with the same database returns the old record. Keep real device URLs out of commands and logs.

For a **Base64** subscription, the core’s linked-subscription reader
fetched the same URL again when parsing the same local list. The parsed
list changed from two exits to one. The next read failed after revocation
or grant expiry. Files downloaded earlier remained readable.

Developers can repeat the client checks in a disposable Linux ARM64 guest
with only `lo` and an unprivileged user. Set `PROXY_WORKBENCH_TEST_HIDDIFY`
to the absolute path of the extracted `hiddify-core` binary from
`hiddify-core-linux-arm64.tar.gz` in the release above. Run
`python -m unittest -v tests.project.test_mobileclient215`. The test verifies
the executable SHA-256 and uses a private, temporary CA for the child
process. It advances only the grant store clock to test expiry.

## Schedule exit updates in Mihomo

Use this option with Mihomo 1.19.36 and a client that preserves HTTP
proxy providers. Both the initial downloader and Mihomo must trust the
[private HTTPS server](vpn-share-tls.md). Keep certificate checks enabled.

1. Activate a **Clash** invitation without country routes. Choose the
   interval in **Device subscription updates**. Exact site restrictions
   are supported. Set the link lifetime longer than the interval.
2. On the [Android invitation page](../phone/device-invite.md#mihomo), choose Clash
   or automatic selection. After **Check subscription**, expand the Mihomo
   option and choose **Download private YAML file**. Confirm that you can
   keep it private. Import the downloaded `pwb-device.yaml` in step 3.
   For a manual download, request the activated HTTPS subscription URL
   once with the single header `X-PWB-Mihomo-Profile: 1`. Save the response
   as a private YAML file. For example, run this Bash command in a private
   directory. Paste the subscription URL at the hidden prompt. The command
   uses curl's existing trust settings and keeps the URL out of its arguments.

   ```bash
   (
     set -e
     set +x
     umask 077
     read -rs -p 'Activated HTTPS URL> ' link </dev/tty
     printf '\n'
     [[ $link =~ ^https://[0-9.]+:[0-9]+/sub/pwg_[a-zA-Z0-9_-]{43}$ ]] || exit 1
     mkdir pwb-device
     printf 'url = "%s"\n' "$link" |
       curl -q --silent --fail --noproxy '*' --proto '=https' \
         --header 'X-PWB-Mihomo-Profile: 1' --config - --output pwb-device/device.yaml
   )
   ```

3. Import the downloaded YAML file as a local configuration. The **Approved** provider
   fetches the exits at startup and then checks on its own timer, by
   default every 3,600 seconds. The provider connects directly to the
   configured private HTTPS listener so site rules cannot block its own
   download. Device traffic keeps the approved rules and UDP block. An
   empty group rejects traffic. The file enables no proxy listener or TUN.
4. Save an exit change on the desktop and check the next request under
   **Refresh devices**. Exit changes stay pending until the client
   requests the exit list. The provider uses ordinary GETs and its own
   ETag. A changed exit list produces a new download. For a new interval,
   download and import the startup file again in a fresh directory.
   Changing site rules requires a new invitation.

**Treat the startup file as a password.** It contains the private URL.
The provider cache can contain proxy credentials. Keep both out of logs,
support bundles and shared directories. The profile silences core logs
because a failed download can expose the URL. Check whether the app
overrides this setting. Revocation stops future downloads. The last
loaded exits can keep working. Remove the configuration and its cache
from the device and rotate exposed credentials if needed.

A regular GET returns the original profile without embedding the URL.
The two representations have independent ETags. The opt-in header is
refused on loopback HTTP, other formats and country-routed profiles.

## Compare core versions for all active subscriptions offline

Use this check before upgrading clients or changing the server minimum.
Desktop and the CLI compare each device with a reviewed
[server.json policy](../phone/device-bundle.md#use-a-saved-snapshot-offline).
Enter the version from the app or select a local **Mihomo or sing-box
executable or official release archive** (up to 256 MiB). For example,
you can check a saved download before unpacking it.

| Client | Official release archives in the current catalog |
| --- | --- |
| Mihomo 1.19.36 | macOS and Linux `.gz`, Windows `.zip`, each for amd64 and arm64 |
| Mihomo 1.19.36 compatible | macOS and Linux `.gz`, Windows `.zip`, each for baseline x86-64 (v1) |
| sing-box 1.14.11 | macOS and Linux `.tar.gz`, Windows `.zip`, each for amd64 and arm64 |

For Intel and AMD, check the full platform shown in Desktop or in the
CLI field `proposed_platform`. The baseline builds appear as
`darwin-amd64-compatible`, `linux-amd64-compatible` or
`windows-amd64-compatible`. The standard builds end in `-amd64`.
Both builds have the same version requirements. Entering a version
manually cannot identify the build. Check the target computer separately
for OS and CPU support. The [Desktop bundle review](../phone/device-bundle.md#compare-selected-bundles-in-desktop)
shows the same platforms for unpacked executables only.

Workbench compares the SHA-256 of the entire file with the bundled
catalog. Archives must also match the recorded size. Renaming a file
preserves the match. Repacking an archive or changing a byte breaks it,
even if the executable inside is unchanged. The comparison never opens
archive members, extracts files, runs a client or downloads a release.

The result identifies the selected file. It cannot confirm which build
is installed or running on the device. Neither check contacts the remote
server, changes delivery settings or verifies an import or a connection.
Other checks that require an executable still require the unpacked file.

### In Desktop

1. Open **Sources → VPN setup → Device access → Compare active client versions**.
   The list covers this session’s active local subscriptions and claimed
   HTTPS invitations. Pending invitations and ended subscriptions are
   excluded. No export is needed.
2. Select the current **server.json** from the server owner. Use UTF-8,
   at most 4096 bytes. Include the minimum for each core in `minClientVer`.
   Desktop checks the file contents. The browser cannot verify filesystem
   permissions, the file’s origin or later changes to the server.
3. Match each row to the subscription by the last eight characters of its
   ID. Select **Core file or official archive** on that row or enter the
   program and **X.Y.Z** version manually. Leave unknown versions blank.
   Selecting a file clears the manual entry. Use **Enter manually** to remove the file.
4. Choose **Check all versions**. For a recognized file the row shows
   **Executable** or **Official archive** with the program, release and
   platform. If a file is unknown or changes during the check, choose a
   fresh copy or enter a version you verified separately.
   Each row shows the required minimum and any discrepancies. A dash means
   the server minimum is missing. Plain links and Base64 appear with an
   explanation and prevent an all-clear.

Keep profiles, links and passwords out of this check. The browser hashes
each selected client file locally and repeats the check before showing
the result. It sends the reviewed policy text, manual entries or known
catalog hashes, and list and session revisions to the local Desktop
endpoint. Client file contents, paths, filenames and unknown hashes stay
in the browser.
Desktop reads the active subscriptions again before and after comparison.
While the panel is open it periodically checks the list. If a subscription
is revoked, expires or changes, refresh the list and enter the versions again.
Select a fresh file whenever the server policy changes.

### With the CLI

The CLI reads two private snapshots and any selected core files offline.

1. Open **Sources → VPN setup → Device access** and select
   **Download active client requirements**. Desktop requests fresh owner
   status and downloads `client-requirements.json` only if the list still
   matches. Review any changes and select the button again. Save the file
   in a private directory. On macOS and Linux set its permissions with
   `chmod 600 client-requirements.json`. From the authenticated
   `/api/personal/vpn-preview` status response, the same field is
   `devices.client_requirements`. In Python the object is
   `subs.status()['client_requirements']`. Keep both files private
   (mode `0600` on POSIX). Never pass a subscription URL, token, profile
   or the whole Desktop response. The object lists each active local
   subscription and each claimed HTTPS invitation in this session.
   Pending invitations and ended grants are excluded. If the object is
   absent, check for active links, store availability and clock rollback.
2. Obtain the current reviewed [server.json policy](../phone/device-bundle.md#use-a-saved-snapshot-offline).
   Include the server minimum for every relevant core in `minClientVer`.
3. Match each full grant ID with its device in the owner's status.
   Use `--client-file GRANT_ID FILE` for an executable or archive, or
   `--client GRANT_ID PROGRAM VERSION` for a version read inside the app.
   Supply one entry per grant in any order, including separate entries
   for devices using the same program. For example, to check one Clash
   and two sing-box profiles, run

```sh
proxy-workbench vpn-compat \
  --devices ./client-requirements.json --server-requirements ./server.json \
  --client-file "$LAPTOP_ID" ./mihomo-windows-amd64-compatible-v1.19.36.zip \
  --client "$PHONE_ID" sing-box 1.14.11 \
  --client "$TABLET_ID" sing-box 1.13.0
```

Use regular local core files without links. For `invalid_client_file`,
check the file type, size and release against the current catalog. For
`selection_changed`, refresh the inputs and rerun the whole check.

The JSON result lists each `id`, `format`, settings `revision`, saved
`client`, `proposed_program` and `proposed_version`. Recognized files also
show `proposed_platform` and `proposed_file_kind` (`binary` or `archive`).
Both checks compare a pinned release by version.
The owner snapshot omits the original executable hash, so they cannot
confirm a byte-for-byte match to that earlier file.

`minimum_version` is the highest of the
profile minimum, the owner's minimum on that link and the server minimum.
Clash requires Mihomo. A sing-box profile with measured DNS requires
at least 1.12.0 and the exact release approved for that DNS revision.
The verified sing-box maximum still applies. A missing server minimum
leaves the combined minimum unknown. Plain links and Base64 have no
supported version check and always return `unversioned_format`.

Exit 0 with `versions_match` means every proposed version met these
snapshot requirements. **Import remains unverified** even on success.
For exit 2, inspect each row's `reasons` or the input error `code`.
Omitting both client options lists requirements with missing versions.
Duplicate or unrelated IDs are rejected. An unknown saved
declaration still pauses delivery. A proposed upgrade cannot replace
a [saved declaration](#require-a-compatible-core-on-an-activated-device),
a [pinned release](#verify-a-core-upgrade-on-the-same-https-link) or DNS
approval. Review those settings separately before repeating the check.

Refresh both snapshots after any change. The CLI checks expiry but
cannot authenticate either file, discover later activations or revocations,
check a remote installation or confirm delivery to the device.

## Require a compatible core on an activated device

In **Sources → Device subscription updates**, match the device ID and
expand **sing-box core version** or **mihomo core version**. The invitation
fixes the format. Clash profiles use Mihomo. Base64 and plain URI lists
have no core check. A different format requires a new invitation.

1. Select **Require a compatible core for this subscription**. The default
   minimum comes from [device-bundle](../phone/device-bundle.md). You can raise it.
   Use sing-box 1.11.0 through 1.15.0 or Mihomo 1.19.35 and newer.
2. Enter **Version on the device** from the app's core information.
   Use three numbers such as `1.14.0`. Use the core release, even if the
   app has a different version. Leave it empty to pause delivery until
   you know the version.
3. Choose **Save version settings** and confirm the device and versions.
   An empty version, a release below your minimum or a sing-box release
   above the verified range pauses delivery. Even a matching conditional
   GET receives an empty `503` without a tag or usage headers. A malformed
   version or unsupported minimum leaves the previous settings in place.
4. After a core upgrade, edit the version here and save again. When the
   declared version meets the limits, refresh the same URL in the app.
   To remove a declaration-only check, clear the checkbox and confirm the change.

The check starts when you save it. Existing links and new invitations
start with it off. Renewal and changes to exits, country or interval keep
the check for this URL. A replacement needs its own settings. The server
uses your declaration on each read and ignores `User-Agent`. It cannot
inspect the installed binary, detect a downgrade or recall a downloaded
file. Use [offline client validation](../phone/device-bundle.md#check-with-installed-clients)
to test a local executable against an exported profile.

## Verify a core upgrade on the same HTTPS link

Choose a **fixed profile** when you can verify the exact release locally.
This checks a local file and cannot inspect a phone. For automatic changes
to the exit list, keep the declaration-only check above.

### Check the installed Mihomo core from Desktop

1. Run Desktop as a regular user on macOS or Linux with offline client
   isolation available. [Install Mihomo](../development/vpn-distribution.md) in the same
   Workbench data directory. This check never downloads a file.
2. Open **Sources → Device subscription updates**. Find the activated
   Clash invitation and select **Review installed Mihomo**. The preview
   runs no program. Desktop uses the active Workbench installation and
   the packaged hash. The page cannot supply a path, binary or hash.
3. Match the device ID, expiry, exit endings, SHA-256, release and minimum.
   Desktop uses the saved minimum or 1.19.35 if checks were off. A release
   below it cannot pass. Confirm that the device uses the same release.
   Pinning replaces the declared version with the local release.
4. Choose **Verify and pin this profile** within two minutes only if you
   trust Mihomo with the **full profile**, including any approved credentials.
   Desktop checks the release and tests the profile with networking blocked.
   **Cancel preview** returns to the list without running a program.
5. Look for **Pinned Mihomo profile**. Refresh the original URL in the
   device app and check the latest response. A changed exit list, including
   a different ranking result, cannot update automatically. Repeat the
   review after a change. To remove the pin, revoke and replace the link.

If verification fails, check the installed core, minimum and freshness
of the original exits. After an interrupted session, check that the link
is still active. Select **Refresh devices** before a new review.

### Check the installed sing-box core from Desktop

Use an activated personal **sing-box** invitation in the current session.
Run Desktop as a regular user on Linux with network namespaces or macOS 26
or later. Both ARM64 and x86-64 are supported by the version check. On
[Apple silicon](../development/vpn-distribution.md#move-a-previous-intel-selection-to-apple-silicon),
use ARM64 even under Rosetta. On Windows only the offline file comparison
is available for sing-box. Desktop does not run the Windows executable.
The check requires offline isolation. It never starts a VPN or downloads
a program. The browser cannot supply a path, executable or hash.

1. In **Sources → Device subscription updates**, find the device and
   match its target and release with the table. Get the corresponding
   archive from [SagerNet sing-box 1.14.11](https://github.com/SagerNet/sing-box/releases/tag/v1.14.11).
   Extract it locally. Compare the SHA-256 of the **unpacked** `sing-box`
   file with the value shown by Desktop. Use `shasum -a 256 sing-box` on
   macOS or `sha256sum sing-box` on Linux.
2. In your Workbench data directory (the directory passed to `--data`),
   create `vpn-core` with permissions `700` if absent. Copy just that
   executable to `vpn-core/sing-box` with permissions `500`. Both must
   belong to you. Use regular local files without links. For a first
   installation, run the commands below from the data directory after
   checking the source and replacing the example path. Keep any existing
   Mihomo installation and `active.json` intact.

   ```sh
   mkdir -p -m 700 vpn-core
   install -m 500 /path/to/unpacked/sing-box vpn-core/sing-box
   ```

3. Choose **Review installed sing-box**. Desktop checks the local file
   without executing it. Match the device ID, expiry, exit endings,
   credential choice, SHA-256 and release. Verify that the device uses
   the same release. The saved minimum stays in force (default `1.11.0`).
   A minimum above `1.14.11` blocks this release.
4. Choose **Verify and pin this profile** within two minutes only if
   you trust this copy of sing-box with the entire profile, including
   any credentials. Desktop verifies the release and runs `sing-box check`
   with networking blocked. **Cancel preview** runs nothing.
5. After **Pinned sing-box profile**, refresh the **same HTTPS URL** in
   the app. Check the latest response in Desktop. Verification uses none
   of the device’s download allowance and preserves its exits, routes,
   limits, expiry and sharing permissions. It cannot confirm import on
   the device.

| Desktop target | Official archive |
| --- | --- |
| `darwin-arm64` | `sing-box-1.14.11-darwin-arm64.tar.gz` |
| `darwin-amd64` | `sing-box-1.14.11-darwin-amd64.tar.gz` |
| `linux-amd64` | `sing-box-1.14.11-linux-amd64.tar.gz` |
| `linux-arm64` | `sing-box-1.14.11-linux-arm64.tar.gz` |

A failed check keeps the previous settings and pin. If the installed file
or exact profile changes after pinning, even a conditional refresh can
return an empty `503`. Restore the approved selection or repeat the review
and check. To remove the pin, revoke the link and issue a new invitation.

### Check a private executable from the owner API

Use the in-process API for sing-box or Mihomo.

Use the live `preview.subscriptions` instance that owns the link. Get the
full grant ID from the invitation result. Obtain the expected SHA-256 from
a trusted source. Use a private local executable and the same
[isolated client checks](../phone/device-bundle.md#check-with-installed-clients)
as for device bundles.

```python
from proxy_workbench.device_bundle_check import Pin

subs = preview.subscriptions
options = dict(pin=Pin(absolute_path, trusted_sha256),
               version="1.14.9", minimum="1.13.0")
plan = subs.rollover_client(grant_id, **options)
```

This preview runs no program and consumes no device use. Check the ID,
exit endings in `members`, credential flag, SHA-256, program, version and
minimum. Confirm only if you trust this executable with the **entire**
current profile, including any approved passwords. For Clash, use a
Mihomo executable and a minimum of at least `1.19.35`.

```python
result = subs.rollover_client(grant_id, **options, confirm=plan["confirmation"])
```

Confirmation verifies the binary hash and release and tests the freshly
rendered profile offline. A different file, version, minimum, composition
or settings revision requires a fresh preview. A failed check leaves the
prior settings in force. A successful check returns `checked=True` and
the updated revision. It preserves the selection, rules, credentials
decision, expiry and URL. Refresh the same URL on the device.

- The minimum can only increase on a verified link. You can still enter
  an unknown or older installed version in Desktop to pause delivery.
  Repeat the local check for another release. To remove the check, revoke
  this link and issue a new invitation.
- Every GET rechecks the local file identity and timestamps, selected
  accounts and exact profile bytes before responding, even with a
  matching ETag. GET never runs a program. Replacing the binary or
  changing profile contents pauses delivery with an empty `503` until
  you repeat the check or restore the verified selection. Review the
  last attempt in Desktop. An interval change alone is safe.
- Only the ordinary profile is approved. The optional Mihomo startup
  file is a different representation and receives `503`. Existing
  provider downloads use the ordinary profile. Pending invitations,
  loopback HTTP, Base64 and URI lists cannot use this check.

## Diagnose a failed update on Android or iPhone

Give each device its own invitation. In **Sources → Device subscription
updates**, match the device ID and note **Last request #**. Refresh the
remote subscription in the app, then select **Refresh devices** on the
desktop. The request number increases even if two requests arrive in the
same second. An unchanged number means the server saw no new request
it could attribute to this link. Check that the app saved a remote
subscription and can reach the HTTPS listener.

| Latest server result | What to check |
| --- | --- |
| 200 or 304 | The server sent the file or confirmed it was unchanged. If import still fails, verify that the app supports the approved format. Base64 and plain URI lists have no core check. A different format requires a new invitation. |
| 503 with a core warning | Compare the declaration used for that request with the release shown in the app. A downgrade warning compares it with the last successful version-checked reply. Correct the declaration under **core version**, confirm and retry. A lower version within the allowed range can still work. |
| 503 with an exit or settings conflict | Review the approved selection and rankings. Repeat comparable checks in **My proxies** and retry. |
| 429 | Wait one minute and retry on the device. This is the server’s shared refusal limit. |
| 404 on a recognized link | Check for expiry, revocation, stale proxy checks, exhausted traffic, changed permissions or an incompatible profile. Correct the cause before creating a new invitation. |
| Interrupted write | Retry on the device. The earlier successful response remains listed separately. |

Saving a correction keeps the old observation until the next request.
Check for a higher number and a new 200 or 304. A browser can request the
same URL, so this cannot prove an app imported the file. The server
does not inspect the phone or infer the core from request headers.

To stop delivery, select **Review revocation for this link**, verify the
single device and confirm. This also works for a plain URI list. Ended
links appear without editing controls. Revocation or expiry alone does
not create a request. Once the token is forgotten, later requests cannot
be attributed to it.

The authenticated desktop keeps one observation per activated link in
memory, including recent ended links. Restarting the subscription service
clears it. The observation contains the request number, time, outcome,
settings revision and declared version information. It contains no URL,
client address, request headers, credentials or profile contents. Failed
device responses stay empty.

## Conditional requests

The device can send a previous `ETag` in `If-None-Match` on its next GET.
The opaque tag is specific to the device and profile bytes. For links
following signed updates it also covers the approved release. Authorization,
eligibility, selection, rendering and the final handoff checks still run.
A matching request receives a bodyless `304`, otherwise the server writes
the current profile with `200`. Both include the latest refresh suggestion,
approved exit count in `announce` and available usage headers. An ordinary
`304` counts as an authorization and a completed check. Only a complete `200`
write counts as a file delivery. Clients without conditional requests can
continue using ordinary GET. Responses retain `Cache-Control: no-store`.

If rankings become incomparable or the owner changes the composition
during preparation, the device gets an empty `503` with `Retry-After: 60`.
Review the selection and retry. A `429` asks the client to wait for the
refusal limit to clear. Neither response supplies an old profile or a tag.
After a change to the profile bytes, a GET with the previous tag receives
`200` with the new profile and tag. An interval change alone can yield
`304` with the new interval. After revocation, both the previous and
current tags receive an empty `404` while the HTTPS listener remains open.
The listener can close when the last device is revoked. See device
activity in VPN setup for retained delivery and refusal events.

## Retry a lost HTTPS refresh

A client that controls its request headers can recover one interrupted
download from an **activated HTTPS URL**. This applies after the
[invitation has been claimed](../phone/device-invite.md#claim-retry). A normal
GET continues to count as a new use. Stock clients need no changes.

1. For a new refresh generate a private random ID of 16 bytes encoded as
   32 lowercase hexadecimal digits. Send one `X-PWB-Refresh: start <id>`
   header on the GET. Disable automatic transport retries. Every `start`
   requests a new authorization, even if the ID repeats.
2. If the connection breaks or the response is lost, immediately repeat
   the GET once with `X-PWB-Refresh: retry <id>` from the same IP address.
   Keep the same URL, `If-None-Match` fields and Mihomo startup option.
   Finish within **30 seconds** of the first write attempt. Use the same
   trusted HTTPS connection settings. Keep the ID and URL out of logs.
3. Accept a complete `200` or reuse the local profile for a matching
   `304`. Discard partial files. A missing, spent or expired retry, a
   changed composition or an ended grant can return an empty `404`.
   Check the link with the owner before starting a fresh update. An
   expired or revoked link needs a new invitation. Respect `Retry-After`
   on `429` or `503`.

For example, with a private activated URL in memory and the owner's CA
already trusted by `tls_context`, an HTTPX client can use the following
pattern. Use it with a Workbench version that supports this header.
Older servers may ignore it and count the retry as another use.

```python
import secrets
import httpx

request_id = secrets.token_hex(16)
with httpx.Client(verify=tls_context, trust_env=False, timeout=5) as client:
    try:
        reply = client.get(url, headers={"X-PWB-Refresh": "start " + request_id})
    except (httpx.ReadError, httpx.ReadTimeout, httpx.RemoteProtocolError):
        reply = client.get(url, headers={"X-PWB-Refresh": "retry " + request_id})
# For this unconditional GET, only install a complete, validated 200 response.
```

Only the most recent download per link is eligible. A new GET supersedes
it. A matching retry spends the opportunity before rendering. The server
rechecks the live grant, credentials, selection, client requirements and
exact profile. It recalculates usage headers. A retry never adds a second
`uses` entry. Each successful full write still counts as a delivery, so
two successful writes can correspond to one authorization. This does
not refund network traffic. Recovery never extends the grant or restores
a revoked link. Loopback HTTP refuses this header.

### Automatic recovery on the invitation page

Keep the original tab open on the same network. **Check subscription**
and a confirmed Mihomo YAML download each make one automatic retry if
the connection breaks. The page discards partial data and verifies the
entire new response against the activation snapshot before enabling
import or saving a file. The retry needs the same IP address and must
fit both the 30-second recovery window and the original one-minute page
lifetime. **Stop waiting** cancels recovery. A new tap starts a new use.
Server refusals, validation failures and a second interruption stop the
operation. If the owner changed the profile, ask for a new invitation.

These requests include `X-PWB-Invite-Check: 1` and a single `If-Match`
with the private activation tag for the requested file. The server checks
the claim, peer, revision and tag before issuing a receipt. A page retry
cannot substitute for a client retry, request a conditional `304` or
confirm receipt by an app. This is separate from
[retrying activation](../phone/device-invite.md#claim-retry).

## Verify HTTPS refresh with Mihomo offline

From the repository root, set `PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE` to
the absolute path of a local archive for this platform matching
[`vpn-cores.json`](../../proxy_workbench/vpn-cores.json), then run

```sh
python -m unittest -v tests.vpn.test_subscription_client151 tests.vpn.test_subscriptions199
```

Both suites use temporary accounts and a temporary certificate on loopback.
The first activates a Clash subscription, reduces two approved exits to one
through the desktop API and requests the same URL with the original tag.
It checks the archive and executable against the manifest and feeds both
HTTPS response bodies unchanged to Mihomo in separate temporary directories
with networking disabled (`-t -d . -f config.yaml`).

On macOS, the second suite also starts one sandboxed Mihomo process.
It adds the temporary CA and an authenticated loopback controller and
shortens the verified one-hour interval to one second. The only permitted
outbound connection is to the test HTTPS listener. The test checks the
empty group during a delivery pause, then the live group membership after
scheduled downloads, conditional reads and revocation.

Client validation requires macOS with `sandbox-exec` or Linux with
`unshare` and permission to create user and network namespaces. With no
archive specified, the client check is skipped. The HTTPS delivery,
conditional requests and revocation tests still run.

## Application interface

```python
from proxy_workbench.vpn_subscription import Subscriptions
from proxy_workbench.vpn_exits import VpnError

subs = Subscriptions(desk)            # opens no socket and creates no file

# Owner action. The selection rows come from PersonalPool.candidates().
answer = subs.issue(selection, kind='sing-box', ttl=7 * 86400, confirm=True)
answer['grant']                       # public grant: id, state, expires_at, selection, uses...
answer['url']                         # http://127.0.0.1:<port>/sub/<token>, shown once

grant_id = answer['grant']['id']
# Ask for fresh consent to keep this profile and its credential policy.
status = subs.renew(grant_id, ttl=7 * 86400, confirm=True)
subs.revoke(grant_id)                 # public summary, idempotent
subs.status()                         # listening, port, closed, store, rate_limited, served
subs.close()                          # stop and revoke this session's grants
```

- Choose `sing-box` for JSON, `clash` for a YAML-compatible JSON document, `links` for a UTF-8 URI list or `base64` for the encoded list. Base64 provides no confidentiality.
- Every flag must be a real `bool`. Passwords are included only when both
  `include_credentials=True` and `confirm_credentials=True`. Otherwise the
  call fails with `confirmation_required`.
- `issue()` renders the profile once before it creates a grant. A selection
  that cannot be delivered fails without a token and without a listener.
- The URL is the only copy of the token. Show it to the owner once and do not
  store, log or put it in `status()`. The store keeps only a verifier.

## Renewing an existing link

Use the public grant ID from `status()['served']` and obtain a fresh
confirmation for that grant. The URL, selected accounts, format and decision
to include credentials stay the same. The result is the ordinary `status()`
response. The URL cannot be displayed again. If it has been lost, revoke the
grant and issue another one.

The new expiry is the current time plus `ttl` seconds, which can shorten the
remaining lifetime. The [grant store](vpn-grants.md) accepts 60 seconds to
90 days. Renewal increases `renewals` without counting a device request.
It only works for an active grant served by this instance.

Renewal rechecks the entire selection, including ownership, availability,
recent successful checks, revisions and vault identity. It makes no network
probe. The store checks expiry and revocation again when writing the new
deadline. An expired, revoked or stale grant needs a new issue. If the store
is temporarily busy, retry with fresh consent while the grant is still
active. A device GET refused during that outage ends the link permanently.

## Shorten or revoke selected device links

Use the local `vpn-grants` CLI with the owner's existing data directory.
The `activity` command lists grant IDs and Unix expiry times without device
names or subscription URLs. A grant ID identifies one issued link. Two
links using the same login have separate IDs.

```sh
python -m proxy_workbench vpn-grants --data "$DATA" activity
python -m proxy_workbench vpn-grants --data "$DATA" revoke-batch \
  --id "$FIRST_ID" --id "$SECOND_ID" --reason retired
```

The second command opens the grant database read-only and shows a preview.
Review the selected IDs, existing `expires_at` values, use counts and reason.
To commit exactly that selection, copy the preview's `confirmation` digest
and repeat the command with `--confirm`.

```sh
python -m proxy_workbench vpn-grants --data "$DATA" revoke-batch \
  --id "$FIRST_ID" --id "$SECOND_ID" --reason retired --confirm "$CONFIRMATION"
```

To select **all active grants expiring in the next 24 hours**, use a time
window in place of IDs. A window accepts 1 through 2160 whole hours.
Already expired, stale or revoked grants are excluded. The selection covers
the whole local grant store, including links from previous sessions.

```sh
python -m proxy_workbench vpn-grants --data "$DATA" revoke-batch \
  --expires-within-hours 24 --reason expiry
```

To shorten one or more active links, set a UTC deadline in
`YYYY-MM-DDTHH:MM:SSZ` form. It must remain at least 60 seconds ahead
and earlier than every selected expiry at confirmation time. The preview
shows the new `until` and previous `expires_at` values as Unix seconds.
The link, approval, destination rules and renewal count stay unchanged.
Use the existing owner renewal flow to extend access.

```sh
python -m proxy_workbench vpn-grants --data "$DATA" shorten \
  --id "$FIRST_ID" --until "$UTC_DEADLINE" --reason owner
```

Both operations accept `owner`, `lost`, `retired` or `expiry` as a fixed
reason. Only the grant ID and event code, such as `revoked_lost` or
`shortened_owner`, accompany the journal time and count. An empty preview
returns a null confirmation. A changed selection, renewal, authorization
or expiry can invalidate a preview. On `plan_changed`, request a new
preview and review the differences. Confirmation reads the grant records
again under the same write transaction as the changes and journal entries.
The batch commits in full or leaves every grant unchanged.

These commands change future access through Workbench. A downloaded copy
of a profile can survive revocation. Neither operation modifies the saved
personal logins or the provider's paid period. For measured traffic limits
use [device usage](../phone/device-usage.md) with the same grant ID.

## What the server does

- It starts with the first successful `issue()` on a port chosen by the
  kernel. All grants of the session share this port.
- It accepts only `GET /sub/<token>` with exactly `Host: 127.0.0.1:<port>`,
  no `Origin` and no query on loopback. HTTPS uses its own exact host
  and requires an activated invitation. Other requests get a bodiless `403`, `404` or
  `405`. There are no CORS headers or redirects. Responses carry
  `Cache-Control: no-store`.
- Each request rechecks revocation, expiry and the access revisions in the
  grant store, then approves and resolves the pool again. After rendering,
  the server checks the same grant and the selected access identities once
  more, including the encrypted vault's unlock session. If the owner rotated
  a password, reopened the vault, or revoked the grant during preparation,
  or if the grant expired, the server discards the profile and returns an
  empty `404`. It never runs a check, a provider sync or any outbound connection.
- For a repeated GET, each active grant can reuse one encrypted profile
  up to 256 KiB. Profiles following signed site restrictions are rendered
  again on every request. The server derives the encryption key from the token
  presented on that request. It keeps neither the key nor the plaintext
  in this cache. A match requires the same resolved endpoints, credentials
  (including passwords), format and destination rules. The server checks
  restricted profiles against the approved rules and exits on every hit.
  Country-based profiles always render again. Renewal clears the saved
  profile and runs the normal validation. Revoking the grant or stopping
  the server discards its encrypted copy.
- `status()['served']` lists this instance's tokens with active grant records.
  It excludes expired and externally revoked grants. A grant's `uses` counts
  successful authorizations. A later refusal or a broken client connection
  can prevent delivery after authorization.
- After 20 refused requests within 60 seconds, every request gets `429` until
  the window passes. A valid token is also refused during that time.
- Nothing is logged. The grant journal has only codes and grant IDs.

## Limit a device to approved sites

In **VPN setup**, choose **Clash** or **sing-box** and enable **Limit
this device to specific sites**. Add one exact DNS name per line under
**Allowed sites**. List subdomains separately. Confirm trust after each
edit. The formats check refuses links and Base64 for this selection.
Both supported formats reject unlisted destinations and UDP. The desktop
also checks the selected endpoints, credentials and rule order before
issuing, renewing or serving the file.

The local issue and export operations accept an optional policy object.

~~~json
{"destination_policy":{"schema":1,"rules":[{"match":"portal.example.test","action":"allow"}]}}
~~~

Omitting the field leaves the profile unrestricted by this feature.
An empty rules array refuses all destinations. Duplicate names are
invalid. A replacement after an interruption requires the original list
in the original order and a new confirmation. Grant status exposes only
`destination_restricted: true` for restricted grants. The grant store
itself retains the rules privately and upgrades to schema 2 on first use.
Keep the same application version across processes sharing this store.

Downloaded files can be edited. For enforcement by Workbench itself,
[assign the grant to a personal listener](../gateway/listener-usage.md). A listener
accepts one current access. Traffic outside Workbench is outside this
control. See the [device rules instructions and request examples](../phone/device-rules.md).

## Allow exact DIRECT exceptions on a local subscription

**DIRECT bypasses the proxy. The sites see your network’s public IP and
DNS queries may use the local network.** Use only names you control.
Workbench cannot check domain ownership.

1. In **VPN setup**, choose Clash or sing-box, select one verified exit
   per country for at least two countries and enable **Assign sites by exit
   country**. Enter each country and exact domain on a separate line.
   Keep at least one site per country. Add a line such as
   `DIRECT own.invalid` for each exception. List subdomains separately.
2. Check the preview and confirm trust in the exits. Set the lifetime
   and check **Include DIRECT in this local subscription and every download
   from its link**. Choose **Create local subscription**. Check the names
   in every direct connection warning and confirm. Cancel to stop issuance.
3. For **Change lifetime**, re-enter just the DIRECT names, one per line
   in the original order, and confirm again. After an interruption,
   reselect all original exits and re-enter the entire mapping, including
   the DIRECT lines. Review the names again before replacing the link.
   For a different mapping or exit set, issue a new link and revoke the old one.

Every download rechecks the approved grant, exit countries and routes.
UDP and unlisted sites remain blocked. A failing proxy never triggers
DIRECT. Invitations, router exports, URI lists and Base64 do not support
these exceptions. Revocation cannot change an imported copy.

The [Desktop request example](../gateway/country-routes.ru.md#пример-локального-запроса)
uses `country_routes`. On `issue` and `restore-issue` with DIRECT, send
`confirm_direct: true`, `confirm_direct_subscription: true` and
`approved_direct` containing the exact lowercase names without trailing
dots in rule order. On `renew`, send those three fields again with the
grant ID, lifetime and regular confirmation. Omit the fields for profiles
without exceptions. Active subscription status shows `grant.direct_routed`
for these links and omits the names.

## Paid term and remaining local traffic

A successful refresh, including a conditional `304`, can return two optional numeric headers. The server
recalculates them on every GET from the exact selected accesses and the
current grant. It checks access identity and revocation again before sending
the response. Refused requests never receive these headers.

**`subscription-userinfo`** can include either or both of the following.

- `expire` gives the first instant after the earliest paid-through date in
  **My proxies**, in Unix seconds. A date includes the whole local calendar
  day. The field is omitted if any selected date is missing or cannot be
  converted. The device link has its own lifetime. Renewing a link does not
  extend paid access. The link can expire before the paid period ends.
- `upload`, `download` and `total` give measured bytes in each direction and
  the configured byte limit for [this device grant](../phone/device-usage.md). These
  three fields appear together only for an active measured policy with a
  positive limit and complete, verified sessions in its current accounting
  period. Unfinished sessions, overlapping periods, guest tests, missing
  readings and unverified counts cannot supply these fields. A new grant
  never inherits another device's meter.

**`X-PWB-Gateway-Remaining-Bytes`** gives a separate snapshot of the
[personal gateway allowance](../gateway/traffic-budget.md). Each selected login's
positive limit uses decimal MB minus bytes already charged in both
directions. The server adds the balances and applies any
[shared provider ceiling](../proxies/provider-budget.md) once per provider and store.
For example, balances of 2 MB and 3 MB under one remaining provider
allowance of 4 MB give `4000000`. A login with no individual limit can
still have a finite shared allowance. An unbounded group, unresolved
reservation or invalid counter makes the aggregate unavailable. In that
case the server omits this header. Zero means a known exhausted balance.

The individual balances are not transferable between exits. A subscription
client connecting directly to the exported proxies can bypass the local
gateway. These headers cannot establish a provider bill or enforce a cap on
that client's traffic. Some clients ignore custom headers.

## Check two devices using the same endpoint

Issue a separate single-access grant for each saved login. Assign the
[measured listener](../gateway/listener-usage.md) to the matching grant and give
each grant its own byte limit. After disconnect, request each local
subscription again. Only that grant’s settled transfers appear in its
directional counters. Each paid date follows the selected access, while
a provider budget can cap several accesses together.

The loopback test exercises two logins, separate paid terms, successful and
refused transfers, repeat reads and individual revocation. A grant identifies
the owner’s assignment of a listener. It does not identify a physical phone
or track traffic sent outside Workbench.

## When a subscription ends

The grant is revoked and the token is forgotten when authorization or
identity validation fails. Causes include revocation, expiry, a rotated password, a locked
vault, a deleted access, a check older than the pool limit and a store error.
Unlocking or re-checking afterwards does not restore it. Issue a new one.

Tokens are kept in memory only. `close()` and a closed desk revoke the
grants of the session. After a crash the grants stay active in the store until
they expire or are revoked, but a new `Subscriptions` never serves an earlier
token.

An in-process `revoke()` or `close()` can cancel a profile during preparation.
The server rechecks the local token, selected accesses and grant at the point
of delivery. A cancelled request gets an empty `404` and no delivery event.
If the HTTP reply has already been committed, revocation waits for the write
to finish or hit the socket timeout (five seconds per write). Vault
operations do not wait on the network write. Already committed replies cannot
be recalled. Concurrent `close()` calls wait for the same listener to stop.
Revoking an individual grant leaves the shared listener available until the
owner closes the session.

Sleep and wake close the preview listener and revoke its grants even if the
network tracker cannot read its clock. A failed transition blocks delivery
until a successful retry. Old links stay revoked.

## Limits

- Ordinary issues use plain HTTP on loopback. Only grants activated through a separate HTTPS invitation are served to a trusted local network. A copy already imported into a client can survive link revocation.
- The default is `profile-update-interval: 1` with a static `profile-title`. The optional usage headers above contain no labels, credentials or endpoint addresses. Access can expire before a client refreshes. The server checks authorization on every read.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
