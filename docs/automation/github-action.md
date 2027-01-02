# Check proxies in GitHub Actions

[Русский](github-action.ru.md)

This action tests every proxy of a list on a page of your choice. You get the counts, a file with the proxies that answered and the numbers for a badge. It uses the same check as the app and the [command line](../program/guide.md#-command-line).

It fits two cases: you keep a list of proxies in a repository, or your project builds a proxy server and you want to test it on every change.

## Start

```yaml
- uses: actions/checkout@v7
- uses: DavidVoitenko/proxy-workbench@v4.0.0
  with:
    list: proxies.txt
    url: https://example.com/
```

The list has one proxy per line: `host:port` or `socks5://host:port`. What follows after a space or tab, and lines that begin with `#` or `//`, are ignored.

Whole files to copy: [a daily check with a badge](https://github.com/DavidVoitenko/proxy-workbench/blob/main/examples/github-action/check-list.yml) · [a test of your own proxy server](https://github.com/DavidVoitenko/proxy-workbench/blob/main/examples/github-action/own-proxy.yml) · [a check from three countries](../../examples/github-action/check-by-country.yml)

## Settings

| Setting | What it does | If you leave it out |
| --- | --- | --- |
| `list` | The file with the proxies. Several files on several lines. | Required |
| `url` | The page that every proxy has to open. | `https://example.com/` |
| `contains` | Words that the page must hold. A proxy that shows something else does not count. | Not checked |
| `protocol` | How to read lines without a protocol: `http`, `socks4`, `socks5`, or `auto` to try all three. | `http` |
| `sample` | At most so many addresses of a longer list, chosen at random. `0` checks all of them. | `500` |
| `workers` | How many addresses are tried at the same time, 1 to 128. | `48` |
| `timeout` | Seconds for one request, 1 to 60. | `10` |
| `minutes` | Stop after so many minutes, 0.1 to 300. | `10` |
| `min-working` | Fail the step when fewer proxies answer. `0` never fails because of the number. | `1` |
| `allow-private` | `true` allows proxies on the runner itself, such as `127.0.0.1`. | `false` |
| `working-file` | Write the proxies that answered to this file. | No file |
| `badge-file` | Write the numbers for a badge to this file. | No file |

<!-- {% raw %} -->

**Results** for the next steps: `total`, `checked`, `working` and `share` (per cent). For example `${{ steps.check.outputs.working }}`, when the step has `id: check`.

<!-- {% endraw %} -->

## A badge with real numbers

Set `badge-file: badge.json` and save the file in the repository, as in the [example](https://github.com/DavidVoitenko/proxy-workbench/blob/main/examples/github-action/check-list.yml). Then put this line into your README, with your own name, repository and branch:

```markdown
[![Checked with Proxy Workbench](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/NAME/REPOSITORY/main/badge.json)](https://github.com/DavidVoitenko/proxy-workbench)
```

It shows, for example, "38 of 500 answered · 2026-12-23". The picture comes from shields.io, a service that is not ours. The date is part of the badge, so everybody sees when the last check was.

## Check a page from several countries

To check one page through proxies from several countries in parallel, copy [check-by-country.yml](../../examples/github-action/check-by-country.yml). It runs a matrix for `DE`, `NL` and `JP`, picks `lists/CC.txt` (or filters `proxies.txt` lines whose second field matches the country code), runs the action with `min-working: '1'`, and verifies that `working` is at least 1 and `working-CC.txt` is not empty.

## What to know

- **A proxy that answers here can be silent at your home, and the other way round.** The check runs on a server of GitHub.
- **A small share is normal** for free lists. Most free proxies live for hours.
- **Use it for the project of the repository.** GitHub allows Actions for building and testing that project, not for other work, and it can stop accounts that load its servers without need. Check your own list in its own repository, once a day is enough, and keep `sample` small. [Terms of GitHub for Actions](https://docs.github.com/en/site-policy/github-terms/github-terms-for-additional-products-and-features#actions)
- **Choose a page that you may ask that often,** best of all your own.
- **Proxies with a login and a password are skipped.** The check takes no passwords.
- The log shows numbers only. Addresses go into `working-file` and nowhere else.
- Your job keeps its own Python. The action needs a runner with internet, because it installs four packages from PyPI.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
