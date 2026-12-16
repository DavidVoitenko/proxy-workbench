# My proxies

[Русский](personal.ru.md) · [Privacy](privacy.md)

This feature is in development after 3.1.0. From a checkout with the project dependencies installed, run `python -m proxy_workbench`. Open **Sources**.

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

## Profiles, history and limits

1. Select the entries you own and enter an authorized target under **My proxies**. Open **Checks and profiles** to specify one HTTP status from 200 to 399, a text match and a minimum interval. An empty status accepts any 2xx. To save the profile, use a URL without a query string. Choose an unlocked encrypted file for persistence or keep the profile for this session.
2. Loading a profile fills the form without making requests. Start a check manually. A minimum interval of 0 to 10,080 minutes applies to each account and profile. If recent history was truncated, the interval can delay a check until the oldest omitted measurement is out of scope.
3. **Stable only** requires five definite observations in seven days, at least 80% success over the most recent ten, a success in the last day and no active failure streak. After three confirmed proxy failures in a row the account is quarantined. Select it explicitly and use **Check selected** to retry. Site refusals do not count as proxy failures. See [private history](personal-history.md).
4. The successful profile filter applies to the table and exports. [Provider comparison](provider-comparison.md) and [network overlap](network-overlap.md) use existing measurements.
5. For exit country and IP family, choose an authorized HTTPS target returning one public IP as text or in a JSON field named `ip` or `origin`. Enable local exit lookup before checking. From this response, Workbench records only the address family and, when a local country database is available, the country code. The exit IP itself is discarded. Seeing IPv6 on one check does not establish support at every site.

A positive MB limit stops transfers by default. You may disable enforcement before starting the private gateway. Both directions count, with one MB equal to 1,000,000 bytes. A normal stop saves the actual usage. An interrupted session leaves the unused allowance reserved. Check the provider's records before changing the limit. See [traffic limits](traffic-budget.md) and [recovery](storage.md).

For tables and messages from providers see [mixed imports](personal-import.md) and [export templates](export-templates.md).

## Open an encrypted file

Before importing, open **Sources → Encrypted file**. Choose a unique passphrase of at least 12 characters and repeat it. There is no recovery key. Choose **Encrypted file** as storage when importing. This creates `personal.pwv` in the data directory. Copy it for backup while the file is locked. The normal database backup excludes it.

The file contains the private index, notes, credentials and any linked provider key. Workbench keeps an unlocked copy in the application process. Unlocking is shared by the local app's tabs. Stop the associated gateway before choosing **Lock file**. Closing a tab leaves the file unlocked. Exiting the app locks it. Edit encrypted entries separately from entries in other stores. If the file changes on disk, reopen it and review the current list before retrying.

## Import a provider list

1. Open **Sources → Providers**. Select Webshare, Proxy-Cheap or Proxy-Seller and choose where to store the account. Enter the API key. Proxy-Cheap also requires the API secret. **Preview list** retrieves the list without checking individual proxies.
2. Review the counts and select **Connect and import** within two minutes. Existing logins from other providers and manual entries are protected.
3. Refresh manually or enable hourly sync. Each provider has its own setting. A reduction in list size needs manual approval. Proxy-Cheap and Proxy-Seller also require approval if an ID disappears and a different ID replaces it. The previous list stays available on a provider failure. Stop the private gateway before replacing its login.
4. **Disconnect account** removes the selected provider credential and keeps the remaining rows as manual entries. If deletion is pending, unlock the OS vault and retry cleanup. Encrypted entries only sync while the file is open.

Proxy-Seller sends the API key in the HTTPS path. The provider may log it. You can also import saved JSON without providing a key.

See [provider support and replacement rules](provider-adapters.md), [importing saved Proxy-Seller JSON](personal-import.md) and [comparing equal sample sizes](provider-report.md).

## Use or remove an account

- Select one working proxy with a password and choose **Start private gateway**. Confirm that applications on your computer may use it. Copy the Chrome flag, the Python Playwright argument or the PAC text. Any application on the computer can use the listener without a password.
- This gateway listens only on a temporary port on `127.0.0.1`. A failure never switches the connection to a public pool. Closing the tab leaves the gateway running. Select **Stop private gateway** before editing this account or quit the application.
- Export selected entries to TXT or a Clash or sing-box configuration section. Exports omit usernames and passwords by default. Explicitly including credentials creates a plaintext file.
- Delete an entry in **My proxies** to remove its login and password from the vault. If deletion is pending, unlock the vault and retry. The main database backup excludes the private list. Make sure you can recover access through your provider.

## Continue an interrupted manual check

After a stop or a service pause, choose **Continue unfinished checks** in
**My proxies**. Use the original site, response rules, reference and interval.
Wait for any service cooldown. Repeating a quarantined selection requires
fresh consent. A committed attempt leaves the list. An interrupted request
may reach the service again. A changed access or a newer measurement on a
remaining entry requires a new selection.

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
2. After restarting, unlock the encrypted file if you used it. Open
   **My proxies** and choose the same saved profile or re-enter the site,
   response requirements, reference, exit lookup setting and interval.
   Choose **Continue saved check** and confirm. Nothing starts on its own.
3. If an account changed, expired, moved, received a new measurement or
   lost access to its credentials, resolve the issue or delete the plan and
   make a new selection. A different trusted certificate or check profile
   also prevents resuming. Service delays and provider limits still apply.

The private index stores salted fingerprints, counts and scheduling limits
for this plan. No target URLs, address lists, usernames, passwords or
response bodies are copied into it. Encrypted plans stay inside the
encrypted file. A committed result and removal from the queue are one
transaction. The encrypted file is saved after each such result, which
can add disk activity on large selections. An interrupted request with
no committed result may run again. The plan clears when the queue empties.
**Delete saved plan** removes the remainder without deleting accounts,
history or an outstanding service delay.
