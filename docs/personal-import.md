# Import a mixed private list

Open **Sources → Add my proxies**. Paste the list or select a UTF-8 TXT, LIST, CSV or TSV file. The preview checks the text locally. It does not resolve domains, fetch links or connect to a proxy. All examples below use fictional records.

## Import a provider JSON file

Choose the saved JSON file under **Add my proxies**. The app recognizes two formats.

- [Proxy-Seller v2](https://docs.proxy-seller.com/api-v2/actions-with-proxies-2/retrieve-active-proxy) supports an active list under `data.items` or the supported product arrays under `data`. Each active record needs `ip`, `port_http`, `login` and `password`. The app ignores management links and comments. A paginated file contains only the items on that page.
- [Proxy-Cheap](https://docs.proxy-cheap.com/) supports a saved active list with username and password. Pending or expired rows are skipped. To keep the list synchronized, use the separate [provider connection](provider-adapters.md).

Review the detected provider and counts, choose a store and confirm. The limit for files is 2 MiB and 1,000 records. A malformed provider file is rejected as a unit. The original file can contain passwords. Keep it private and do not paste an API request URL into the importer.

## One proxy per line

```text
edge.example:8080
edge.example:8080:demo:first
demo:second@other.example:3128
https://demo:p%40ss%25word@secure.example:8443
socks5://demo:sample@[2001:db8::1]:1080
socks5h://demo:sample@relay.example:1080
```

A missing scheme means HTTP. For a single-label hostname such as `relay`, use `http://relay:8080` or `Proxy: relay:8080`. A bare name and number can look like a reference code in a message. Use percent encoding for reserved characters in URL credentials. For example, `%40` represents `@` and `%25` represents `%`. Bracket IPv6 addresses. Zone identifiers such as `%25en0` are rejected. Lines beginning with `#` are comments. A leading bullet or list number followed by a space is allowed.

## Tables

Use a comma, a semicolon, a vertical bar or a tab between columns. Include a header when possible. The column order can vary between tables. A blank line ends a table. Quotes protect delimiters inside a single CSV cell. Keep each row on one physical line. An unterminated quoted cell can hide the rest of the table until its closing quote.

```text
protocol,host,port,username,password
socks5h,edge.example,1080,demo,"example,with,commas"

Хост;Порт;Пароль;Логин
other.example;8000;example-password;example-login

proxy|user|password
https://secure.example:8443|demo|literal%40

| Host | Port | Proxy login | Proxy password |
| --- | ---: | --- | --- |
| relay.example | 8081 | demo | example-password |
```

Use `host` or `ip` plus `port`, or put a complete address and port in `proxy`. The optional scheme column accepts `http`, `https`, `socks5` and `socks5h`. Supply both a login and password or omit both columns. Separate credential cells are literal text, including percent signs. Do not mix credentials embedded in a URL and separate login columns. Remove unrelated columns and duplicate headings.

Without a header, an address and port separated into two cells are accepted for dotted hosts and bracketed IPv6. Three or four unlabeled columns require an explicit choice.

1. Review the highlighted line numbers. No password or login is displayed.
2. Select the matching column order and paste the list again or reselect the file. The choice applies once to unlabeled rows. An explicit header takes precedence.
3. If orders differ inside the same file, add a header before each group. Confirm the new preview before importing.

## Labeled provider messages

Copy complete records. Start each block with its proxy address or host, then include the login and password together. Separate records with a blank line. English and Russian field names are accepted. Use a colon or equals sign after a label. A two-column block can use a tab or vertical bar between each label and its value.

```text
Proxy: https://edge.example:8443
Login: demo
Password: example-password

Host | edge.example
Port | 8080
Proxy user | demo
Proxy password | example-password

Proxy:secure.example:8443
Логин:demo
Пароль:example-password

Хост=relay.example | Порт=1080 | Протокол=socks5h | Логин=demo | Пароль=example-password
```

The importer never searches a sentence for a password or proxy. Use separate CSV columns for credentials containing spaces or delimiters. Keep action URLs and account tokens out of the selected text. Recognized service labels and ordinary message text interrupt a block. Credentials above the address do not attach to it.

An HTTP(S) URL with a port and no path beyond `/` looks exactly like a proxy. Remove such website links before pasting. Links with action paths, queries or fragments cannot serve as endpoints. The preview skips recognized message text and flags malformed or ambiguous records by their original line number. For a block of labeled fields, the number identifies its first line.

## Confirm the result

Review valid entries, duplicates, password-protected entries and rejections. Up to 50 issues are listed. The preview lasts two minutes. The limits are 1,000 physical lines, 4,096 characters per line and 2 MiB per import. Different logins on the same endpoint remain separate. If the same login and endpoint have conflicting passwords, the first value stays in the preview and the conflict is reported.

Choose storage and import the valid entries. To update a password already stored, use **My proxies → Change password**. See [storage and checking](personal.md) for the available storage modes and connection precautions.
