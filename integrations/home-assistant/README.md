# Home Assistant integration

Packages a read-only Home Assistant local app that displays fresh Proxy Workbench counts, shortage vs minimum, and queue depth in the sidebar (from a live internal HTTPS API or a local `snapshot.json` file).

## Files

- `package.py` — Builds the `proxy_workbench-0.5.2.zip` local app bundle from the repository.
- `automation.yaml` — Example Home Assistant automation in English.
- `automation.ru.yaml`: Same example in Russian.
- `config-events.yaml.example` — Example event configuration.
- `watch.example.json` — Example watch configuration.
- `proxy_workbench/` — Local app source (`config.yaml`, `Dockerfile`, `panel.py`, `DOCS.md`, `README.md`, `translations/`).

## Try it

Build the local app bundle from the repository root (Python 3.11+):

```sh
python3 integrations/home-assistant/package.py
```

## Full guide

See [`docs/automation/home-assistant.md`](../../docs/automation/home-assistant.md) for Supervisor installation, LXC snapshot mode, and HTTPS setup.

## Links

[Website](https://proxyworkbench.com/) · [Set up with the Telegram bot](https://t.me/ProxyWorkbenchBot) · [News in the Telegram channel](https://t.me/ProxyWorkbench)

License: [MIT](proxy_workbench/LICENSE).
