# Pin device destinations to personal exits

[Инструкция на русском](country-routes.ru.md)

A rule with a country code pins a domain to one personal proxy. For example, a shop can go through an exit in Germany and news through an exit in the Netherlands. If a proxy fails, the rules do not switch the client to another exit or a direct connection.

## Confirm exit countries

1. Download DB-IP Country Lite under **Sources → Country database → Download / update**. The file is saved in the `geoip` subfolder of your [data folder](../program/guide.md).
2. Obtain an [independent range table](../proxies/purchase-history.md#cross-check-the-measured-exit-country) in UTF-8, `.csv` or `.csv.gz`. Each line has the first and last IP (inclusive) and a country code, for example `11.22.33.0,11.22.33.255,DE`. Overlapping ranges and copies of the first database are refused.
3. Close the app. Set the absolute path to the second database and start the [preview version (in Russian)](../development/vpn-preview.ru.md) with the same data folder. In this macOS and Linux example, replace both paths with your own.

   ```sh
   PROXY_WORKBENCH_EXIT_COUNTRY_CSV="$HOME/Geo/second-country.csv.gz" \
   PROXY_WORKBENCH_VPN_PREVIEW=1 \
   proxy-workbench --data ./preview-data
   ```

4. Under **Sources → My proxies**, enter an approved HTTPS service in **Site to check** that returns a single public IP as plain text or in the single `ip` or `origin` field of a JSON object (up to 4,096 bytes). Tick **Use this HTTPS target as an IP echo for local exit-country lookup** and click **Check selected**.
5. Under **Sources → VPN setup**, look for the **Verified exit country** label. This requires a successful check of the current access less than 15 minutes ago with both local country indexes agreeing on the same IP. Without the label, check both files and run the check again. A provider’s advertised country is insufficient.

## Choose countries in VPN setup

Select one verified personal exit per country (up to 30). Choose **Clash YAML** or **sing-box JSON**, then tick **Assign sites by exit country**. In **Country and site**, enter the approved domains, one per line.

```text
DE shop.invalid
NL news.invalid
DE static.shop.invalid
```

These example domains are fictional. Up to 256 distinct names are allowed. List subdomains separately. Use valid ASCII IDNA labels for international names. URLs, ports, IP literals, wildcards and duplicate normalized names are refused. Every selected country must be used in the list. The **Limit this device to specific sites** mode is separate and replaces country mode when ticked.

Confirm that you trust the selected exits and click **Check export formats**. Passwords are excluded by default. After ticking **Include passwords** and confirming, logins and passwords are visible to the recipient.

- **Save device profile** also works for a single country. Pass the file to your client. Even without passwords, proxy addresses and site names remain visible in it.
- **Create local subscription** requires at least two different countries, so it cannot be mistaken for a single-access port grant. Set a lifetime from 1 to 1,440 minutes and copy the link right away. It is served only on this computer via `127.0.0.1`, and the link field disappears after 1 minute.

Saved client files remain editable outside Workbench. The measurements describe the last check, without guaranteeing future location or system routing.

## Connect to your own sites directly

You can add a `DIRECT` exception to a device file or a local subscription. **The site will see the public IP of your current network.** Your home IP is used only while you are at home; when traveling, the client uses the network it is connected to. DNS requests may use your local network. Add only approved exact names. Workbench does not verify domain ownership.

1. Keep at least one line with a verified country. For a single site, add `DIRECT own.invalid` to **Country and site**.
2. If you need both the bare domain and `www.`, enter `own.invalid` in **Your domain without www**. Since 3.3.0 you can paste up to 128 comma-separated domains, for example `own.invalid, second.invalid`. Review the proposed names and click **Add domain and www to DIRECT**. Each domain adds two editable lines. Duplicate names, conflicts with an existing rule or exceeding the 256-rule limit leave the previous list unchanged.

   ```text
   DIRECT own.invalid
   DIRECT www.own.invalid
   ```

3. Check every assignment in **Review site routes**. Remove any line you do not want. Other subdomains are not included. The combined limit for all routes is 256 names.
4. Confirm trust in the exits. For a file, click **Check export formats** or **Save device profile**. For a subscription, you need at least two different verified countries in addition to `DIRECT`. Set the lifetime, tick **Include DIRECT in this local subscription and every download from its link**, and click **Create local subscription**.
5. Review the names in the separate direct-connection warning. A long list is split into several dialogs; confirm each one. Canceling creates no file or link. Consent for checking formats or exporting a file does not carry over to a subscription.

Every download from the link receives the same exceptions. To renew, find the subscription by the last 8 characters of its ID, enter the lifetime, and re-enter only the domains from `DIRECT` lines in their original order, one per line, without the word `DIRECT`. Click **Change lifetime · \<8 chars\>** and confirm the list again. If the names or their order differ, the lifetime does not change. To change the list or exits, create a new subscription and revoke the old one.

Exceptions take effect after the profile is imported into the client. They do not change earlier profiles and do not enable direct fallback when a proxy fails. UDP and unlisted destinations remain blocked. Remove `DIRECT` lines before creating an invitation or exporting to a router.

## Country DIRECT presets

**Since 3.3.0.** In this panel, a country code groups your own sites. In **Country and site**, the same code denotes a verified exit country. For example, to route a shop through Germany and a bank site through your home network:

1. Select a verified DE exit and enter `DE shop.invalid` in **Country and site**. For a subscription, select another verified exit such as NL and add `NL news.invalid`.
2. Open **Country DIRECT presets**. Paste up to 256 distinct names into **Local list of approved sites**, one per line. You may place a country code from Workbench’s list before a domain.

   ```text
   PL bank.invalid
   PL login.bank.invalid
   DE other.invalid
   ```

3. In **Destination country**, choose **PL · Poland**. The two names from the example appear. Tick only `bank.invalid` and click **Add checked sites to DIRECT**.
4. Check **Review site routes**. `shop.invalid` shows DE and the selected exit, while `bank.invalid` shows DIRECT. `login.bank.invalid` and `other.invalid` stay in the local list. Only the routes in the main field are sent to Desktop.
5. Check formats and save a profile or create a local subscription as described above. Check every name in each warning before confirming. After changing the list, confirm trust in the exits again.

For a name without a code, the group is inferred from the last label, for example `.pl` → PL, `.de` → DE, `.uk` → GB. An explicit code before the name takes precedence. For generic zones such as `.com`, add the code yourself. Grouping happens in the browser without DNS lookups or server-location checks. It does not include all sites in a zone, subdomains or IP ranges. If a name is already in the routes or adding it would exceed the 256-rule limit, the entire previous route list stays unchanged.

### Save and reopen a draft

Under **Country DIRECT presets**, click **Save route draft** and confirm saving `vpn-routes.txt` in a private location. It stores the current rules in plain text under `[routes]` and the **entire** local list with country codes under `[sites]`, including unchecked names. The draft contains no selected proxies, passwords, consents or links. Saving a draft does not deliver a profile to a client.

The next time you open Desktop, enable **Assign sites by exit country → Country DIRECT presets** and choose the file in **Open route draft**. If the form already contains data, confirm replacement. Canceling or loading an invalid file keeps the existing lists unchanged. Review the restored routes, select exits with fresh checks again, and confirm the operation. Opening a draft does not update existing subscriptions.

## If delivery stops

During download and renewal, Workbench re-checks the saved data without running a new measurement. If a check expires, the country of any exit changes, or both databases no longer agree on it, delivery stops. Renewing a link does not extend a check. After an HTTP 404 refusal, re-check the exits and create a new subscription.

After sleep or a network change, click **Review interrupted subscriptions**. Select all original accesses, re-enter exactly the original pairs in their original order (including any `DIRECT` lines), and confirm the selection. A country swap between the original access IDs also invalidates the old binding. Click **Create replacement link**, confirm any direct connections again, and replace the link in your client. If recovery is unavailable, create a new subscription. **Revoke · \<8 chars\>** stops future downloads while leaving previously downloaded files on the device.

## Render a private profile

Use this offline renderer after the owner has selected and approved the personal exits for each country. The caller must check the current country observation, eligibility and access revision for every exit before export. An exit ID alone cannot establish location or ownership. The renderer does no country lookup and sends no traffic.

Pass the current [approved exits](../development/vpn-foundation.md) and an ordered list of `(domain, exit.id)` pairs. In this example the caller has chosen two exits and assigned three synthetic destinations. (The former import name `proxy_workbench.vpn_country_routes` also works via the compatibility loader.)

```python
from proxy_workbench.vpn.country_routes import render

first, second = pool.resolve()
routes = [
    ("reports.invalid", first.id),
    ("media.invalid", second.id),
    ("payments.invalid", first.id),
]
profile = render("clash", [first, second], routes)
private_bytes = profile.to_bytes()
```

Choose `clash` for JSON compatible with YAML or `sing-box` for a JSON fragment with rule actions. Both use the same [device export](../vpn/vpn-devices.md) rules for HTTPS certificate verification and credentials. Only the two explicit boolean arguments `include_credentials=True, confirm=True` include readable logins and passwords. The profile always contains private destinations, proxy addresses and exit tags. Keep the bytes out of status reports and logs.

## What the rules enforce

1. Reject UDP first, including UDP to a listed destination.
2. Match each complete DNS name in the supplied order. A match routes to the exact `exit-<id>` tag (or `DIRECT` when explicitly approved). The same exit can serve multiple destinations.
3. Reject unmatched traffic, including unlisted subdomains and IP-only destinations. There is no selector, direct fallback or backup exit.

Supply 1–30 distinct owner-approved exits. Each must appear in at least one route. All 1–256 routes must reference a supplied exit (or `DIRECT` with matching `approved_direct`). Use exact ASCII names with at least two labels. Names are lowercased and one final dot is removed. Use valid ASCII IDNA labels for international names. Duplicate normalized names, wildcards, URLs, ports, IP literals, CIDR ranges and unknown exit IDs refuse the whole profile. Never retry a refusal with an unrestricted export.

The receiving client must preserve the rules and provide the original destination name. Importing the profile cannot establish UDP capability, DNS isolation, actual egress country or protection of the operating system. These exports do not install a tunnel, change DNS settings or configure automatic downloads. Replace a profile when an approval or country observation changes.

## Local API request example

In an authenticated panel session, send `POST /api/personal/vpn-preview` with JSON. Replace the fictional `id`, `revision` and `storage` values with the matching entries from `candidates` in the response to `{"action":"status"}`. Check `verified_country`. If `delivery.revision` is not `null`, also pass it in the `delivery_revision` field.

```json
{
  "action": "country-export",
  "format": "clash",
  "selection": [
    {"id": "acc_111111111111111111111111", "revision": 1, "storage": "session"},
    {"id": "acc_222222222222222222222222", "revision": 1, "storage": "session"}
  ],
  "country_routes": [
    {"domain": "shop.invalid", "country": "DE"},
    {"domain": "news.invalid", "country": "NL"}
  ],
  "confirm": true,
  "include_credentials": false,
  "confirm_credentials": false
}
```

The response contains `filename` and the profile text in `content`. Save `content` in a private location. For a subscription, change `action` to `issue` and add `"minutes": 15`.

For direct connections in `country-export` or `formats`, add `{"domain":"own.invalid","country":"DIRECT"}` to `country_routes`. After reviewing the names and the consequences of connecting directly, pass `"confirm_direct": true` and `"approved_direct": ["own.invalid"]` at the top level. List every direct destination in rule order, in lowercase without a trailing dot. If the list differs, the whole request is refused. Omit both fields when there are no direct destinations. For `formats`, omit `format`.

For `issue` and `restore-issue` with exceptions, also pass `"confirm_direct_subscription": true` together with `confirm_direct` and `approved_direct`. For `renew`, pass those same three fields after fresh consent, without `country_routes`. Omit all three fields when there are no exceptions. In an active subscription’s status, `grant.direct_routed` shows that direct destinations are present; the names themselves are not returned.

### Add several own domains with www

In the local API, `domains_with_www` applies the “domain and www” preset to several of your sites at once. In the `country-export` request above, replace `country_routes` and add the two consent fields as shown below. Check every name in `approved_direct` before sending. Connections to any of these four names expose your network’s public IP.

```json
{
  "country_routes": [
    {"domain": "shop.invalid", "country": "DE"},
    {"country": "DIRECT", "domains_with_www": ["own.invalid", "second.invalid"]},
    {"domain": "news.invalid", "country": "NL"}
  ],
  "confirm_direct": true,
  "approved_direct": ["own.invalid", "www.own.invalid", "second.invalid", "www.second.invalid"]
}
```

For each item in the non-empty list, enter the domain without the `www.` prefix. Workbench inserts the bare domain first and then its `www.` variant in place of the object. Other subdomains are not included. If one of the two names should go through a proxy, specify both rules separately. Duplicate names, conflicts with another rule or exceeding 256 total names after expansion cancels the whole request.

The preset is also available for `formats`, `issue` and `restore-issue`. Subscriptions still require `confirm_direct_subscription`. On renewal, repeat the full `approved_direct` list without `country_routes`. On restore, you can replace the preset with individual lines for the same destinations in the same order.

## How rule execution was checked in Mihomo

In a local macOS test, Mihomo 1.19.35 loaded the original **Clash YAML** file from a `country-export` response. To run it, the test added a temporary password-protected listener on `127.0.0.1`, a local hosts table and logging settings. TUN, the DNS server and geodata updates were disabled. Rules and the proxy list were unchanged. A sandbox allowed outbound connections only to three local servers.

All names pointed to the same reachable address and port. Three distinct replies and the Mihomo log confirmed that `shop.invalid` used the first personal proxy (DE), `news.invalid` used the second (NL) and `own.invalid` went directly. An unknown name, the subdomains `sub.own.invalid` and `sub.shop.invalid`, and an IP-only request received `REJECT`. When the first proxy refused the connection, the client returned an error without falling back to the second proxy or DIRECT.

The DE and NL labels in this test are synthetic. The check covers HTTP over TCP. It does not establish the real exit country or home public IP, and it does not check sing-box, UDP or external DNS.

To repeat the check in the project test environment on macOS, pass the path to the local Mihomo archive for your architecture from `proxy_workbench/vpn-cores.json`.

```sh
PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE="/path/to/mihomo-darwin-arm64-v1.19.36.gz" \
python3 -m unittest -v tests.vpn.test_country_live198
```

### Checking presets in Desktop, Mihomo and sing-box

In a separate test, Chrome opened **Country DIRECT presets** and ticked two of the three names in the RU group. For Mihomo 1.19.35 and sing-box 1.14.9, the bytes of the downloaded profile matched two downloads from the corresponding local subscription. Both pairs matched. After the confirmed exit country changed from DE to FR, the old link stopped serving the profile.

Both clients accepted the original files. For the run, the test added a temporary password-protected listener and local name resolution. Rules and exits were unchanged. All addresses in the check shared one local port. Two different proxies and the direct server returned distinct marker replies. Both ticked sites connected directly. The unticked name from RU, the site from the other group, an unknown name, two subdomains and an IP-only request were refused. When the DE proxy refused, no new requests reached the other servers.

The test uses synthetic country labels and HTTP over TCP in isolation on macOS. To repeat it with local clients and Chrome, pass the path to the Mihomo archive, the path to sing-box and the verified checksum of that exact executable.

```sh
PROXY_WORKBENCH_TEST_CHROME=1 \
PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE="/path/to/mihomo-darwin-arm64-v1.19.36.gz" \
PROXY_WORKBENCH_TEST_SING_BOX="/path/to/sing-box" \
PROXY_WORKBENCH_TEST_SING_BOX_VERSION=1.14.11 \
PROXY_WORKBENCH_TEST_SING_BOX_SHA256="<SHA-256>" \
python3 -m unittest -v tests.project.test_country323 tests.vpn.test_country323_live
```

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
