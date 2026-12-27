# Crawl4AI integration

[worker.py](worker.py) reads one verified UTF-8 HTML document (up to 256 KiB)
from stdin. It uses Crawl4AI to convert the page to Markdown and writes only
the SHA-256 digest of that Markdown to stdout.

From the repository root, build `localhost/workbench-crawl4ai:0.9.0` using
the [Compose file](../compose.monitors.yaml) and [Containerfile](Containerfile).

```sh
docker compose -f integrations/compose.monitors.yaml build crawl4ai
```

Follow [Run the converters with Docker Compose](../../docs/automation/change-monitor.md#run-the-converters-with-docker-compose)
to check a page with networking disabled in the worker. For the Podman
instructions, see [Crawl4AI](../../docs/automation/change-monitor.md#crawl4ai).

License: MIT.
