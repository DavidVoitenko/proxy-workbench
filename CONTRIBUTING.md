# Contributing to Proxy Workbench

Thanks for helping. Bug reports, new public proxy sources, translations, documentation and code are all welcome.

## Quick ways to help

- **Report a bug:** open an [issue](https://github.com/DavidVoitenko/proxy-workbench/issues) with your OS, the app version (shown in **How it works**) and what you expected to happen. Diagnostics from **How it works → Run diagnostics** help a lot.
- **Suggest a source:** add it to [issue #6](https://github.com/DavidVoitenko/proxy-workbench/issues/6) with the URL and the format it serves.
- **Improve a translation:** the interface has 12 languages; corrections from native speakers are very welcome.
- **Pick up a task:** look for issues labelled [`good first issue`](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) or [`help wanted`](https://github.com/DavidVoitenko/proxy-workbench/labels/help%20wanted), or an item on the [roadmap](https://github.com/DavidVoitenko/proxy-workbench/issues/17).

## Development setup

Python 3.11 or newer.

```sh
git clone https://github.com/DavidVoitenko/proxy-workbench
cd proxy-workbench
./run.sh            # macOS/Linux; use Start.bat on Windows
```

The tests use temporary databases and local mock proxies, so they never touch external services:

```sh
python -m unittest discover -s tests -v
```

## Pull requests

- Keep each pull request to one change, and add or update tests for it.
- Describe what a user will see before and after the change.
- Add a line under **Unreleased** in [CHANGELOG.md](CHANGELOG.md).
- CI must pass on Linux, macOS and Windows.

## Security

Please report vulnerabilities privately through [GitHub security advisories](https://github.com/DavidVoitenko/proxy-workbench/security/advisories/new), not in a public issue.

## Responsible use

Contributions must fit the project's purpose: engineering experiments, availability benchmarking and quality checks. See **Responsible use** in the [README](README.md#️-responsible-use).
