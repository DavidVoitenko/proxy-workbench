# Proxy Workbench documentation

[English user guide](guide.md) · [Руководство на русском](guide.ru.md) · [Release history](../CHANGELOG.md)

The guides cover the current checkout. The downloadable 3.1.0 builds predate private accounts, the encrypted file, version notices and live progress. Read the unreleased section of the changelog before comparing a local build with a downloaded installer.

| Task | Guide |
| --- | --- |
| Install the desktop app and verify a download | [Quick start](guide.md#-quick-start) · [Signatures and checksums](signing.md) |
| Import your own proxies and connect Webshare | [Private accounts](personal.md) · [Свои прокси](personal.ru.md) |
| Protect credentials and backups | [Storage and recovery](storage.md) · [Provider adapters](provider-adapters.md) |
| Connect an application | [Python clients](clients.md) · [Gateway traffic and metrics](gateway-stats.md) |
| Run a scheduled or on-demand check | [Command line](guide.md#-command-line) · [API examples](api.md) · [OpenAPI](../proxy_workbench/openapi.json) |
| Host the service | [Docker and Compose](docker.md) · [Inspect unused data](orphans.md) |
| Install or release the wheel | [Python packaging](python-package.md) |
| Understand external requests and local storage | [Privacy](privacy.md) · [Приватность](privacy.ru.md) |
| Check for releases or prepare a report | [Version notices](version-notice.md) · [Issue preview](issue-report.md) |
| Contribute a fix or translation | [Contributing](../CONTRIBUTING.md) · [Translation audit](translating.md) · [План разработки](roadmap.ru.md) |

## Find a problem

- **No matches.** Open Profile diagnostics for the full check. The Results table describes the published selection. A filter for a refused request can match a proxy that passed the overall profile on other attempts.
- **Slow service.** Check service responses before increasing concurrency. If the service requests a cooldown, wait for the pause to expire. The progress stream resumes from a fresh snapshot after a disconnect.
- **Unexpected bandwidth.** The transfer test is optional. Its byte limit applies to each qualifying address per pass. The gateway reports relayed bytes, excluding transport overhead. The provider may bill a different amount.
- **Missing provider rows.** Verify the storage choice and unlock the encrypted file. The provider panel shows the last successful synchronization and whether hourly refresh is enabled. A manual entry with the same address and login takes precedence.
- **Login refused.** Stop a running private gateway before changing that login. For provider-managed entries, update the provider list or disconnect the account to keep a manually managed copy.
