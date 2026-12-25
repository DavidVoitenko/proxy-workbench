# Local network facts

The [network overlap report](network-overlap.md) can count mobile, hosting, residential and ISP entries from a local CSV. The file is optional. The application does not fetch it, resolve hostnames, contact an IP service or require an API key. The overlap report describes saved proxy endpoints. A [separate provider trial](../proxies/provider-trial-ui.md) can also classify observed exits locally when you enable exit lookup. Network type does not establish reputation.

## Validate a file

Use a UTF-8 CSV with a header. A UTF-8 BOM and gzip compression with a `.gz` suffix are supported. These synthetic rows use documentation ranges.

```csv
network,asn,as_name,as_type,is_mobile,is_hosting,is_residential,network_type
192.0.2.0/26,AS64496,Example Operator,isp,false,false,true,
192.0.2.64/26,AS64496,Example Operator,isp,false,false,,
192.0.2.128/25,AS64497,Example Hosting,hosting,false,true,,
2001:db8::/64,AS64498,Example Mobile,isp,true,false,,
2001:db8:0:1::/64,AS64499,Example Operator,isp,,,1,residential
```

From an environment with Proxy Workbench installed, run

```sh
python -m proxy_workbench.network_facts validate facts.csv
```

The command prints JSON with a row count, type counts and the number of conflicting type signals. A rejected file produces exit code 2 and a short error code, with a line number where available. No original row is printed.

* `network`, `asn` and `as_name` are required column names. A blank AS number means unavailable. Otherwise use a positive number below 2³² with or without the `AS` prefix.
* Use an exact IPv4 or IPv6 CIDR. Sort order is immaterial. Duplicate, nested or overlapping ranges reject the whole file. IPv4-mapped IPv6 prefixes are normalized to IPv4 before overlap detection.
  For example, `::ffff:c000:200/120` and `192.0.2.0/24` describe the same range. Use just one of them. A native IPv6 range such as `2001:db8::/64` covers both compressed and expanded spellings of its addresses.
* `as_type`, `is_mobile`, `is_hosting`, `is_residential` and `network_type` are optional. A flag can be empty, true, false, 1 or 0. Extra columns are ignored. Keep secrets out of the CSV.
* Use `network_type` for a classification of this specific range. Use `mobile`, `hosting`, `residential`, `isp`, `unknown` or an empty field. Values are case insensitive. An unrecognized value rejects the file with `invalid_network_type`.
* **Residential** requires an explicit `is_residential=true` or `network_type=residential` in a trusted local dataset. Check the source, age and definition of the label yourself. File validation checks structure and consistency only. A negative hosting flag, an organization name or `as_type=isp` cannot establish a residential connection.
* Positive flags and specific network types must agree. A contradictory negative flag or an incompatible `as_type=hosting` also gives **unknown** and increments the conflict count. A blank or unknown network type supplies no evidence. The broader AS category `isp` serves as a fallback. In the example, the first two ranges share an ISP and only the first has residential evidence.
* A Lite-style file containing just a network, country, ASN and organization leaves the type unknown.

## Enable the desktop report

Set `PROXY_WORKBENCH_NETWORK_FACTS` to an absolute path to the checked file in the environment that starts the application. For example, from a shell in the directory containing the file, run

```sh
PROXY_WORKBENCH_NETWORK_FACTS="$PWD/facts.csv" python -m proxy_workbench
```

Use a regular file on local storage. URLs, UNC paths and symbolic links to files are rejected. The browser cannot supply a path. Unset the variable and restart to disable the feature.

## Results

The network type describes the saved endpoint IP. It does not confirm the exit IP, the device behind it or a reputation score. An ISP entry stays separate from a residential one. The country filter and the existing option to exclude hosting providers remain independent.

Enable **Proxy address network** under **Results → Columns** to see a separate label for each endpoint. The filter also works when the column is hidden.

The desktop accepts one `network_type` in `GET /api/results` or the query object of `POST /api/results/query`. Leave it empty for all types. Use `mobile`, `hosting`, `residential`, `isp` or `unknown` for an exact match. For example, `/api/results?view=fresh&network_type=residential` selects fresh results with explicit residential evidence. If the file is absent or invalid, only `unknown` can match. The response includes `network_facts` status and a per-row `network_type` when the file is configured or a type is selected.

Filtering runs before pagination. It preserves publication and collection boundaries, exclusions and other filters. Saved views store the selected type without a file path. They use the current local data when reopened. A file replacement can change which rows match. Refresh the table before repeating a bulk action or download if its selection has expired. The downloaded result formats retain their existing fields.

The private network report counts **list entries** per type, including repeated logins or ports. Counts add up to the number of processed rows. To preserve the previous JSON format, a zero residential count is omitted. Hostnames and addresses without a matching classification count as unknown. If the optional ASN database disagrees with the file about an AS number, both the ASN and the type remain unknown for that entry. A missing or invalid file leaves the original network overlap calculation available and reports the file state without revealing its path.

## Reuse the local index

Read the configured index once for a report or page. The two helpers return only type labels. Both accept literal IPs or numeric proxy endpoints without credentials, paths or query strings.

```python
from proxy_workbench import network_facts

facts, error = network_facts.configured()
state = network_facts.status(facts, error)
labels = network_facts.lookup_types(["192.0.2.10", "192.0.2.65", "2001:db8::5"], facts)
single = network_facts.network_type("192.0.2.10", facts)
```

With the example file, the labels are `residential`, `isp` and `mobile`. Without a valid index each result is `unknown`. Pass `asn_lookup=asn_db.lookup` to cross-check against an already loaded local ASN database. The batch keeps input order and queries each distinct IP once, including IPv4-mapped aliases.

## Run a standalone report

For a separate local check, put an array of synthetic entries in `items.json`. The command also accepts a JSON object with an `items` array. The optional weekly fields use the [private history](../proxies/personal-history.md) definition.

```json
[
  {"provider":"Example A","proxy":"http://192.0.2.15:8080","history":{"checks_7d":5,"passed_7d":4}},
  {"provider":"Example B","proxy":"socks5://[2001:db8::5]:1080"}
]
```

```sh
python -m proxy_workbench.network_facts report facts.csv --items items.json
```

The output contains aggregate counts and provider and ASN labels. It omits proxy addresses, site history and credentials. This command does not open the application's personal database or vault.

## Resource limits

The loader accepts up to 250,000 ranges, 64 MiB of file data and 64 MiB after decompression, 16 KiB per input line and 128 columns. It checks an eight-second parsing budget between lines and after indexing. The JSON inventory limit is 8 MiB. The [report limits](network-overlap.md#coverage-and-privacy) apply separately.

The desktop process caches one validated index or rejection for the current file identity. Replacing the file or changing its metadata triggers a new validation. Lookups use binary search in the sorted IPv4 or IPv6 ranges. A rejected replacement cannot silently reuse the old classifications.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
