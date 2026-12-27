# OpenClash, HomeProxy, Passwall2 and Podkop exports for OpenWrt

OpenClash is the default target for a Mihomo rule-mode profile. HomeProxy
and [Passwall2](#save-passwall2-links-directly-from-vpn-setup) accept node lists.
[Podkop](#save-a-podkop-outbound-directly-from-vpn-setup) takes one sing-box outbound.
VPN setup and the CLI support all four formats. The CLI can also update
an approved local file for any of them. You can optionally
[serve the ranked result to one router over private HTTPS](#serve-one-router-over-https).
The command never installs a profile, changes router settings or contacts a proxy.

All four formats can [follow fresh personal checks](#follow-my-proxies-without-re-exporting-checks)
from the local index. For Podkop you can also [validate the outbound in a pinned
sing-box](#check-the-podkop-outbound-with-sing-box). Without that option
Workbench checks file structure only. Separate [offline import tests](#offline-import-tests)
exercise upstream parsers with synthetic data. They do not validate firmware
or connect to a proxy.

## Follow My proxies without re-exporting checks

Use this CLI workflow to update one local file whenever another approved
exit ranks higher. **My proxies** supplies the measurements. The watcher
only reads them. It does not schedule checks or connect to a proxy.

For [OpenClash](#follow-personal-checks-with-openclash), keep the complete
Clash profile with its rules. For Podkop, HomeProxy and Passwall2 use
the links workflow below.

1. In **My proxies**, use 1–30 HTTP, HTTPS or SOCKS5 accesses you own in
   **system storage**, each without a username or password. Check them
   with the same profile. Each address, protocol and port must identify
   exactly one personal access. Removing a password from a link cannot
   turn an authenticated access into an eligible one. For shared endpoints,
   logins, session entries or an encrypted file use the
   [links and checks.json workflow](#choose-the-best-measured-nodes).
2. Save **all** approved links once in a private folder as `personal-device.txt`.
   Use canonical personal links or the complete numbered HomeProxy export.
   For Podkop and Passwall2, a complete numbered Passwall2 export works too.
   Keep the file unchanged. Use this method only if you handle routing, DNS,
   UDP rejection, LAN and IPv6 separately and need no policy from the source.
3. Locate `personal.sqlite3` in your Workbench data directory. Use the actual
   local index so new checks appear. On POSIX keep the data and output
   folders private (mode `0700`) and input files at `0600`. On Windows
   restrict access to your account. Replace the sample path below and
   preview a **new** destination. To require a local sing-box check, add
   [both client options](#check-the-podkop-outbound-with-sing-box) from
   this step onward.

```sh
proxy-workbench router-profile --target podkop --input-format links \
  --input personal-device.txt --personal-checks /path/to/data/personal.sqlite3 \
  --output podkop.json --confirm-owner --confirm-nodes-only --preview-refresh
```

4. Review the selected and omitted positions, byte size, policy omissions
   and `"check_source": "personal"`. Within 120 seconds repeat the command
   with `--enable-refresh --confirm-preview CODE` in place of
   `--preview-refresh`. Replace `CODE` with the returned `preview_token`.
   A new check during review requires a new preview.
5. Start the watcher. Keep the same options. For a list of the two best
   nodes instead, use `--target passwall2 --max-exits 2 --output best.txt`
   or `--target homeproxy --max-exits 2 --output best.txt` throughout
   steps 3–5, replacing the Podkop target and destination.

```sh
proxy-workbench router-profile --target podkop --input-format links \
  --input personal-device.txt --personal-checks /path/to/data/personal.sqlite3 \
  --output podkop.json --confirm-owner --confirm-nodes-only --refresh --watch 60
```

6. Repeat the checks in **My proxies** with the same profile. For example,
   if the second of three candidates now ranks first, the next poll reports
   `updated` and `"included_positions": [1]` for Podkop. No new links or
   measurements export is needed. Identical output reports `unchanged`.
   Review the result before manually importing it on the router.
7. Press Ctrl+C to stop watching. To withdraw the 30-day approval, run
   the following command with the approved target and paths. Revocation
   works even if the personal database or client is unavailable.

```sh
proxy-workbench router-profile --target podkop --input personal-device.txt \
  --output podkop.json --confirm-owner --revoke-refresh
```

For all four formats the approval covers the exact input file contents,
database identity, access IDs and revisions, check profile and options.
Workbench opens the index read-only and never opens the password store.
Each candidate, including omitted ones, needs a successful check less
than 15 minutes old. A blocked, expired,
over-limit, missing or ambiguous access stops the watcher. So do stale
checks, an edited output or a client validation failure. On refusal the
command exits with code 2 and preserves the existing file. After a temporary
failure, refresh the checks or fix the cause and restart the watcher. Changed
accounts, profile, client or selection require a fresh approval at a new
destination.

### Follow personal checks with OpenClash

1. In **My proxies**, check 1–30 HTTP, HTTPS or SOCKS5 accesses you own
   with the same profile. Use **system storage** and a unique access per
   protocol, address and port. Each must be anonymous. This workflow
   rejects SOCKS5h, embedded credentials and profiles exported from
   authenticated accounts even when credentials were omitted.
2. In **VPN setup**, save the complete Workbench Clash profile as
   `personal-device.yaml`. Keep all candidates and the intended site rules.
   Leave the file unchanged. Follow the private folder and file permissions
   in step 3 above. Preview a new destination, for example to keep the best
   two exits of a larger manual selector.

```sh
proxy-workbench router-profile --target openclash --input personal-device.yaml \
  --personal-checks /path/to/data/personal.sqlite3 --output openclash.yaml \
  --max-exits 2 --confirm-owner --preview-refresh
```

3. Review the byte count, `"check_source": "personal"`, `"rules_exported": true`
   and the included and omitted positions, numbered from zero in the input
   profile. Within 120 seconds repeat the command with
   `--enable-refresh --confirm-preview CODE` in place of `--preview-refresh`.
   Use the returned `preview_token` for `CODE`. New checks during review
   require a new preview.
4. Repeat the command with `--refresh --watch 60` in place of
   `--preview-refresh`. After fresh checks in **My proxies**, the next poll
   selects the highest-ranked exits that fit. The selector keeps canonical
   identifier order. A changed set reports `updated`. An unchanged file
   reports `unchanged`. Check the file before manually importing it.
5. Press Ctrl+C to stop watching. To withdraw the 30-day approval, run
   the command below. A running watcher stops on its next poll. The last
   exported file stays in place.

```sh
proxy-workbench router-profile --target openclash --input personal-device.yaml \
  --output openclash.yaml --confirm-owner --revoke-refresh
```

The [limits and rule protections](#how-openclash-command-line-limits-apply)
still apply. Exact site-to-exit assignments stay pinned and must all fit.
If a new ranking would change the approved exit count because of the byte
limit, the command refuses the update. A different profile, even a subset
of the original, needs new approval. The separate local subscription
workflow below allows subsets and does not read personal checks.

## Serve one router over HTTPS

This separate foreground command serves one already approved, password-free
selection from **My proxies**. The private subscription is read-only. Each
successful request ranks the latest checks in memory, leaving the original
output file unchanged. Run the normal watcher separately if the local file
also needs to change. A router can use the URL only while the command runs.

1. Complete [the personal approval](#follow-my-proxies-without-re-exporting-checks)
   through `--enable-refresh`. For [OpenClash](#follow-personal-checks-with-openclash),
   use the complete Clash input and preserve its policy. For other formats,
   use links and confirm the omitted routing policy. The serving command
   cannot invoke a local executable. If a Podkop approval requires a pinned
   client check, keep using that local workflow.
2. On the Workbench host, set the five [private TLS settings](../vpn/vpn-share-tls.md).
   Use an existing certificate valid for the host's private IPv4 address.
   The router must trust its issuer. For example, with Workbench at
   `192.168.40.2`, restrict clients to `192.168.40.3/32` for a router at
   `192.168.40.3`. Use a stable address. Keep the port private and do not
   forward it from the internet. On Windows see [file permissions](../vpn/vpn-share-tls.md#windows-setup).
3. Use the same input, target, private index, output and limits as for
   approval. Replace `--refresh` or `--enable-refresh --confirm-preview CODE`
   with the following three options. Choose a **new directory** under a
   private local folder. A HomeProxy example for the two best nodes is

```sh
proxy-workbench router-profile --target homeproxy --input-format links \
  --input personal-device.txt --personal-checks /path/to/data/personal.sqlite3 \
  --output best.txt --max-exits 2 --confirm-owner --confirm-nodes-only \
  --serve-https ./router-access --confirm-router-ip 192.168.40.3 --serve-seconds 3600
```

4. After `subscription_ready`, transfer the URL in
   `router-access/subscription.txt` privately to the approved router.
   Anyone with this URL and access from that address can read the profile.
   Do not paste it in logs or use a public subscription converter. Use a
   client that verifies HTTPS. OpenClash receives YAML, HomeProxy and
   Passwall2 receive the approved links, and Podkop receives one sing-box
   outbound in JSON. For HomeProxy and Passwall2, download the text over
   verified HTTPS and use the manual link import instructions below. A
   subscription downloader may expect a different format or skip certificate
   checks. The command cannot install or activate the result.
5. Press Ctrl+C to stop serving. Moving the link file or using the existing
   `--revoke-refresh` command with the original input and output also stops
   delivery. Idle sessions check for revocation every two seconds. A new
   run needs a fresh directory and generates a new token. Stopping delivery
   does not invalidate a downloaded copy on the router.

The duration must be 30–86,400 seconds. The underlying approval may end
earlier. Keep measurements current on the host. A GET, including one with
an ETag, requires every candidate to have a successful, comparable check
less than 15 minutes old. The server never schedules those checks. An
expired result, changed selection, modified link, conflicting local file
or revoked approval blocks delivery. Review the reason, then start a new
session after correcting it. For overlapping requests or a busy file,
honor `Retry-After`. One read may start each second. No earlier file is
served on a failed check.

[Loopback tests](../../tests/network/test_router_https196.py) use a temporary CA,
a verified TLS connection and simulated LAN addresses. They received all
four payloads, selected a new winner and exercised conditional GET and
revocation. Mihomo 1.19.35 accepted the delivered OpenClash file. Sing-box
1.14.9 accepted the delivered Podkop outbound with a local tag.

## Offline import tests

The [manual import tests](../../tests/vpn/devices/test_router_accept198.py) pass both CLI
files and the bytes downloaded over loopback HTTPS to the upstream importers.
They check the nodes before and after a ranking change, including the label,
host, port, protocol and TLS flags. Private file cases also check escaped
credentials, IPv4 and IPv6. No test supplies real accounts or activates a node.

HomeProxy runs its share-link parser and import button handler in Node.js.
Passwall2 runs its Lua `add` command with sing-box and Xray availability
simulated separately. The tests capture UCI writes in memory. They simulate
the UI, firmware services and native IP checks for the sample addresses.
They run without the optional Lua YAML converter module.

To reproduce on macOS or Linux with network isolation available, put trusted
`node` and `lua5.1` executables on PATH. Save the following upstream files
by basename in one private directory outside the checkout.

- HomeProxy [node.js](https://github.com/immortalwrt/homeproxy/blob/fadaa676104f59ff6ace480a780a258d846d0aec/htdocs/luci-static/resources/view/homeproxy/node.js)
- Passwall2 [api.lua](https://github.com/Openwrt-Passwall/openwrt-passwall2/blob/16297c037ff35ef8e3e2295aafeb33276234c383/luci-app-passwall2/luasrc/passwall2/api.lua),
  [subscribe.lua](https://github.com/Openwrt-Passwall/openwrt-passwall2/blob/16297c037ff35ef8e3e2295aafeb33276234c383/luci-app-passwall2/root/usr/share/passwall2/subscribe.lua)
  and [clash_subconverter.lua](https://github.com/Openwrt-Passwall/openwrt-passwall2/blob/16297c037ff35ef8e3e2295aafeb33276234c383/luci-app-passwall2/root/usr/share/passwall2/clash_subconverter.lua)
- LuCI [datatypes.lua](https://github.com/openwrt/luci/blob/eaef67d4d58af31a11921c70f887b542a2b7654e/modules/luci-compat/luasrc/cbi/datatypes.lua)

```sh
PROXY_WORKBENCH_TEST_ROUTER_SOURCES=/path/to/private/sources \
  python -m unittest -v tests.vpn.devices.test_router_accept198
```

The test checks SHA-256 digests before running either importer in a fresh
temporary directory without network access. Without the source directory
setting, only the Workbench address checks run in this module.

## Check the Podkop outbound with sing-box

For either Podkop workflow, add these options to the preview, confirmation
and each refresh. Supply the exact release, absolute executable path and
trusted SHA-256 digest of your own local sing-box binary.

```sh
--check-client sing-box@1.12.0 /absolute/path/to/sing-box SHA256 --confirm-client-check
```

Workbench verifies the digest and exact version in network isolation
on supported macOS or Linux systems. It runs `sing-box check` with the
selected outbound in a temporary configuration, adding a temporary tag
as Podkop would. The saved JSON stays tag-free. The executable sees the
selected credentials if you explicitly included them. Use a trusted client.

Look for `"status": "passed"` and the installed version under `client_check`.
An unavailable sandbox, digest or version mismatch, timeout or rejected
configuration stops publication. Once approved, the check cannot be
dropped or switched to a different executable on refresh. This check covers
the outbound only. Review Podkop routing and firmware compatibility separately.

## Save a Podkop outbound directly from VPN setup

1. In **My proxies**, check your own HTTP, HTTPS or SOCKS5 accesses with
   one profile. In **VPN setup**, select 1–30 of them. Open **Router export**
   and select **Podkop · Outbound Config** under **Router format**.
2. Keep any required site restrictions, country assignments, application
   rules or device traffic limit in a compatible profile. Each blocks
   Podkop export. Workbench also refuses SOCKS5h and accounts that would
   become identical after removing credentials, even among omitted entries.
3. Set the byte limit (default 65,536, maximum 262,144). Confirm ownership
   and that you will configure routing, DNS, UDP blocking, LAN access and
   IPv6 separately on the router. To save a readable login and password,
   select **Include passwords** in the router section and confirm the warning.
4. Choose **Preview Podkop outbound**. Check the selected and omitted
   entries, file size, missing policies and credential counts. The preview
   does not expose the address, login or password. Changing the selection
   or options, withdrawing consent or choosing **Cancel preview** clears it.
5. Confirm the review and choose **Save Podkop JSON** within two minutes.
   Workbench checks the entire selection again, including omitted entries,
   and allows one save. Choose a new empty file named `podkop.json` in a
   private folder. Browsers without a save picker can download a file
   without credentials after a warning. Check the file permissions.
6. On your router, follow [step 4 of the CLI guide](#prepare-a-podkop-outbound-from-the-cli).
   Enter any omitted login and password privately. Saving the JSON grants
   no update permission.

**How Workbench chooses one outbound.** Even for one entry, the latest
personal check must be unambiguous, successful and less than 15 minutes
old. Every candidate needs comparable results from the same profile.
Workbench prefers higher success rate, then lower average latency, more
checks, newer results and finally selection order. If the best outbound
exceeds the byte limit, saving stops. To refresh from local files later,
use [the CLI workflow](#prepare-a-podkop-outbound-from-the-cli) with a
complete links export and its matching measurements or
[follow the personal index](#follow-my-proxies-without-re-exporting-checks).
The Desktop Podkop export writes only the selected outbound.

## Prepare a Podkop outbound from the CLI

Podkop's [Proxy → Outbound Config](https://podkop.net/docs/sections/)
field accepts [one sing-box outbound](https://podkop.net/docs/own-outbound/).
Workbench writes a single JSON object per file. Podkop
[assigns the section tag](https://github.com/itdoginfo/podkop/blob/main/podkop/files/usr/lib/sing_box_config_facade.sh#L1488-L1499).
Both export paths support [HTTP CONNECT](https://sing-box.sagernet.org/configuration/outbound/http/)
including HTTPS with certificate verification, and
[SOCKS5](https://sing-box.sagernet.org/configuration/outbound/socks/) with
`network` set to `tcp`.

1. Save a fresh personal links export for **one** reviewed access you own.
   Use a private folder and a new destination. On POSIX use mode `0700` for
   the folder and `0600` for input files. On Windows restrict access to
   your account. Without measurements the input must have been saved
   less than 15 minutes ago.
2. Proceed only if you manage routing, DNS, UDP rejection, LAN access
   and IPv6 separately. A TCP outbound alone cannot enforce those rules.
   If you depend on site, country, application or other device restrictions,
   keep a full profile in a compatible client. Preview the export.

```sh
proxy-workbench router-profile --target podkop --input-format links \
  --input personal-device.txt --output podkop.json \
  --confirm-owner --confirm-nodes-only --preview
```

3. Check the selected and omitted positions (starting at zero), file size,
   omitted policies and credential counts. To include credentials from
   the source in **plaintext**, add both `--include-credentials` and
   `--confirm-credentials` to **both** commands. A new preview replaces
   the previous one. Use the latest `preview_token` in place of `CODE`
   within 120 seconds, keeping the files and options unchanged.

```sh
proxy-workbench router-profile --target podkop --input-format links \
  --input personal-device.txt --output podkop.json \
  --confirm-owner --confirm-nodes-only --save --confirm-preview CODE
```

4. On your own OpenWrt router, use the **Proxy** section's **Outbound Config**
   field for the entire contents of `podkop.json`. Check the server, port,
   protocol and any TLS settings against the reviewed access. Supply any
   missing credentials privately. Protect the file and clipboard. Review
   router policies before using the section.

**Choosing one of several nodes.** For 2–30 candidates, include
`--measurements checks.json` in both commands. Use the complete
[matched pair from VPN setup](#choose-the-best-measured-nodes), either
HomeProxy or Passwall2 links with their matching results, as input.
Even with a larger `--max-exits`, the file contains only the top-ranked
node. If that object exceeds `--max-bytes` (default 65,536, maximum
262,144), export stops. Workbench never substitutes a lower-ranked node.

Every candidate must be representable. Workbench rejects SOCKS4, SOCKS5h,
duplicate identities after credential removal and ambiguous SOCKS DNS
settings. With `--input-format clash`, only the standard unrestricted
Workbench `Personal` selector is eligible. Extra rules, pinned routes
and deny-all policies block export.

**Local refresh.** A one-time save consumes its approval. To allow local
updates, use a new destination, replace `--preview` with `--preview-refresh`
and replace `--save` with `--enable-refresh`. Follow the
[local refresh and revocation steps](#refresh-homeproxy-from-local-files)
with `--target podkop` and the same paths. Review each new outbound before
manual import. Revocation leaves the last file and router settings intact.

## Save Passwall2 links directly from VPN setup

1. In **My proxies**, check your own HTTP, HTTPS or SOCKS5 accesses with
   one check profile. In **VPN setup**, select the ones you approve. Open
   **Router export** and choose **Passwall2** under **Router format**.
   Workbench uses saved checks and makes no new connections.
2. Use this transfer only if you manage routing, DNS, UDP blocking, LAN
   access and IPv6 separately on your router. Site or country rules,
   application lists and a device data limit block export. Workbench
   refuses SOCKS5h, the address `127.0.0.1` and accounts that would become
   identical after password removal, even outside the final selection.
3. Set the node and byte limits. The defaults are 8 and 65,536. The maxima
   are 30 and 262,144. If the selection exceeds either limit, Workbench
   [ranks the entire group](#choose-the-best-measured-nodes) before cutting
   it down. If you want the CLI to choose among all candidates later,
   make sure **every node** fits this first export.
4. Confirm ownership and separate router policy. Choose **Prepare checks.json**
   for CLI ranking. Passwords are off by default. To include them, use
   the router's own password checkbox and confirm plaintext exposure.
   This requires a browser with a Save As dialog.
5. Choose **Preview Passwall2 nodes**. Review the retained and omitted
   nodes, the reason for exclusions, bytes, credentials and missing rules.
   The preview contains no links or passwords. **Cancel preview**, changing
   the selection or options, or clearing consent invalidates the review.
6. Confirm the review and choose **Save Passwall2 links** within two
   minutes. Workbench rechecks the full selection, including omitted
   candidates, and allows one save. Choose a new empty file named
   `passwall2-links.txt` in a private folder. If requested, choose
   **Save checks.json** before leaving the panel. A browser without a
   save picker can download password-free files after a warning.
7. For manual import, follow [step 4 below](#prepare-passwall2-links-from-the-cli).
   Keep the HTTPS parameter `?allowinsecure=0` and verify certificate
   checking on your router. Keep `checks.json` on your computer.

### Refresh the downloaded Passwall2 selection

The download authorizes no future updates. For password-free system
entries you can [follow My proxies directly](#follow-my-proxies-without-re-exporting-checks).
To use exported measurements, keep the two original files
together in a private folder. Use mode `0700` for the folder and `0600`
for both files on POSIX, or restrict access to your account on Windows.
The checks cover the exact links, numbering, order and line endings.
They must be less than 15 minutes old. For example, to keep the best
two nodes from a larger selection, preview a **new output file**.

```sh
proxy-workbench router-profile --target passwall2 --input-format links \
  --input passwall2-links.txt --measurements checks.json --output best.txt \
  --max-exits 2 --confirm-owner --confirm-nodes-only --preview-refresh
```

Review the receipt. Repeat the command with `--enable-refresh --confirm-preview CODE`
in place of `--preview-refresh`, using its `preview_token` within 120 seconds.
To include passwords present in the input, add both `--include-credentials`
and `--confirm-credentials` throughout. After fresh checks with the same
profile, save another pair for the same complete selection. Replace only
`checks.json` if the links are byte-identical. Run the same command with
`--refresh` in place of `--preview-refresh`. Follow the
[local refresh rules](#refresh-homeproxy-from-local-files) for expiry,
watch mode and conflicts. To withdraw approval, run

```sh
proxy-workbench router-profile --target passwall2 --input passwall2-links.txt \
  --output best.txt --confirm-owner --revoke-refresh
```

Revocation leaves the last file and any installed nodes in place.

## Prepare Passwall2 links from the CLI

1. Save a fresh personal links export containing only your own reviewed
   HTTP, HTTPS or SOCKS5 nodes. For an unrestricted Workbench Clash
   selector, use `--input-format clash` instead. Use a private folder
   and a new destination. On POSIX use mode `0700` for the folder and
   `0600` for input files. On Windows restrict access to your account.
2. Confirm that you manage routing, DNS, UDP rejection, LAN access and
   IPv6 policy separately. Preview before saving. Without measurements,
   all nodes must fit and the source must have been saved less than
   15 minutes ago.

```sh
proxy-workbench router-profile --target passwall2 --input-format links \
  --input personal-device.txt --output passwall2-links.txt \
  --confirm-owner --confirm-nodes-only --preview
```

3. Review the zero-based positions kept and omitted, output size,
   credential counts and policy omissions. The private preview record
   beside the destination expires after 120 seconds. Copy its
   `preview_token` from the receipt in place of `CODE`. Keep all other
   options and inputs unchanged. A new preview replaces the previous one.

```sh
proxy-workbench router-profile --target passwall2 --input-format links \
  --input personal-device.txt --output passwall2-links.txt \
  --confirm-owner --confirm-nodes-only --save --confirm-preview CODE
```

4. In Passwall2 LuCI, open the node list and choose
   [Add the node via the link](https://github.com/Openwrt-Passwall/openwrt-passwall2/blob/16297c037ff35ef8e3e2295aafeb33276234c383/luci-app-passwall2/luasrc/view/passwall2/node_list/node_list.htm#L1787-L1804).
   Paste the file contents and choose **Add**. Use an installation with
   a compatible sing-box or Xray core. Check that the imported count,
   endpoints, ports and credentials match. For HTTPS, verify TLS is on
   and insecure certificates are disabled. Keep nodes inactive until
   you have reviewed the router policies.

The [manual importer](https://github.com/Openwrt-Passwall/openwrt-passwall2/blob/16297c037ff35ef8e3e2295aafeb33276234c383/luci-app-passwall2/root/usr/share/passwall2/subscribe.lua#L2175-L2220)
accepts one URI per line. Workbench gives each an explicit port and a
neutral label. For HTTPS it adds `?allowinsecure=0` before the label to
request certificate verification in the
[Passwall2 parser](https://github.com/Openwrt-Passwall/openwrt-passwall2/blob/16297c037ff35ef8e3e2295aafeb33276234c383/luci-app-passwall2/root/usr/share/passwall2/subscribe.lua#L1590-L1634).
Check compatibility with your installed version before using the file.
Credentials are omitted unless you add both `--include-credentials` and
`--confirm-credentials` throughout. Percent-encoded credentials are
readable. Protect the file, clipboard and router access.

Every node must be representable, including candidates outside the
limits. Use canonical IPv4, IPv6 or a hostname. Numeric names such as
`127.1` or `010.0.0.1` trigger `passwall2_ambiguous_address` because LuCI
can discard them. The importer discards `127.0.0.1` and treats SOCKS5h like SOCKS5,
so Workbench refuses both that literal address and SOCKS5h. It also
refuses SOCKS4, duplicate identities after credential removal, additional
or pinned Clash policies and unverifiable SOCKS5 identities in Clash.
Use canonical personal links to retain the original DNS scheme. Do not
remove required policies to make a node-only transfer possible.

**Selecting the best nodes.** Use up to 30 candidates. The defaults are
8 nodes and 65,536 bytes including TLS parameters, labels and newlines.
The maximum is 262,144 bytes. If trimming is needed, add
`--measurements checks.json` and the desired limits to both commands.
Use the [same measurements and ranking rules](#choose-the-best-measured-nodes)
as HomeProxy. You can use the exact Desktop Passwall2 or HomeProxy links file together
with its matching `checks.json` as input. Keep all candidates in that
pair. Use a separate destination for the Passwall2 file.

**Refreshing from disk.** A one-time save consumes the preview and grants
no refresh permission. For a refreshable file, start at a new destination
with `--preview-refresh` in place of `--preview`, then use
`--enable-refresh --confirm-preview CODE` in place of the save options.
Continue with [the local refresh and revocation steps](#refresh-homeproxy-from-local-files)
using `--target passwall2` and the same paths. Keep the approved settings
and full selection for `--refresh`. The 30-day approval is specific to
Passwall2. Import desired updates manually and review existing nodes to
avoid duplicates.

## Save HomeProxy links directly from VPN setup

1. In **My proxies**, check your own accesses with a common check profile.
   Open **VPN setup** and choose the eligible personal exits. Under
   **Router export**, select **HomeProxy**.
   The router selector is separate from the device format selector.
2. Set the node count and byte limits before confirming ownership.
   A change of format, selection or limits clears the existing approval.
   The defaults are 8 nodes and 65,536 bytes. The upper limits are 30
   nodes and 262,144 bytes, including labels and newlines.
3. If any selected node requires SOCKS5h, the export is blocked. The
   interface identifies the incompatible selections. Site restrictions,
   country assignments, application rules and a device traffic limit also
   block the transfer. Keep those protections in a compatible format.
4. Confirm ownership. For [CLI ranking](#choose-the-best-measured-nodes),
   also select **Prepare checks.json** before previewing. The router password option starts off and has its
   own plaintext confirmation. Acknowledge that you will manage router
   policy separately. Choose **Preview HomeProxy nodes**.
5. Review the retained nodes in file order, excluded nodes and reason,
   byte size, credentials included or left for manual entry, and the
   omitted policies. If a limit requires trimming, Workbench ranks the
   selection using comparable check results. If it cannot compare them,
   it refuses to select on your behalf.
6. Tick the review confirmation and choose **Save HomeProxy links**.
   Select a new empty `.txt` file in a private folder. The suggested name
   is `homeproxy-links.txt`. A browser without a save picker can download
   a password-free file after an additional warning. Credentials require
   a save picker or the private CLI export.
7. If you requested the check results, choose **Save checks.json** now.
   Use a new empty JSON file in a private folder. Changing the selection
   or leaving the panel can dismiss this button. If you cancel the second
   save, the links remain on disk. A browser without a save picker may
   place each file in Downloads. Verify both files and their permissions.
8. In HomeProxy, disable **Allow insecure** under subscription settings.
   Open **Nodes → Import share links** and paste the lines from the file.
   Review the node settings and separately configure routing, DNS, UDP,
   LAN and IPv6 restrictions before activating any node.

The preview contains counts and positions, without links, usernames,
passwords or addresses. The short-lived approval is held in memory for
one save and expires after two minutes. A new review replaces the prior
one. Saving rechecks the full selection under the personal desk lock,
including access revisions, eligibility, limits, file contents and the
exact list of exclusions. If approval expires or the selection changes,
request another preview. Cancelling the browser picker can leave an empty
file. Browser downloads use the permissions of the selected destination.
Workbench does not change the router or the saved personal accesses.

## Prepare HomeProxy links from a reviewed file

1. In **My proxies**, use your own checked accesses. In **VPN setup**
   review the exact selection and save the personal **links** export.
   The command also accepts the standard unrestricted Workbench Clash
   selector, as described below. Keep all source files private.
2. Decide whether a node-only transfer is appropriate. HomeProxy share
   links do not encode the Workbench UDP rejection, LAN restrictions,
   IPv6 policy or DNS handling. Use this mode only when you manage those
   restrictions separately on the router. If a site, country, application
   or DNS rule is required, keep the full profile in a compatible client.
   Do not convert a restricted profile to a plain list to evade the refusal.
3. Use a new local filename. Both confirmations are required. The first
   attests that you own and reviewed these exits. The second acknowledges
   that the output contains nodes only.

```sh
proxy-workbench router-profile --target homeproxy --input-format links \
  --input personal-device.txt --output homeproxy-links.txt \
  --max-exits 8 --max-bytes 65536 --confirm-owner --confirm-nodes-only
```

4. Review the counts in the JSON receipt. In the installed HomeProxy LuCI
   interface, disable **Allow insecure** under subscription settings.
   This setting can disable certificate verification even for a manual import.
   Open **Nodes**, choose **Import share links** and paste the lines from the
   private file. Check that **Allow insecure** is off on each HTTPS node.
   Review each scheme, port, TLS setting and label. Add omitted credentials
   privately. Keep the nodes inactive until the router's own access,
   DNS and UDP policies are in place.

This targets HomeProxy's own
[share-link parser](https://github.com/immortalwrt/homeproxy/blob/fadaa676104f59ff6ace480a780a258d846d0aec/htdocs/luci-static/resources/view/homeproxy/node.js#L22-L134)
and [manual import handler](https://github.com/immortalwrt/homeproxy/blob/fadaa676104f59ff6ace480a780a258d846d0aec/htdocs/luci-static/resources/view/homeproxy/node.js#L1230-L1288).
Each line has an explicit scheme, host, port and neutral label such as
`#PWB%2001`. IPv6 literals retain brackets. The accepted personal schemes
are HTTP, HTTPS and SOCKS5. The HTTPS scheme requests TLS. The exporter
never substitutes plain HTTP for HTTPS. The project's personal approval
path does not accept SOCKS4. A SOCKS5h entry is refused with
`homeproxy_remote_dns_unsupported` because changing it to SOCKS5 would
lose the remote DNS requirement.

The file is **not a subscription or a full router configuration**.
Use canonical IP literals or a hostname whose final label is neither
decimal nor hexadecimal (including a bare `0x` prefix). HomeProxy can
reinterpret `127.1` as `127.0.0.1` or reject the link. Workbench refuses
ambiguous names with `homeproxy_ambiguous_address` before trimming the list.
The CLI cannot establish provenance or freshness from a text file.
Use only a recent Workbench personal export, with one canonical URI per
line and no labels, comments, remote subscriptions or other additions.
The only label exception is the exact numbered HomeProxy export paired
with `--measurements` for [ranked refresh](#choose-the-best-measured-nodes).

For a personal Clash file, use `--target homeproxy --input-format clash`
with the same confirmations. Only the standard manual `Personal` group
with its two original default rules is eligible. Additional or pinned
rules, including a deny-all policy, produce
`homeproxy_policy_not_representable`. Clash stores SOCKS5 and SOCKS5h
using the same type. If the original exit ID cannot establish the plain
SOCKS5 identity, the command returns `homeproxy_socks_dns_unproven`.
This can happen when the login was omitted. A fresh personal links export
retains the original scheme without requiring the login.

A one-time CLI export keeps the longest leading selection that fits both limits,
including label and newline bytes. It never writes a partial line.
`source_exits`, `exits`, `omitted`, `bytes` and `credentials` describe the
result. `nodes_only: true` and `rules_exported: false` distinguish it from
OpenClash. Two retained accounts that would collapse to the same node
after credential removal cause `homeproxy_duplicate_node`.

Credentials are omitted by default. To include credentials already
present in your private input, pass both `--include-credentials` and
`--confirm-credentials`. Percent encoding protects the URI syntax.
It does **not** encrypt credentials. Protect the file and clipboard.
The CLI never prints the generated links.

## Refresh HomeProxy from local files

Use a **new destination** and a private folder. On POSIX use mode `0700`
for the output directory and `0600` for all input files. On Windows set
owner-only ACLs. Review the full personal selection, including any nodes
that may be omitted initially. Use up to 30 canonical personal links or
the unrestricted Workbench Clash selector described above. All protocol,
credential and policy restrictions apply to the entire selection.

1. Preview the export. For this example all nodes must fit. Use a fresh
   snapshot saved less than 15 minutes ago. File modification time only
   indicates when the file was saved. It cannot establish check quality.

```sh
proxy-workbench router-profile --target homeproxy --input-format links \
  --input personal-device.txt --output homeproxy-links.txt \
  --confirm-owner --confirm-nodes-only --preview-refresh
```

2. Check the zero-based `included_positions` and `omitted_positions`,
   credential counts, byte size and omitted policies in the JSON receipt.
   The preview writes a private approval record beside the destination.
   It leaves the destination absent. Replace `CODE` below with the
   `preview_token` from the receipt within 120 seconds. Another preview
   replaces the pending one. Changing files, limits or credential options
   requires another preview.

```sh
proxy-workbench router-profile --target homeproxy --input-format links \
  --input personal-device.txt --output homeproxy-links.txt \
  --confirm-owner --confirm-nodes-only --enable-refresh --confirm-preview CODE
```

3. Save a fresh complete source to the same path. In the example you can
   reorder the original links. New nodes, missing nodes, duplicate accounts
   and changed credentials are refused. Keep the same options for every
   refresh. Omit `--watch 60` for one pass. Otherwise press Ctrl+C to stop.

```sh
proxy-workbench router-profile --target homeproxy --input-format links \
  --input personal-device.txt --output homeproxy-links.txt \
  --confirm-owner --confirm-nodes-only --refresh --watch 60
```

4. Revoke local approval separately, including when a device grant is
   revoked. This also works without the measurements or credential flags.

```sh
proxy-workbench router-profile --target homeproxy --input personal-device.txt \
  --output homeproxy-links.txt --confirm-owner --revoke-refresh
```

Approval expires 30 days after preview (`expires_at` in Unix seconds).
Revocation and expiry leave the last file intact. To start over, review a
new destination. Keep `.homeproxy-links.txt.refresh.json` private and
untouched. Each pass checks the approval and existing file before atomic
replacement. An edited or replaced destination causes `refresh_conflict`.
A refusal stops the watcher with exit code 2. A successful pass reports
`refresh_enabled`, `unchanged` or `updated`. Import each desired update
into HomeProxy yourself. This command cannot update a router or observe
a remote revocation.

### Choose the best measured nodes

For example, to keep the best two of four nodes, add
`--measurements checks.json --max-exits 2` to **preview, enable and
refresh**. A count or byte limit that requires trimming multiple candidates
without measurements returns `measurements_required`. For a one-time
selection using saved Workbench results, use the VPN setup preview above.

**From VPN setup.** [Save both files](#save-homeproxy-links-directly-from-vpn-setup)
from one review. Set the Desktop limits high enough to include **all**
candidates. A trimmed Desktop file only has results for the retained nodes.
Use a different path for the CLI output. For example, after saving four nodes
in a private folder, restrict both input files to mode `0600` on POSIX and run

```sh
proxy-workbench router-profile --target homeproxy --input-format links \
  --input homeproxy-links.txt --measurements checks.json \
  --output ranked-links.txt --max-exits 2 \
  --confirm-owner --confirm-nodes-only --preview-refresh
```

Follow the [refresh steps](#refresh-homeproxy-from-local-files) with these
same paths and options for enable and refresh. Leave the numbered labels,
line endings and order unchanged. Desktop binds the results to the exact
file bytes and checks the measurements again on save. A changed check
requires a new review. When rechecking the same set, you can replace only
`checks.json` if the new links file is byte-identical to the approved input.

The JSON contains a file digest and check statistics, without addresses,
usernames or passwords. Keep it private even if you omitted credentials.
It uses the retained history for the latest common check profile over
the last seven days. The latest result for each current access revision
must be an unambiguous recent pass, with a measured average latency.
Desktop makes no new connections. If results are missing or incomparable,
recheck the nodes with the same profile or clear **Prepare checks.json**
to use the ordinary links export. Its trimming rules still apply.

**From another trusted local check process.** You can also supply a private
UTF-8 JSON file in this format. The example shows one result. Replace the
placeholders and provide one result per input node in exact file order.

```json
{
  "schema": "homeproxy-checks/1",
  "source_sha256": "<lowercase SHA-256 of the entire input file, including newlines>",
  "results": [
    {
      "profile_id": "0123456789abcdef01234567",
      "status": "passed",
      "checked_at": 1760000000,
      "checks": 10,
      "success_rate": 0.9,
      "avg_latency_ms": 42.5
    }
  ]
}
```

Use one common check profile (24 lowercase hexadecimal characters).
Every latest check must have passed less than 15 minutes ago. Supply
`checked_at` as Unix seconds, a positive integer check count, a success
fraction above zero through 1 and a finite nonnegative mean latency.
Keep the complete input in its approved order. Replace the results file
atomically when new checks are ready. Workbench verifies the snapshot
digest and profile consistency. It cannot authenticate who measured the
results. Protect both files as private data.

When trimming, the highest success rate wins, followed by lower mean
latency, more checks, newer results and original order. Workbench takes
the leading ranked nodes that fit both limits. If the best node cannot
fit or the retained count would change, refresh stops. Expired, missing,
inconsistent or incomplete measurements also stop refresh. The command
never substitutes an unchecked node.

## Save OpenClash directly from VPN setup

1. In **My proxies**, check your own accesses with the same profile.
   In **VPN setup**, choose the eligible personal exits. Set the destination
   restrictions or exact site-to-country assignments you want to keep.
   An application list cannot be exported to this router format. Clear it
   only if you intend to use a profile without application restrictions.
2. Open **Router export** and keep **OpenClash**
   selected. Set the number of exits (1–30)
   and the UTF-8 byte limit (1–262144). The defaults are 8 and 65536.
   This choice produces a Clash file independently of the device format selector.
3. Confirm ownership. The router has its own password checkbox, initially
   off. If you choose it, confirm that you accept plaintext credentials.
   Otherwise add the credentials for protected accounts on the router.
4. Choose **Save OpenClash profile**. Review the retained count, byte
   size and any omitted entries before confirming the download of
   `openclash.yaml`. Cancel to change the selection or limits. The
   original selection and saved accounts remain unchanged.

If a manual group fits, all selected exits stay in the file. If either
limit forces a reduction, Workbench ranks the selected entries by saved
success rate, average latency, number of checks and recency. A complete
tie keeps your selection order. The highest-ranked prefix that fits is
kept. Files still use canonical identifier order, so the first entry
need not be the highest-ranked one. If the results cannot be compared,
repeat the checks with a common profile or choose fewer entries.

Exact site permissions and the final rejection stay in restricted
profiles. With country assignments the whole mapping must fit. Workbench
refuses the export if it would need to remove or reassign a pinned exit.

## Prepare a source file for the command line

1. In **My proxies**, check your own accesses using the same profile.
2. In **VPN setup**, select the ones you approve. Enter the number you
   want to keep and choose **Keep the best selected exits**. Workbench
   compares the saved success rate and latency, then the number and
   recency of observations. Review the resulting selection.
3. Save a [personal Clash device profile](../vpn/vpn-devices.md). Keep your
   intended destination restrictions in the source profile. Review the
   endpoints and the exact site rules before confirming ownership.

The file contains no check history. The command can verify structure,
but cannot establish ownership, detect an unreported credential rotation
or measure availability. Use a fresh, reviewed export that you control.
Never use a third-party subscription or paste credentials into the command.

## Save an OpenClash file from the command line

```sh
python -m proxy_workbench.router_profile \
  --input personal-device.yaml --output openclash.yaml \
  --max-exits 8 --max-bytes 65536 --confirm-owner
```

The example shows the default limits. `--max-exits` accepts 1–30 and
`--max-bytes` accepts 1–262144, counting actual UTF-8 bytes including
the final newline. The result reports the original and retained counts,
the file size and whether credentials were included. It omits endpoints,
site names, paths, usernames and passwords. The input file stays unchanged.
A first export requires a new local file in an existing directory. Protect
the destination directory even when the file contains no passwords.

By default, the command removes usernames and passwords from every retained
entry. Authenticated proxies then need their credentials on the device.
Only if you have reviewed a private file that already contains credentials
and accept a plaintext copy, supply both `--include-credentials` and
`--confirm-credentials`. On POSIX, the source must then belong to you
and deny group and other access. New files are created with mode `0600`
on POSIX. Protect files with an owner-only ACL on Windows.

## How OpenClash command-line limits apply

- Without measurements a manual `Personal` group keeps a prefix of the
  original selector, including its default exit. The command removes
  trailing exits until both limits fit. For ranking, use the selection
  step above or [follow personal checks](#follow-personal-checks-with-openclash).
  Workbench orders exported members by identifier in either case.
- A country-routed profile binds each site to an individual exit. If
  keeping every assignment would exceed either limit, the command returns
  `pinned_routes_exceed_limit` and publishes no file. Review a smaller
  selection and its rules in Workbench before exporting again.
- A single member and its rules must fit. A manual profile that cannot
  fit returns `profile_too_large`. A regular export never replaces an existing file.

The input must be a Workbench Clash export in JSON syntax, which is also
valid YAML. Arbitrary YAML, remote providers, controllers, automatic tests
and unsupported fields are rejected. The output preserves the UDP refusal,
TLS verification, original rule order, exact destination assignments and
final action. A restricted profile keeps its final rejection, including
when its allow list is empty. Podkop cannot carry these restrictions.

## Refresh OpenClash from a local subscription

Use this opt-in CLI workflow for a **private file on disk** containing your
own Workbench Clash subscription snapshot. Supply a local filename only.
Another trusted process or the owner must save each complete snapshot there.
Workbench never reads a URL, registers a service or sends a file to a router.

1. Save the **full** personal selection in `subscription.yaml`. Review all
   its exits, credentials and rules, including the exits outside the first
   export's limits. Use at most 30 original exits. Keep the files in an
   owner-only folder. On POSIX use mode `0700` for the output directory
   and `0600` for the source, even with credentials omitted. On Windows
   restrict access with an owner-only ACL.
2. Approve a **new** destination with `--enable-refresh`. For example, with
   four approved exits this writes the first two if they fit. This step
   authorizes future selections from all four. An ordinary export, a
   browser download or an already existing file cannot be enrolled in place.

```sh
proxy-workbench router-profile --input subscription.yaml --output openclash.yaml \
  --max-exits 2 --confirm-owner --enable-refresh
```

3. Save a fresh complete subscription snapshot over the input. To switch
   the two exits, supply exactly two of the original four. The full original
   set is also accepted and restores the original prefix. Keep the same
   paths, limits and credential flags. Run once with `--refresh` or add
   `--watch 60` to check immediately and then every minute.

```sh
proxy-workbench router-profile --input subscription.yaml --output openclash.yaml \
  --max-exits 2 --confirm-owner --refresh --watch 60
```

4. Press Ctrl+C to stop watching. To withdraw the local approval, use the
   same input and output paths with `--revoke-refresh`. No credential flags
   are needed for withdrawal. A watcher checks the approval on every pass.
   If a write is in progress, retry withdrawal after `refresh_busy`.

```sh
proxy-workbench router-profile --input subscription.yaml --output openclash.yaml \
  --confirm-owner --revoke-refresh
```

**What can change.** A manual selector must still produce exactly the first
export's retained count. A different subset must fit without further trimming.
If every exit fit initially, there is no spare exit to rotate in. Each row
must match an approved row including name, protocol, address, TLS, UDP and
any credentials, even when omitted from the output. Rules, their order and
the final action stay fixed. Country assignments require the complete
original mapping. A changed account, policy or limit requires a fresh review
and a new destination.

**Receipts and failures.** Each successful pass prints one JSON line with
`refresh_enabled`, `updated` or `unchanged`. Unchanged output is left in
place. The watch interval accepts 1–86400 whole seconds. A refusal stops
the watch with exit code 2 and a JSON error on stderr. For example,
`incomplete_selection`, `unapproved_exit`, `policy_changed`, `refresh_revoked`
or `refresh_conflict` leave the previous profile in place. An editor's
conflicting changes are preserved. Fix the source or review a new destination
before restarting. A successful local withdrawal reports `ok: true` and
`refresh_revoked` and leaves the file intact.

Keep the private approval record `.openclash.yaml.refresh.json` beside the
example output. It stores fingerprints of the approved inputs and files.
It also records the staged and previous output identities so a failed atomic
replacement can be retried. A missing or damaged record blocks refresh.
Do not edit, restore or share the record. The directory lock coordinates
Workbench writers. Keep other writers away from the destination and record.

A snapshot carries no live grant status. **Revoking the original device URL
cannot notify this offline command.** Revoke local refresh separately and
retire installed copies yourself. Neither action removes an existing file.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
