# Docker deployment

[На русском](docker.ru.md). One image, three files:

| You want | File |
| --- | --- |
| a VPN address for the devices of your home (HTTP/SOCKS5 proxy with password) | [compose.vpn.yml](../../compose.vpn.yml) |
| VPN for the whole home: console, TV, iPhone (home-network gateway and DNS) | [compose.gateway.yml](../../compose.gateway.yml) |
| checked proxies for programs: an API and a rotating port | [compose.yml](../../compose.yml) |

## A VPN for your home

One container on a home server or any computer with Docker. Your key goes in, one address with a password comes out.
A TV, a laptop or a console uses it as an HTTP or SOCKS5 proxy.

1. Take [compose.vpn.yml](../../compose.vpn.yml). The page of a home server (a project, a stack) accepts its text as it is: it
   names the published image and builds nothing.
2. Fill in the values, in the fields of that page or in a file `.env` beside the compose file:

   | Variable | What to put there |
   | --- | --- |
   | `PROXY_WORKBENCH_VPN_PASSWORD` | A password for your devices: 12 to 255 Latin letters, digits and signs without spaces. Needed. |
   | `PW_VPN_KEY` | Your key, the lines of your proxies or the address of your subscription. |
   | `PW_BIND` | The address of this server in your home network, for example `192.168.1.10`. Without it only the server itself reaches the port. |
   | `PW_VPN_PORT` | Another port instead of 7890. |
   | `PW_VPN_STRANGERS` | `yes` if you have no key: a consent to free servers of strangers. Their owners see which sites you open. |

   In `.env` put the password and the key between single quotes: `PW_VPN_KEY='…'`. Without them Docker cuts out what
   follows a `$`.

3. Start it: `docker compose -f compose.vpn.yml up -d`. The first start downloads the Mihomo component, about 25 MB, and
   compares its checksum. `docker compose -f compose.vpn.yml ps` says `healthy` when the connection works.
4. On the device enter a proxy: the address of the server, port 7890 (or your `PW_VPN_PORT`), user `workbench` and your password.

- **The password crosses your home network unencrypted.** Never open this port to the internet. The container refuses
  public addresses, but in some setups of Docker every device looks like a private one to it.
- While no server of the VPN answers, the port is closed. Nothing goes out directly in its place.
- It is a proxy for the devices and programs that you set up, not a VPN for the whole network by itself.
- A reason why it does not connect: `docker compose -f compose.vpn.yml logs vpn`.
- The log says that the container cannot write to its data folder? Then a folder of the server stands in the place of the
  volume and belongs to another user. Give it to the container: `sudo chown -R 10001:10001 FOLDER`.
- The component starts from a copy in `/tmp`. If your compose file is older and gives `/tmp` too little room (`size=64m`), the
  container keeps the copy in its volume instead. You do not have to change the file.
- The keys stay in the volume. See them with `docker compose -f compose.vpn.yml exec vpn python -m proxy_workbench unblock list`
  and delete one with `unblock remove ID` in the same way.

The image runs both kinds of commands: `docker run --rm IMAGE preset list` and `docker run --rm IMAGE unblock --help`.

<a id="home-gateway"></a>

## VPN for the whole home: console, TV, iPhone (`compose.gateway.yml`)

A second mode of the container (`PW_VPN_MODE=gateway`) gives it its own IPv4 address on your home LAN via `macvlan`, which requires a **wired Ethernet cable** from the Linux host to the router (Wi-Fi cards do not work). Any device whose **Gateway** and **DNS** point to that address sends IPv4 TCP, UDP and DNS queries through Mihomo inside the container. Step-by-step setup for non-programmers: [VPN for the whole home](../start/home-gateway.md).

- **Linux with a wired cable only:** Docker on Windows and Mac cannot attach a container directly to your home LAN via `macvlan`, and Wi-Fi cards do not support `macvlan`. The Linux computer needs an Ethernet cable to the router.
- **Host requirements:** a 64-bit OS (`amd64` or `arm64`), Linux kernel **4.11 or newer** (for `net.ipv4.ip_unprivileged_port_start`), `/dev/net/tun`, and `nf_tables` (required in the default closed mode). Many older NAS models, including many Synology models, run kernel 4.4 or lack `/dev/net/tun` after a reboot and do not meet these requirements out of the box, while a Raspberry Pi or mini computer with 64-bit Linux does. Check on the host first:

  ```sh
  uname -r; ls /dev/net/tun /proc/sys/net/ipv4/ip_unprivileged_port_start
  ```

- **Minimal rights:** `cap_drop: [ALL]`, `cap_add: [NET_ADMIN]`, `/dev/net/tun`, `read_only: true`, `no-new-privileges:true`, no `privileged` and no `host` network. `sysctls` enables `net.ipv4.ip_forward=1` and `net.ipv4.ip_unprivileged_port_start=53` (so ports 53 and 80 bind without `CAP_NET_BIND_SERVICE`). No ports are published to the host or the internet.
- **Why TUN + gVisor instead of TPROXY:** `/dev/net/tun` is present on standard 64-bit Linux kernels (for example Raspberry Pi OS, Debian, Ubuntu, TrueNAS), needs no `xt_TPROXY` or `nft_tproxy` kernel modules and no `iptables`/`nft`/`ip` userspace tools in `python:3.12-slim`, and handles TCP and UDP cleanly while reusing the existing TUN profile builder.
- **Fail closed by default:** in closed mode, the `nf_tables` guard (`forward` policy `DROP`, port 53 `input` allowlist) loads right at startup before keys or subscriptions are fetched (leaving only the brief second or so of container and Python startup) and stays in place on exit. Together with the Mihomo `Open` selector, it keeps **IPv4** device traffic blocked whenever no VPN server responds. Set `PW_VPN_WHEN_DOWN=direct` to let devices go directly instead.
- **Directly for some devices only:** with `PW_VPN_DIRECT_WHEN_DOWN` the core keeps a second selector, `Spare`, for these addresses, for `PW_VPN_DIRECT_DEVICES` and for the search of the container itself. The core has one resolver for all and does not know who asks it for a name. So when the last server falls silent, the `nf_tables` guard first shuts out every other device, forwarding and port 53, then waits 8 seconds until no question of theirs is on its way, and only then `Spare` turns to `DIRECT`. On the way back the selector turns first, the core gets a new resolver, because the old one may still hold a direct connection to its DNS service, everything that went directly is closed, and the guard opens last. If the guard cannot be changed, nobody goes directly. An address that is also in `PW_VPN_DEVICES` stays closed. Without this list a device in `PW_VPN_DIRECT_DEVICES` gets no names, and so no sites, while no server works.
- **Kids mode and ads:** `PW_VPN_KIDS` refuses the names of the list [porn-only of Steven Black](https://github.com/StevenBlack/hosts) (MIT) and everything below them for these addresses, `PW_VPN_BLOCK_ADS=yes` the names of the desktop app's ad list for all. Both rules stand before every direct way. The core looks at the DNS answer it has given and at the name in the TLS, QUIC or HTTP connection. The lists are fetched only through the VPN, kept in the volume (`unblock/kids.txt`, `unblock/ads.txt`) and renewed after 7 days, and an old one stays in force when a renewal fails. Without any list kids' devices are closed, and ads get through. The family addresses of public resolvers are not used: the core cannot give one device another resolver.
- **IPv6 bypasses the gateway:** the container network is IPv4-only. If the router announces IPv6 addresses and IPv6 DNS, devices (especially Windows and Android) keep using the router over IPv6 past the container and its `nf_tables` guard. Turn IPv6 off on the router first (most TVs, consoles and phones have no IPv6 toggle) or in the device's network adapter properties (Windows).
- **Banks, payments, seller accounts and state services:** when using free servers of strangers (`PW_VPN_STRANGERS=yes`), destinations from the shared lists `finance`, `government` and `SELLERS` in `proxy_workbench/vpn/sensitive.py` ([names](../vpn/finance-domain-sources.md)) go directly (with direct DNS policy) unless `PW_VPN_HIDE_ADDRESS=yes` is set.
- **UDP for consoles:** `PW_VPN_UDP=yes` checks up to eight working servers with the existing game/call probe (`calls.server`) and keeps the one whose datagrams come back soonest, with a penalty for lost ones. It asks once after connecting and again after the server has changed (waiting at least 1 minute when UDP is blocked, or 10 minutes when UDP works), and never while datagrams flow in both directions. It stops re-checking the same server once a probe finishes, until the server changes. If none passes UDP, one plain sentence is logged and regular TCP traffic keeps working.
- **Which way each device went:** the command `devices` lists the addresses of the last ten minutes with the time of the last connection through the VPN, directly, or refused. It comes from the connections of the core and from a set in the `nf_tables` guard, which notes refused senders. Only the address, the way and the time are kept, in memory. Unencrypted connections that the container stops in front of a stranger's server count as refused. Refusals by the two lists are not shown. The kernel needs sets with timeouts for the refused devices; without them the guard works the same and the command says that these are missing.

  ```sh
  docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container devices
  ```

- **A page for the browser of a device:** `http://PW_NET_ADDRESS` (port 80 of the container) says whether this device goes through the VPN. It is read-only, without scripts and without anything from outside, and the guard lets only allowed devices reach it. It answers only under its own addresses, so a website cannot read it through a name of its own. Two tiny pictures on the inner address `198.18.0.1` are the proof: a browser reaches them only when the container is its gateway, and the second one only by a name that the container's DNS knows.
- **Logs and steps:** logs say when the gateway starts, connects to a country, changes server, or has no working server, without site addresses or keys. Print real numbers and setup steps for PlayStation 5/4, Xbox, Switch, Apple TV, TV, iPhone, Android and Windows anytime:

  ```sh
  docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
  ```

| Variable | Default | Purpose |
| --- | --- | --- |
| `PW_NET_CARD` | required | Parent wired Ethernet interface on Linux connected to the router by cable (e.g. `eth0`), not Wi-Fi |
| `PW_NET_SUBNET` | required | Home subnet (e.g. `192.168.1.0/24`) |
| `PW_NET_ROUTER` | required | Home router IP (e.g. `192.168.1.1`) |
| `PW_NET_ADDRESS` | required | Free IP for the container (e.g. `192.168.1.250`) |
| `PW_VPN_KEY` | empty | Your own key or subscription address |
| `PW_VPN_STRANGERS` | empty | `yes` consents to free servers of strangers |
| `PW_VPN_WHEN_DOWN` | `closed` | `closed` (fail closed) or `direct` |
| `PW_VPN_DEVICES` | empty | Optional private IPv4 addresses or CIDRs allowed to use the gateway. When set, only devices in `PW_VPN_DEVICES` and in the other lists of devices are served; when empty, all private networks are allowed (never public addresses) |
| `PW_VPN_DIRECT_DEVICES` | empty | Optional private IPv4 addresses or CIDRs routed directly through the gateway. Setting it alone (with `PW_VPN_DEVICES` empty) does not lock out other devices in the home network |
| `PW_VPN_DIRECT_WHEN_DOWN` | empty | Optional private IPv4 addresses or CIDRs that go directly while no server works, for example the TV. All others stay closed, and so does a device that is in `PW_VPN_DEVICES` too. No effect with `PW_VPN_WHEN_DOWN=direct` |
| `PW_VPN_KIDS` | empty | Optional private IPv4 addresses or CIDRs for which sites for adults are refused. A help and not a guarantee, [the ways around it](../start/home-gateway.md#kids-mode) |
| `PW_VPN_BLOCK_ADS` | empty | `yes` refuses ads and trackers for all devices |
| `PW_VPN_UDP` | empty | `yes` prefers servers that pass UDP, the one with the lowest delay first |
| `PW_VPN_HIDE_ADDRESS` | empty | `yes` routes banks, payments, seller accounts and state services through the server too when using strangers' servers |
| `PROXY_WORKBENCH_LANG` | `en` | `en` (default) or `ru` to switch logs and setup steps to Russian |

The existing `compose.vpn.yml` proxy mode is unchanged.

## Checked proxies for programs

The [Compose example](../../compose.yml) runs the checker, HTTP API and gateway. It takes the published image, and with `--build` an image from this checkout for the Docker host's architecture. It has no browser GUI and gives proxies, not a VPN. The checker fetches public source lists and tests their addresses when started. Run only the API and gateway if you want to serve an existing export without starting that checker.

### First start

Create two different random strings in a password manager and keep them stable across restarts. Set `PROXY_WORKBENCH_API_TOKEN` and `PROXY_WORKBENCH_GATEWAY_TOKEN` in the shell or a private `.env` file beside `compose.yml`. Use printable ASCII without surrounding whitespace. The SOCKS5 password must fit 255 bytes. On Unix, restrict `.env` to your account with `chmod 600 .env`. Keep it out of backups intended for sharing.

From the project directory, run

```sh
docker compose config --quiet
docker compose up -d
docker compose ps -a
```

Add `--build` to `up` to build the image from the checkout instead of taking the published one.

For an existing export without the periodic checker, start with `docker compose up -d api gateway`. The API can still process authorized jobs. On an empty installation there will be no proxies to serve until a check and export complete.

A successful `preflight` exits with code 0. This network-disabled service checks the two credentials and data directory permissions before starting the long-running services. The API receives only its own token, the gateway only its own password and the checker neither. Docker administrators can inspect environment values, including those of the stopped preflight container. Avoid sharing raw `docker inspect` or `docker compose config` output. After changing credentials, use `docker compose up -d --force-recreate` to refresh container environments.

* The HTTP API is published on `127.0.0.1:8765`. Send the read token as an `Authorization: Bearer` header for the legacy read endpoints. The v1 control API has its own scoped keys. Version and health information are public.
* The gateway is published on `127.0.0.1:8899`. Use HTTP or SOCKS5 TCP, username `workbench` and the separate gateway password. To keep one proxy for a program, give it the username `session-NAME`, other names are in [sessions](../gateway/gateway-sessions.md). The Compose gateway requires authentication even from its own loopback interface. Its private statistics mode omits recent proxy samples from `/status`. In current source builds, sensitive destinations such as banking, mail, and sign-in services require a trusted personal route and are refused by this public-pool gateway.
* Inside each container the service listens on all IPv4 interfaces so Docker can forward the host port. Keep the default network namespace and the host-side loopback bindings. Other containers on the same Compose network can reach the listeners.
* Host ports are loopback-only by default. For other devices of your home set `PW_BIND` to the address of this computer in the home network, for example `192.168.1.10`. The passwords then cross that network unencrypted. Do not expose these plaintext protocols directly to the internet. Use a protected tunnel for remote access.

For a local check from the host, run the following command and enter the gateway password at the prompt. Substitute your host port if customized. The request reads the gateway's own status without sending traffic through a proxy. A positive `available` count means the gateway has candidates for client traffic.

```sh
curl --noproxy '' --proxy http://127.0.0.1:8899 --proxy-basic --proxy-user workbench --request-target /status http://127.0.0.1:8899/
```

## Optional Compose variables

| Variable | Default | Effect |
| --- | --- | --- |
| `PW_BIND` | 127.0.0.1 | Address of this computer that both ports use |
| `PW_IMAGE` | `ghcr.io/davidvoitenko/proxy-workbench:latest` | Another image or a fixed version |
| `PW_API_PORT` | 8765 | API port on the host |
| `PW_GATEWAY_PORT` | 8899 | Gateway port on the host |
| `PW_WANT` | 100 | Checker goal |
| `PW_WATCH_MINUTES` | 30 | Positive interval between checks |
| `PW_WORKERS` | 128 | Upper limit on concurrent checks |
| `PW_RATE` | 100 | Request starts per second |
| `PW_ROTATE` | round-robin | Gateway rotation, also accepts `random` and `health-aware` |
| `PW_MAX_PER_PROXY` | 0 | Maximum simultaneous connections per proxy, 0 removes the cap |
| `PW_SESSION_TTL` | 10 | How many minutes `session-NAME` keeps one proxy |

The Compose healthchecks run every 30 seconds. The API and gateway probes request their own `/status` on container loopback. They never dial an upstream proxy or follow redirects. An empty pool is healthy. The checker probe opens SQLite in read-only mode and checks that its schema is accessible. It does not measure scan progress or export freshness. Docker reports failed checks as unhealthy. The restart policy restarts exited services, not a running but unhealthy process.

## Preserve an existing installation

The named volume `workbench-data` still mounts at `/app/data`. This is the image's `PROXY_WORKBENCH_DATA` directory and includes SQLite, exports, backups and local settings. Keep a copy of the environment variables separately. The API, gateway, checker and preflight run as UID and GID 10001. Their root filesystems are read-only.

1. Before an upgrade, stop all writers with `docker compose stop` in the old project. Obtain the actual volume name with `docker volume ls` and verify it with `docker volume inspect NAME`. Back up the entire stopped volume, including any SQLite WAL files. Keep the old image and the backup until you have checked your saved pools and settings.
2. Keep the previous Compose project name, including any `-p` option. Moving to a differently named folder can otherwise create a new empty volume. To select a specific existing volume, create an override file `compose.volume.yml` using its actual name.

   ```yaml
   volumes:
     workbench-data:
       external: true
       name: existing-project_workbench-data
   ```

3. Run `docker compose -f compose.yml -f compose.volume.yml build`, then `docker compose -f compose.yml -f compose.volume.yml run --rm --no-deps preflight`. Use these same two file options on subsequent commands. If permissions fail, have the storage administrator restore the backup into a **new** volume with files readable and writable by UID/GID 10001. Change the override to that copy and repeat preflight. Leave the original volume untouched. For a bind mount, use the same approach with a separate restored directory.
4. Start the new services, check `docker compose ps -a`, confirm the expected pools and settings, then check them again after `docker compose restart`. To roll back a schema change, use the old image with the pre-upgrade backup. Do not run `down -v` or prune volumes containing installation data.

## Offline restart check

From a source checkout with the Python dependencies installed on macOS or Linux, run

```sh
python -m unittest -v tests.gateway.test_docker_acceptance150
```

The test uses temporary storage, synthetic credentials and a local export. It
runs preflight, starts the API and gateway in separate Python processes, checks
authenticated and anonymous responses on loopback, then stops and starts both
processes again. It checks the saved pools and settings after each stop. The
Compose test renders the deployment and workspace profiles with an empty
environment file. It skips if Compose is unavailable in the isolated home.

This check runs without a Docker daemon or public checker. To verify the
actual image, volume permissions and host port forwarding, repeat the first
start and restart checks on each target Docker host.

### Repeat the check in real Linux containers

Use a disposable Linux VM with only loopback, a local Docker Engine on
`/var/run/docker.sock`, Python 3.11 or newer and Compose with `!reset` and `up --wait`
support. Disable Docker's default bridge in that guest. Provide the base
image and dependency wheels locally before disconnecting the VM. For
example, in the disposable daemon only, prepare a local derivative of
`python:3.12-slim` with the wheels in `/wheels` and an `/etc/pip.conf` that
sets `no-index = yes` and `find-links = /wheels` under `[global]`. Use it as
the guest's local `python:3.12-slim` tag. Do not publish this test build.

Run the following command from the checkout inside the guest.

```sh
PWB_DISPOSABLE_DOCKER=1 python3 tests/project/test_container_linux152.py
```

The test builds the checkout Dockerfile with networking disabled, runs
the CLI and creates a separate Compose project. By default the override
disables container networking and removes published ports. The test
compares Docker's image platform with the architecture reported by the
running Python interpreter and the machine type in its ELF header.

To test a specific platform, set `PWB_TEST_PLATFORM` to `linux/amd64` or
`linux/arm64`. Supply the matching base image and wheels. Cross-platform
runs require emulation configured inside the disposable VM. For example,
an ARM64 guest can run AMD64 containers with a static QEMU x86-64
interpreter registered in the guest's `binfmt_misc` with the `F` flag.
For a cross-platform target the test allows a 180-second startup period and
120 seconds per health probe. The deployed Compose defaults stay unchanged.

To include port forwarding, the VM must have **no external network
adapter**. Allow Docker to create a project bridge in the guest and keep
its default bridge disabled. Run inside the guest, for example

```sh
PWB_DISPOSABLE_DOCKER=1 PWB_TEST_PLATFORM=linux/amd64 PWB_TEST_LOOPBACK=1 python3 tests/project/test_container_linux152.py
```

This mode keeps the Compose bindings for the API and gateway on the VM's
`127.0.0.1` at ports 8765 and 8899. It checks both bindings before startup
and requests `/status` through each published port after startup. Anonymous
requests must return 401 for the API and 407 for the gateway. Authenticated
requests must return 200 and report one saved candidate.

In both modes, the test seeds a new named volume with two synthetic pools,
settings and a ranked export. Twice it starts preflight, API and gateway,
waits for healthy services, checks authenticated and anonymous status
inside the containers, then removes the containers and verifies the saved
data. The second run must use new container IDs. Discard the VM, including
its local images and test volume, when finished. The public checker and
upstream connections remain outside this offline test.

## News about a new version

`serve` asks GitHub once a day for the newest release and writes one line with the command to its log. It downloads nothing. Set `PROXY_WORKBENCH_UPDATES=off` in the environment of the container to stop the question. [Automatic updates of the installed app](../program/auto-update.md).

The first line of the log names the version and the address of the project. `PROXY_WORKBENCH_SIGN=off` removes it. Files generated in a container carry [no such line](../development/project-sign.md) until you set `PROXY_WORKBENCH_SIGN=on`.

## Platform checks

CI builds and loads Linux AMD64 and ARM64 images on separate native runners. Release jobs smoke-test each architecture with networking disabled. Only after both jobs succeed does the index job verify both platforms and assign the version and `latest` tags. This requires an available GitHub ARM64 runner. Existing registry tags may predate that workflow. Inspect a published tag with `docker buildx imagetools inspect ghcr.io/davidvoitenko/proxy-workbench:VERSION` before using it. ARM64 requires a 64-bit OS, including on Raspberry Pi. There is no 32-bit ARM build.

## Create a workspace from a plan

Use [compose.workspace.yml](../../compose.workspace.yml) separately from the
normal deployment. Its setup service has no network and the plan is mounted
read-only. Select the local [declaration](workspace-plan.md) with
`PW_WORKSPACE_FILE`. By default it uses the shipped example. The example
creates empty pools, disabled schedules and stopped groups in a separate
named volume. Building the image may require internet access.

For a new workspace, the commands below use the separate project name
`workbench-plan`. Both files define a service called `api`. Using the same
project name can replace the main API when starting the workspace API. Keep
the same `-p` value on every workspace command. For an existing installation,
retain its original project name to reuse its volume. If both APIs run at once,
set a different `PW_API_PORT` in the workspace shell, for example `8766`.

~~~sh
docker compose -p workbench-plan -f compose.workspace.yml build workspace
docker compose -p workbench-plan -f compose.workspace.yml run --rm workspace
docker compose -p workbench-plan -f compose.workspace.yml run --rm workspace apply --data /app/data/workspace /app/plan.json --confirm PLAN_ID --approve-policy POLICY_ID
~~~

For a [block YAML declaration](workspace-plan.md), use the separate
`workspace-yaml` profile service. Its input is mounted read-only and
the setup container has no network. The default example is
[workspace-plan.yaml](../../examples/workspace-plan.yaml). To supply your
own file, set `PW_WORKSPACE_YAML_FILE` to an existing local file.
The JSON and YAML services share the same named volume, so choose one
format for each new workspace.

~~~sh
docker compose -p workbench-plan -f compose.workspace.yml --profile yaml config --quiet
docker compose -p workbench-plan -f compose.workspace.yml run --rm workspace-yaml
docker compose -p workbench-plan -f compose.workspace.yml run --rm workspace-yaml apply --yaml --data /app/data/workspace /app/plan.yaml --confirm PLAN_ID --approve-policy POLICY_ID
~~~

Review the plan first. Replace both IDs with the values from the same
preview. Omit the policy approval if no destination rules are declared.
Changes to the plan invalidate the previous confirmation. Apply only to a
new directory. Running the application can create files that prevent a
repeat preview from matching the initial receipt.

The optional API service uses the same volume. Set a private
`PROXY_WORKBENCH_API_TOKEN` in your environment, then explicitly start
it with `docker compose -p workbench-plan -f compose.workspace.yml --profile api up -d --build api`.
The port is published on host loopback only. No gateway starts. The API
can execute authorized jobs. Keep its credentials out of the declaration.
For YAML with a declared [runtime variable](workspace-plan.md), use the
`api-yaml` profile and service instead of `api`, with the same project name
and plan file used during setup.

## Route another container through VPN or the host proxy

To run your own service container behind the `vpn` container on an `internal: true` network (so it cannot bypass VPN if the tunnel stops), copy [compose.container-via-vpn.yml](../../examples/docker-vpn/compose.container-via-vpn.yml). Put `PROXY_WORKBENCH_VPN_PASSWORD` and `PW_VPN_KEY` into a `.env` file beside it (never inside YAML). To undo, run `docker compose -f compose.container-via-vpn.yml down`.

To route an existing Compose service through a passwordless local Proxy Workbench port on your host (service name `app`, variable `PW_PROXY_PORT`, default `8899`), add [compose.host-proxy-override.yml](../../examples/docker-vpn/compose.host-proxy-override.yml) with `-f`. To print the read-only Docker daemon drop-in (for `docker pull`), Compose fragments and exact undo commands for your active port, run:

```sh
proxy-workbench tools docker
```

Proxy Workbench never edits `/etc/systemd/system` and never asks for administrator rights.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
