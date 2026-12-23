# Grafana dashboard

`proxy-workbench.json` is a Grafana dashboard for Proxy Workbench that shows three rows: group budgets (`group-ports.json` snapshot), publication health from `home_metrics`, and live gateway and group listener measurements from `/metrics`.

## Import steps

1. Open Grafana and go to **Dashboards → New → Import**.
2. Upload `proxy-workbench.json` (or paste its contents).
3. Pick your Prometheus data source and save the dashboard.

A row stays empty if you do not collect that metric source, and panels display `unknown` where a value is missing.

## Full guide

See [Group metrics — Grafana dashboard](../../docs/gateway/group-metrics.md#grafana-dashboard) for Prometheus scrape configuration, textfile collector output, and metric definitions.

License: MIT. You may copy and use this dashboard freely.
