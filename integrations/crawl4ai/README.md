# Crawl4AI integration

A disposable worker container that turns one verified HTML document, received on stdin, into a Markdown digest with Crawl4AI. Only the digest leaves the worker; it has no network access.

- `Containerfile` — pinned Python image with Crawl4AI.
- `worker.py` — stdin/stdout entry point.

See [Crawl4AI](../../docs/automation/change-monitor.md#crawl4ai) in the change-monitor guide for building and running it.

License: MIT.
