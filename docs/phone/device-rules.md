# Which sites to allow for a device

[Русский](device-rules.ru.md)

In **VPN setup**, you can issue different site lists to two devices even for the same personal proxy. Create a separate subscription for each device so you can revoke one while keeping the other.

**The file takes effect in a client that loads the profile and honors its rules.** To have Workbench itself check requests, separately [assign the grant to a personal port](#how-to-assign-a-grant-to-a-port). Issuing a file or link does not turn on a system VPN or change device routes.

## How to prepare a profile

1. Open **Sources** (in Simple mode, expand **More settings**), open **My proxies**, add or unlock your personal proxies, and run a check (the successful check must be less than 15 minutes old). On the same **Sources** tab, if **VPN setup** is not shown yet, click **Show VPN setup for this session** in the desktop app (save any unsaved edits first and confirm the reload; in `proxy-workbench web`, start with `--vpn-preview`), then click **VPN setup**. See the [preview panel](../development/vpn-preview.ru.md) (in Russian). Select 1 to 30 checked exits. To bind a port, select exactly one entry.
2. Under **Device profile format**, choose **sing-box JSON** or **Clash YAML** and enable **Limit this device to specific sites**. In **Allowed sites**, enter 1 to 256 full domain names, one per line. For example, for a site and a separate account sign-in host, you can enter two names.

   ```text
   portal.example.test
   login.example.test
   ```

3. Review the list and confirm **I trust these personal proxies for this operation.** After changing the site list or format, confirm trust again (**Include passwords** is also cleared). Including usernames and passwords requires checking **Include passwords** and confirming its separate warning dialog.
4. For a subscription, set **Lifetime in minutes** (default 15, range 1 to 1440). Click **Save device profile** or **Create local subscription**, and confirm the warning dialog. For a subscription, copy the link immediately: it disappears from the screen after 60 seconds and is not shown again. It works on the same computer over `127.0.0.1`. On a phone, that address points to the phone itself.

Matching is exact. For example, allowing `portal.example.test` does not cover `img.portal.example.test`. If images or sign-in use another domain, verify it and add it on a separate line. For internationalized names, use valid ASCII IDNA form. Do not enter a scheme, path, port, IP address, subnet, or wildcard pattern.

Both profiles reject UDP. Allowed destinations go through the `Personal` group; all others are rejected. If a client sends only an IP address, a domain rule will not match. **Link lists and Base64 do not carry rules.** Checking export formats does not confirm that a client enforced the restrictions. The site names are present in the profile itself. Keep both the profile and the subscription link private.

**Check export formats** checks the contents of each profile with the current rules. Before issuing, the application verifies route order, blocking of UDP and unlisted destinations, exit selection, ports, and TLS settings. The report does not include the addresses themselves. This check does not replace verifying the client on the device.

On the first issue with rules, the application upgrades a version 1 local grant store to schema version 2. Existing unrestricted grants are preserved. Version 1 does not support the new rules. Use the updated application for all processes sharing the same data directory. The store retains the rules themselves, while the in-memory recovery journal stores only a digest. Do not publish the data directory.

## How to test issuance via the local API

Use an authenticated Desktop session with **VPN setup** enabled for the session (otherwise the endpoint returns HTTP 404 with `unavailable`). Send JSON to `POST /api/personal/vpn-preview` with the `X-Workbench-Token` session header. The examples use placeholder identifiers. Do not pass the session token in the request body or in URLs.

First send `{"action":"status"}`. From each chosen entry in `candidates`, copy only `id`, `revision`, and `storage` into `selection`. Between 1 and 30 distinct entries are allowed. If `delivery.revision` is not `null`, include it in the issue or export request as `delivery_revision`. The following examples assume an initial value of `null`.

### Issue a subscription

```json
{
  "action": "issue",
  "selection": [{"id": "acc_000000000000000000000000", "revision": 1, "storage": "session"}],
  "format": "sing-box",
  "minutes": 60,
  "confirm": true,
  "include_credentials": false,
  "confirm_credentials": false,
  "destination_policy": {
    "schema": 1,
    "rules": [
      {"match": "portal.example.test", "action": "allow"},
      {"match": "login.example.test", "action": "allow"}
    ]
  }
}
```

The lifetime `minutes` is an integer from 1 to 1440. On success, the response contains `grant` and a one-time `url` field. Save `grant.id` to manage the grant. The link contains a secret and will not appear again in status responses.

### Export a file

```json
{
  "action": "export",
  "selection": [{"id": "acc_000000000000000000000000", "revision": 1, "storage": "session"}],
  "format": "clash",
  "confirm": true,
  "include_credentials": false,
  "confirm_credentials": false,
  "destination_policy": {
    "schema": 1,
    "rules": [
      {"match": "portal.example.test", "action": "allow"},
      {"match": "login.example.test", "action": "allow"}
    ]
  }
}
```

The response contains `filename` and the `content` text. The `export` action does not create a grant. The `minutes` field is not allowed here. Both actions support both formats. To include passwords, both credential flags must be `true`.

The API accepts up to 256 rules with `allow` and `block` actions. Duplicate names after normalization are rejected. Rule order is preserved and must match the original order during recovery. **If you omit** `destination_policy`, no restriction from this list is applied. **If you pass** `{"schema":1,"rules":[]}`, all destinations are refused. Passing `null` in the request is not allowed.

### Check the result and restore a subscription

Send `{"action":"status"}` again and find the issued `grant.id` in `devices.served`. Each entry includes `kind`, the `credentials` flag indicating whether passwords are included, `device_name`, and the `grant` object. For a restricted grant, `grant.destination_restricted` is `true`; for an unrestricted grant, this field is omitted. `grant` also shows the state, `expires_at` lifetime, `selection`, and usage and renewal counters. Status does not reveal the site list or the subscription token.

The `devices.listening` and `devices.port` fields refer to the subscription server. The client fetches the profile through this port. Forwarding traffic through a personal gateway requires a separate start.

Renewal preserves the rules. To change them, revoke the old subscription and issue a new one. Revocation does not delete a file that was already downloaded and does not change copied passwords.

After an interruption, check `restore.has_pending`. If an entry can be restored, **enter the same names in the same order and confirm trust again**. The recovery journal stores only a digest of the list; the original names cannot be recovered from it. The UI restore form only accepts non-empty `allow` lists, so grants issued via the API with `block` rules or `rules: []` must be restored via the API (`restore-issue`).

Via the API, send `{"action":"restore-status"}`. Pick an entry in `entries` with `can_resume: true`. In the issue request, change the action to `restore-issue` and add `entry_id` and the one-time `restore_revision` from that entry. Use the current `delivery.revision` as described above. The selection must be a subset of `resumable_selection`. Keep the format and original rules, do not increase the lifetime, and do not add passwords if they were not previously included. You will receive a new link; the old one will not become active again. See the [recovery guide](../vpn/vpn-wake.md) for details.

## How to assign a grant to a port

For a grant issued for **that single proxy alone**, make sure the proxy is unlocked, has a login and password, is not quarantined or over its traffic limit, and has a successful check less than 15 minutes old, then configure [traffic accounting](device-usage.md) with source `measured` for the issued `grant.id`. In **Sources → My proxies**, select that same access, enable **Use a device grant for this port**, select the grant in **Choose a device grant**, click **Start private gateway**, and confirm the dialog. The equivalent API request is an authenticated `POST /api/personal/connect`.

```json
{
  "ids": ["acc_000000000000000000000000"],
  "device_id": "grt_000000000000000000000000",
  "confirm": true
}
```

Put the **grant ID** from `grant.id` into `device_id`. The subscription token does not work here. The port reads the rules from the grant and checks HTTP, CONNECT, and SOCKS5 destinations. The connect request cannot override the rules. The local blocklist and traffic limits continue to apply.

All clients using this port share the same rules and counters. Workbench does not identify physical devices. Do not share one personal gateway port between different devices or grants. **My proxies** runs one personal gateway at a time, so click **Stop private gateway** before starting another. Direct connections to an exported proxy bypass this enforcement. When a grant is revoked or expires, the port closes and active transfers are interrupted. To finalize accounting, stop the personal gateway. Issuing a new grant does not restart the old port. See [binding and stopping a port](../gateway/listener-usage.md).

## If an operation is rejected

| Code | What to check |
| --- | --- |
| `invalid_policy` | Format, exact names, duplicates, and order during recovery. Do not remove rules just to retry. |
| `invalid_selection`, `selection_changed` | Refresh the access list and check the selection and revisions. |
| `confirmation_required` | Confirm trust and separately allow credential inclusion if needed. |
| `preview_expired`, `confirmation_stale` | Request status or restore status again and reconfirm the operation. |
| `device_denied` | Check the single access, grant, storage, accounting, and remaining limit for the port. (`POST /api/personal/connect` can also return `budget_exhausted` when the limit is reached, `busy` when a session is already open, or `check_first` when the proxy is unchecked, has no login/password, or is quarantined.) |

For more details, see [client formats](../vpn/vpn-devices.md), [grant issuance and revocation rules](../vpn/vpn-grants.md), and [local subscription terms](../vpn/vpn-subscription.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
