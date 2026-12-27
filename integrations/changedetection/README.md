# changedetection.io integration

On a trusted Linux host, the `monitor` service in [compose.yaml](compose.yaml)
uses host networking to reach the local Workbench personal listener. Have
`dgtlmoon/changedetection.io:0.71.3` available locally. Compose never pulls it.

Follow [Run locally with Compose](../../docs/automation/change-monitor.md#run-locally-with-compose)
to prepare the private directory `$monitor`. From the repository root, validate
the settings before starting the paused monitor.

```sh
docker compose --env-file "$monitor/monitor.env" -f integrations/changedetection/compose.yaml config --quiet
```

License: MIT.
