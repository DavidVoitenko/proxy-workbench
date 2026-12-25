# Portable source bundles

A source bundle describes public HTTP or HTTPS lists you control and have permission to share. Prepare the JSON yourself. The example uses fictional hosts.

```json
{
  "schema_version": 1,
  "sources": [
    {"kind": "http", "url": "https://lists.example/http.txt"},
    {"kind": "socks5", "url": "https://lists.example/socks.txt"},
    {"kind": "json-records", "url": "https://data.example/records.json"}
  ]
}
```

Save the document as `bundle.json` in UTF-8. Run these commands from an environment with Proxy Workbench installed.

```sh
python -m proxy_workbench.source_bundle check bundle.json
python -m proxy_workbench.source_bundle preview bundle.json
python -m proxy_workbench.source_bundle convert bundle.json --output my-sources.json
```

- **check** validates every declaration and prints unique and duplicate counts.
- **preview** also shows each format and host. Paths are omitted from this output.
- **convert** creates a flat JSON array for the application's existing `--sources` option. The output contains full URLs. Use a new filename on a local filesystem that supports hard links. Existing files are never replaced. The command creates no output if validation fails.

All three commands run locally. They make no DNS lookups, contact no providers, start no collection and leave the installed catalog, selections and database untouched. Offline validation cannot establish ownership, reachability or the addresses behind a hostname. Review the complete URLs before sharing either file. A path can contain a private token. Keep the collector's normal destination checks enabled for any later use.

## Direct use

Use `proxy-workbench source-bundle preview bundle.json` for offline review.
To use the declared sources directly in `collect` or `run`, select
`--source-bundle FILE`. This replaces the catalog selection for this run
only and is mutually exclusive with `--sources` and `--no-sources`.
A combined run can use a separate `--check-bundle FILE` for the
[checks](check-bundle.md). Review both files first. Running the command
contacts the selected sources and destinations.

## Version 1 limits

- A regular local file of at most 256 KiB may contain 1–256 entries, counted before duplicate removal. The version must be the integer `1`. Every entry requires exactly `kind` and `url`. Unknown fields and duplicate JSON keys invalidate the whole file.
- `kind` selects a built-in list reader, independent of the URL scheme. Supported values are `http`, `https`, `socks4`, `socks5`, `socks5h`, `auto`, `text`, `geonode`, `http-fields`, `line`, `json-records`, `fields`, `page-json` and `html-table`. The bundle cannot define parser code, custom profiles, headers, templates, redirects or exceptions to destination checks.
- Use an ASCII HTTP(S) URL of up to 4,096 characters with a dotted hostname or public IP literal. The path accepts letters, digits, dots, underscores, hyphens, tildes and single slashes. Credentials, queries, fragments, percent escapes, dot segments, private IPs, local names and known metadata destinations are rejected.
- Duplicate detection compares the scheme, normalized host, effective port and case-sensitive path. The first spelling wins. Assigning different formats to the same address invalidates the entire file.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
