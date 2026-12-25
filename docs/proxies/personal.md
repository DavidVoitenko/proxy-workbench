# My proxies

[Русский](personal.ru.md) · [Privacy](../privacy.md)

**My proxies** is in the app itself: open **Sources**. In the simple view press **More settings** there first.

## Import and check

1. Choose **Add my proxies**. Paste text or choose a UTF-8 file of up to 1,000 lines and 2 MB. The examples below use fictitious accounts.
2. Check the counts and open **Review lines**. The preview shows line numbers and up to 50 reasons for rejection. It expires in two minutes. Import skips an existing address and login in the same store. Use **Change password** to replace credentials.
3. Select the system password store, an unlocked encrypted file or **This session only**. Temporary entries disappear on exit. Confirm the import. Provider, note, paid-through date and traffic limit are optional. Keep secrets out of these fields.
4. Open **My proxies** and enter a URL you are authorized to check, without credentials. Check all entries or select specific rows. Give accounts on a shared endpoint different notes. Editing multiple rows replaces all four metadata fields, including blank values.

```text
edge.example:8080:account-one:example-password
account-two:example-password@edge.example:8080
https://example:demo%40password@proxy.example:8443
socks5://example:demo@proxy.example:1080
socks5h://example:demo@proxy.example:1080
```

An omitted scheme defaults to HTTP. Encode reserved URI characters such as `@` as `%40`. HTTP and SOCKS5 can expose the proxy login and password on the connection to the proxy even when you check an HTTPS site. Ask the provider whether it supports HTTPS to the proxy itself.

Each selected access gets a GET request. The checker allows eight concurrent checks and ten request starts per second in total. HTTP 407 and a SOCKS5 password refusal have a dedicated authentication status. A 429 stops the batch and preserves the previous result. Wait before retrying manually. The checker skips expired entries. A warning appears three days before expiry.

When checking several providers manually, the desk alternates between them if one provider could occupy every slot. As long as another provider can start, it gets a turn before the first fills the last slot. Checks keep their selection order within each provider. Results appear in their original rows as they finish. [Provider limits](provider-limits.md) still apply.

### Check through a personal HTTPS proxy

Use **Sources → My proxies → Check through a personal HTTPS proxy**
to test one authorized HTTP proxy without a login through your private
HTTPS proxy. A free endpoint still needs its operator's permission.
Use this option only for your own HTTPS service. The two operators
can see the next destination. The service sees the exit's address.

1. Import both entries into the same store. The first needs HTTPS
   and a login. The second needs HTTP, a separate public IPv4 address
   and no login, provider management or traffic cap. It can be unchecked.
2. Check **only the first entry** against your service, for example
   `https://status.example.org/ready`. Its latest result must be a
   successful check of that HTTPS origin less than 15 minutes ago.
3. Choose the first entry under **Connect through**. Select the second
   entry and verify your hostname. The check sends one HEAD request
   to `/` on port 443. It requires valid HTTPS and a 2xx response.
   Redirects are not followed. The route result stays separate from
   each proxy's saved status.
4. To use the same route from an application, select **After a successful
   check, keep a password-protected local port open for this service**
   before confirming. Use the displayed loopback address, username
   `workbench` and the one-time display of the local password. Use HTTP
   CONNECT or SOCKS5 with remote DNS for the exact service name. Stop
   the route in My proxies when finished. Reopen it for a new password.

Only the first proxy receives its upstream credentials. A failed first
connection stops the attempt without a direct connection to the second
proxy or service. Unfinished checks do not mark the second proxy dead.
Access and provider traffic accounting apply to the first entry. Stop
the port before editing or checking either entry separately. This choice
is local to this panel. It does not change other checks or schedules.
Do not include the second entry in independent checks if it must never
see your direct address.

### When one IP family is unreachable

For a personal check or a connection through the personal port, Workbench can use the first IPv4 and IPv6 addresses from one lookup of your proxy host. If the first family is unavailable or has no route **before TCP connects**, the other can be tried once within the same time limit. A blocked first address stops the attempt. A blocked alternative is never used. A timeout, connection refusal, TLS error or failed login does not switch families. Explicitly pinned addresses keep their original selection.

## Manage a list together

Open **Sources → My proxies**. The counters above the table cover all
visible stores. Filter by provider, last status or upcoming expiry to
narrow the table. The header checkbox selects only the displayed rows.
Changing filters clears the selection. Under a long table, use the button
with the selected count to return to the actions near the summary.

- Use **Edit details** to record the provider, note, paid-through date
  and traffic limit. A bulk edit replaces all four fields.
- Select password-protected accounts from a provider, choose **Change
  password**, enter the common password once and confirm the count. Logins
  remain separate. Update provider-managed credentials with the provider.
  Edit encrypted-file entries separately from other stores.
- **Delete** removes the selected accesses and their saved passwords.
  If the vault refuses deletion, the entry stays pending for another
  attempt. If account revisions changed since selection, reopen the list
  before applying the change.

The [reminder banner](renewal-panel.md) defaults to today plus three days.
The table highlights upcoming expiry dates and shows the days left.
Open the encrypted file to include its entries.

## Reuse a selection

1. In **Sources → My proxies**, select 1–1,000 entries from one store.
   Open **Reuse a selection** and choose **Save selection**. Confirm the
   store and count. Each store has room for one selection, including
   entries that a check may skip.
2. Next time, choose **Restore selection**. Confirm to clear the table
   filters and replace the current checkmarks. Enter an authorized URL
   under **Site to check** or load a profile. You can also preview the
   currently checked rows without saving them.
3. Under **Which entries to check**, choose **Never checked with any
   profile** for new accesses. **Missing or stale result for this profile**
   includes accesses last checked with other settings if the current
   profile has no result or its result is at least the age you set.
   The default is 1,440 minutes, with a range of 15–10,080.
4. Choose **Preview selected checks**. Review the counts, addresses and
   reasons for skipping rows. Only **Check eligible entries** followed
   by confirmation starts this batch. Preview again after two minutes
   or if the selection, results or settings change.

The minimum profile interval, quarantine, local exclusions and traffic
limits still apply. An active gateway, expired access, login error, future
timestamp or incomplete recent history can also prevent a check.
**Stop check** leaves completed results in place. To keep the unfinished
queue across a restart, enable **Keep unfinished checks after restarting
Desktop** before previewing. Use the same profile to [continue the saved
check](#continue-after-restarting-desktop). Only pending entries run.

The saved selection keeps salted fingerprints of the original accesses.
New results preserve membership. If you remove an access or change its
credentials, select the rows again and confirm replacement. A session
selection lasts until you quit. Unlock the encrypted file to see its
selection. **Forget saved selection** leaves accounts, history and any
unfinished queue intact.

## Profiles, history and limits

1. Select the entries you own and enter an authorized target under **My proxies**. Open **Checks and profiles** to specify one HTTP status from 200 to 399, a text match and a minimum interval. An empty status accepts any 2xx. To save the profile, use a URL without a query string. Choose an unlocked encrypted file for persistence or keep the profile for this session.
2. Loading a profile fills the form without making requests. Start a check manually. A minimum interval of 0 to 10,080 minutes applies to each account and profile. If recent history was truncated, the interval can delay a check until the oldest omitted measurement is out of scope.
3. **Stable only** requires five definite observations in seven days, at least 80% success over the most recent ten, a success in the last day and no active failure streak. After three confirmed proxy failures in a row the account is quarantined. Select it explicitly and use **Check selected** to retry. Site refusals do not count as proxy failures. See [private history](personal-history.md).
4. The successful profile filter applies to the table and exports. [Provider comparison](provider-comparison.md) and [network overlap](../vpn/network-overlap.md) use existing measurements.
5. For exit country and IP family, choose an authorized HTTPS target returning one public IP as text or in a JSON field named `ip` or `origin`. Enable local exit lookup before checking. From this response, Workbench records only the address family and, when a local country database is available, the country code. The exit IP itself is discarded. Seeing IPv6 on one check does not establish support at every site.

A positive MB limit stops transfers by default. You may disable enforcement before starting the private gateway. Both directions count, with one MB equal to 1,000,000 bytes. A normal stop saves the actual usage. An interrupted session leaves the unused allowance reserved. Check the provider's records before changing the limit. See [traffic limits](../gateway/traffic-budget.md) and [recovery](../program/storage.md).

For tables and messages from providers see [mixed imports](personal-import.md) and [export templates](export-templates.md).

## Open an encrypted file

Before importing, open **Sources → Encrypted file**. Choose a unique passphrase of at least 12 characters and repeat it. There is no recovery key. Choose **Encrypted file** as storage when importing. This creates `personal.pwv` in the data directory. Copy it for backup while the file is locked. The normal database backup excludes it.

The file contains the private index, notes, credentials and any linked provider key. Workbench keeps an unlocked copy in the application process. Unlocking is shared by the local app's tabs. Stop the associated gateway before choosing **Lock file**. Closing a tab leaves the file unlocked. Exiting the app locks it. Edit encrypted entries separately from entries in other stores. If the file changes on disk, reopen it and review the current list before retrying.

Workbench saves the whole import to the encrypted file before preparing the updated list. If the connection drops after you confirm, reopen **My proxies** and check the same file. If entries are missing, preview the list again and confirm a new import. Existing address and login pairs keep their saved passwords.

## Import a provider list

For [IPRoyal Datacenter](iproyal.md#connect-a-local-export), select the
local export and its protocol under **Providers**. Keep the plaintext
export private. Changing the file invalidates an outstanding approval.

For [IPRoyal Residential](iproyal.md#connect-iproyal-residential-by-api),
use the API token and select HTTP or SOCKS5 for your sub-users. Review
the counts before connecting. A saved account can be refreshed even
after restarting the app.

For the remote providers, use the following steps.

1. Open **Sources → Providers**. Select Webshare, Proxy-Cheap, Proxy-Seller, IPRoyal Residential or Decodo Residential and choose where to store the account. Enter the API key. Proxy-Cheap also requires the API secret. **Preview list** retrieves the list without checking individual proxies.
2. Review the counts and select **Connect and import** within two minutes. Existing logins from other providers and manual entries are protected.
3. Refresh manually or enable hourly sync. Each provider has its own setting. A reduction in list size needs manual approval. Proxy-Cheap and Proxy-Seller also require approval if an ID disappears and a different ID replaces it. The previous list stays available on a provider failure. Stop the private gateway before replacing its login.
4. **Disconnect account** removes the selected provider credential and keeps the remaining rows as manual entries. If deletion is pending, unlock the OS vault and retry cleanup. Encrypted entries only sync while the file is open.

Before applying a [provider update](provider-adapters.md#review-a-provider-list-before-applying-it),
review the two totals, changed passwords, endpoints or usernames, country
labels and conflicts. A list can keep the same size even if every password changed.

For [Decodo Residential](provider-adapters.md#decodo-residential), also enter the proxy username and password. Sync checks that the account is active and displays its latest traffic figures. Check authentication separately in **My proxies**.

Proxy-Seller sends the API key in the HTTPS path. The provider may log it. You can also import saved JSON without providing a key.

See [provider support and replacement rules](provider-adapters.md), [importing saved Proxy-Seller JSON](personal-import.md) and [comparing equal sample sizes](provider-report.md).

## Use or remove an account

- Select one working proxy with a password and choose **Start private gateway**. Confirm that applications on your computer may use it. Copy the Chrome flag, the Python Playwright argument or the PAC text. Any application on the computer can use the listener without a password.
- This gateway listens only on a temporary port on `127.0.0.1`. A failure never switches the connection to a public pool. Closing the tab leaves the gateway running. Select **Stop private gateway** before editing this account or quit the application.
- Export selected entries to TXT or a Clash or sing-box configuration section. Exports omit usernames and passwords by default. Explicitly including credentials creates a plaintext file.
- Delete an entry in **My proxies** to remove its login and password from the vault. If deletion is pending, unlock the vault and retry. The main database backup excludes the private list. Make sure you can recover access through your provider.

### SOCKS5 UDP for one service

1. On a trusted single-user computer, [configure your own UDP echo server](../vpn/vpn-devices.md#measuring-one-approved-socks-exit).
   Set `PROXY_WORKBENCH_UDP_ECHO` and `PROXY_WORKBENCH_UDP_ECHO_KEY` in the
   private process environment before launching Desktop. Keep the key out
   of the browser. Start `python -m proxy_workbench.vpn_udp --serve-once`
   on the server for each attempt.
2. In **Sources → My proxies**, select one password-protected SOCKS5 or
   SOCKS5h entry from your unlocked encrypted file. Its latest check must
   have passed in the last 15 minutes. Stop any running private gateway.
3. Open **SOCKS5 UDP for one service**. Enter the echo server’s public
   IPv4 and your application port as `IPv4:port` (1024–65535). Choose
   1–900 seconds. Confirm ownership, select **Verify and start UDP** and
   approve the exact destination. Local applications need no password.
   SOCKS5 leaves your upstream credentials and data unencrypted.
4. Wait for the signed echo result, measurement time, deadline and
   `socks5://127.0.0.1:PORT`. The probe verifies the relay to the echo
   service. The application port may still be unreachable. A saved note
   cannot authorize forwarding. Use a [UDP ASSOCIATE client](../automation/proxybroker.md#relay-udp-to-one-application-on-your-own-server)
   with a fixed local source port and unfragmented IPv4 payloads of 1–1200 bytes.
5. To keep the current port, check the time left and the latest possible
   end time in **My proxies**. Restart the one-time echo responder. Enter the
   additional seconds, choose **Verify and extend UDP** and confirm the same
   proxy, local address and destination. Leave time for the signed reply
   before the current deadline. Probes must start at least three seconds
   apart and need a free provider connection.
6. Check the updated measurement and deadline. The session keeps the same
   pinned proxy IP, local port, active associations and traffic counters.
   Each extension needs confirmation. A failed probe adds no time. A late
   reply cannot reopen a stopped session. Once the original 15-minute
   check expires, check the account again and confirm a new session.

After the gateway stops, look in the proxy’s **Status** cell for **Last
signed UDP echo** and the local date and time, including seconds. An
explicit SOCKS5 refusal appears separately as **Proxy refused UDP ASSOCIATE**.
A refusal can appear alongside an earlier success. A timeout, invalid reply
or successful web check establishes neither result. The echo check covers
only your echo server. Each new session still requires your confirmation
and a fresh signed reply.

Desktop keeps these dates in memory only. They disappear when you lock
the encrypted file or the original 15-minute check expires. Checking the
account again or changing the credentials or echo settings clears the old result.

The panel counts both directions including the SOCKS headers. Configured
account and provider limits always apply. Closing a tab leaves the gateway
running. Choose **Stop private gateway** to settle usage early. The earlier
of the session deadline and the original check expiry ends the session.
Closing the TCP control connection or 30 seconds of inactivity ends an
association. There is no direct retry, alternate exit or system proxy change.

## Continue an interrupted schedule

In **My proxies → Schedules**, a confirmed plan handles a service pause
separately from manual checks. Three matching HTTPS 502 or 504 replies in
a row through distinct proxy hosts within one minute pause the check. A
valid future Retry-After on 502 or 504, a 429 or 503 reply, or a detected
network outage also pauses the check. The first retry waits two plan intervals.
Consecutive failures double the delay up to seven days. A later Retry-After
takes priority. Only unfinished eligible entries run again. After this cycle
finishes, the full selection returns to its regular cadence.

Closing Desktop stops all timers. Session queues disappear. A file schedule
keeps its selection in the encrypted file, even before its first run.

1. Unlock the same file and open **My proxies → Schedules → Saved schedules**.
   Check the profile, site, interval, selected rows, pending count and wait.
2. To put the rows back in the table, choose **Restore selection**. This clears
   filters and replaces your selection. The timer stays off.
3. Choose **Resume** on the saved schedule and confirm. This uses the saved
   selection even if the table has different rows checked. Each timer needs
   separate confirmation. Renew any restriction under **Trusted networks**.

The first run waits at least one new interval and respects the saved deadline.
A changed profile, rotated login, revoked access or a newer measurement on a
pending entry blocks continuation. **Delete saved plan** removes the selection
and queue. Recorded results and the site's Retry-After stay in effect.

Older queues lack the full selection. For these, select the same accounts
once and confirm **Create a schedule** with the original profile and interval.
See [schedule rules](personal-schedule.md).

## Continue an interrupted manual check

After a stop or a service pause, choose **Continue unfinished checks** in
**My proxies**. Use the original site, response rules, reference and interval.
Wait for any service cooldown. Repeating a quarantined selection requires
fresh consent. A committed attempt leaves the list. An interrupted request
may reach the service again. A changed access or a newer measurement on a
remaining entry requires a new selection.

When you start or continue a manual check, Desktop reads recent results
only for the selected or unfinished accounts, even for lists over 500 rows.
To speed up long histories, Desktop validates each distinct combination
of site and profile once per account during each read. It still reads
each result and rechecks quarantine and the minimum interval
every time you start or continue. Adding accounts during a pause leaves
them outside the original selection. The full history and ratings remain
available in **My proxies**.

For an HTTPS site, three different proxy hosts returning the same HTTP
error in a row within one minute (all 502 or all 504) pause the manual
check. This can indicate a problem at the site or its gateway. Workbench
shows the code and leaves those entries unfinished with their previous
results intact. It keeps at most 16 such attempts in memory. An isolated
error is recorded when the sequence breaks or the check ends normally.
Plain HTTP replies and rejected proxy tunnels cannot establish this pattern.

HTTP 429 and 503 still pause new requests on the first reply. A valid
future **Retry-After** on 502 or 504 also pauses immediately. Wait for the
requested delay and continue manually when the service recovers. No extra
request is sent to confirm an outage.

If the operating system reports a network loss, the check pauses immediately.
There is also a precaution for a connection that goes silent. It applies
after a successful check in this run, after a success for the same profile
on a selected entry in the past day, or when continuing unfinished checks.
If three different proxy hosts give no reply in a row within a minute,
Workbench pauses new requests. Several ports or logins on one host count
once. This pattern cannot identify the cause. Check your connection and
continue manually when ready. Workbench sends no background test request.

While looking for this pattern, Workbench holds up to 16 unanswered
attempts in memory. A pause leaves those entries unfinished with their
previous results and scores intact. An isolated timeout is recorded when
the next answer arrives or the check ends normally. Definite connection
refusals, authentication failures and HTTP responses stay separate.
Successful replies already in flight still count. During a reference
check, a proxy refusing the tunnel with HTTP 429 or 503 also pauses the
check. The panel identifies the proxy as the source of that reply.
Any delay requested by the site still applies.

**Forget unfinished list** retains all recorded history. By default the pending
list lives in memory until a new manual check, closing the app or locking a
related encrypted file. Scheduled checks and provider comparisons keep
their own policies. During a run the panel retrieves only progress counters
and reloads histories when the run finishes.

### Continue after restarting Desktop

1. In **My proxies**, select accounts from one persistent store. Choose
   **Keep unfinished checks after restarting Desktop**, start the manual
   check and confirm. Session-only entries and mixed selections cannot be
   saved. Each persistent store holds one unfinished plan.

   If the connection dropped before you chose this option, you can still
   choose **Save unfinished checks before quitting** in **My proxies**.
   Confirm the count and storage before starting another manual check,
   locking the file or quitting. This saves only the pending entries from
   the original selection, even after several interruptions. It keeps the
   original check settings as a fingerprint, the stricter provider limits
   and any service delay. Saving sends no request and starts no checks.
   A changed pending account or another saved plan in that store blocks
   saving. The existing plan stays intact.

2. After restarting, unlock the encrypted file if it contains your plan
   or profile. Open **My proxies**. The unfinished plan lists each visible
   profile whose current settings match the original fingerprint. Choose
   **Load profile** beside the name and storage you want, then review the
   form. Matching and loading are local. Neither contacts the site or
   starts a check.

   A session-only profile disappears when you quit. To have it available
   next time, save it in the encrypted file before quitting. If no profile
   matches, re-enter the original site, response requirements, reference,
   exit lookup setting and interval. A changed default reference or trusted
   certificate can prevent a match.
3. Choose **Continue saved check** and confirm. Desktop checks the settings
   and pending accounts again. Only unfinished entries can run.
4. If an account changed, expired, moved, received a new measurement or
   lost access to its credentials, resolve the issue or delete the plan and
   make a new selection. A different trusted certificate or check profile
   also prevents resuming. Service delays and provider limits still apply.

The private index stores salted fingerprints, counts and scheduling limits
for this plan. No target URLs, address lists, usernames, passwords or
response bodies are copied into it. Encrypted plans stay inside the
encrypted file. A committed result and removal from the queue are one
transaction. The plan clears when the queue empties.
**Delete saved plan** removes the remainder without deleting accounts,
history or an outstanding service delay.

### When encrypted checks count as complete

For a saved manual check in the encrypted file, Desktop groups up to 16
results. It starts saving a smaller group after about one second from the
first result, or sooner on Stop, normal exit or completion. The interval
is a scheduling target. Encryption and disk synchronization take additional
time. A service delay is saved immediately.

Each group updates history and the unfinished plan together. Desktop
saves time by encoding each account's recent results together. The same
limits of 128 results and 16 KiB of event data per account still apply.
Desktop increments the completed count and notifies local pools only
after the encrypted file has been atomically replaced and synchronized.
This is why progress may advance in steps. During the check, Desktop can reuse an
in-memory copy of unchanged credentials. It verifies the references and
encrypts the entire file again for every group. The temporary copy is
discarded when the check ends or the vault closes. No plaintext checkpoint
file is created. The existing encrypted format and provider limits are unchanged.

After an unexpected exit, reopening the latest file keeps confirmed
attempts out of the remaining queue. A request whose result was still in
memory can run again. If the file changes or is unlocked with a different
key, the old worker cannot transfer pending results to the new vault.
Reopen the file and review the saved remainder before continuing.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
