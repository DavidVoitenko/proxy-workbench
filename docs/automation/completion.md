# Shell completion

Run `proxy-workbench completion` with the name of your shell. The Python entry points `python -m proxy_workbench completion` and `python -m proxy_workbench.completion` generate the same script. Choose your shell below. Loading the script registers completion for this session. The generator writes only to standard output. It does not install anything or change startup files.

## Bash

```bash
source <(proxy-workbench completion bash)
```

## Zsh

Use Zsh's completion system. If `compdef` is already available, skip the first line.

```zsh
autoload -Uz compinit && compinit -D -i
source <(proxy-workbench completion zsh)
```

## Fish

```fish
proxy-workbench completion fish | source
```

## PowerShell 7

Save the generated script in a trusted working directory. Load it after reviewing it. The example refuses to overwrite an existing file.

```powershell
proxy-workbench completion powershell | Out-File -Encoding utf8 -NoClobber ./workbench-completion.ps1
```

```powershell
. ./workbench-completion.ps1
```

## Try it

Type a prefix and press **Tab**. For example, `proxy-workbench doct` completes to `doctor`, `proxy-workbench doctor --port-d` to `--port-details`, and `proxy-workbench run --protocol so` offers `socks4` and `socks5`.

Put standalone utilities first, before their options. For example, type `proxy-workbench vpn-grants --data ./demo jou` and press **Tab** to complete `journal`. The examples below show the text after `proxy-workbench`. Press **Tab** to see a suggestion without running the command.

| Type | Completion |
| --- | --- |
| `dev-clients set` | `setup` |
| `dev-clients setup pl` | `plan` |
| `dev-clients setup plan --tool do` | `docker` |
| `dev-clients setup apply --rev` | `--revision` |
| `quick-find --res` | `--resume` |
| `vpn --move` | [`--move-from-intel`](../development/vpn-distribution.md#move-a-previous-intel-selection-to-apple-silicon) |
| `quick-find --ins` | [`--inspect-plan`](../proxies/quick-find.md#inspect-plan) |
| `provider-cost --text --out` | `--output` |
| `launch-local --port 8080 --cho` | `--choose-browser` |
| `launch-local --port 8080 --browser ch` | `chrome`, `chromium` |
| `launch-local --port 8080 --browser e` | `edge` |
| `exit-sample --port 8080 --ech` | `--echo-url` |
| `exit-sample --echo-url https://echo.invalid/ --con` | `--confirm-owner` |
| `vpn --sta` | `--status` |
| `vpn-policy dry-run example.invalid --ex` | `--exit-id` |
| `vpn-policy linux-guard --confirm-ip` | `--confirm-ipv6` |
| `vpn-compat --client-f` | `--client-file` |
| `doctor --migration-plan --rehe` | `--rehearse-in` |
| `watch-jobs --snapshot-d` | `--snapshot-digest` |
| `group-plan apply groups.json --con` | `--confirm` |
| `profile-gallery export --mai` | `--maintainer` |
| `research-report --bef` | `--before` |
| `home-metrics --format pr` | `prometheus` |
| `vpn-conflicts routes.txt --format mac` | `macos-netstat` |

Complete nested commands one word at a time. After `dev-clients setup`, press **Space**, then **Tab** to see `apply`, `check`, `plan`, `restore` and `status`. Each action has its own options. For example, `--revision` is available for `apply` only. Enter revision IDs and file paths yourself.

Both `--browser chrome` and `--browser=chrome` work with `launch-local`. The browser choices come from the CLI and do not indicate which browsers are installed. For `exit-sample`, completion leaves the echo URL and owner hostname blank. Omit `--confirm-owner` for an offline preview.

The script contains a snapshot of commands, public options, enumerated values and common management actions. Most CLI commands share one option parser. Use `--help` to check which options apply to the selected operation. Regenerate the script after upgrading. The registration targets the executable. It does not change completion for Python or other commands.

## Optional public names

By default, completion includes no local names. To add known public identifiers, pass a JSON object to the generator with `--names-stdin`. For example, in Bash or Zsh, run the following command and substitute `zsh` for `bash` when appropriate.

```bash
source <(printf '%s\n' '{"collections":["Example"],"profiles":["Fast"],"pools":["Europe"],"groups":["Office"],"tags":["work"]}' |
  proxy-workbench completion bash --names-stdin)
```

Try `proxy-workbench pool status Eu`, `proxy-workbench profile show Fa` and `proxy-workbench run --collection Ex`. The five optional arrays accept up to 256 names each. Use 1–32 letters, digits, underscores or hyphens, starting with a letter or digit. The input limit is 64 KiB. Invalid input stops generation. Profile names also work with `profile-gallery export --name` and `source-assessment --profile`. In `group-plan export`, try `--group Of` and `--tag wo`. The script never reads a group plan or suggests grant IDs, confirmation codes, proxy addresses or credentials.

**Only supply names you are comfortable publishing.** They appear in the generated script and can enter shell history. Keep credentials, proxy addresses and private labels out of the list. The generator rejects shell syntax and common credential patterns, but cannot recognize every secret. It never searches your data folder. Pressing Tab does not run Workbench, read the database or send your command line to a helper.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
