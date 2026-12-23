# Crawlee integration

Provides local Python and JavaScript adapters for configuring Crawlee with a private Proxy Workbench gateway or running single-host `HEAD /health` checks against a service you own.

## Files

- `index.mjs` — JavaScript adapter entry point (`withDesktopSession`, `monitorFromDesktop`, `withTieredDesktopSession`).
- `monitor.mjs` — JavaScript monitor implementation.
- `monitor.py` — Python adapter implementation (`desktop_session`, `monitor_from_desktop`, `tiered_desktop_session`).
- `package.json` — Local Node.js package manifest (`proxy-workbench-crawlee`).
- `pyproject.toml` — Local Python package manifest.
- `__init__.py` — Python package exports.

## Try it

Install the local Python package without consulting an index:

```sh
python -m pip install --no-index --no-build-isolation /path/to/proxy-workbench/integrations/crawlee
python -c 'from proxy_workbench_crawlee import desktop_session, monitor_from_desktop, tiered_desktop_session'
```

## Full guide

See [`docs/automation/crawlee.md`](../../docs/automation/crawlee.md) for Node.js installation, session handling, and refusal callbacks.

License: MIT. You may copy and use these adapters freely.
