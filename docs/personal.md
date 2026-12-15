# My proxies

[Русский](personal.ru.md) · [Privacy](privacy.md)

This feature is in development after 3.1.0. From a checkout with the project dependencies installed, run `python -m proxy_workbench`. Open **Sources**.

## Import and check

1. Choose **Add my proxies**. Paste text or choose a UTF-8 file of up to 1,000 lines and 2 MB. The examples below use fictitious accounts.
2. Check the counts and open **Review lines**. The preview shows line numbers and up to 50 reasons for rejection. It expires in two minutes. Import skips an existing address and login in the same store. Use **Change password** to replace credentials.
3. Select the system password store or **This session only**. If the OS store is unavailable, temporary entries disappear on exit. Confirm the import. Provider, note, paid-through date and traffic limit are optional. Keep secrets out of these fields.
4. Open **My proxies** and enter a URL you are authorized to check, without credentials. Check all entries or select specific rows. Give accounts on a shared endpoint different notes. Editing multiple rows replaces all four metadata fields, including blank values.

```text
edge.example:8080:account-one:example-password
account-two:example-password@edge.example:8080
https://example:demo%40password@proxy.example:8443
socks5://example:demo@proxy.example:1080
socks5h://example:demo@proxy.example:1080
```

An omitted scheme defaults to HTTP. Encode reserved URI characters such as `@` as `%40`. HTTP and SOCKS5 can expose the proxy login and password on the connection to the proxy even when you check an HTTPS site. Ask the provider whether it supports HTTPS to the proxy itself.

Each selected access gets a GET request. The checker allows eight concurrent checks and ten request starts per second in total. HTTP 407 and a SOCKS5 password refusal have a dedicated authentication status. A 429 stops the batch and preserves the previous result. Wait before retrying manually. The checker skips expired entries. A warning appears three days before expiry. Traffic limits are manual notes. Exit country stays empty without an observation.

## Use or remove an account

- Select one working proxy with a password and choose **Start private gateway**. Confirm that applications on your computer may use it. Copy the Chrome flag, the Python Playwright argument or the PAC text. Any application on the computer can use the listener without a password.
- This gateway listens only on a temporary port on `127.0.0.1`. A failure never switches the connection to a public pool. Closing the tab leaves the gateway running. Select **Stop private gateway** before editing this account or quit the application.
- Export selected entries to TXT or a Clash or sing-box configuration section. Exports omit usernames and passwords by default. Explicitly including credentials creates a plaintext file.
- Delete an entry in **My proxies** to remove its login and password from the vault. If deletion is pending, unlock the vault and retry. The main database backup excludes the private list. Make sure you can recover access through your provider.
