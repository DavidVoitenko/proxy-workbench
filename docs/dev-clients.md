# Developer tools through a local gateway

`proxy_workbench.dev_clients` routes trusted developer tools through your own
passwordless gateway on `127.0.0.1` **for one terminal or one command**. It
writes no file: `~/.gitconfig`, `.npmrc`, `pip.conf`, `~/.curlrc`, shell
profiles and system proxy settings stay as they are. To route an arbitrary
program, use [launch_local](launch-local.md) instead.

## Plan, apply, restore

```sh
python -m proxy_workbench.dev_clients plan --port 8899 --tool git --tool npm
python -m proxy_workbench.dev_clients plan --port 8899 --tool all --shell powershell
python -m proxy_workbench.dev_clients restore --tool all
```

`plan` prints three things: an apply block for the current terminal, the
restore command and a one-command `env ... PROGRAM` prefix (POSIX only).
`--json` prints the same data for other programs.

The apply block does nothing and prints a warning if any of its variables is
already set. As a result, the restore command (`unset ...` or
`Remove-Item Env:...`) brings the terminal back to exactly its previous state.
Closing the terminal has the same effect.

| Tool | What the plan sets | Why it wins over your files |
| --- | --- | --- |
| all | `HTTP_PROXY`, `HTTPS_PROXY`, `NO_PROXY=localhost,127.0.0.1,::1` and lowercase copies | curl reads only lowercase `http_proxy` |
| curl | start commands with `curl -q` | `-q` (first argument) skips `~/.curlrc` |
| git | `GIT_CONFIG_COUNT=1`, `GIT_CONFIG_KEY_0=http.proxy`, `GIT_CONFIG_VALUE_0=<gateway>` | command scope beats system, global and repository `http.proxy` |
| pip | `PIP_PROXY` | pip environment variables beat `pip.conf` |
| npm | `npm_config_proxy`, `npm_config_https_proxy`, `npm_config_noproxy` | environment beats project, user and global `.npmrc` |

An existing `NO_PROXY` is replaced, not merged, so a `*` cannot bypass the
gateway silently. TLS settings and CA variables are never changed.

## Read-only check

```sh
python -m proxy_workbench.dev_clients check --port 8899 --tool all
python -m proxy_workbench.dev_clients check --port 8899 --tool curl --tool git --url https://example.org/repo.git
```

First `GET /status` is sent once to the gateway. An offline, empty or
password-protected gateway stops the check. Then fixed programs from `PATH`
run with fixed arguments in an empty temporary directory, with an allowlisted
environment plus the plan and without a shell:

- without `--url`, only the effective setting is read: `curl -q --version`,
  `git config --show-scope --get-urlmatch http.proxy`, `pip config list`
  and `npm config get proxy https-proxy noproxy` (offline). For Git the result
  names the winning scope (`command`, `global`, ...), never its value;
- with `--url`, `curl` sends one GET without following redirects and reports
  `%{proxy_used}`, `git ls-remote` lists refs, and `npm ping` pings that
  registry. These probes ignore stored credentials: `~/.curlrc` is skipped,
  Git runs with empty global and system configuration, no credential helper
  and no prompt, and npm uses empty user and global `.npmrc` files.
  pip has no network probe.

`--url` accepts only `http(s)://hostname[:port]/path` without user, query,
percent escapes or special characters. Local names and IP addresses are refused
because `NO_PROXY` sends them past the gateway. Output shows `OK`/`FAIL` per
action. Raw tool output is not shown, and only the first redacted error line
appears on failure. Exit status: 0 all OK, 1 failure, 2 invalid input.

## Gradle and apt project previews

Use a separate, trusted project directory and a POSIX shell. These examples
only print plans. Substitute an existing project path.

```sh
python -m proxy_workbench dev-clients project --tool gradle --project "./my project" --target build --port 8899
python -m proxy_workbench dev-clients project --tool apt --project "./my project" --target hello --port 8899 --json
```

Review the printed command or the JSON `one_shot` field. Run that command
yourself only when ready, as an ordinary user. The Gradle plan uses
`--no-daemon`, a project-local Gradle user home and JVM HTTP and HTTPS proxy
properties. The apt plan uses `apt-get download` with two `-o` proxy options.
Running it requests the named package without installing it. A Gradle task
can execute project code. Both commands can access the network.

The subshell changes directory and supplies the project as the child HOME.
The proxy options expire on exit, including failure. No shell restore command
is needed. Build outputs, caches and downloaded packages may remain in the
project. Existing client configuration may still affect routing. The preview
does not check the gateway, inspect client settings or run either client.
Offline tests use substitute executables to verify arguments and shell state.
Actual Gradle and apt routing remains unverified.

## Limits

- Passwordless loopback gateway only. A nonempty
  `PROXY_WORKBENCH_GATEWAY_TOKEN` stops `plan` and `check`.
- A URL-specific `http.<url>.proxy` in your Git configuration still wins.
  `check` shows its scope. Change it yourself if needed.
- Use `https://` registries and remotes. Over plain `http://` the gateway sees
  tokens that your tools send.
- Programs started from the configured terminal inherit the variables.
  Tools that ignore these variables are not covered.
- Docker is not covered. Gradle and apt are separate from `--tool all`.

Tests: `tests/test_dev_clients.py` runs real curl, Git, pip and npm, when
installed, against a loopback fixture that plays the gateway, with a temporary
`HOME` under `offline_network()`.
