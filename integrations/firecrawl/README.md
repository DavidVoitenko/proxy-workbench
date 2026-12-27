# Firecrawl integration

[worker.go](worker.go) reads one verified UTF-8 HTML document (up to 256 KiB)
from stdin. It uses Firecrawl’s HTML-to-Markdown library and writes only the
SHA-256 digest of the Markdown to stdout. No Firecrawl server or API key is needed.

From the repository root, build `localhost/workbench-firecrawl:1af9901a5d61` using
the [Compose file](../compose.monitors.yaml) and [Containerfile](Containerfile).

```sh
docker compose -f integrations/compose.monitors.yaml build firecrawl
```

Follow [Run the converters with Docker Compose](../../docs/automation/change-monitor.md#run-the-converters-with-docker-compose)
to check a page with networking disabled in the worker. For the Podman
instructions, see [Firecrawl](../../docs/automation/change-monitor.md#firecrawl).

License: MIT.
