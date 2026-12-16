# Developer tools through a local gateway

`proxy_workbench.dev_clients` routes trusted developer tools through your own
passwordless gateway on `127.0.0.1` **for one terminal or one command**.
The optional project profile stores separate settings. Existing `~/.gitconfig`, `.npmrc`, `pip.conf`, `~/.curlrc`, shell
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

The one-command prefix replaces an inherited `NO_PROXY`, including `*`, for
that command alone. The terminal apply block refuses to replace existing
variables. Use the restore command only after a successful apply. TLS settings
and CA variables stay unchanged.

The pip plan uses `pip3` when available, matching the executable used by
`check`. An explicit `PIP_PROXY` can override `NO_PROXY` even for a loopback
index. Run local index commands outside the plan if they must stay direct.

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
  registry with retries disabled. The network probes run with a temporary
  home to keep user credentials such as Git's `.netrc` out of the request.
  curl skips `~/.curlrc`, Git disables system and global configuration,
  credential helpers and prompts, and npm uses empty user and global
  `.npmrc` files. Both npm actions use a temporary cache. pip only checks
  configuration, even when a URL is supplied.

A curl probe fails on HTTP errors or an explicitly reported direct route.
For curl versions without `%{proxy_used}`, the route is unknown even if the
HTTP request succeeded.

`--url` accepts only `http(s)://hostname[:port]/path` without user, query,
percent escapes or special characters. Local names and IP addresses are refused
because `NO_PROXY` sends them past the gateway. Output shows `OK`/`FAIL` per
action. Raw tool output is not shown, and only the first redacted error line
appears on failure. Exit status: 0 all OK, 1 failure, 2 invalid input.

## Persistent project profiles on POSIX

Choose a trusted project and a new directory outside it. Use real paths
without symlinks. The parent of the profile directory must already exist.
Each command requires `--confirm` and accepts `--json`.

```sh
project="$HOME/src/example"
profile="$HOME/example-tool-profile"
proxy-workbench dev-clients profile-create --project "$project" --directory "$profile" --port 8899 --confirm
```

The new private directory contains `gitconfig`, `pip.conf`, `npmrc` and
`profile.json`. The last file binds it to the project path and directory
identity. A second create refuses to overwrite an existing directory.

From that project's root, run one command to load the settings. This works
again after closing the terminal. Without a URL the client reads its proxy
setting offline.

```sh
cd "$HOME/src/example" || exit 1
proxy-workbench dev-clients profile-run --directory "$HOME/example-tool-profile" --tool git --confirm
```

For a live check, add `--url` for a service you control. Git runs
`ls-remote`, npm runs `ping`, and pip runs `index versions` with an HTTPS
index URL and a required `--package NAME`. A live check first checks the
gateway. It reports success or failure without printing raw tool output.
It installs no package. This interface supports only those fixed operations.

Each client reads a verified copy of the saved settings from a private
temporary home. The command leaves the terminal, the original project and
user configuration unchanged. Other projects cannot select the profile.

To remove the profile, use the same project and directory.

```sh
proxy-workbench dev-clients profile-rollback --project "$HOME/src/example" --directory "$HOME/example-tool-profile" --confirm
```

Before running or removing a profile, Workbench checks the complete file
list, contents, owner, permissions and project identity. Missing, changed,
linked or extra files stop the operation. Inspect any rejected directory
manually. Removing the profile does not require the gateway to be online.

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

## Offline routing test

Run `python -m unittest tests.test_dev_clients_132` on POSIX. Each installed
tool runs in a temporary home. Two loopback listeners serve fixed replies and
forward nothing. The test removes only `127.0.0.1` from the generated bypass
list so that the synthetic origin can stand in for a remote host.

The test checks a curl GET, Git ref listing, pip index version lookup and npm
ping. With the gateway up, only the gateway receives the prefixed request.
After it closes, the same request must fail without reaching the origin.
In both cases the next unprefixed command in the same shell must reach the
origin directly. The pip fixture serves index metadata only. No package is
downloaded or installed.
