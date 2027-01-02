# Examples

Ready-made files you can copy and adapt: check configurations, client snippets and workflow templates for Proxy Workbench. Each row links the guide that explains the example.

| Example | What it is for | Guide |
| --- | --- | --- |
| `check-bundle.json` | A declarative bundle of custom checks for your own HTTPS service, compiled to a regular check configuration without running code. | [Declarative check bundles](../docs/proxies/check-bundle.md) |
| `region-watch.json` | Saved settings for comparing your site's browser results by country. | [Compare your site's browser results by country](../docs/proxies/region-report.md) |
| `regional-qa.cjs` | A script that checks your own site's localization through the group ports you configured. | [Regional QA of your own site](../docs/development/regional-qa.md) |
| `service.example.json` | An example service-check configuration: targets, expected status and text, and reputation settings. | — |
| `workspace-plan.json`, `workspace-plan.yaml` | The same declarative plan for bootstrapping a new data directory from one local file, in JSON and YAML. | [Declarative Workspace Plan](../docs/automation/workspace-plan.md) |
| `api/` | Nine read-only requests for the local control API, for VS Code (REST Client) and JetBrains editors. | [Ready-made API requests](api/README.md) |
| `converters/` | Small scripts that turn proxy lines into the format another tool expects, including Playwright, Prometheus `file_sd`, Surge, [3proxy](converters/threeproxy.py), [ZeroOmega](converters/zeroomega.py), nginx stream, Telegram SOCKS5 links, Quantumult X, Glider and curl. | [Extra export formats](../docs/proxies/export-formats.md) |
| `gateway-clients/` | Minimal Java, C#, PHP and Puppeteer examples for sending a request through the local gateway. | [Local gateway client examples](../docs/gateway/gateway-clients.md) |
| `gallery/` | Sample check-profile files for the local profile gallery. | [Локальная галерея профилей проверки](../docs/proxies/profile-gallery.md) (Russian) |
| `github-action/` | Workflow files that check your own proxy list on a schedule and publish the result as a badge. | [GitHub Action](../docs/automation/github-action.md) |
| `notebooks/` | A notebook that reads a private check-history export with pandas and Matplotlib, with invented sample data. | [Private history export](../docs/development/research-report.md) |
| `proxybroker/` | Scripts that keep a ProxyBroker-style queue while reading your own checked endpoints from Workbench results. | [Migrate a ProxyBroker queue](../docs/automation/proxybroker.md) |
| `workload-proxy/` | Compose and Kubernetes files for sending only selected services and containers through the proxy. | [Proxy for selected Compose services and Kubernetes containers](../docs/gateway/workload-proxy.md) |

## Convert a proxy list

From the repository root, pass a UTF-8 file with one proxy URL per line.
Use a new output file for each command. Check the exit status before using it.

```sh
python examples/converters/threeproxy.py proxies.txt > local-3proxy.cfg
python examples/converters/zeroomega.py proxies.txt > profiles.bak
```

Both commands accept HTTP, SOCKS4 and SOCKS5 URLs with an explicit port.
Put IPv6 addresses in brackets. Both skip malformed lines and duplicates.
If no usable proxy remains, the command exits with status 1.

- **3proxy** listens on `127.0.0.1:3128` and chooses one of the first 1000 distinct
  proxies per connection. It skips URLs with a login and treats `socks5h` as
  `socks5`, so DNS lookups can happen locally.
- **ZeroOmega** creates one fixed profile per proxy. HTTP passwords are stored
  in plain text. Keep the file private. SOCKS URLs with a login are skipped.
  Restoring replaces the extension settings. Use **Import/Export → Make backup**
  first, then **Restore from file** and select a profile.

### HAProxy TCP pool (development checkout)

```sh
python examples/converters/haproxy.py proxies.txt > haproxy.cfg
haproxy -c -f haproxy.cfg
```

The converter keeps valid `http://` proxy URLs with an explicit port and no
login, including bracketed IPv6. The listener is on `127.0.0.1:3128`; each parent
gets a TCP reachability check (not an HTTP response or trust check). An empty
or entirely invalid list creates a backend that rejects connections. Use only
proxies you own or trust; HAProxy passes the client byte stream through as-is.

All code examples and sample configurations in this folder are under the [MIT License](../COPYRIGHT.md). You may copy, change and use them freely.
