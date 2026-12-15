# Local network facts

The [network overlap report](network-overlap.md) can count mobile, hosting and ISP entries from a local CSV. The file is optional. The application does not fetch it, resolve hostnames, contact an IP service or require an API key. The report describes the saved proxy endpoints. It cannot verify the exit network of a rotating service or determine reputation.

## Validate a file

Use a UTF-8 CSV with a header. A UTF-8 BOM and gzip compression with a `.gz` suffix are supported. These synthetic rows use documentation ranges.

```csv
network,asn,as_name,as_type,is_mobile,is_hosting
192.0.2.0/25,AS64496,Example Operator,isp,false,false
192.0.2.128/25,AS64497,Example Hosting,hosting,false,true
2001:db8::/64,AS64498,Example Mobile,isp,true,false
```

From an environment with Proxy Workbench installed, run

```sh
python -m proxy_workbench.network_facts validate facts.csv
```

The command prints JSON with a row count, type counts and the number of conflicting type signals. A rejected file produces exit code 2 and a short error code, with a line number where available. No original row is printed.

* `network`, `asn` and `as_name` are required column names. A blank AS number means unavailable. Otherwise use a positive number below 2³² with or without the `AS` prefix.
* Use an exact IPv4 or IPv6 CIDR. Sort order is immaterial. Duplicate, nested or overlapping ranges reject the whole file. IPv4-mapped IPv6 prefixes are normalized to IPv4 before overlap detection.
  For example, `::ffff:c000:200/120` and `192.0.2.0/24` describe the same range. Use just one of them. A native IPv6 range such as `2001:db8::/64` covers both compressed and expanded spellings of its addresses.
* `as_type`, `is_mobile` and `is_hosting` are optional. A flag can be empty, true, false, 1 or 0. Extra columns are ignored. Keep secrets out of the CSV.
* A positive mobile or hosting flag supplies the classification. Both true together yield **unknown**. Without either positive flag, an explicit `as_type` of `hosting` or `isp` supplies the AS category. A negative hosting flag conflicting with `as_type=hosting` yields **unknown**.
* **ISP** identifies an autonomous-system category. It does not establish a residential connection. A Lite-style file containing only a network, country, ASN and organization cannot confirm any of these types. Organization names never supply a type.

## Enable the desktop report

Set `PROXY_WORKBENCH_NETWORK_FACTS` to an absolute path to the checked file in the environment that starts the application. For example, from a shell in the directory containing the file, run

```sh
PROXY_WORKBENCH_NETWORK_FACTS="$PWD/facts.csv" python -m proxy_workbench
```

Use a regular file on local storage. URLs, UNC paths and symbolic links to files are rejected. The browser cannot supply a path. Unset the variable and restart to disable the feature.

The private network report counts **list entries** per type, including repeated logins or ports. The four counts add up to the number of processed rows. Hostnames and addresses without a matching classification count as unknown. If the optional ASN database disagrees with the file about an AS number, both the ASN and the type remain unknown for that entry. A missing or invalid file leaves the original network overlap calculation available and reports the file state without revealing its path.

## Run a standalone report

For a separate local check, put an array of synthetic entries in `items.json`. The command also accepts a JSON object with an `items` array. The optional weekly fields use the [private history](personal-history.md) definition.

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
