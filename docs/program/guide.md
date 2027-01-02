# Proxy Workbench user guide

[Release 4.7.0](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v4.7.0) · [Quick start](#quick-start) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/SHA256SUMS)

**The 4.7.0 installers have no publisher signature.** Check SHA-256 before opening a file. Back up your workspace before installing.

**Mac with an M-series chip (Apple Silicon)** · [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy-workbench-4.7.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy-workbench-4.7.0-macos-arm64.zip)

**Mac · Intel** · [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy-workbench-4.7.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy-workbench-4.7.0-macos-x86_64.zip)

**Windows x64** · [Installer](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy-workbench-4.7.0-windows-x64-setup.exe) · [Portable ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy-workbench-4.7.0-windows-x64-portable.zip)

**Linux** · [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy-workbench-4.7.0-linux-x86_64.AppImage) · [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy-workbench-4.7.0-linux-arm64.AppImage)

## What it does

Free proxy lists go stale quickly. Proxy Workbench turns candidates into a list measured against your own success criteria:

1. **Collect:** choose from a catalog of **168 entries**; **93 of the 118 feeds that the app can read** are enabled for new installations. You can also import your own list. Addresses are normalized and deduplicated.
2. **Check:** make real requests through each candidate to one or more target URLs. Set accepted HTTP status codes, body text or hash, retry threshold, timeouts, and optional reputation or anonymity checks.
3. **Use:** filter and export the results, connect to the local rotating gateway at `127.0.0.1:8899`, or read the latest published list from the API. Pools and schedules can refresh it.

The interface and its local API bind to loopback by default. The headless service can be exposed deliberately with a separate API token.

## Compare a response or review a purchase

In **Results**, choose **Matches reference** or **Differs from reference** to filter [saved integrity evidence](../proxies/integrity.md). A confirmed difference can also come from a change at the service. Equal length alone cannot establish equal content.

For a [purchase review](../proxies/purchase-history.md), set the optional second local network database using `PROXY_WORKBENCH_PURCHASE_NETWORK_FACTS`. Select the expected network type and build the report. The two classifications describe the entry address. Agreement alone cannot verify the exit or the terms of a purchase.

## Live group dashboard

Run `proxy-workbench group-metrics --data ./data --working-from-publication --serve-port 0`.
Use the `dashboard` address from the startup JSON for current counts. The
[local metrics server](../gateway/group-metrics.md) accepts only requests to its
loopback address. It makes no new checks. Stop it with Ctrl+C.

## Review a service before checking it

In **Scan → Service catalog → Open catalog**,
open **Service** on one entry. Its definition already includes the method,
URL, pass conditions and limits. Opening this panel makes no request to
the service. A named set has its own details, combination rule and list
of required and optional members.

Select services one by one. The summary shows the number of requests per
pass, largest byte limit and combined weight, even across search filters.
The largest limit is the maximum of the individual values. It cannot
predict the total traffic. **Clear** removes the selection.

The separate **Source catalog** reports the result of a refresh.
A completed update keeps its revision and counts, an unchanged response
keeps the previous local catalog, and a failure displays its reason.
A background notice means the refresh was still running at the last poll.
Keep **Sources** visible to follow a long update. Returning to this tab
or reloading the same page checks the local status again. A lost start
reply triggers a lookup for that request. The browser never repeats
the start action automatically. Closing Desktop stops the local status
session. The revision counts reflect added, changed and retired IDs.

Some records are only named: the application never collects from them. Choose
**State → Other services the app does not read** to see them. Each states its
reason, such as a paid plan, an account of its own or a client configuration.

## Network filters and saved checks

To see which local country and provider
databases a command uses, run `proxy-workbench geo status --json --data DIR`.
The `data` field follows the selected directory. `country` and `provider`
are now JSON objects with `path`, `available`, `stale`, `version` and `error`.
Update any parser that expected a Python diagnostic string. A missing file
reports `GEOIP_ABSENT`. The command does not download data.

In **Results → Columns**, enable **Proxy address network**. The matching filter uses a [local dataset](../vpn/network-facts.md) to classify the saved address. A residential label needs explicit evidence. If the file is absent, filtering for **Unknown** keeps addresses without a classification. A saved view and its fresh download use the same filter. Refresh the table if the file changes before download.

In **Local check failures**, select a saved job and an attempt, then choose **Explain**. The [stage list](../proxies/check-explanation.md) distinguishes elapsed time from the duration of a step. An interrupted attempt can lack a final response. Opening the report makes no new test requests. For data analysis, [export the check history](../development/research-report.md) and keep individual measurement rows private.

[Result details](../proxies/result-stability.md) show how many timed successes contributed to each daily and weekly mean. A missing failure streak means its length could not be established. For a [reference check](../proxies/integrity.md), equal length alone cannot establish equal content.

## Verified targets and local purchase checks

Under **Rotating Gateway → Group ports**, choose the saved target by host
and position. [Group membership](../gateway/group-ports.md) requires all planned
attempts for that target to have passed. A changed check is shown as
unavailable until you choose a valid target or remove the filter.

Use **Sources → Review a purchase** to compare the expected network type
and check for exact matches in the local public list. This [report](../proxies/purchase-history.md)
tests the saved address, protocol and port. It cannot establish the egress
address or whether anonymous use is possible.

Start with `proxy-workbench doctor` for [local diagnostics](doctor.md).
The separate `--check-internet` flag makes a direct request to Google.
In the opt-in VPN panel you can also request a read-only
[route review](../vpn/vpn-conflicts.md).

## Stable results

In **Results → Proxy stability**, choose [Stable only](../proxies/result-stability.md).
The table, copy action, fresh download and recheck use the same selection.
The stability score on the card can include older checks. Open the card
to see whether the weekly filter applies.

After three confirmed failures, the [public gateway](../gateway/gateway-stats.md)
holds back the address. [Scheduled checks](../automation/scheduled-quarantine.md)
skip it during the hold. A manual check is still available. A confirmed
success clears the hold on the next refresh. The displayed retry time
marks eligibility for a later scheduled run.

## Explore saved results

These features are included in version 3.1.0 and later.

- **Getting started** guides you through comparing results, reviewing failures, importing a list, or transferring settings. To try the interactive demo without installing, open the [browser demo](https://proxyworkbench.com/try.html). It uses sample data and never contacts a proxy.
- In **Results**, select two to five rows and click **Compare**. The comparison uses saved checks. A dash means the measurement is missing. **Details → Recent checks** shows up to 20 comparable observations. The strip runs from oldest to newest, and the table lists the newest first.
- Before starting, choose **Review check settings** on the Check page. The local review flags duplicate services, inconsistent response checks and ineffective timeout settings. Simulate successes and failures for one address to see the per-service threshold and early stopping. The example uses no network requests and saves nothing.
- Use **Results → Manage views** to find a view by name, country, tag or collection. Review the filters and columns before applying, renaming or duplicating a view. **Use current filters** shows the changes before replacing the saved settings. Deletion requires confirmation. If another window changed the same view, reload it before editing again.
- In **Manage views → Compare views**, choose A and B to compare all matching measurements in the same local snapshot. Overlap counts each address once. Latency uses available values only. Swap A and B without rereading the database, or refresh to recalculate. The summary CSV omits names, filters and addresses.
- In **Results → Service diagnostics**, compare attempts across all pages, including early stops, missing data and mixed outcomes. Switch between all result states and the current tab. A warning means the service never passed on at least 80% of five or more distinct comparable addresses. Each comparable address had a successful response from a different service during the same measurement. Check the service and its response rules before drawing conclusions. No new checks run. Export aggregate counts by service number as CSV.
- In **Results → Country matching**, choose the endpoint, the observed exit, or either. When a country is selected, the table explains each match. Unknown locations can be excluded, included as unverified, or flagged for measurement. Flagging a row starts no checks. The summary and the country column in fresh downloads refer to the endpoint. Selecting a country in the summary restores endpoint matching and excludes unknowns.
- In **Results**, choose **Recommended** and open **Why this ranking?** to see how quality, past checks, independent publishers and source performance contribute to the score. Compare two rows on the page or pin one to compare on another page. The pin keeps one snapshot in this tab and clears when the result scope changes. A rating only determines order. It does not certify freshness or availability.
- Choose **Details** on a result to inspect the exact measurement, including its access revision and the admission rules from the table. Filter recorded attempts by success, failure or reason. HTTP status and check outcome are shown separately. If the record or profile has changed, refresh the table and select the row again.
- In **Details → Analyze history**, compare two consecutive groups of 5, 10, 20, 50 or 100 saved checks. Each group uses the outcome recorded at the time and includes latency only for timed successes. The log shows up to 200 comparable checks through the selected measurement. Filter by outcome or first recorded failure category and download matching rows as CSV with UTC timestamps and no addresses.
- In **Results → Check quality over time → Changes by address**, compare the latest measurement for each address across two consecutive periods of 1, 7 or 30 days. Separate new failures, recoveries and gaps. Filter by last failure or by a minimum change in latency between two successful checks. The summary CSV contains counts only. No checks are started.
- If an export is empty, choose **Profile diagnostics** in Results. The report uses the latest measurement for each address in the published profile, including failed addresses absent from the export. It shows how many addresses were analyzed, any unreadable rows and the 20,000-address limit when reached. The local diagnostic package contains at most 25 example rows. Review it before sharing because it can contain addresses.
- In **Service diagnostics**, choose a failure reason or **Inspect measurements** under a service. Browse failed, mixed, missing and skipped measurements across all pages. Open **Details** to review the saved attempts for that service. Several failures can belong to one measurement. The summary CSV still excludes addresses.
- In **Results → Service diagnostics → What if the success threshold changed?**, adjust how many recorded successes each service needs. The selection stays fixed. Missing, invalid, duplicated and unnumbered attempts do not count as successes or failures. A change is counted only if both outcomes are certain. This is a local analysis of the success rule alone. Download the counts for all thresholds as CSV.
- Checking a row switches bulk actions to **Selected**. Use **Review** in the selection bar to search across pages, remove matches or keep only matches. Changes take effect when you apply the selection. Multiple measurements for one address share a checkbox. Comparison uses the measurement you first selected, even after you turn the page.
- If a saved measurement cannot be decoded or its address disagrees with the stored key, Results skips it and shows the count before filters. Refresh the table to read it again or open **Local database backups** to inspect available copies. Neither action modifies the database.
- In the **Targets matrix**, select a service cell to inspect the saved attempts for that measurement. Switch services or filter by outcome without running a new check. The dash means there are no usable attempts for that service.
- To open a specific results page, enter its number below the table and press **Enter**. Use **«** or **»** for the first or last page. Your filters and selected addresses carry across pages.
- In **Selected addresses**, choose **Save to collection**. Create a private collection or pick an existing one. The preview includes checked addresses across all pages, even those hidden by search. For an existing collection, it separates new addresses from those already present. Only new addresses are added. Your selection and check scope stay unchanged. If a measurement changed, refresh and reselect it.
- Bulk changes to tags, favorites and notes open a preview for the selected addresses, current page or all matching rows. Duplicate measurements share one address. **Fill empty notes only** preserves existing notes. Replacing or clearing notes requires a separate confirmation. Use **Action history** to undo the change as a group.
- In **Sources**, preview a TXT, URI, CSV or JSON list before applying it. Browse rejected entries or duplicates by reason. Choose **Correct** beside a rejected record and enter one replacement address without credentials. Each correction recalculates the preview, including duplicates. The original file stays unchanged. Changing the source, collection, format or column mapping resets the corrections. Replacement requires confirmation of removals and cannot empty the list.
- Open **Sources → Import history** to search by current list name or batch ID and filter by list or status. **Open report** shows the recorded changes and rejected rows. The CSV includes all matching row numbers and reason codes, even across pages. It omits addresses, source names and original text. Cancelled or failed attempts may have counts only.
- After a replacement, choose **Recover removed addresses** in the report. Preview the addresses still missing from the original list or include those that have since returned. **Create private list** copies only entries still in the local database. The original list and check scope stay unchanged.
- In **Sources → Compare two collections**, choose A and B. Switch between shared addresses, entries unique to either list and all differences. Matching uses protocol, host and port. The overlap percentage is the shared count divided by the number of distinct addresses in the two lists. Search filters all pages. Open an address in A or B without changing the scan scope. The CSV contains totals and search counts only.
- In **Sources**, open **Addresses of the selected collection**. Search by address or port and choose **Also in other collections** or **Only in this collection**. Filters cover the entire list, with 50 addresses per page. Adding or removing addresses affects only the open collection. The scan scope is selected separately.
- After a restart, **Review paused jobs** on the Scan tab opens the saved queue. The list shows the newest jobs first and lets you page back through older ones. Review the saved collection, profile revision and counters before choosing **Resume**. Confirming puts the same job back on the queue and may start network requests. **Find interrupted jobs** only moves abandoned work to the paused list after the heartbeat timeout. Completed measurements are kept.
- In **Pools & Schedules → Jobs**, choose **Progress**. The latest 50 events appear first. Use the controls to browse older or newer events, jump to the beginning or end, and focus on job transitions, item outcomes, or issues and stops. The filtered log covers the entire job. The viewer omits raw event data, addresses and item identifiers.
- **Check quality over time** groups saved measurements from the current export profile and network into hourly or daily intervals for 24 hours, 7 days, or 30 days. The success rate describes recorded checks. P50 and P95 use successful checks with a measured latency. Large databases show a partial-history notice when the read limit is reached.
- **Auto-refresh** follows new measurements while the quality panel is open in the visible Results tab. During a scan, intermediate updates are grouped into 15-second intervals. A completed check or a new export updates the panel immediately. Turn it off to hold the displayed figures for review. The timestamp indicates which data you are reading.
- Turn on **Compare with previous period** under **Check quality over time** to see how many addresses recovered or started failing. Each address checked in both periods contributes one result per period, its latest. Success rates change in percentage points. Latency comparisons include only addresses with successful timings in both periods.
- **Compare networks (ASN)** shows the latest check per address in each network, including failures, success rates and latency percentiles. The table shows up to 50 networks by address count. A network may serve several proxy vendors. New tracked checks record only the network number from the optional local ASN database. Older checks without that number stay unclassified. Period changes count addresses present on the same network in both periods.
- Expand **Failure analysis** under **Check quality over time** to see how many checks failed for each reason and how many distinct addresses were affected. Expand a reason to see the affected hours or days and a suggested next step. Each failed check counts once. Percentages use all checks in that period. The change in percentage points is hidden for incomplete readings or periods with no checks.
- In **Compare**, choose a reference address to see signed changes in time and success rate. **Differences only** hides matching rows. Missing values stay blank and do not produce deltas.
- In **Results**, remove one filter or clear filters while keeping the success threshold and collection. **Undo filter change** restores the previous tab and page within the same snapshot. When no rows match, the table lists the first blocking condition per address. **Rejected by rules** shows saved measurements excluded by the current policy, separately from failed checks.
- In **Results → Recent actions**, choose **Full history** to explore the last 50 actions. Filter by action, status or time range, search by name or local date, and reverse the order. **Review undo** shows the affected counts before you confirm. If newer edits conflict, the app leaves the data unchanged. The review does not display addresses, tag names or note text.
- Open **Details → Personal marks** on a published result to edit its star, tags and note together. One save creates one undoable action. Closing the dialog keeps drafts by address until you reload or close the tab. If another window edits the same field, compare the saved version with your draft. Choose **Keep my edits** to review the merged draft before saving, or **Use saved version** to discard your changes.
- In **Results → Favorites, tags and notes**, combine a mark, an exact tag and a phrase from a note. Search ignores case across every page. Click a tag in a row to filter by it. Saved views remember the mark and tag. Clear the note search before saving a view. In **Recent actions**, undoing a star or tag keeps later edits to other fields. If the same field changed, the app leaves the entire selection untouched.
- In **Results → Fresh**, choose TXT, CSV or JSON under **Fresh results file** and click **Download fresh rows**. This collects every filtered page in table order, up to 50,000 rows. The Top setting and checkbox selection do not limit this file. Each address must still qualify in the publication and the local table when the file is prepared. CSV and JSON include country, measurement time, expiry, latency and minimum target reliability. Notes, tags and raw samples stay local. The original download buttons keep serving unchanged snapshots, which can include rows that have since expired.
- In **Results**, expand **Current measurements in the full snapshot** to see how many would still be current in 5, 15 and 60 minutes without new checks. The panel covers the entire publication, independent of filters. It shows the next and last deadlines in local time. Once every measurement expires, downloads for that snapshot stop.
- In **Results → Country distribution**, open **All countries and statuses** to compare fresh, expired, failed, rejected and undated results across every filtered page. Select a country to narrow the results. **Clear country filter** leaves your other filters in place. The CSV includes only endpoint country codes and counts. A blank code means the country is unknown.
- **Targets matrix** follows the current page and filters. Each cell shows how many recorded attempts succeeded and the median latency of successful attempts. Choose **Only failures or missing checks** to focus on services that need review.
- In **Check quality over time**, select the time range and comparison options, then choose **Preview quality report**. Save the exact preview as standalone HTML or print to PDF with browser headers and footers off. The document omits target names, individual addresses and network identifiers. Read limits are flagged.
- **Preview anonymous report** previews totals from the last published export, with a comparison when the earlier report is compatible. Save the preview as standalone HTML or print to PDF with browser headers and footers turned off. The report omits addresses, targets, logs and keys.
- Under **Pools & Schedules**, local alerts can watch either a minimum count or the percentage of checked addresses that matched, before the export limit. Only a complete check with a known denominator can trigger a percentage alert. Recovery requires comparable checks under the same rule. System notifications require separate permission. Keep the application and tab open. Browser suspension can delay notifications. Up to 20 recent alerts are stored locally.

## Screenshots

![The page Internet while it is connected](../assets/screenshots/open/connected.webp)

**Internet**: one button, the country and the speed.

![The page Check with the proxies it has found](../assets/screenshots/open/quick-start-found.webp)

**Check**: type a site, press Find, copy the result.

![The page Proxies with response time and country](../assets/screenshots/open/proxies.webp)

**Proxies**: search, filter, sort and export.

![The page Gateway with the address for programs](../assets/screenshots/open/gateway.webp)

**Gateway**: one address for your programs.

![The page Sources with groups of lists](../assets/screenshots/open/sources.webp)

**Sources**: switch public lists on and off.

![The page All ways and settings with the switch Entire computer](../assets/screenshots/open/whole-computer.webp)

**Entire computer**: the switch that sends every program through the VPN.

<sub>Proxy results, metrics, and locations shown here are synthetic; IPs use RFC 5737 documentation ranges. The Sources catalog is the bundled catalog. No working public proxy is implied.</sub>

## The tabs

New installs start with the simple tabs. Use **Advanced mode** for all of them. Under **Sources → Add my proxies**, paste a list or choose a text file. You can [check, manage and use separate logins on the same address](../proxies/personal.md).

| Tab | What you do there |
| --- | --- |
| **Scan** | Choose target sites and success rules, use a preset or tune the check, start and resume a scan, and follow live progress. |
| **Results** | Inspect fresh, expired, failed, and unknown results; filter and sort proxies; review individual attempts; build TXT, CSV, JSON, PAC, Clash, and sing-box exports. |
| **Rotating Gateway** | See gateway health and pool size, copy its local HTTP/SOCKS5 endpoint, and get client setup examples. |
| **Mobile & Clients** | Copy or download sing-box and Clash/Mihomo configs. Set up Telegram through a link, or a QR code after enabling authenticated LAN mode. |
| **Sources** | Select supported public feeds, import your own lists, inspect source yield and errors, and manage the optional country database. |
| **Tools** | Find anything the app can do by what you want. [How it works](all-tools.md). |
| **Pools & Schedules** | Keep a target number of passing proxies for a list and profile; set refresh intervals, quiet hours, and budgets. |
| **API Keys** | Issue and manage scoped keys for the authenticated `/v1` control API. Secrets are shown once. |
| **How it works** | Read setup guidance, investigate empty results and run diagnostics. Create a verified database backup, choose a saved copy and preview its restoration into an empty folder. |

Open **Find a tool** in the header or press **Ctrl+K** (**⌘K** on macOS). Type a tool name such as “backup” in the interface language. Use the arrow keys to choose a match and Enter to jump to it.

To transfer settings, use **How it works → Save settings to a file**. On the destination computer, choose **Import settings or views** and review the changes against its saved settings. Confirm to apply them or cancel to keep editing. A partial JSON file updates the fields it contains. If the saved settings change while the preview is open, you can preview the same file again.

Database backups do not include personal marks. In **How it works → Back up personal marks**, choose **Save marks to JSON** to keep favorites and tags. Note text is opt-in. The file contains plain-text addresses and the selected marks. Keep it private. To restore, choose **Restore marks**, select the fields and review the counts. Tags and favorites are merged. To replace conflicting note text, explicitly enable replacement before confirming. You can undo the entire import in **Results → Recent actions**. The import does not add addresses to collections or start checks.

To transfer saved views, set the filters and **Columns** in **Results** and click **Save view**. In **How it works**, choose **Export saved views**. Open the JSON on the other computer with **Import settings or views**. The preview shows which views will be added or skipped. If a name is already in use for different filters or columns, the incoming view gets a numbered name such as “Weekly (2)”.

In **Results → Compare export reports**, choose two completed reports by date. The table shows how many candidates were checked, matched and exported at the time. For matching settings, it also shows changes in counts and how many addresses were added, removed or present in both files. Older reports with incomplete settings show the original counts. The app normally keeps the latest three export generations.

The interface has dark and light themes and 24 languages. HTTP(S), SOCKS4, SOCKS5 and IPv6 are supported. Checks can use several target URLs, repeated attempts, status/body/hash conditions, a local denylist, optional DNSBL zones, and an optional anonymity judge. The full options are documented in the [CLI](#command-line), [gateway](#rotating-proxy-gateway), and [API](#local-api-use-the-proxies-from-your-own-code) sections below.

<a id="-quick-start"></a>

## Quick start

**The 4.7.0 installers have no publisher signature.** Check SHA-256 before opening a file. [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy_workbench-4.7.0-py3-none-any.whl) · [Full source archive](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy-workbench-v4.7.0.tar.gz) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/SHA256SUMS)

| System | Install or run | Requirements |
| --- | --- | --- |
| **Mac with an M-series chip (Apple Silicon)** | Open the [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy-workbench-4.7.0-macos-arm64.dmg) or extract the [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy-workbench-4.7.0-macos-arm64.zip) to a separate directory. | No Python needed |
| **macOS, Intel** | **Mac · Intel** · [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy-workbench-4.7.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy-workbench-4.7.0-macos-x86_64.zip) | No Python needed |
| **Windows x64** | [Installer](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy-workbench-4.7.0-windows-x64-setup.exe) or [Portable ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy-workbench-4.7.0-windows-x64-portable.zip) | No Python needed |
| **Linux** | [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy-workbench-4.7.0-linux-x86_64.AppImage) or [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.7.0/proxy-workbench-4.7.0-linux-arm64.AppImage). Allow the file to run in its properties or with `chmod u+x FILE`, then open it. | No Python needed |
| **Any OS with Python** | `pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@v4.7.0` then `proxy-workbench` | Python 3.11+, Git and [pipx](https://pipx.pypa.io/) |
| **Source checkout** | `Start.bat` on Windows, `Start.command` on macOS, or `./run.sh` on Linux. | Python 3.11+ |
| **Docker server/NAS** | Set distinct `PROXY_WORKBENCH_API_TOKEN` and `PROXY_WORKBENCH_GATEWAY_TOKEN` and run `docker compose up -d --build` with [`compose.yml`](../../compose.yml). | Docker; headless CLI/API/gateway, no GUI |

`proxy-workbench` without arguments starts the application: the interface opens in your browser, and on macOS a menu bar item shows what is happening and offers pause, start, “start at login” and quit. Starting it a second time reaches the one that is already running instead of opening a rival. `proxy-workbench run …` and the other commands below work the same way as `./run.sh …`.

```sh
proxy-workbench                  # the application: interface + menu bar + one instance
proxy-workbench gui              # the interface alone, no menu bar
proxy-workbench --no-desktop     # the same, spelled the other way
proxy-workbench --print-paths    # which data/cache/log folders this launch would use
```

Installed builds keep their data in your own per-user folders (`%LOCALAPPDATA%\proxy-workbench`, `~/Library/Application Support/proxy-workbench` or `~/.local/share/proxy-workbench`) and never write into their own program folder; a source checkout keeps `data/` next to the project; `PROXY_WORKBENCH_DATA` overrides all of it. Portable mode is opt-in: put an empty `proxy-workbench-portable.json` next to the program and it keeps its data beside itself.

Release installers are **not code-signed**. macOS Gatekeeper or Windows SmartScreen may ask you to confirm the first run. Compare the published SHA-256 checksum if you want to verify the downloaded file; a checksum does not establish the publisher's identity.

1. In **Scan**, add your target URL and success rules (status code and, when useful, expected text). A proxy must pass each selected target.
2. Press **Find and check**. You can stop and later resume from saved progress.
3. In **Results**, review attempts, select filters and sort order, press **Build export**, and download the format you need.

Closing the browser tab does not stop the check. Quitting from the menu bar (or `Ctrl+C` in a terminal launch) stops it.

**Scope and limits:** free proxy addresses can disappear or change without notice; a passing check applies to the targets and time measured, not every site or future connection. Country lookup needs the optional offline database, and anonymity classification needs a judge endpoint. The local gateway handles TCP through HTTP or SOCKS5; it does not support SOCKS5 UDP ASSOCIATE. Docker runs without the browser GUI.

### Start from source after an update

In the updated source folder, run `./Start.command --version` on macOS,
`./run.sh --version` on Linux or `Start.bat --version` in Windows Command
Prompt. This checks startup without opening the app. Omit `--version` to
start normally.

The launcher needs Python 3.11 or newer. It checks the packages pinned in
`requirements.txt`, including SOCKS support and the native cryptography
module. If they load at the required versions, startup skips pip even when
`.venv/.dependencies-ready` is missing or outdated. Otherwise the launcher
asks the environment’s pip to install the affected packages and their
required dependencies. It reinstalls only packages that still fail the check.

For offline repair, set `PIP_NO_INDEX=1` and set `PIP_FIND_LINKS` to a
local wheel directory for your Python version, system and processor. Use a
`file://` URI with spaces encoded as `%20` if needed. Keep both settings
in the terminal where you run the launcher. If a wheel is missing, add it
and retry. The launcher checks imports again before starting the app.

If the environment’s Python or pip is broken, close the app, rename
`.venv` to an unused name and run the launcher again with Python 3.11+
installed. Keep the old environment until the new one works. Leave
`data/` in place.

### Stop a running Desktop on macOS and Linux

From a terminal, use `./run.sh --quit` for the current profile. If you
started with a separate data folder, pass the same `--data DIR`. In the
foreground you can also use Ctrl+C. Closing a browser tab does not stop
Desktop.

A process manager's normal `SIGTERM`
also goes through the shutdown path of an active Desktop or GUI. The
signal sets a flag. Between requests, the server stops accepting work,
closes listeners, asks workers to stop and releases its profile locks.
Give the process time to finish. A forced kill, power loss or a parent
application with a custom signal handler can prevent this cleanup. See
[interrupted system proxy sessions](../gateway/system-proxy.md#if-the-session-was-interrupted).

## How it works

```mermaid
flowchart LR
    A["Public lists<br/>(sources.json)"] --> C["Normalize &<br/>de-duplicate"]
    B["Your TXT files"] --> C
    C --> D{"Local denylist /<br/>DNSBL"}
    D -- listed --> X["Excluded"]
    D -- "clean / unknown" --> E["N real requests<br/>per service<br/>through the proxy"]
    E --> J["Optional judge:<br/>transparent / anonymous / elite"]
    J --> F["SQLite profile<br/>(resumable)"]
    F --> G["Rank: quality / speed"]
    G --> H["proxies.txt · ranked.csv · ranked.json<br/>http.txt · https.txt · socks4.txt · socks5.txt"]
```

**Scoring.** `speed` sorts by median time of a full successful request (connect + TLS + response), `stability` by the lowest jitter. `quality` uses

```text
score = 100 × (lowest success rate among targets) / (1 + (median_ms + stdev_ms) / 1000)
```

so a proxy has to be both reliable _for every service_ and fast to rank high.

**Profiles.** Target URLs, checks, headers, request profile, cleanliness policy, attempts, timeout and response-size limit together form a _profile_. Re-running the same profile resumes it; changing any of them starts a separate result set, so old and new measurements never mix.

<a id="-command-line"></a>

## Command line

`proxy-workbench <command>` (pipx or the `.exe`), `./run.sh <command>` in a source folder on macOS/Linux, or `.venv\Scripts\python proxytool.py <command>` in a source folder on Windows. Messages follow your system language (English or Russian); set `PROXY_WORKBENCH_LANG=en` or `ru` to choose. `--help` lists every option with examples.

**Check your own list once without writing a database.** Use a UTF-8 file with one proxy per line and your service targets in `service.json`.

```sh
./run.sh test --input my-list.txt --config service.json --workers 8 --max-per-host 2 --deadline 30 --json
```

You can combine addresses and multiple `--input` files. The checker measures each distinct address once, keeps first-seen order and leaves the published list untouched. Use `--allow-private-endpoints` for your own hostnames or non-public IPs. Credentials in URLs are rejected. Set `--max-requests` and `--run-max-bytes` to bound the entire run. For early stopping, use `--want` with `--count-what endpoint` or `ip`. Confirmed exit addresses require `scan` with a judge.

`test`, `collect` and `run` accept UTF-8 input files with or without a BOM. Put one address on each line. Leave a space or tab before a trailing `# comment`. The line limit counts the full line in bytes, including comments and line endings. A BOM counts towards the first line of each file.

The checker applies `data/denylist.txt` before TCP or HTTP work. Use one IP, IPv4/IPv6 CIDR or exact proxy address per line. An exact address includes the scheme and port. The CLI accepts another file through `--denylist-file`. In `test --json`, `blocked` counts local policy rejections among failed items. They carry `E_SCOPE_DENYLIST`, `local_rule` and zero requests. Background jobs read the current file when they start. A missing default file means no local rules. An unreadable enabled file stops checks before connecting.

JSON marks each item as `passed`, `failed` or `pending` and includes per-service outcomes under `items[].targets` in configuration order. Exit code 0 means every valid address passed or the requested goal was met. Exit code 1 means a failed or incomplete check, and 2 means invalid input.

**Keep only the addresses that passed.** The checker validates all input files before sending the first request. Use `--passed-only` to print one passing proxy URL per line in input order, or add `--format hostport` to omit the protocol.

```sh
./run.sh test --input my-list.txt --config service.json --want 5 --passed-only
```

With `--json`, this option filters `items` and sets `passed_only` to `true`. Counts and exit codes still describe the entire check. Requests already in flight can yield extra matches after the goal is met.

**Refill an existing collection.** `collect --collection "Work" --want 20 --no-sources --input my-list.txt --json` fills Work to 20 members. If it already has 20, no file or feed is opened. Use a collection ID or a unique active name. Without `--collection` the destination is the public base. The JSON summary includes `collection_before`, `collection_size`, `added` and, for a requested size, `goal_met`.

For `POST /v1/checks/collect`, poll `GET /v1/jobs/{id}?progress=true` to see `sources_done`, `sources_total`, `active_requests`, `requests`, `bytes`, `added` and `collection_size` at the top level. Source counts describe the current pass. Resuming the job deducts saved costs from its limits. If you set `budget.max_items`, `budget_remaining.items` counts how many more members this job may add. An address added manually during a pause changes the collection size without spending that allowance.

When a local file supplies the last needed address, `collect --want` skips the remaining files and feeds. Its report counts through the matching line, including any comments and duplicates before it. The current file gets `stop_reason: want_reached`. A separate `--max-items` below the number still needed remains a hard limit and reports the first excess address.

Once the requested collection size is saved, `collect --want` and API collect jobs cancel other downloads and pending retries. Requests already started and bytes received still count. Completed pages are kept, but a partial list never replaces the last full cached version. A successful job can finish with `sources_done` below `sources_total`. Use `run --want` to set a goal for successful checks.

The [combined run deadline](../automation/run-overlap.md#whole-run-deadline) includes the wait for the first list, setup and checks in both modes. A resumed run retains the time and requests it already spent.

In the full Desktop form, **Check addresses while collecting** is on by default for **Find and check**. To finish an interrupted collection, use the same button again with the same settings. **Continue** only checks the database. Clear the checkbox to wait for every source before the first check. [Recovery details](../automation/run-stream-recovery.md#обычный-поиск-из-desktop)

If a run stops after reaching `--want` but before saving the final report, repeat the same command or use **Find and check** with the same settings. Workbench checks the saved results against current membership, freshness and filters. If enough matches still qualify, it finishes without opening lists or repeating checks, even when the final check used the last allowed request. The report shows `want_reached`, retains the check costs and counts unchecked addresses as pending. If the goal is still short, the remaining budget applies. [CLI recovery details](../automation/resume-collection.md)

**Start checking while lists are loading.** `run --want 5` does it by itself. Add `--cancel-on-goal` and use it with your configured lists and check profile. Existing members and local inputs can start the first batch. Later batches contain newly saved members of the selected collection. Each batch has a fixed job queue. The check request and byte limits, host spacing, rate and match count span all batches. The run deadline includes the wait for the first list and the gaps between batches. Source limits remain separate. When the goal is met, list downloads stop even while earlier checks are finishing. A redirect or retry waiting at that point cannot start another download. Add `--cancel-on-goal` to close unfinished checks too. Without `--want` add `--check-as-collected`. `--no-check-as-collected` loads every list first. A list of more than 10,000 addresses is saved between two batches, because the checks would stand still meanwhile. If the goal is met before, it is not saved.

**The check looks for the pace of your network.** A home router lets only so many new connections through. A faster check loses them, calls live proxies dead and slows down every other program. Workbench asks proxies that have already answered: while they answer, it speeds up; when they fall silent together, it stops, waits and tries again what seemed dead. Until it knows the limit, sites can open slowly for a few seconds. You need not set anything. `--prefilter N` limits the quick connections beside the full checks, 512 by default.

**SOCKS4.** Clash and many antidetect browsers do not support it: add `--protocol socks5` or `--protocol http` for them.

Resuming a paused API collection skips lists that finished successfully in that job. Interrupted lists and changed source plans or local filtering rules require a fresh request. Starting a new job reads the selected lists again.

In `run`, `--want` counts successful checks. Use `--max-items` to cap new collection members separately. Both commands accept `--collect-max-requests` and `--collect-max-bytes` for the whole collection phase. In `collect` alone, `--max-requests` and `--run-max-bytes` also apply to collection. In `run` they remain check budgets.

```sh
# Collect from all sources and check every candidate against example.com
./run.sh run

# Check against your own endpoint
./run.sh run --url https://example.org/health

# Several services, status/body/hash checks: copy the example config first
cp examples/service.example.json data/service.json
./run.sh run --config data/service.json

# Only your own list, no public sources, separate data folder
./run.sh run --no-sources --input data/my-proxies.txt --data data/my-run

# Resume after Ctrl+C / re-check everything from scratch
./run.sh scan --config data/service.json
./run.sh scan --config data/service.json --recheck

# Export without new requests
./run.sh export --top 500 --sort quality
./run.sh export --top 0 --sort speed --min-success 1
./run.sh export --protocol socks5 --max-latency 800 --sort stability

# Need just 20 working German or Dutch SOCKS5 proxies, fast
./run.sh update-geoip          # once: offline country database (DB-IP Lite, ~7 MB)
./run.sh run --country DE,NL --protocol socks5 --want 20 --attempts 1

# Refresh only the proxies that currently pass
./run.sh scan --recheck-passing
# ...or keep the list fresh automatically every 30 minutes (Ctrl+C to stop)
./run.sh run --want 50 --watch 30

# Rate anonymity with an echo judge and keep only elite proxies
./run.sh run --judge-url http://judge.example/azenv.php --min-anonymity elite

# Tune performance and cleanliness
./run.sh run --workers 256 --rate 100 --timeout 8 --connect-timeout 3 --attempts 3
./run.sh run --no-fail-fast   # always run every attempt, e.g. for research
./run.sh run --dnsbl --dnsbl-zone bl.example.org --strict-clean

# Bound what one run may spend, and say what --want is counting
./run.sh run --max-requests 500000 --run-max-bytes 2147483648
./run.sh run --want 20 --count-what ip

# Measure the pipeline on a local fixture: no network, no public proxies
./run.sh bench --bench-items 2000 --bench-n 20

# Delete local databases and exports (keeps settings and denylist)
./run.sh clear-data --yes
```

<details markdown="1">
<summary><b>Service config format</b> (<code>data/service.json</code>)</summary>

```json
{
  "request_profile": "workbench",
  "reputation": { "local_enabled": true, "dnsbl_enabled": false, "dnsbl_zones": [], "timeout": 2.5, "strict": false },
  "anonymity": { "judge_url": "http://judge.example/azenv.php" },
  "targets": [
    {
      "url": "https://example.com/",
      "method": "GET",
      "statuses": [200],
      "contains": "Example Domain",
      "headers": {}
    }
  ]
}
```

| Field | Meaning |
| --- | --- |
| `url` | Required HTTP/HTTPS URL. Redirects are not followed — use the final URL or allow the redirect status. |
| `method` | `GET` (default) or `HEAD`. |
| `statuses` | Accepted status codes, default 200–299. |
| `contains` | UTF-8 text that must be present in the body. |
| `not_contains` | Fail if this UTF-8 text appears, for example on a maintenance page. |
| `content_type` | Required media type. Parameters such as charset are ignored. |
| `min_body_bytes`, `max_body_bytes` | Inclusive size bounds. The run's byte limits still apply. |
| `json_assertions` | Up to 32 conditions on JSON fields. For example, `[{"path":"items.0.ready","op":"equals","value":true}]`. |
| `sha256` | Expected SHA-256 of the full body. |
| `headers` | Safe headers only: `Accept*`, `Cache-Control`, `Pragma`, `User-Agent`, `X-Request-ID`, `X-Client-Version`. |
| `request_profile` | `workbench`, `standard` or `minimal` — neutral User-Agent/Accept presets. |
| `reputation` | Local denylist and DNSBL policy. |
| `anonymity.judge_url` | Optional echo endpoint for anonymity levels (see [FAQ](#faq)). |

Use `exists`, `equals`, `not_equals`, `type`, `contains`, `min` and `max` with dot-separated JSON paths. Add `exists` without a value if a field checked with `not_equals` must be present. The checker distinguishes booleans from numbers. A new response rule selects a version 3 profile so older successful measurements cannot silently satisfy it.

For several independent targets, `scan` and `run` can use spare worker capacity within the host limit. Try `--workers 8 --max-per-host 3` on your own services, or set `"max_per_host": 3` in the body of a check, recheck or quick-test API request. The default is 1. Without the option the CLI checks up to 4 ports of one host together at the end of the queue. The checker respects request pacing, byte budgets and early termination. If a failure could end the check, subsequent targets wait. In `ranked.json`, `probe_targets` records attempts, successes, reliability and skipped targets separately.

To find two distinct IPs in a saved collection, send `{"want": 2, "count_what": "ip", "min_host_interval_s": 0.25}` to `POST /v1/checks/check` or `POST /v1/checks/recheck`. The pause applies between checks of the same host. Two ports on one IP count once. The default unit `endpoint` counts them separately. Only literal IP addresses count in IP mode. Resuming the same job credits its still-valid matches.

For the fastest return after the first match, use `test`, `scan` or `run` with `--want 1 --cancel-on-goal`, or send `{"want": 1, "cancel_on_goal": true}` to either check route. The default lets in-flight replies finish. With cancellation enabled, unfinished checks stay pending and keep their previous results. Started requests and bytes already read still count toward the budget. The job can be `partial` with `goal_met: true` when some addresses remain unchecked.

Both routes accept `protocol` with values `all` (the default), `http`, `https`, `socks4` or `socks5`. For example, `{"protocol": "socks5", "budget": {"max_items": 20}}` queues up to 20 SOCKS5 or SOCKS5H addresses from the selected collection. The protocol filter applies before the item limit. The job counters and export use the same protocol selection as `scan --protocol`.

Use top-level `"workers": 4` and `"rate": 20` on `check`, `recheck` or `quick-test` to limit a job to four worker slots and 20 request starts per second. The API accepts whole numbers from 1 to 128 for `workers` and 1 to 100 for `rate`. Omitting either keeps its existing default. These settings persist on resume and retry. After the run, `GET /v1/jobs/{id}` reports the number of workers allocated, `peak_inflight` for busy slots and `peak_requests` for concurrent transport requests. Slots waiting for pacing or the traffic budget do not inflate `peak_requests`.

While a check runs, use `GET /v1/jobs/{id}?progress=true` to see the last committed queue counts under `progress`. The response includes `total`, `finished`, `unfinished`, `by_state` and the latest event number `last_seq`. Finished items include rejections and failures. Omitting `progress` skips the queue count. Job lists, details and events remain readable while a batch is being written. If the next response stalls, the worker saves completed results and releases the database for pause and cancel requests.

For a running check, the same request also returns the latest saved measurement counters at the top level. `sampled_at` is the Unix timestamp of that sample. `active_requests` counts requests in flight, `peak_requests` is the maximum so far, and `requests` includes those still waiting for a reply. During long waits the worker refreshes the sample about once a second. Until the current run has a sample, use the queue counts and treat missing counters as unknown.

After the run, read `GET /v1/jobs/{id}`. Compare `found` with `requested` or check `goal_met`. A `partial` job can have met the goal with addresses still pending. A `succeeded` job can have checked everything and fallen short. The response includes `stop_reason`, `checked`, `pending`, `passed`, `unique_ips`, `requests` and `bytes` for searches.

After a pause or cancellation, the job details show the last counters saved by the worker. For a limited check, `budget_remaining` reports the unused `requests`, `bytes` and `seconds` for the limits that apply. Resuming the same job preserves spending against both job and profile limits. Time spent paused does not count. While a resumed job is queued or running, use `?progress=true` to see the committed queue.

The background worker saves request and byte counts together with each batch of results. After a crash, recovery keeps the last committed counts, including requests already sent while waiting for a response. An unfinished address stays pending. Work since the last save can be lost if the process exits abruptly.

For saved URL profiles, the job reports `min_success`. Each target must meet this fraction of successful attempts and have at least one success. The worker uses the saved `fail_fast.min_success`, defaulting to two thirds when absent. Named profiles apply each service's own rules. A failed optional service stops consuming requests once it cannot recover. Other services continue while the profile can still pass.

Named services can set `max_latency_ms`. The worker compares it with the slowest successful response across that service's URLs. An equal time passes. A slower success ends that service with `E_TARGET_LATENCY_EXCEEDED`. Independent alternatives can run together while enough services could still pass. Waiting for the shared traffic budget counts toward the job deadline and is excluded from response times and individual request timeouts.

`POST /v1/jobs/{id}/resume` continues a paused check. `POST /v1/jobs/{id}/retry` creates a new job with the same search settings and budgets. It keeps the original queue order, skips completed items and excludes blocked or removed members. The response reports these exclusions in `excluded_blocked` when present. Reuse the same `Idempotency-Key` to retrieve the same retry after a lost response.

If `/retry` returns HTTP 409 with a [service cooldown](../automation/api.md#retry-during-a-service-cooldown), wait for the delay in `Retry-After` and resend the same request with the same key. No new job was queued.

An unexpected HTTP 429 or an unexpected 502, 503 or 504 with a future `Retry-After` stops new requests for the current batch. Completed measurements stay in history. Unfinished proxies remain pending and the active publication stays unchanged. Explicitly accepted statuses still follow the target's configured rules.

Without a valid `Retry-After`, an isolated rejection with HTTP 502, 503 or 504 counts as a failed check. The checker holds up to two such results per target until it has more evidence or the batch ends. If three distinct proxy hosts fail solely with the same unexpected code (502, 503 or 504) from the same target within 60 seconds, it reports a suspected service outage (`TARGET_UNAVAILABLE`). Those checks stay pending. Another HTTP response from that target breaks the streak. Ports, protocols and repeated attempts on one host count as one signal. The checker makes no extra requests to infer an outage.

A broken response never satisfies a body rule. Decoded bytes received before a connection drops still use the check budget. If the remaining budget cannot complete a recheck, the previous result is preserved.

### Collect and check in one API job

Submit `POST /v1/checks/run` with a bearer key and an `Idempotency-Key`. The body below uses a previously saved profile and collection. Replace both IDs with your own.

```json
{"collection_id":"work","profile_id":"office","want":5,"max_seconds":60,
 "prioritize_sources":true,"collect_budget":{"max_requests":4,"max_items":200},
 "budget":{"max_requests":80},"cancel_on_goal":true}
```

The worker reads the configured lists, freezes the selected collection once and checks it under the same job ID. Use `GET /v1/jobs/{id}?progress=true` to see `phase` (`collect` or `check`), collection costs under `collect`, and check costs at the top level. Both phases share the deadline. The check timer fields `time_to_first_pass_s` and `time_to_n_s` appear when those milestones are reached. After the queue is fixed, retrying checks the remaining eligible items without collecting again. CLI `run --check-as-collected` supports overlapping phases.

The combined job reuses fresh results by default. Set `reuse_fresh` to false to force new checks. For `POST /v1/checks/check`, set it to true to opt in. Reuse respects collection, network, profile revision and access identity. `recheck` always measures again.

**Stream committed results.** `GET /v1/jobs/{id}/results?wait_s=5&limit=100` returns server-sent events in completion order. The key needs `jobs.read`, `read.results` and `read.results.detail` for the job's collection. Reconnect with the last event ID in `cursor`. Each connection can wait up to ten seconds. An empty stream means there are no new results in this window. A `check.result` event contains a credential-free address and measurement fields. `reused` distinguishes cached observations. Check `passed` on new measurements, since `state=done` only indicates completion.

Set `history=true` for an optional recheck hint. For passing addresses the worker examines up to 64 earlier observations from the same profile revision and filters for the same scope. After three completed intervals from a successful check to the next observed failure, it suggests checking again after half the median interval or at expiry, whichever is earlier. The actual failure time is unknown. This hint does not extend validity or create a schedule.

**Optional check settings** for `run`, `scan` and `test`

- `--confirm-passed` requires one extra successful HTTP request per URL after the initial checks pass. Confirmation uses the same rules and budgets. An incomplete confirmation leaves the address pending. Supported for URL profiles only.
- `--adaptive-timeout` uses each target's last eight successful response times after five successes. The timeout is at most the configured value and at least half that value. An error resets the estimate. The equivalent JSON profile options are `confirm_passed` and `adaptive_timeout`.
- `run --prioritize-sources` favors lists with more uniquely contributed passing addresses per second of download time. The default sample floor is 20 checks. `source compare ID1 ID2 --collection work --profile-id office --survival --json` reports efficiency and observed survival at 5, 15 and 60 minutes. Missing follow-ups are excluded.
- When the OS reports a disconnected network, checks stop with `LOCAL_NETWORK_UNAVAILABLE`. The previous publication stays active. Unexpected 503s from one target are correlated across the batches of a single streaming CLI run.
- On Linux and macOS, each scan estimates available memory at startup. The response buffer allowance uses up to one quarter of that estimate, subject to existing limits and a minimum of one slot. This does not cap total process memory.

`test --json` and `GET /v1/jobs/{id}` report a partial run with `stop_reason` set to `RATE_LIMITED` or `TARGET_UNAVAILABLE`, the HTTP `target_status`, zero-based `target_index` and `next_attempt_at` (Unix time, or null if unknown). Wait until that time before manually retrying. Watch mode honors the later of the next scheduled check and the supplied retry time. Separate jobs do not share this pause.

</details>

<details markdown="1">
<summary><b>Source list format</b> (<code>proxy_workbench/sources.json</code>)</summary>

A JSON array of strings, one per source:

Fresh installations select 93 of the 118 feeds that the app can read. On 2026-12-22 every feed was read once and 20,100 addresses were tried on two HTTPS sites. 18 feeds had no working proxy that the others lack, or take up to a minute to read. They are read last, an address that only they name is checked last, and they do not count when addresses named by many lists are checked first. So they do not delay the first results. A full check of everything takes several times longer with them: they name almost nine of every ten addresses. You can switch off any feed in **Sources**. A default selection of an earlier version is upgraded if nobody changed it. Custom selections stay unchanged. In the Sources catalog **quick** selects 14 feeds for a shorter collection, and **all-supported** all 93 again (`./run.sh source set all-supported`). On 2026-12-22 the quick ones named 71 of the 83 working proxies among 4,600 addresses. Catalog visibility (134 public-free entries) is separate from readable HTTP/SOCKS feeds: documentation, Tor/MTProto data and unsupported or restricted formats are not downloaded as proxy lists.

On 2026-12-29 the feeds were looked through again. 25 of them had not changed for six weeks to almost four years, and they are off now. Every address of theirs that the [check on GitHub](../vpn/server-lists.md#pre-checked-list-from-github) had found working was also in a feed that is still renewed. If you chose such a feed yourself, the app goes on reading it. You can [switch it on again](../proxies/proxy-sources.md#why-some-lists-are-off) in **Sources**. In **quick** a new feed took the place of one that had stopped.

Five feeds that are renewed several times a day were added then: [proxy-scraper](https://github.com/maximilianfeix/free-proxy-list), [proxy.monster](https://github.com/proxy-monster/free-proxy-list) and [Dahono](https://github.com/Dahono-com/free-proxy-list) under the MIT licence, and two official exports of [free-proxy-list.net](https://github.com/didsoft-ltd/free-proxy-list) under CC BY 4.0. On that day 4 to 7 of every 100 addresses in them were among those that the check on GitHub had found working.

- `https://…/list.txt` — plain HTTP/CONNECT list (`IP:port` or `scheme://IP:port`);
- `socks4 https://…/list.txt` / `socks5 https://…/list.txt` — SOCKS lists without a scheme;
- `auto https://…/list.txt` — protocol unknown: every address is tried as HTTP, SOCKS4 and SOCKS5;
- `text https://…` — any web page, CSV or HTML table: every `ip:port` in it is collected;
- `http-fields https://…` — `IP:port:country` lines;
- `geonode https://proxylist.geonode.com/api/proxy-list?...` — paginated Geonode JSON API.

Remote lists are streamed with limits (32 MiB, 64 KiB per line, 500,000 candidates, 5 redirects by default; see `--source-max-*`). Per-source results are written to `data/sources-report.json`. Authenticated proxies, hostnames and non-public IPs are rejected. `--detect-protocols` tries addresses without a protocol from your own `--input` files as HTTP, SOCKS4 and SOCKS5.

</details>

<details markdown="1">
<summary><b>All CLI options</b></summary>

Run `./run.sh --help` for the complete list: `--input`, `--sources`, `--no-sources`, `--source-timeout`, `--url`, `--config`, `--request-profile`, `--attempts`, `--timeout`, `--workers`, `--rate`, `--max-bytes`, `--denylist-file`, `--local-denylist/--no-local-denylist`, `--dnsbl`, `--dnsbl-zone`, `--reputation-timeout`, `--strict-clean`, `--judge-url`, `--min-anonymity`, `--connect-timeout`, `--fail-fast/--no-fail-fast`, `--protocol`, `--max-latency`, `--country`, `--want`, `--count-what`, `--max-requests`, `--run-max-bytes`, `--geoip-db`, `--recheck`, `--recheck-passing`, `--watch`, the `bench`, `update-geoip` and `serve` commands with `--bench-items`, `--bench-n`, `--host`, `--port`, `--api-token`, `--top`, `--sort`, `--min-success`, `--data`.

| Flag | What it actually is |
| --- | --- |
| `--workers N` | **A ceiling, not a number of simultaneous checks.** The pipeline starts fewer threads when there is less work, when the source list is small, or when the rate limit says so; `N` is the most that may ever run at once. Raising it above the default (128) can only help a run that is genuinely concurrency-bound. |
| `--rate N` | Space request starts across a check, including the judge, speed test and capability checks. After HTTP client setup, Workbench checks the cooldown and budget again at dispatch. Cancellation during setup costs no request. Waiting for the byte allowance cannot build up a burst of starts. Replies can still overlap within the worker and host limits. |
| `--max-requests N` | Request budget for one run. `0` means no ceiling. When requests are scarce, the checker prioritizes finishing checks already in progress. With one target and three attempts, six requests can complete two addresses. An early rejection frees unused attempts. Incomplete addresses stay pending. |
| `--run-max-bytes N` | Byte budget for one run, counted over what the run actually transferred. `0` means no ceiling. Same rule as above. |
| `--want N` | In `test`, `scan` and `run`, stop starting requests as soon as N matches are confirmed. Responses already in flight can yield extra matches. Incomplete checks stay pending. The default `0` checks everything. |
| `--min-host-interval S` | Wait S seconds after a check finishes before checking another port on the same host. A positive pause serializes that host even with multiple slots. Different hosts can still run in parallel. The default `0` uses only the per-host concurrency limit. |
| `--count-what endpoint\|ip\|exit` | What `--want` counts: candidate endpoints, unique IPs behind them, or IPs a check confirmed as the exit address. These are three different numbers, and the default (`endpoint`) is the one that is easiest to reach. |
| `bench` | Runs the pipeline against a **local synthetic fixture** and prints throughput, time to first result and time to N. No sockets, no DNS, no public proxies — a number from `bench` is a measurement of the pipeline, not of the internet. |

</details>

<a id="-rotating-proxy-gateway"></a>

## Rotating proxy gateway

The gateway uses matching proxies from the latest export. By default, it listens on this computer at `127.0.0.1:8899`. To share it with another device on a trusted local network, explicitly enable LAN access with `./run.sh gui --lan`. The QR code contains the computer’s LAN address and a session password. Treat it as a password.

The local endpoint is **HTTP/SOCKS5 TCP only**. SOCKS5 UDP ASSOCIATE, Telegram calls and games that require UDP are not implemented by this local gateway; use a dedicated VPN/tunnel for those workloads.

```sh
curl -x http://127.0.0.1:8899 https://example.org/
curl -x socks5h://127.0.0.1:8899 https://example.org/
```

- Every new TCP connection takes the next proxy (`--rotate random` picks at random).
- If a proxy fails, the same connection is retried through another one (up to 7). The failed one waits a minute behind the others. After two failures in a row it rests for 5 minutes.
- Plain `http://` requests reach HTTP proxies directly, because many of them allow CONNECT only to port 443.

On a server, start it with `./run.sh gateway` and narrow the pool with the usual filters, for example `gateway --protocol socks5 --country DE --max-latency 1500`. Binding to a network address requires `--host 0.0.0.0 --lan` and a password: `--gateway-token <secret>`, or the `PROXY_WORKBENCH_GATEWAY_TOKEN` variable; when it is not given the gateway makes one and prints it. Clients then log in with any user name and that password, over HTTP Basic or SOCKS5 user/password.

**The gateway password is not the API token.** They are separate identities on purpose: whoever knows the password you handed to a phone must not be able to read the published snapshot, and a leaked API token must not be a working proxy. Pass `--api-token` to `serve` and `--gateway-token` to `gateway`; `compose.yml` shows both variables.

Browser without extensions: use `http://127.0.0.1:8765/pac` as the automatic proxy configuration URL. It serves the 10 best matching proxies and accepts the same filters as the API, for example `/pac?country=DE`. `/clash` returns a complete Clash / Mihomo config.

## API and keys: `/v1`

The GUI and `./run.sh serve` default to `http://127.0.0.1:8765`. The separate `make_control_api` server defaults to port 8766. Use the actual port printed at startup. On loopback, `/v1/health` and `/v1/version` work without a key. Protected operations need a key with the corresponding permissions.

Create the first administrator key locally in **API Keys** or with `./run.sh api-key bootstrap`. The secret appears once. Set `PROXY_WORKBENCH_ADMIN_KEY` in your environment to manage keys. Use a separate read-only key to retrieve results.

```sh
# Set PROXY_WORKBENCH_ADMIN_KEY first
./run.sh api-key list
./run.sh api-key create --name reader --permission read.results --permission read.status
# Set KEY_ID to the key you want to manage. Choose one operation.
# ./run.sh api-key rotate --key-id "$KEY_ID"
# ./run.sh api-key revoke --key-id "$KEY_ID"
```

Set `PROXY_WORKBENCH_KEY` to the read-only key for these examples. See the [API guide](../automation/api.md) and [OpenAPI document](../../proxy_workbench/openapi.json).

```sh
curl -H "Authorization: Bearer $PROXY_WORKBENCH_KEY" http://127.0.0.1:8765/v1/service
curl -H "Authorization: Bearer $PROXY_WORKBENCH_KEY" http://127.0.0.1:8765/v1/results
```

```python
import os
import httpx

key = os.environ["PROXY_WORKBENCH_KEY"]
r = httpx.get("http://127.0.0.1:8765/v1/results",
              headers={"Authorization": f"Bearer {key}"}, timeout=10)
r.raise_for_status()
for item in r.json()["items"]:
    print(item["proxy"])
```

```js
const key = process.env.PROXY_WORKBENCH_KEY;
const r = await fetch("http://127.0.0.1:8765/v1/results", {
  headers: { Authorization: `Bearer ${key}` },
});
if (!r.ok) throw new Error(String(r.status));
for (const item of (await r.json()).items) console.log(item.proxy);
```

**What a key may do.** Permissions (`read.results`, `jobs.submit`, `export.create`, `admin.keys`, …) say *which* operations are allowed; the resource scope says *over what*: a key scoped to a collection does not see another collection's results, jobs, export artifacts or pool, and an object outside the scope answers exactly as a missing one does. Exporting vault references through the API requires `export.secret`. The separate **My proxies** workflow can export plaintext credentials with explicit confirmation.

If the list is empty, `./run.sh diagnose zero` reports the stage, counters and suggested action.

<a id="-local-api-use-the-proxies-from-your-own-code"></a>

## Local API: use the proxies from your own code

While the GUI is open, a read-only API runs on `http://127.0.0.1:8765` (this computer only). On a server, start it with `./run.sh serve` (Windows: `.venv\Scripts\python proxytool.py serve`). It serves the latest export and picks up every new one automatically, so it can run next to `run --watch`.

| Request | Returns |
| --- | --- |
| `GET /random` | one random working proxy; `limit=5` for several |
| `GET /proxies` | all working proxies, best first (the export order) |
| `GET /pac` | proxy auto-config for browsers with the 10 best matching proxies |
| `GET /clash` | Clash / Mihomo config with an automatic fastest-proxy group |
| `GET /status` | how many are available, when the export was built, which services were checked |

Filters for `/random` and `/proxies`: `protocol=http\|https\|socks4\|socks5`, `country=DE,NL`, `max_latency=800` (ms), `anonymity=anonymous\|elite`, `limit=N`, `format=json\|txt\|hostport` or [the key of a program](../proxies/export-formats.md#command-line-and-api), for example `format=squid`.

```sh
curl "http://127.0.0.1:8765/random?protocol=socks5&country=DE&format=txt"
# socks5://203.0.113.7:1080
```

```python
import httpx

proxy = httpx.get("http://127.0.0.1:8765/random?protocol=http&max_latency=1500&format=txt").text.strip()
print(httpx.get("https://example.org/", proxy=proxy, timeout=15).status_code)
```

JSON rows contain `proxy`, `protocol`, `host`, `port`, `country`, `exit_ip`, `exit_country`, `anonymity`, `latency_ms`, `jitter_ms`, `reliability`, `uptime`, `checks`, `score`, `checked_at`. The GUI shows the address with a **Copy** button under the download buttons; change the port with `gui.py --api-port 9000` or turn it off with `--no-api`.

To reach the API from other machines (for example from Docker), bind it to a network address and set a token: `serve --host 0.0.0.0 --api-token <secret>` or the `PROXY_WORKBENCH_API_TOKEN` variable. Clients then send `Authorization: Bearer <secret>`.

## Docker (headless CLI)

Run scans on a server or NAS without installing Python. The image contains the CLI only; the browser GUI stays on your own machine.

```sh
docker build -t proxy-workbench .
mkdir -p data
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/data:/app/data" \
  proxy-workbench run --url https://example.org/health --judge-url http://judge.example/azenv.php
```

Serve fresh proxies to other containers: one container re-checks, the other answers API requests from the same data folder.

```sh
# Set distinct values for PROXY_WORKBENCH_API_TOKEN and PROXY_WORKBENCH_GATEWAY_TOKEN.
docker run -d --name pw-check --user "$(id -u):$(id -g)" -v "$PWD/data:/app/data" proxy-workbench run --want 50 --watch 30
docker run -d --name pw-api --user "$(id -u):$(id -g)" -p 127.0.0.1:8765:8765 -e PROXY_WORKBENCH_API_TOKEN \
  -v "$PWD/data:/app/data" proxy-workbench serve --host 0.0.0.0
docker run -d --name pw-gateway --user "$(id -u):$(id -g)" -p 127.0.0.1:8899:8899 -e PROXY_WORKBENCH_GATEWAY_TOKEN \
  -v "$PWD/data:/app/data" proxy-workbench gateway --host 0.0.0.0 --lan
```

The [GitHub Container Registry image](https://github.com/DavidVoitenko/proxy-workbench/pkgs/container/proxy-workbench) is available as `ghcr.io/davidvoitenko/proxy-workbench:3.1.0` and `ghcr.io/davidvoitenko/proxy-workbench:latest`.

## Where your data lives

Run `proxy-workbench --print-paths` to locate the data folder. See [Privacy and responsible use](../privacy.md) for network destinations, credentials and browser storage.

| How you run it | Data folder |
| --- | --- |
| Source checkout (`./run.sh`, `Start.bat`, `Start.command`) | `data/` next to the project (git-ignored) |
| pipx / `pip install` | the per-user data folder for your operating system |
| Installed build (`.app`, `.exe`) | your own per-user folders: `~/Library/Application Support/proxy-workbench` on macOS, `%LOCALAPPDATA%\proxy-workbench` on Windows, `$XDG_DATA_HOME/proxy-workbench` on Linux |
| Portable build (only if you ask for it) | next to the program, inside the `.app` or beside the `.exe` |

An installed program **never** writes into its own folder: `.app` bundles and `Program Files` are read-only, and a build that tried would not start. Portable mode is opt-in (a `proxy-workbench-portable.json` file next to the program) and never happens just because a folder happens to be writable.

| Path | Content |
| --- | --- |
| `data/proxies.sqlite3` | candidates, profiles, jobs and observations |
| `data/personal.sqlite3` | addresses and metadata for persistent entries in **My proxies** |
| `data/exports/` | `proxies.txt`, `ranked.csv`, `ranked.json`, `http.txt`, `https.txt`, `socks4.txt`, `socks5.txt`, `hostport.txt`, `proxychains.txt`, `proxy.pac`, `clash.yaml`, `status.json` |
| `data/sources-report.json` | per-source rows, rejects and errors |
| `data/source-freshness.json`, `data/proxy-lists.json` | the days when proxy lists last changed, without addresses |
| `data/geoip/dbip-country-lite.csv.gz` | optional offline country database |
| `data/denylist.txt` | your IP / CIDR / proxy rules (`#` comments allowed) |
| `data/gui-settings.json` | GUI settings |

In **Sources → My proxies**, import up to 1,000 lines at a time. Session entries stay in memory until the app exits. Persistent entries use the OS vault for credentials. Explicitly confirming an export with credentials creates a plaintext file.

`./run.sh clear-data --yes` removes the main database, runtime reports and exports. It leaves settings, the denylist, personal entries, annotations, backups, browser storage and downloaded copies.

## Troubleshooting

- **macOS blocks `Start.command`:** right-click → Open once, or run `./run.sh` from Terminal.
- **Windows says Python is missing:** install Python 3.11+ from python.org with the *py launcher* option enabled.
- **Wrong Python / broken environment:** delete only the `.venv/` folder and start the launcher again.
- **“Data folder is busy”:** another GUI or CLI process uses the same `data/` folder — stop it first.
- **No results:** check the **Sources** report, your denylist, DNSBL zones and whether the target URL itself is reachable.

<a id="-faq"></a>

## FAQ

**Does this make me anonymous?**
No. Proxy Workbench measures _reachability and latency_. A public proxy sees your IP, your destination and — for plain HTTP — your traffic. Never send passwords, cookies or tokens through untrusted public proxies. Proxy Workbench itself sends no telemetry and has no accounts.

**How long does a full scan take?**
There is no fixed duration: it depends on the number of candidates, their timeouts, the target services, and your connection. Use fewer sources or the **Quick** preset for a shorter run. Progress is saved so you can stop and resume later.

**Why did a proxy that works in my browser fail here?**
Redirects are not followed, TLS certificates are verified, and each target must pass on its own threshold. Check **Details** for the exact error of every attempt.

**What do transparent / anonymous / elite mean, and which judge should I use?**
A *judge* is any page that echoes back the IP and headers it received — for example an `httpbin`-style `/get` endpoint or an `azenv.php` script (ideally one you host yourself). Proxy Workbench asks it directly to learn your public IP (kept in memory only, never saved; when the judge answers over both IPv4 and IPv6, it is asked once over each, because a proxy may pass on either address), then once through every working proxy:

| Level | Meaning |
| --- | --- |
| `transparent` | your real IP is visible to the site |
| `anonymous` | your IP is hidden, but the proxy announces itself (`Via`, `X-Forwarded-For`, …) |
| `elite` | neither your IP nor proxy headers are visible |
| `unknown` | the judge request through the proxy failed |

Use an **`http://`** judge: through an HTTPS tunnel a proxy cannot add headers, so every proxy would look elite.

**I only need a few proxies. Do I have to wait for the whole list?**
No. Set **Stop after finding** in the GUI or `--want 20` in the CLI. Addresses that worked in earlier scans are tried first, then those that several lists of the last day name, then the rest in random order. In a check on 2026-12-22 one address in 35 worked when twelve lists or more had it, and one in 1,000 when only one list had it. The scan stops as soon as 20 match. A home router or a provider may refuse new connections when there are too many. The scan then slows down and tries those addresses again instead of calling them dead. The first finds can be neighbours: in one check 38 of 50 proxies stood in two networks, although they led out at different addresses. Run it again later to continue where it stopped. The **Quick** preset (1 attempt, short timeouts) makes it even faster.

**Free proxies die quickly. How do I keep my list working?**
Press **Re-check only matching proxies** (or `./run.sh scan --recheck-passing`): only the proxies that currently pass are measured again. `--watch 30` repeats this every 30 minutes and rewrites the export files each time. Sort by **uptime** to put the proxies that survived the most re-checks first.

**How do I get proxies from a specific country?**
Download the country database once (**Sources → Country database**, or `./run.sh update-geoip`), then enter the countries (`DE, NL`) in the GUI or pass `--country DE,NL`. Addresses from other countries are skipped before any request is sent. Results from a country-limited run are kept, so a later run for all countries does not check them again. Country data: [DB-IP](https://db-ip.com) (CC BY 4.0) plus the country field of Geonode sources.

**What does “clean” mean?**
The IP is not in your local denylist and (if enabled) not listed by the DNSBL zones you chose. It is a reputation signal, not a guarantee of safety.

**Can I use my own proxy list only?**
Yes: `--no-sources --input my.txt`, or paste/upload a TXT on the **Sources** tab.

**What may I check?**
Check only endpoints and sources you are allowed to use, and follow the applicable service terms and laws.

## Roadmap

### Done

- Interface in 24 languages
- `pipx install` and a single `proxy-workbench` command
- Desktop app: macOS menu bar, Windows installer, per-user data folders
- Persistent pools, schedules, profiles with revisions and list import
- API keys with permissions, scope, rotation and audit
- Diagnostics funnel, backups and restore with preview
- Checking authenticated proxies in **My proxies**
- Anonymity level detection (transparent / anonymous / elite)
- Per-protocol `host:port` exports
- Country column and filters from a local GeoIP database
- “Find N and stop” mode and presets
- Re-check only matching proxies, `--watch` auto-refresh and uptime history
- Source ratings and proxychains export
- Docker image for headless servers

### Planned

- Signed and notarized builds, automatic updates
- PyPI package

Have an idea? Open a [feature request](https://github.com/DavidVoitenko/proxy-workbench/issues/new/choose) or start a [discussion](https://github.com/DavidVoitenko/proxy-workbench/discussions).

## Contributing

[Read the contribution guide](../../CONTRIBUTING.md)

Bug reports, new sources, translations and code are welcome — open an [issue](https://github.com/DavidVoitenko/proxy-workbench/issues) or a pull request. Tests run entirely on local mocks:

```sh
python -m unittest discover -s tests -t . -v
```

For a 15-minute API and memory test on macOS or Linux, run `python -m tests.support.soak_api --seconds 900` from the repository. Four clients poll job state while a worker rechecks 24 synthetic addresses per job. It uses a temporary database and a loopback HTTP server. The last JSON line reports response times, HTTP status counts, database checks and resident memory for the combined process, including the clients.

Found a vulnerability? Please report it privately through [GitHub security advisories](https://github.com/DavidVoitenko/proxy-workbench/security/advisories/new) rather than a public issue.

If Proxy Workbench saved you time, **a ⭐ on GitHub helps other people find it.**

## Responsible use

[Privacy and responsible use](../privacy.md) explains what connects, how to opt out and what stays on your device. Proxy Workbench sends no telemetry.

Test only authorized endpoints. Respect site rules and local laws. Do not bypass access controls or harm others. Keep passwords, payment details and API keys out of traffic through public proxies.

## License

[AGPL-3.0-only](../../LICENSE). Built-in source lists belong to their respective maintainers; their content, availability and licensing may change at any time.

## Version history

### New in 4.7.0

- **[Your home internet while travelling](../start/home-exit.md)** and **[a kit before a trip](../start/before-a-trip.md)** are set up in the window of the app.
- **[Android 8 and 9](../phone/old-android.md).** The app installs on old phones and TV boxes. On a [television](../start/android-tv.md) you can enter your own server from a phone.
- **[Help in three questions](../start/it-does-not-work.md#tree)** and a search through the [messages of the app](../start/messages.md).
- **[Family and friends](../start/family.md).** A new server address reaches the guests in one message. [Home computer](../start/home-pc-remote.md) · [Minecraft with a friend](../start/minecraft-with-friend.md)
- **Connection.** [A WireGuard file](../start/wireguard-linux-window.md) · [The better way for a new site](../vpn/network-modes.md#the-better-way-for-each-new-site) · [Spare places for downloads](../start/without-internet.md#backup-places-on-desktop-and-android) · [An update without a break](auto-update.md#without-a-break)
- **Windows and Mac.** After you shut down or sign out, the previous internet settings come back by themselves.

### New in 4.6.1

- **[The VPN in Docker](../automation/docker.md)** connects again on computers with an Intel or AMD processor.
- **[The package for a router with OpenWrt](../start/openwrt-vpn.md)** connects, and says “Connected” only when the VPN works.
- **[Android](../start/phone-android.md)** keeps the connection while the screen is off and remembers the servers of the chosen country.
- **[Application routes on Windows](../gateway/app-routes-windows.md)** no longer cut the first connection.
- [The Telegram bot](https://t.me/ProxyWorkbenchBot) answers every message and understands typing mistakes. The whole app speaks 24 languages.

### New in 4.6.0

- **iPhone and iPad.** [Add our profile to free sing-box](../start/iphone-auto-switch.md), [put a shortcut on the Home Screen](../start/iphone-home-screen.md) or [use the built-in VPN](../start/iphone-built-in-vpn.md). [Bot and QR code](../start/iphone-telegram.md) · [Telegram proxy only](../start/free-telegram-proxy.md)
- **At home.** [Find nearby devices](../vpn/nearby-devices.md), [install on TV](../start/android-tv.md), [share with a console](../start/xbox.md) or [set up OpenWrt](../start/openwrt-vpn.md). [Family invitations](../start/family.md) · [Remote access](../start/home-pc-remote.md)
- **Connection.** [Choose DNS inside the VPN](../vpn/protected-dns.md), [test a game connection](../vpn/game-mode.md), [check calls or pin a site](../vpn/site-fit.md). [Three ways into your server](../start/own-server.md) · [Key storage](all-tools.md)
- **Tools.** [Offline installers](../start/without-internet.md) · [Team access](../start/small-team.md) · [Compare sites](../proxies/page-from-countries.md) · [Examples for collecting data](../automation/data-collection-tools.md) · [Full manual](manual.en.md)

### New in 4.5.0

- **A site from the country you choose.** The other sites stay as they were. [More](../vpn/site-country.md)
- **Checks with one button:** is the connection fast enough for video, is any VPN hiding your address, which other VPN is in the way. [More](../vpn/trust-and-checks.md)
- **VPN on an iPhone** from one page. [Step by step](../start/iphone-telegram.md)
- [One large button and language settings](look-and-reading.md) · [Scan a server QR code](../start/i-have-a-key.md) · [Ready-made site rules](../start/whole-computer.md) · [Android settings and Tasker](../start/phone-android.md)
- [Video, weak and strict networks](../vpn/network-modes.md) · [Certificates and OONI](../vpn/certificate-errors.md) · [Browser check](../start/check-connection.md) · [Updates](auto-update.md)

### New in 4.4.0

- **Get the internet back after any VPN.** The app finds what is left of it and, when you agree, puts everything back. [Step by step](../start/fix-internet.md)
- **A connection that does not jump** between free servers, and another server when a site refuses the first one. [More](../vpn/site-fit.md)
- **Android** keeps the protection while the network changes and after sleep.
- **A file for your router** with your own server. [Step by step](../start/home-router.md)

### New in 4.3.1

- **Connecting is faster.** The app no longer waits for servers that stay silent, and one dead address does not hold up the others.

### New in 4.3.0

- **A spare server** takes over in about three seconds when the present one dies.
- **Android** together with the car, messages and calls over Wi-Fi. Banks do not go through a stranger’s server.
- **The home:** a rule for each device, a kids mode, fewer ads on the TV. [Step by step](../start/home-gateway.md)

### New in 4.2.0

- **AI services:** the app knows in which countries they open and begins with these.
- **“Only these programs through the VPN”** on Windows and Linux.
- **The Android app installs by cable** from the desktop app.

The [list of changes](../../CHANGELOG.md) has everything.

### New in 4.1.1

- **A new website and front page on GitHub.** The website is new and stands on [proxyworkbench.com](https://proxyworkbench.com/) (old links lead there by themselves). The front page on GitHub is new as well.
- **Repairs.** “Always hide my address” no longer mixes servers up when the connection changes mid-check, Windows retries briefly held files when saving or updating, and allowing public servers as a search ends retries immediately.
- **More banks protected.** The local gateway keeps 55 more bank addresses in France, Germany, Italy, Japan, Poland and Spain away from free proxies.
- **[Terms of use](../terms.md).** A plain-language page says whose servers these are, who answers for what and where to write.
- **[Download tools through the local gateway](../gateway/download-tools.md).** Step-by-step examples for `wget`, `curl`, `aria2` and `yt-dlp` without leaving the gateway password in process arguments.

### New in 4.1.0

- **Countries without riddles.** You see how many servers of a country work and how many are in the lists, and choose any of them. [Choose a country](../start/choose-country.md).
- **What the app is doing now** stands below the big button in one line.
- **A list checked every three hours.** GitHub checks the open lists and publishes the servers and free proxies that answered. [How it works](../vpn/server-lists.md).
- **On the phone:** what opens through the server, games and calls, closed networks, a pause, a new address by the clock, sharing the VPN with a TV. [Android](../start/phone-android.md).
- **[A browser extension](../start/extension.md)** for a computer on which programs cannot be installed. A ready-to-use archive is on the website.
- **Stricter protection:** with “Always hide my address” the app asks before it reads a list without a connection.

### New in 4.0.0

- **Open blocked sites.** On the new page **Internet**, press **Connect**. The app finds a free server by itself and moves to another one if it dies. [Start here](../start/connect.md).
- **Your own proxy.** Press **I have my own proxy**, paste the line from the seller and press **Check and connect**. [How to do it](../start/own-proxy.md).
- **Phones:** an app for Android with the same button, and three ways for an iPhone. [Android](../start/phone-android.md) · [iPhone](../start/phone-iphone.md).
- **Pass the app on** without internet. [How to do it](../start/without-internet.md).
- **Rotating gateway:** change the exit automatically when a site refuses, export to antidetect browsers, a proxy with many IPv6 addresses of your server.
- **For experienced people:** [your own server](../start/i-have-a-key.md), [setting one up](../start/own-server.md), [sharing your internet](../start/help-relatives.md), Tor, Cloudflare WARP and tunnels.
- **Fixed:** protection of banking and mail sites in the Docker gateway, the system proxy on macOS and Windows, several Windows failures.

### New in 3.3.3

In **Gateway**, [check your own IP or a published exit](../vpn/connection-review.md#check-my-ip-or-a-measured-exit).
Online lookups require explicit permission to share the address. In **Results**,
[identify a service that returned a gateway error](../vpn/target-health.md#identify-a-gateway-error-when-the-direct-check-covered-another-service)
without repeating requests. On Linux you can [upgrade an AppImage alongside its previous version](portable.md#upgrade-a-linux-appimage-and-keep-the-previous-copy).

In Desktop, [import several profiles together](../development/asset-catalog.md#import-selected-profiles-in-desktop),
[resume a saved Webshare queue](../proxies/provider-replacement.md#work-through-a-webshare-queue-in-desktop)
or [export a personal gateway for ZeroOmega](../gateway/omega-profile.md#download-from-desktop).
After an outage, [compare saved DNS checks](../vpn/target-health.md#distinguish-dns-failures-from-connection-loss).
A dedicated Linux home gateway can [restore active sharing on the same uplink](../development/vpn-linux-tun.md#restore-active-home-sharing).

The [Windows tunnel service](../development/vpn-windows-service.md) is experimental and
requires a separate [administrator kit](../vpn/windows-tunnel-kit.md). Keep
[local recovery instructions](../development/vpn-windows-service.md#local-recovery) offline.
The computer can stay disconnected after a crash. Filter enforcement still
needs testing on Windows. You can also
[check a client upgrade](../vpn/vpn-subscription.md#check-the-installed-mihomo-core-from-desktop)
or [download a signed update from your mirrors](update-mirrors.md#download-in-desktop).

In **Results**, [show the latest private TLS node checks](../proxies/personal-nodes.md#see-live-results-and-continue-a-stopped-check)
or [inspect a partial direct comparison](../proxies/control-intervals.md). Use
**Gateway → Personal TLS nodes → Review unfinished rows** after cancellation.
On a dedicated Linux machine, [authorize automatic tunnel recovery](../development/vpn-linux-tun.md#recover-after-a-network-change)
only if you accept reconnecting through a different network.

Open **Gateway → Personal TLS nodes** to [check your own VLESS, VMess or Trojan links](../proxies/personal-nodes.md#check-nodes-in-desktop) against your
HTTPS service. Under **Sources → My proxies** you can [save an SSH profile](../gateway/ssh-port.md#my-ssh-servers-in-my-proxies) for a future connection.

For repeated failures, [compare connectivity across saved jobs](../vpn/target-health.md#check-whether-connectivity-returned)
before removing an address. [Compare target and exit families](../proxies/personal-history.md#compare-exit-and-target-families-in-one-run)
with your own HTTPS echo endpoint. On Linux you can [stop sharing with LAN devices](../development/vpn-linux-tun.md#control-home-sharing-in-desktop) while keeping the host tunnel.

Open **Results → Local check failures → Compare the whole job** for a
[diagnosis across all intervals](../vpn/target-health.md#read-the-overall-diagnosis).
If one path failed, open its history from the summary. To maintain a private
collection, [add new records and change selected passwords together](../automation/migration-from-scrapoxy.md#compare-and-reimport-a-fresh-list).

[Check both IP families in Desktop](../proxies/personal-history.md#check-both-families-in-desktop),
[choose a port for a trusted network](../gateway/trusted-networks.md#choose-a-private-exit-for-each-trusted-network)
or [allow private searches over MCP](../automation/mcp-status.md#let-an-agent-check-its-own-collection).
Before setting up a [home gateway](../development/vpn-linux-tun.md#use-a-dedicated-home-gateway)
read the Linux installation and local recovery steps. The gateway can
block all other forwarding on that machine.

You can [compare IPv4 and IPv6 in one command](../proxies/personal-history.md#run-both-checks-now-from-the-cli),
[follow a local IPRoyal export](../proxies/iproyal.md) or
[compare saved Decodo counters](../proxies/provider-invoice.md#compare-two-saved-decodo-readings).
For an authorized site, use [local Compose workers](../automation/change-monitor.md#run-the-converters-with-docker-compose)
or [Crawlee's native configuration](../automation/crawlee.md#use-a-native-crawlee-configuration).

On Windows, [set up quiet sign-in](windows-login.md) and
[check the routes selected for your personal tunnel](../development/vpn-windows-status.md#read-routes-in-desktop).
After a Wi-Fi change, [confirm the connection again](../vpn/vpn-wake.md#events-and-limits)
before resuming a personal port.

You can [compare a private check with a trusted file](../proxies/integrity.md),
[export group ports for your browser](../gateway/browser-groups.md) and
[test client recovery on a separate port](../development/network-lab.md).
For managed environments see [PAC review](../gateway/corporate-pac.md) and
[workload configuration](../gateway/workload-proxy.md).

Use [guest keys](../gateway/team-access.md) for read-only access to reviewed public lists.
The [device ledger](../phone/device-usage.md) can enforce a [shared listener ceiling](../gateway/listener-usage.md).
A separate [timed trial export](../proxies/provider-cost.md) supports invoice reconciliation.
On a Mac with a ready model, ask for a [local explanation](../development/local-explanation.md)
of a saved attempt in Results. Use [workspace plans](../automation/workspace-plan.md) to
upgrade a stopped workspace into a new directory or [archive complete old checks](../development/orphans.md)
on an independent copy.

For a purchased batch, open **Sources → Review a purchase** and choose **Assess the batch using saved checks**.
See [how to read your assessment](../proxies/purchase-history.md), [compare regions for your own site](../proxies/region-report.md)
or [check a supplied certificate chain](../gateway/corporate-chain.md).

In **Sources → Test my providers → Plan a comparison**, choose a saved HTTPS profile and 2–5 providers in one store. **Preview checks** shows the sample size and traffic estimate. [Start comparison](../proxies/provider-trial-ui.md) sends real requests after confirmation and may incur charges. To review saved checks offline, open **Sources → Compare my providers → [Network overlap](../vpn/network-overlap.md)**. The seven-day success rate counts only confirmed outcomes.

In **Results → [Regional redirect review (HAR)](../proxies/redirect-report.md)**, compare saved recordings of your own site without replaying requests.

Two local CLI workflows require a preview before writing.

- Run `proxy-workbench gallery-bundle plan --bundle bundle.json --db ./data` for an existing database. To [install the whole batch](../proxies/gallery-bundle.md), replace `plan` with `install` and add `--confirm-sha256` with the checksum for that database.
- To [create a stopped group](../gateway/group-plan.md#creating-stopped-groups), set `"create": true` in the file. Close the app and run `proxy-workbench group-plan plan --data ./data groups.yaml`. Replace `plan` with `apply` and add `--confirm PLAN_ID --approve-create CREATE_ID`. If the preview also includes `policy_id` for `destinations`, add `--approve-policy POLICY_ID`. Take all values from the same preview.

See [DNS lab](../vpn/dns-lab.md) for `proxy-workbench dns-lab compare` with a saved baseline. To check for free database pages, run `proxy-workbench orphans --data ./offline-copy --dry-run` on a stopped copy before [compacting into a new file](../development/orphans.md#compact-free-pages-into-a-new-file).

Under **Sources**, [import a bundled profile](../proxies/profile-gallery.md) for the API and CLI. In the opt-in VPN panel you can name a device, review supported formats and [renew its local subscription](../vpn/vpn-subscription.md). Network changes invalidate old links.

Link [Webshare, Proxy-Cheap, Proxy-Seller or Decodo Residential](../proxies/personal.md) in **Sources**. Expand a personal entry's score to inspect seven days of results, gaps and recent failure series. A gap does not establish downtime.

Use `proxy-workbench service-evidence --file checks.json` to read [saved service observations](../vpn/target-health.md). Inspect the [local export notification history](../automation/export-events.md) with `proxy-workbench export-events --data ./data --status`. Neither command makes network requests.

Use `GET /v1/jobs?compact=true` for a smaller [job list](../automation/api.md). To investigate failures, [compare two saved checks](../proxies/check-explanation.md) with `proxy-workbench explain-check first.json --compare second.json`. Read [how service failures are interpreted](../vpn/target-health.md) before attributing an outage.

Under **Sources**, set [concurrent check limits by provider](../proxies/provider-limits.md). Choose an unlocked encrypted file to retain a setting across restarts. Session limits stay in memory.

Use **Review a purchase** to [inspect an imported batch](../proxies/purchase-history.md) by provider and date. Enter the refund deadline in UTC. The report separates unchecked entries from access failures and site errors. Check the timestamps and counters before sharing the JSON.

Use **Results → Local check failures** to [review saved failures](../vpn/target-health.md)
outside the published pool. On **Rotating Gateway**, [Active connections](../gateway/gateway-stats.md)
shows only open relays for the selected listener. In **Sources**, choose
[Check provider usage](../proxies/provider-usage.md) to compare a provider’s bill
with complete private gateway sessions.

The opt-in [VPN preview](../development/vpn-foundation.md) checks personal profiles and saved evidence. Device routing remains off.

Use **Sources** to manage [private accounts](../proxies/personal.md). The **?** controls explain the judge, DNS blocklists, anonymity ratings, PAC and session settings. In **Results**, copy a fresh address as a URI or host and port, add a local deny rule or recheck the selected records. The history lets you undo a deny rule.

The recheck button on one row can queue that address while a desktop scan or collection is running. Repeated clicks on one address count once. Up to 50 distinct rows from the same collection and profile can wait in memory. Cancel them from **Results** without stopping the scan. After a successful run the worker checks the saved measurements again and skips changed, removed or newly denied entries. Stopping the scan or closing the app cancels pending work. A request already on the wire may still finish.

For a fresh row, choose a client in the copy menu to get a connection setting for curl, Requests, HTTPX, Playwright or Scrapy where the protocol is supported. These snippets include the selected proxy address only. Use them with a service you control. They do not include a destination or credentials.

The interactive recheck accepts a selection, page or all matches, up to 50 distinct public addresses from one collection and profile. It uses up to four workers with a 45-second group deadline. The browser confirms the exact measurements and an outdated selection is refused. Batch requests require an idle worker. On timeout, completed measurements are saved and other rows retain their prior result. The public export stays unchanged. Use a full run for judge, DNSBL or specialized profiles.

**Gateway** starts on this computer. The LAN switch asks you to confirm a specific private address and closes current connections. The gateway issues a separate password and returns to local mode on a detected network change. Two networks with the same local addressing can look identical without a system event. Disable sharing before leaving a trusted network.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
