# Firecrawl integration

A disposable worker container that converts one verified HTML document, received on stdin, to Markdown with the Firecrawl html-to-markdown library and returns only its digest. No API key or Firecrawl server is needed.

- `Containerfile` — multi-stage build ending in a scratch image.
- `worker.go` — stdin/stdout entry point (`go.mod`/`go.sum` pin the library).

See [Firecrawl](../../docs/automation/change-monitor.md#firecrawl) in the change-monitor guide for building and running it.

License: MIT.
