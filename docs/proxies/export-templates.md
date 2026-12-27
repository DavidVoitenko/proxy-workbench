# Personal export templates

In **Sources → My proxies**, select rows, choose **Export**, then choose **Export template** under **File format**. Type the pattern or use the field buttons. The live example always uses fictional data. It works locally, without reading passwords or contacting a proxy.

| Pattern | Example |
| --- | --- |
| `{scheme}://{host}:{port}` | `https://proxy.example:8443` |
| `{host}:{port}:{username}:{password}` | `proxy.example:8443:demo:demo%40123` |
| `{username}:{password}@{host}:{port}` | `demo:demo%40123@proxy.example:8443` |
| `{host},{port},{country},{note}` | `proxy.example,8443,DE,test%20note` |

## Private link field

Use `{host}|{port}|{change_url}` to include an optional provider-supplied
IP change link alongside each selected record. The editor shows a masked
field for each eligible row. Enter an HTTPS URL without embedded credentials
or a fragment, or leave it empty. Only use links that belong to you.

Workbench does not request the URL. The preview uses a fictional example.
Only the field name is kept in a saved or shared template. After confirmation,
the browser percent-encodes each link and inserts it in the local download.
The link does not travel to the Workbench server. The downloaded file can
grant access even without a password. Treat it as a secret. Switching formats
or removing the field clears the inputs. Loading the template elsewhere
requires entering the values again.

For a custom local UI, send `local_change_urls: true` and `confirm: true`
with the template export request. The server returns `fragments` instead
of `content`. Each entry contains an access ID, storage, revision and the
strings `before` and `after`. Match all three identity fields before inserting
a value. Skipped records have no fragment. Requesting logins or passwords
still requires the independent `include_credentials` flag.

## Save a pattern for later

Choose **Add to library**. Workbench keeps up to 32 distinct patterns in `export-templates.json` in its data folder. The patterns survive a restart and are shared by sessions using that folder. Each entry is identified by its pattern. The library stores only the version and those patterns. It never includes selected rows, logins, passwords, or the choice to include credentials.

Choose **Saved templates** to open or refresh the list, then select a pattern to preview it. **Remove from library** removes that exact pattern and leaves the editor unchanged. If the library is damaged or inaccessible, Workbench leaves it alone. You can still load and download individual patterns.

## Share one pattern

**Download template as JSON** writes `proxy-template.json`. A version 1 file has exactly two keys and uses literal ASCII characters without escape sequences. It can contain up to 1,024 bytes including JSON whitespace.

```json
{"version":1,"template":"{scheme}://{username}:{password}@{host}:{port}"}
```

**Save template** still writes a plain pattern to `proxy-template.txt`. **Load template** opens either format for preview. Check the pattern, then choose **Add to library** if you want to keep it. Loading a file or choosing a saved template clears the password checkbox and leaves the selected records unchanged.

A pattern is one line of up to 128 ASCII characters without a trailing newline. Use one or more of the seven fields shown above, each at most once. Separate them with spaces or any combination of `:`, `/`, `@`, `,`, `;` and `|`. Literal words, addresses, additional fields and executable expressions are rejected.

## Download the selected records

**Download file** writes `my-proxies.txt`, one line per selected access. Expired entries and pending deletions are skipped. The country is the measured exit country. IPv6 addresses use brackets. The host field rejects IPv6 zone identifiers. Missing values become empty strings and separators remain in place. For a list with both authenticated and anonymous proxies, export each group separately if the receiving tool requires URLs without empty credentials.

To include either a login or a password, check **Include passwords** and confirm the warning. Only the requested fields appear. The file contains readable credentials. Keep this file private and check notes for sensitive information before sharing any records.

Logins, passwords, country and notes use UTF-8 percent encoding for reserved characters, whitespace, non-ASCII text and a leading minus sign. A literal `%` becomes `%25`. Parse the fields before decoding them once. For a round trip through Workbench, prefer `{scheme}://{username}:{password}@{host}:{port}` on authenticated rows. The four-field importer treats percent codes in credentials literally. Control characters, Unicode formatting characters and line separators in these fields block the export. Percent encoding provides no secrecy.

## Move your library to another installation

The `proxy_workbench.proxies.own.export_templates` module copies the saved patterns between your own Workbench data folders. It never opens the records, the vault or the network. Close Workbench or leave it idle while importing.

```sh
python -m proxy_workbench.export_templates export --output templates.json [--data DIR] [--dry-run] [--replace]
python -m proxy_workbench.export_templates import --input templates.json [--data DIR] [--dry-run]
```

`--data` defaults to the usual data folder. **Export** writes the library format, `{"version":1,"templates":[...]}`, to a new mode-0600 file through a temporary file in the same folder. It refuses an existing destination or symlink unless `--replace` is given, and `--replace` only atomically replaces a regular file. **Import** accepts that format or a single-pattern `proxy-template.json`. It appends new patterns in file order and skips exact duplicates already in the library. The import is all or nothing.

`--dry-run` runs every check and prints the same JSON report with `"written": false`, without creating or changing files. The report lists `added`, `duplicates`, `library_count` and `conflict` for imports, and `templates` for exports.

An import is refused, and the library left untouched, when the file:

- has keys other than the patterns, for example hosts, logins or passwords (`unexpected_fields`);
- contains a pattern with literal text or addresses, duplicate patterns or keys, another version, more than 32 patterns, or more than 8,192 bytes (`invalid_transfer`);
- is a symlink or not a regular file (`invalid_transfer`);
- would raise the library above 32 patterns (exit code 3, `"conflict": "template_limit"`).

Errors go to stderr as `{"error": "<code>"}` without paths or file contents. Exit codes: 0 done or nothing to add; 2 invalid arguments or input (`source_missing`, `data_missing`, `destination_missing`, `destination_exists`); 1 a damaged or unwritable library (`template_storage`), a library changed during the import (`library_changed`), or `write_failed`; 3 limit conflict.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
