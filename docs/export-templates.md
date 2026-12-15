# Personal export templates

In **Sources → My proxies**, select rows, choose **Export**, then choose **Export template** under **File format**. Type the pattern or use the field buttons. The live example always uses fictional data. It works locally, without reading passwords or contacting a proxy.

| Pattern | Example |
| --- | --- |
| `{scheme}://{host}:{port}` | `https://proxy.example:8443` |
| `{host}:{port}:{username}:{password}` | `proxy.example:8443:demo:demo%40123` |
| `{username}:{password}@{host}:{port}` | `demo:demo%40123@proxy.example:8443` |
| `{host},{port},{country},{note}` | `proxy.example,8443,DE,test%20note` |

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
