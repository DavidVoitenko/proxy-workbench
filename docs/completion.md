# Shell completion

Generate a script with the same Python environment that supplies the `proxy-workbench` executable. Choose your shell below. Loading the script registers completion for this session. The generator writes only to standard output. It does not install anything or change startup files.

## Bash

```bash
source <(python -m proxy_workbench.completion bash)
```

## Zsh

Use Zsh's completion system. If `compdef` is already available, skip the first line.

```zsh
autoload -Uz compinit && compinit -D -i
source <(python -m proxy_workbench.completion zsh)
```

## Fish

```fish
python -m proxy_workbench.completion fish | source
```

## PowerShell 7

Save the generated script in a trusted working directory. Load it after reviewing it. The example refuses to overwrite an existing file.

```powershell
python -m proxy_workbench.completion powershell | Out-File -Encoding utf8 -NoClobber ./workbench-completion.ps1
```

```powershell
. ./workbench-completion.ps1
```

## Try it

Type a prefix and press **Tab**. For example, `proxy-workbench doct` completes to `doctor`, `proxy-workbench doctor --port-d` to `--port-details`, and `proxy-workbench run --protocol so` offers `socks4` and `socks5`.

The script contains a snapshot of commands, public options, enumerated values and common management actions. Most CLI commands share one option parser. Use `--help` to check which options apply to the selected operation. Regenerate the script after upgrading. The registration targets the executable. It does not change completion for Python or other commands.

## Optional public names

By default, completion includes no local names. To add known public identifiers, pass a JSON object to the generator with `--names-stdin`. For example, in Bash or Zsh, run the following command and substitute `zsh` for `bash` when appropriate.

```bash
source <(printf '%s\n' '{"collections":["Example"],"profiles":["Fast"],"pools":["Europe"]}' |
  python -m proxy_workbench.completion bash --names-stdin)
```

Try `proxy-workbench pool status Eu`, `proxy-workbench profile show Fa` and `proxy-workbench run --collection Ex`. The three optional arrays accept up to 256 names each. Use 1–32 letters, digits, underscores or hyphens, starting with a letter or digit. The input limit is 64 KiB. Invalid input stops generation. Port groups and tags have no matching option on the main CLI.

**Only supply names you are comfortable publishing.** They appear in the generated script and can enter shell history. Keep credentials, proxy addresses and private labels out of the list. The generator rejects shell syntax and common credential patterns, but cannot recognize every secret. It never searches your data folder. Pressing Tab does not run Workbench, read the database or send your command line to a helper.
