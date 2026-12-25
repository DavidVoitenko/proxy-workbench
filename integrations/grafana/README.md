# Grafana dashboard

`proxy-workbench.json` is a Grafana dashboard for Proxy Workbench that shows three rows: group budgets (`group-ports.json` snapshot), publication health from `home_metrics`, and live gateway and group listener measurements from `/metrics`.

## Import steps

1. Open Grafana and go to **Dashboards → New → Import**.
2. Upload `proxy-workbench.json` (or paste its contents).
3. Pick your Prometheus data source and save the dashboard.

The dashboard opens on the last 24 hours and does not refresh by itself. Turn on auto-refresh in the top right corner of Grafana to keep it current.

A row stays empty if you do not collect that metric source, and panels display `unknown` where a value is missing.

## Full guide

See [Group metrics — Grafana dashboard](../../docs/gateway/group-metrics.md#grafana-dashboard) for Prometheus scrape configuration, textfile collector output, and metric definitions.

## Alerts

`alerts.yml` is an **example Prometheus rule file** for the live gateway and
group listeners. It is separate from the Grafana dashboard JSON and is not
automatically installed by importing that dashboard.

The example includes three alerts:

- **Gateway scrape down:** `up{job="workbench_groups"} == 0` for 2 minutes.
  It detects failed scrapes of configured targets (not targets removed entirely
  from Prometheus discovery).
- **Low gateway success ratio:** success ratio below **80%** for 5 minutes, but
  only when the `5m` observation window is complete, at least **20 judged
  exchanges** exist, and the pool still has **available addresses**. This avoids
  false alarms for quiet or newly started listeners and distinguishes failures
  despite usable addresses from an empty pool.
- **No available addresses:** the live pool's
  `proxy_workbench_gateway_pool_addresses{state="available"}` is zero for
  5 minutes.

The sample job name `workbench_groups` comes from
[the scrape example](../../docs/gateway/group-metrics.md#live-group-ports).
If your Prometheus uses a different job name, change the `up{job=...}`
selector in the scrape-down rule. The ratio joins retain the `group` label
and match within each `job` and `instance`.

To enable the rules, include the file under `rule_files` in your Prometheus
configuration (use an absolute path in your deployment):

```yaml
rule_files:
  - /etc/prometheus/proxy-workbench-alerts.yml
```

Copy `alerts.yml` to that location and reload Prometheus after updating its
configuration. Alertmanager or your configured notification path is still
required to send notifications; the rule file only defines conditions.

Validate the alert file and its positive/negative examples from the repository
root:

```sh
promtool check rules integrations/grafana/alerts.yml
promtool test rules integrations/grafana/alerts_test.yml
```

The test file references `alerts.yml` in its own directory. Tests cover
scrape failure versus healthy scrape, low ratio versus healthy/quiet/incomplete
windows, available-address gating, and empty versus stocked pools. Missing
ratio measurements are not treated as zero; similarly, the no-address rule
does not confuse a missing series with an actual measured zero.

For metric definitions and scrape configuration, see
[Group metrics](../../docs/gateway/group-metrics.md#live-group-ports).

License: MIT. You may copy and use this dashboard freely.
