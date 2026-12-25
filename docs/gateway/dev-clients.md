# Developer tools through a local gateway

`proxy-workbench dev-clients` supports persistent user defaults, a separate
project profile, or temporary settings for one command or terminal. Only
**user scope** changes existing client files. The CLI can also update one
shell startup file by explicit request. System proxy settings stay
untouched. To route an arbitrary program, see
[launch_local](launch-local.md).

## Save defaults for your POSIX account

These settings affect **all projects** that use the selected user files.
Start your personal passwordless gateway and keep it running on the same
port. Restore the settings before stopping the gateway, changing its port,
or letting another application use that port. Use trusted HTTPS services.
Repository, environment and site settings can take precedence.

Open **Gateway → Save developer tool settings for this user**. Select
Git, pip, npm, Gradle or APT and choose **Preview changes**. Review the
files and new values, then **Confirm and save** within three minutes.
The wizard checks the same personal listener again. It ignores the public
pool selector in the one-command export above it. Use **Show saved
settings** to revisit the selection, **Run offline client checks** for
an explicit check, and **Restore all previous settings** to undo.
Profiles including Docker or shell activation use the CLI for every step.

| Tool | User file | How to use it |
| --- | --- | --- |
| Git | `~/.gitconfig` | Run Git normally. The added `http.proxy` covers HTTP(S) remotes. |
| pip | `~/.config/pip/pip.conf` | Run pip normally. On macOS an existing `~/Library/Application Support/pip` directory takes precedence. |
| npm | `~/.npmrc` | Run npm normally. Both proxy keys are set. |
| Gradle | `~/.gradle/gradle.properties` | The next Gradle invocation uses the HTTP and HTTPS system properties. |
| APT | `~/.proxy-workbench-apt.conf` | In a fresh terminal run `export APT_CONFIG="$HOME/.proxy-workbench-apt.conf"` once, then use ordinary APT commands as your user. System settings may override this file. |
| Docker CLI | `~/.proxy-workbench-docker/config.json` | In a dedicated terminal run `export DOCKER_CONFIG="$HOME/.proxy-workbench-docker"` once. Use only with the approved internal network. |

APT and Docker keep their files between sessions. Repeat the export in
each new terminal that needs those settings, or opt into
[shell activation](#activate-apt-and-docker-in-new-shells). Keep the usual Docker login
directory separate. The CLI profile supplies proxy environment variables
to new containers and build arguments to builds. It does not configure
daemon pulls or attach workloads to a network.

### Preview, apply, check and restore from the CLI

Run as an ordinary POSIX user. Repeat `--tool` to choose a subset. Copy
the printed revision from the preview into the apply command. Any change
to the selection, port, file contents or modes requires a fresh preview.

```sh
proxy-workbench dev-clients setup plan --scope user --port 8899 --tool git --tool pip --tool npm
proxy-workbench dev-clients setup apply --scope user --port 8899 --tool git --tool pip --tool npm --revision PREVIEW_REVISION --confirm
proxy-workbench dev-clients setup status --scope user
proxy-workbench dev-clients setup check --scope user --confirm
proxy-workbench dev-clients setup restore --scope user --confirm
```

For Docker, add the following options to both plan and apply, using the
[approved Compose service](#separate-docker-cli-profile-on-posix). Supply
the same `--project` to status and check for the Compose review. Replace
the tool selections with `--tool all` for all six tools.

```sh
--tool docker --project "$HOME/src/example" --base-compose "$HOME/src/example/compose.json" --service egress --network isolated
```

All commands accept `--json`. Only `check --confirm` runs clients. Add
`--tool NAME` to check just one. After verifying the whole saved profile,
Workbench uses only the generated proxy settings in temporary homes with
a fixed executable search path. Git, pip and npm read configuration and
`apt-config dump` reads APT defaults. Gradle and Docker only report their
versions. No project, package installation, build, daemon operation or
network probe runs. A missing client or failed check returns nonzero.
Success does not establish how a real project routes traffic.
The optional [Docker user profile test](#isolated-docker-user-profile-test)
checks the settings inside new containers in a disposable guest.

### Activate APT and Docker in new shells

For automatic exports, choose **one startup file your shell actually
reads**. Use `--shell-profile profile` for `~/.profile`, `bashrc` for
`~/.bashrc` or `zshrc` for `~/.zshrc`. For example, an interactive Bash
login shell may read `~/.bash_profile` and skip `~/.profile`. If Zsh uses
a custom `ZDOTDIR`, use the manual exports. Plan and apply refuse
`--shell-profile zshrc` when the exported `ZDOTDIR` differs from `HOME`,
including an empty value. Restore still uses the original file.
Workbench does not execute or interpret startup files. Review your file first,
including any early returns. The new block goes at the end.

Include APT, Docker or both in the same selection as the other tools.
Restore any previous selection first. For example, to save Git and APT
and activate APT in new interactive Zsh sessions, run these commands.

```sh
proxy-workbench dev-clients setup plan --scope user --port 8899 --tool git --tool apt --shell-profile zshrc
proxy-workbench dev-clients setup apply --scope user --port 8899 --tool git --tool apt --shell-profile zshrc --revision PREVIEW_REVISION --confirm
```

Check the proposed file and export block before using the preview
revision. Repeat the same choice on apply. Omit the option from both
commands to keep manual exports. For Docker, include the Compose options
above. **Every shell reading the selected file** and its children will
use the separate Docker CLI directory by default. Keep Docker logins,
contexts and unrelated workloads out of these sessions. Use the manual
export instead if you need Docker settings only in a dedicated terminal.

Open a **fresh shell** that reads the chosen file. The block leaves
existing variables intact, even when empty. Run the following in that
shell, adding `--project "$HOME/src/example"` to status and check if
Docker is selected.

```sh
proxy-workbench dev-clients setup status --scope user
proxy-workbench dev-clients setup check --scope user --confirm
```

Status verifies the saved files and reports each selected export as
`active`, `unset` or `conflict` in the current environment. Check skips
an inactive APT or Docker client and returns nonzero when asked to
check it. Neither command starts a shell. The JSON output includes
`shell_profile` and, on status and check, `variable` and `session` on
the relevant preview items. Existing variable values stay private.

Setup refuses a selected variable already present in the environment,
any mention of its name in the startup file or an existing Workbench
activation marker. Changes to the startup file invalidate the preview
and block automatic restore after apply. Use the same restore command
as for the other tools. It removes the block together with the settings
and removes a startup file created by Workbench. Close any sessions
that inherited the exports. Restore cannot change a running shell.

### Undo and conflicts

Only one user selection may be active. Keep the private
`~/.proxy-workbench-dev.json` journal until restore completes. It records
file hashes, permissions and insertion positions, plus project and service
details for Docker. It contains no copy of old file contents. The preview
shows only proposed settings. An existing single-line pip proxy assignment
is commented in place. Ambiguous INI files, custom user file locations,
links, shared writable paths and unsupported permissions can block setup.

Close the terminals using the APT and Docker exports. Restore works
offline and does not require the project. It checks every selected file
before undoing any change, removes generated files and restores the
previous bytes and permission bits of existing files. Empty parent
directories may remain. An unexpected edit blocks restoration. Preserve
your edits separately before returning the file to its exact saved state.
After an interrupted write, keep any adjacent `.pwb-*` recovery directories
and inspect their contents privately. Use
`proxy-workbench dev-clients setup restore --scope user --recover --confirm`
only after reviewing the files. It accepts a mix of original and applied
states and refuses unrelated content.

## One project profile for selected tools

On POSIX, pick an existing trusted project and a **new directory outside
it** with an existing parent. Use real paths without symlinks or `..`.
Keep the profile separate from Docker and Gradle homes. Run as your
ordinary user. The host tools use your passwordless HTTP gateway at
`127.0.0.1` on the chosen port.

```sh
project="$HOME/src/example"
profile="$HOME/example-dev-tools"
proxy-workbench dev-clients setup plan --project "$project" --directory "$profile" --port 8899 --tool git --tool pip --tool npm --tool gradle --tool apt
proxy-workbench dev-clients setup apply --project "$project" --directory "$profile" --port 8899 --tool git --tool pip --tool npm --tool gradle --tool apt --confirm
proxy-workbench dev-clients setup status --project "$project" --directory "$profile" --json
```

Repeat `--tool` for exactly the tools you want. To include Docker in
the same profile, add these arguments to **both** plan and apply, using
the [approved internal Compose service](#separate-docker-cli-profile-on-posix)
in your project root. With these three Compose options, `--tool all`
selects all six tools in `setup`.

```sh
--tool docker --base-compose "$project/compose.json" --service egress --network isolated
```

The Compose service must already provide the intended gateway on that
port within its network. A container's loopback belongs to the container.
Workbench does not create a bridge to your host listener, contact the
Docker daemon or configure image pulls.

`plan` previews the file list and command prefixes without writing.
`apply --confirm` validates the selection again and creates only the
selected files and `workbench-setup.json`. Both commands and `status` run
offline without starting any tool. An existing profile is never overwritten.
`status` reports `absent` or `verified` and returns a nonzero exit code on
a conflict. It also checks the Compose declaration when Docker is selected.
Every action accepts `--json`.

**Use the saved settings** by running `setup status` without `--json` and
copying the relevant prefix from its output. In the project root append
your usual arguments and run the command yourself. Plain invocations keep
their prior settings. Review project scripts and use trusted HTTPS endpoints.
Environment variables or more specific client settings can affect routing.

| Tool | Saved file | How the prefix selects the profile |
| --- | --- | --- |
| Git | `gitconfig` | Adds a command-scoped `include.path` |
| pip | `pip.conf` | Sets `PIP_CONFIG_FILE` for `python -m pip` |
| npm | `npmrc` | Uses `--userconfig` |
| Gradle | `gradle.properties` | Passes the verified proxy values as JVM properties so caches stay outside the profile |
| apt | `apt.conf` | Uses `apt-get -c … download` for a package name |
| Docker | `config.json` | Uses `docker --config` for new containers and builds on the approved network |

**Optional client check.** From the project root, explicitly request a
fixed Git, pip or npm operation on a verified copy of the selected file.
Without a URL the client reads its configuration. To make a network
request, add `--url` for your own Git remote, npm registry or HTTPS pip
index. The pip lookup also requires `--package NAME`. These use the same
fixed operations as `profile-run` below. No build, install or Docker
operation runs. For Gradle, apt and Docker, `status` verifies the saved
configuration only. It cannot confirm traffic through the gateway.

```sh
(cd "$project" && proxy-workbench dev-clients setup check --project "$project" --directory "$profile" --tool git --confirm)
```

**Restore the whole selection** with one command, even with the gateway
offline. The profile must match both directory identities, the original
paths, file list, contents, permissions and owner. Any missing, edited,
linked or extra file blocks removal of the entire set. Inspect conflicts
manually, keeping any new data. The Compose file is external and stays
untouched, so changes to it alone do not prevent removal. Existing builds,
containers and downloads are unaffected.

```sh
proxy-workbench dev-clients setup restore --project "$project" --directory "$profile" --confirm
```

## Export from the desktop

For a browser agent, choose Playwright MCP or Browser Use 0.11.9 and follow
[the local AI browser instructions](../automation/mcp-status.md#connect-a-local-ai-browser-to-one-metered-personal-port).
These choices require a personal port with a measured grant and an approved
list of exact domains. They export a JSON configuration only. No client,
agent, gateway or model starts when you select them.

1. Start a personal gateway on `127.0.0.1` with a working route and
   no listener password. Open **Gateway → Developer tools**. For a public
   pool, select it explicitly. Its operators may see unencrypted traffic.
   Use only trusted HTTPS destinations.
2. Select Git, curl, npm, pip, Gradle or APT. Each click uses the selected
   running gateway's actual port. An unavailable or password-protected
   listener stops the export. Workbench never substitutes the other gateway.
3. Choose **Copy one-command prefix**, paste into your project terminal
   and append your normal arguments before pressing Enter. If clipboard
   access is unavailable, select the displayed prefix manually. For example,
   after the Git prefix you can append `status` for a local operation.
4. Alternatively, choose **Download project settings**. Save the file with
   the suggested name as described below, then use the displayed prefix
   from the project root and append your arguments. Choose a new location
   if a file would be overwritten. Keep these files out of version control.

| Tool | Download | How the command uses it |
| --- | --- | --- |
| Git | `pwb-git.conf` | Adds a command-scoped include from the current directory. |
| curl | `pwb-curl.conf` | Starts with `-q` and reads the file via `--config`. |
| npm | `pwb-npmrc` | Selects a separate `--userconfig` for this invocation. |
| pip | `pwb-pip.conf` | Sets `PIP_CONFIG_FILE` only in the child process. |
| Gradle | `gradle.properties` | Save in a new `workbench-gradle` subdirectory of the project. The command selects that Gradle user home and disables the daemon. |
| APT | `pwb-apt.conf` | Uses `apt-get -c` for a single invocation on systems with APT. |

**Undo** by omitting the prefix or file option on your next command.
Delete the downloaded file if you no longer need it. Gradle can leave
build caches in its separate directory. Keep any unrelated files there.
No global client or system settings are written. Generate a new export
after the listener changes or restarts.

Use a POSIX shell on macOS and Linux or PowerShell on Windows. The one-command
export generates text only. It never runs the selected tool, reads project files
or contacts a remote registry. A tool must be installed for the command
to run. Local environment variables and more specific client settings
can still take precedence. Review the project scripts, destinations and
credential settings before running commands.

The one-command request to `POST /api/developer-export` accepts exactly
`{"tool":"git","gateway":"personal"}`, with the chosen lowercase tool and
either `personal` or `public`. It returns `tool`, `gateway`, `port`,
`command`, `filename`, `content` and `usage`. Ports, paths, command arguments,
credentials and target URLs are never accepted as input. The separate
user workflow sends `action: "user-plan"` with a `tools` array or
`action: "user-status"` alone. Its `user-apply`, `user-check` and
`user-restore` requests require the returned `revision` and `confirm: true`.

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

## Separate Docker CLI profile on POSIX

Use this profile only for new containers and build steps that share an
isolated network with a reviewed, passwordless HTTP proxy service.
`127.0.0.1` inside a container refers to that container. Workbench accepts
only an approved Compose service name and its exposed TCP port. It never
copies registry credentials or reads the default Docker client directory.

Supply a JSON-compatible Compose file. This illustrative declaration assumes
a local proxy image. It creates no route out of the internal network.

```json
{
  "networks": {"isolated": {"internal": true, "driver": "bridge"}},
  "services": {
    "egress": {
      "image": "example-proxy:local",
      "networks": ["isolated"],
      "expose": ["8899/tcp"],
      "labels": {"proxy-workbench.local/docker-proxy": "enabled"}
    }
  }
}
```

The proxy must have that approval label, attach only to the named internal
bridge and publish no host ports. External or custom-named networks, network
aliases, custom DNS, host mappings, includes and inheritance are refused.
Use a new private directory outside the Compose project. Leave
`DOCKER_CONFIG` unset for this directory.

```sh
project="$HOME/src/example"
profile="$HOME/example-docker-client"
proxy-workbench dev-clients docker-create --directory "$profile" --base-compose "$project/compose.json" --service egress --network isolated --port 8899 --confirm
proxy-workbench dev-clients docker-check --directory "$profile" --base-compose "$project/compose.json" --json
```

`docker-check` reads `config.json` and reports the verified
`proxies.default` settings as `effective`. It rechecks the Compose document
against the approved snapshot. It needs no Docker process or daemon. A changed
declaration requires a fresh review and profile.

Select the directory per command with `docker --config "$profile" …`.
These defaults supply proxy environment variables to new containers and
proxy build arguments to builds. Explicit options can override them.
The file cannot attach a container or builder to a network, verify DNS or
guarantee connectivity. Make sure the intended workload can resolve the
service before using it. Docker daemon image pulls, existing containers and
the host keep their previous settings.

```sh
proxy-workbench dev-clients docker-rollback --directory "$profile" --project "$project" --confirm
```

Rollback removes only the unchanged profile. Workbench refuses existing
output directories, changed or linked files, and additional files such as
Docker login credentials. Inspect the directory manually if another program
has written to it.

## Gradle and apt project profiles on POSIX

Choose an existing, trusted project and a **new** private directory outside
the project. Use local paths without symlinks. Keep this directory separate
from Gradle user homes, Docker settings and other Workbench profiles.

```sh
project="$HOME/src/example"
profile="$HOME/example-build-tools"
proxy-workbench dev-clients project-create --project "$project" --directory "$profile" --port 8899 --confirm
proxy-workbench dev-clients project-check --project "$project" --directory "$profile" --json
```

The profile stores `apt.conf` with `Acquire::http::Proxy` and
`Acquire::https::Proxy`, and `gradle.properties` with the matching JVM
`systemProp` host and port settings. Both point to the passwordless gateway
on `127.0.0.1`. The private marker binds the files to the two directory
identities and a digest of their paths. It contains no credentials.
Creation and checking leave project files, system settings and user caches
untouched.

Use the saved profile to prepare a command in a later session.

```sh
proxy-workbench dev-clients project --project "$project" --directory "$profile" --tool gradle --target build
proxy-workbench dev-clients project --project "$project" --directory "$profile" --tool apt --target hello
```

Both previews check the complete profile and copy the verified settings into
one-command options. The tools never need to write caches into the profile.
`project-check` compares the files byte for byte and checks ownership,
permissions, directory identities and links. It runs no client or build
script and makes no network request. It cannot confirm which settings an
installed client ultimately uses.

To remove the three generated files and their directory, run the following
command. Extra files, edits, replacement directories and links block removal.

```sh
proxy-workbench dev-clients project-rollback --project "$project" --directory "$profile" --confirm
```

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
The [isolated APT test](#isolated-apt-user-profile-test) covers user setup
only. Routing with the Gradle and APT project previews remains unverified.

## Limits

- Host tool plans require a passwordless loopback gateway. A nonempty
  `PROXY_WORKBENCH_GATEWAY_TOKEN` stops `plan` and `check`.
- A URL-specific `http.<url>.proxy` in your Git configuration still wins.
  `check` shows its scope. Change it yourself if needed.
- Use `https://` registries and remotes. Over plain `http://` the gateway sees
  tokens that your tools send.
- Programs started from the configured terminal inherit the variables.
  Tools that ignore these variables are not covered.
- The terminal `plan` and `check` commands use `--tool all` for curl, Git,
  pip and npm. The project `setup` commands use the six-tool list above.

## Offline shell activation test

Run `python -m unittest -v tests.integrations.dev.test_dev_shell151` as an ordinary POSIX
user. The test starts fresh interactive Bash and Zsh sessions with a
temporary `HOME` and `ZDOTDIR`. It runs the public user setup commands,
checks the selected settings and verifies the original bytes and modes
after restore. Missing shells are skipped. The test expects `setup check`
to report any missing clients and return a nonzero exit code in that case.

Where installed, Git, pip and npm read their proxy values before apply,
after apply and after restore. APT reads the activated file with
`apt-config shell`. Docker CLI switches between a synthetic context and
the default context, verified with `docker context show`. The test reads
the Docker proxy values and Gradle properties directly from disk. It
runs no build, container or network request and does not check routing.

## Offline routing test

Run `python -m unittest tests.integrations.dev.test_dev_clients_132` on POSIX. Each installed
tool runs in a temporary home. Two loopback listeners serve fixed replies and
forward nothing. The test removes only `127.0.0.1` from the generated bypass
list so that the synthetic origin can stand in for a remote host.

The test checks a curl GET, Git ref listing, pip index version lookup and npm
ping. With the gateway up, only the gateway receives the prefixed request.
After it closes, the same request must fail without reaching the origin.
In both cases the next unprefixed command in the same shell must reach the
origin directly. The pip fixture serves index metadata only. No package is
downloaded or installed.

## Isolated APT user profile test

Run this optional check from the checkout as an unprivileged user in a
disposable Linux guest. Give the guest only the loopback interface,
an empty `/etc/apt` in the guest image, APT, Python and the project
dependencies. Keep the host configuration separate.

```sh
PWB_APT_LAB=1 python -m unittest -v tests.base.test_apt_live152
```

The test runs `dev-clients setup` in a temporary home with
`--scope user --tool apt --shell-profile profile`. Fresh shells read the
test profile. `apt-config dump` checks both proxy keys before apply,
after activation and after restore. The explicit `setup check` remains
offline.

Two loopback servers return different synthetic HTTP indexes and never
forward requests. With fresh lists for each run, `apt-get update` and
`apt-cache show` must see version 1.0 directly, 2.0 through the selected
listener and 1.0 directly again after restore. Closing the listener before
restore must cause an error without a request to the direct server.
The test also checks the original startup file bytes and permissions.
It retrieves no packages and makes no HTTPS or external requests.

## Isolated Gradle user profile test

Run this optional test from the checkout as an unprivileged POSIX user.
Use a clean standalone Gradle 8.14.3 distribution and JDK 21. Replace the
two paths with absolute installation directories containing `bin/gradle`
and `bin/java`. Only the test adds them to the client search path.

```sh
PWB_GRADLE_LAB=1 GRADLE_HOME=/path/to/gradle-8.14.3 JAVA_HOME=/path/to/jdk \
  python -m unittest -v tests.integrations.dev.test_gradle_live152
```

The test runs `dev-clients setup` with `--scope user` in a temporary home.
The normal `check` reports the Gradle version and isolates the JVM home
and temporary directory. A separate local task runs with
`--offline --no-daemon` before apply, after apply and after restore.
It reads the HTTP and HTTPS proxy hosts and ports from the JVM. Both must
change to `127.0.0.1:8899`, then return to the original HTTP proxy and
unset HTTPS properties. The test also checks the restored file bytes and
permissions. It uses no repositories or external plugins and sends no
proxy requests.

## Isolated Docker user profile test

Run this optional test from the checkout in a disposable Linux VM with
only loopback, Python and the project dependencies. Use a non-root test
account with access to the guest's own Docker socket at
`/var/run/docker.sock`. Preload a trusted `python:3.12-slim` image in
that guest. Never share the host socket with the guest.

```sh
PWB_DOCKER_CONFIG_LAB=1 python -m unittest -v tests.project.test_docker_config152
```

The test uses a temporary home and a synthetic Compose declaration.
Each fresh shell reads the test `~/.profile`. Before apply, after
`setup apply --scope user --tool docker` with shell activation and
after restore, Docker starts a fresh container with
`--rm --pull=never --network=none`.

While the profile is active, the container must see only `HTTP_PROXY`,
`HTTPS_PROXY`, `NO_PROXY` and their lowercase copies among proxy variables.
The test checks their exact values, excludes the old FTP proxy and the
shell's `ALL_PROXY`, and verifies that restore brings back the original
container defaults, file contents and permissions. It starts no Compose
service and tests neither routing nor build arguments.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
