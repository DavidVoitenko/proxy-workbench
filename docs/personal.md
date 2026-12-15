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

To see the exit country, select an authorized HTTPS target that returns exactly one public IP address as plain text or in a JSON field named `ip` or `origin`. Enable local exit lookup before checking. The app reads the existing response and requires a local country database. It records only the country code. Missing or ambiguous data leaves the country blank.

Traffic usage in this table covers relayed bytes through the private gateway for this particular login. The total is saved when that listener stops normally. A crash can lose the current session’s count. The limit warns you when reached. It does not stop traffic. See [gateway accounting](gateway-stats.md) and [storage and recovery](storage.md).

## Open an encrypted file

Before importing, open **Sources → Encrypted file**. Choose a unique passphrase of at least 12 characters and repeat it. There is no recovery key. Choose **Encrypted file** as storage when importing. This creates `personal.pwv` in the data directory. Copy it for backup while the file is locked. The normal database backup excludes it.

The file contains the private index, notes, credentials and any linked provider key. Workbench keeps an unlocked copy in the application process. Unlocking is shared by the local app's tabs. Stop the associated gateway before choosing **Lock file**. Closing a tab leaves the file unlocked. Exiting the app locks it. Edit encrypted entries separately from entries in other stores. If the file changes on disk, reopen it and review the current list before retrying.

## Import a provider list

1. Open **Sources → Providers · Webshare**. Choose storage, enter your API key and select **Preview list**. The first adapter supports [direct lists on the default Webshare plan](https://apidocs.webshare.io/proxy-list/list). It skips entries reported as invalid. Up to 1,000 records can be read across pages. No live proxy check runs during import.
2. Review the counts and select **Connect and import** within two minutes. An overlapping manual login stays under manual control. The provider-reported endpoint country is separate from the measured exit country.
3. Use **Refresh Webshare** or enable hourly refresh explicitly. A complete sync can remove missing provider rows. A replacement keeps the note and limits for the same provider ID, clears the previous result and requires a new check. An incomplete list, no valid rows, an authentication error or a failed page leaves the previous list in place. A rate limit pauses updates for an hour. If a replacement affects the current gateway, stop the gateway before retrying.
4. **Disconnect account** removes the API key and keeps the remaining rows as manual entries. If deletion is pending, unlock the OS vault and retry cleanup. One account can be linked per storage mode. Encrypted entries only sync while the file is open.

## Use or remove an account

- Select one working proxy with a password and choose **Start private gateway**. Confirm that applications on your computer may use it. Copy the Chrome flag, the Python Playwright argument or the PAC text. Any application on the computer can use the listener without a password.
- This gateway listens only on a temporary port on `127.0.0.1`. A failure never switches the connection to a public pool. Closing the tab leaves the gateway running. Select **Stop private gateway** before editing this account or quit the application.
- Export selected entries to TXT or a Clash or sing-box configuration section. Exports omit usernames and passwords by default. Explicitly including credentials creates a plaintext file.
- Delete an entry in **My proxies** to remove its login and password from the vault. If deletion is pending, unlock the vault and retry. The main database backup excludes the private list. Make sure you can recover access through your provider.
