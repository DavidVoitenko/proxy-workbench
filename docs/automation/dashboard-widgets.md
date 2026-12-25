# Local dashboard examples

Create a summary of saved group budgets, publication health and optional working counts. Each export is a point-in-time snapshot. The examples use Workbench's local data format.

## Start with an offline report

```sh
python -m proxy_workbench.dashboard_widgets --data ./data --working-from-publication --format markdown
python -m proxy_workbench.dashboard_widgets --data ./data --working-from-publication --write ./widgets
```

The output includes `widget-summary.json`, `status-table.md`, `readme-badges.md` and `dashboard-widgets-manifest.json`. The table contains group pseudonyms and aggregate numbers. A missing working count means the tool has no verified reading. An open traffic reservation can leave only a lower bound for usage.

For your own readings, use `--working FILE` instead of `--working-from-publication`. Both accept `--working-max-age` in seconds from 60 through 10000000. A saved publication is a separate signal with thresholds `--pub-min` (1 through 1000000) and `--pub-max-age` (60 through 10000000 seconds).

## Read an existing local metrics server

```sh
python -m proxy_workbench.dashboard_widgets --data ./data --metrics-port 8910 --write ./live-widgets
```

This command sends a single GET to the requested port on `127.0.0.1` for `/group-dashboard.json`. Use a trusted local server. The client does not follow redirects or use environment proxies. The response is limited to 1 MiB and 500 groups. The server snapshot expires after 300 seconds. Older individual readings also invalidate the display once they exceed the server's working-count lifetime.

Supplying `--data` compares the set of pseudonyms with the local configuration. If the server uses a key, pass the same existing private key via `--key-file FILE` (16 through 1024 bytes with no group or other permissions on POSIX). A mismatch produces an unavailable summary. The command never creates a key.

Live mode adds `homepage-services.yaml` and `dashy-section.json`. These examples contain the configured loopback port and local endpoint paths. A dashboard in another machine or container may have a different loopback interface. The README contains static badge examples and a placeholder URL. No external service receives data. Keep group labels, metrics and reports private unless you have reviewed them for sharing. A custom `--label` is printed in badge examples.

The group display limit `--max-groups` is 1 through 100, default 32. Totals cover all groups. The example Homepage refresh interval `--refresh-seconds` is 10 through 86400, default 60.

## Get live URLs for a local dashboard

With a [local metrics server](../gateway/group-metrics.md) on port 8910, run
`proxy-workbench dashboard-widgets --metrics-port 8910 --format endpoints`.
Live `--write` also saves the result in `widget-endpoints.json`.

- `all_groups` points to the compact JSON for the whole inventory.
- Under `groups`, choose a pseudonym. Its `json` link returns only
  `state`, `working`, `assigned` and `age_seconds`. Use a numeric
  zero for a confirmed outage. Display a missing reading as unavailable.
- The `shields` link returns that group's badge JSON. It can include budget
  information. Review the file before sharing. A public Shields service
  cannot reach a local loopback URL.

These links can be read by a server-side JSON consumer on the same host.
For Homarr, use the JSON link only where a server-side HTTP request is
supported. No Homarr configuration is imported or changed by Workbench.
The generated Homepage and Dashy examples remain separate files.

## Update a report

Supply the previous manifest's 32-character `revision` with `--expected-revision HEX`. Use the same input options as the original command. A missing or stale revision, a manual edit or a name conflict prevents an ordinary update.

Use a dedicated local output directory outside the data folder on a filesystem that supports hard links. The writer reserves `.dashboard-widgets-writing`, stages documents there, retains previous files during publication and publishes the manifest last. Readers must check the manifest and hashes before using a generation. The directory as a whole is not replaced atomically.

- If a handled write fails, the tool attempts to restore the previous files. Check the generation time before relying on any earlier report.
- A concurrent writer or interrupted update can leave `output_busy` or `recovery_required`. Stop writers and inspect the private staging directory. Save both versions before manual recovery, or generate a fresh report into another empty directory. Never publish staging files.
- If the server or group snapshot fails validation, the summary shows `unavailable` and omits group readings. A confirmed refresh with a broken key or working file also withdraws previous readings. An invalid command or refused update leaves existing files unchanged.

Exit code 0 means the command produced a result. Check the reported status before displaying it. Code 1 indicates a write failure, 2 a refusal or invalid input and 130 an interruption.

## Краткая справка

Команда `dashboard-widgets` создаёт локальную сводку и примеры конфигурации. Для обновления укажите `--expected-revision` из предыдущего манифеста. Проверяйте время формирования, контрольные суммы и статус. При `unavailable` актуальных показаний нет. После сбоя или параллельной правки сохраните обе версии файлов, включая содержимое `.dashboard-widgets-writing`, до ручного восстановления.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
