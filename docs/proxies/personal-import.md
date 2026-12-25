# Import a mixed private list

Open **Sources → Add my proxies**. Paste the list or select a UTF-8 TXT, LIST, CSV or TSV file. The preview checks the text locally. It does not resolve domains, fetch links or connect to a proxy. All examples below use fictional records.

## Private JSON without a provider account

Paste an array or select a UTF-8 JSON file. The same array can be wrapped in
an object with the single key `proxies`.

~~~json
[
  {"protocol":"socks5h","host":"relay.example","port":1080,"username":"demo","password":"example%40pass"},
  {"protocol":"http","host":"other.example","port":"3128"}
]
~~~

Each object requires `host`, `port` and `protocol` (HTTP, HTTPS, SOCKS5 or
SOCKS5h). Supply both username and password or omit both. Use the literal
password. For example, `%40` remains three characters. Unrecognized fields,
repeated JSON keys, invalid endpoints or conflicting passwords for the same
endpoint and login invalidate the whole preview. Identical records count
once. Two different logins on one endpoint stay separate. This import
creates no synchronized provider account. Keep the original file private.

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

Use `host` or `ip` plus `port`, or put a complete address and port in `proxy`. The optional scheme column accepts `http`, `https`, `socks5` and `socks5h`. Supply both a login and password or omit both columns. Separate credential cells are literal text, including percent signs, spaces and doubled quotes inside a quoted cell. Do not mix credentials embedded in a URL and separate login columns.

### Localized headings

Headings are matched without regard to case, `ё`, underscores, hyphens, extra spaces, a trailing colon or the style of apostrophe. Examples:

| Column | Russian | Ukrainian | German | Spanish |
| --- | --- | --- | --- | --- |
| Address | Хост, Адрес, IP-адрес, Прокси | Хост, Адреса, Проксі | Host, Adresse, IP-Adresse | Servidor, Dirección IP |
| Port | Порт, Порт прокси | Порт, Порт проксі | Port | Puerto |
| Scheme | Протокол, Тип, Схема | Протокол, Тип | Protokoll, Typ | Protocolo, Tipo |
| Login | Логин, Пользователь, Имя пользователя | Логін, Користувач, Ім'я користувача | Benutzer, Benutzername | Usuario, Nombre de usuario |
| Password | Пароль, Пароль прокси | Пароль, Пароль проксі | Passwort, Kennwort | Contraseña |

The same proxy field names work in labeled messages, including hyphens,
underscores and apostrophes in labels such as `IP-адрес` and `Ім’я користувача`.

A few descriptive columns are ignored: country, region, city, comment or note, label or name, number or ID, expiry date, provider and status, in the same languages. Their values are not imported. Every other heading rejects the table. This applies to a token or key column, a second login or password column, a combined `login:password` column and an empty heading between columns. Two headings for one field, for example `IP` and `Host`, are also rejected. The preview reports the header line as a table error and does not guess the rows below it. A heading named only `Имя` or `Nombre` is not accepted because it can mean either a label or a login.

Spreadsheet exports are accepted with these details:

- Empty headings after the last named column are ignored. Their cells must be empty.
- A line such as `sep=;` names the delimiter of the tables that follow. It is not reported as an issue.

```text
sep=;
№;Страна;Хост;Порт;Логин;Пароль;Комментарий;;
1;DE;edge.example;8080;demo;"example;password";office;;
```

Without a header, an address and port separated into two cells are accepted for dotted hosts and bracketed IPv6. Three or four unlabeled columns require an explicit choice.

1. Review the highlighted line numbers. No password or login is displayed.
2. Select the matching column order and paste the list again or reselect the file. The choice applies once to unlabeled rows. An explicit header takes precedence.
3. If orders differ inside the same file, add a header before each group. Confirm the new preview before importing.

## Labeled provider messages

Copy complete records. Start each block with its proxy address or host, then
include its port if needed. Supply both the login and password or omit both.
Each new host starts another record, even without a blank line. Place the
protocol inside its own record. English, Russian, Ukrainian, German and
Spanish field names are accepted. Use a colon or equals sign after a label.
A two-column block can use a tab or vertical bar between each label and
its value.

```text
Host: first.invalid
Port: 8123
Username: demo-user
Password: a,b;|%40#@!
IP-адрес: second.invalid
Порт: 8124
Имя пользователя: пример
Пароль: букв@:%25|;,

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

On a dedicated login or password line introduced with `:` or `=`, punctuation
such as commas, semicolons, vertical bars and percent signs is literal.
For example, `%40` stays three characters. A second field, service token or
endpoint after a delimiter makes that line ambiguous. The importer rejects
the block instead of splitting the credential.

### Quoted logins and passwords

Put double quotes around the entire value when it contains spaces or
delimiters. Spaces inside the quotes are preserved, including leading and
trailing spaces. Write `""` for one literal double quote. Keep each field
on one line. The same quoting works in a labeled block, a single line of
labeled fields, or four colon-separated fields.

Paste this example into **Add my proxies**. The preview should show three
valid entries with passwords and no rejected lines.

```text
Host: first.invalid
Port: 8123
Login: "demo user"
Password: "blue, green | red; %40"

Host=second.invalid | Port=8124 | Login="desk 2" | Password="two ""quoted"" words"
third.invalid:8125:"desk 3":" padded: password "
```

In a table without headings, quoting identifies field boundaries but cannot
identify which column is the password. For example, paste the following row,
choose `host,port,password,user` in the preview and paste the same row again.
Only the second preview should accept it.

```text
fourth.invalid,8126,"demo, password; 4","desk | 4"
```

An unclosed quote can hide subsequent lines until its closing quote. Fix
the original text and repeat the preview. Unquoted prose, empty fields,
control characters, a colon in the login and management URLs are rejected.
For links with a protocol and embedded credentials, use URL percent encoding
as described above.

The importer never searches a sentence for a password or proxy. Keep action
URLs and account tokens out of the selected text. Blank lines, comments,
recognized service labels and ordinary message text interrupt a block.
A port, login or password above an address cannot attach to it. An empty
credential field or a repeated login or password invalidates the block.

An HTTP(S) URL with a port and no path beyond `/` looks exactly like a proxy. Remove such website links before pasting. Links with action paths, queries or fragments cannot serve as endpoints. The preview skips recognized message text and flags malformed or ambiguous records by their original line number. For a block of labeled fields, the number identifies its first line.

## Confirm the result

Review valid entries, duplicates, password-protected entries and rejections. Up to 50 issues are listed. The preview lasts two minutes. The limits are 1,000 physical lines, 4,096 characters per line and 2 MiB per import. Different logins on the same endpoint remain separate. If the same login and endpoint have conflicting passwords, the first value stays in the preview and the conflict is reported.

Choose storage and import the valid entries. To update a password already stored, use **My proxies → Change password**. See [storage and checking](personal.md) for the available storage modes and connection precautions.

A fresh paste or file selection replaces the previous preview. Import uses
the entries from that preview once. If saving the batch fails, review the
list again before retrying. Reimporting an existing endpoint and login skips
that pair and keeps its stored password.

On confirmation the app checks the selected store again. An address
shared by several logins is added once. Removing one login leaves the
others in place. If you import the deleted login again, it gets a new
access record. An address that conflicts with its stored identifier
stops the batch before any new credentials are saved.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
