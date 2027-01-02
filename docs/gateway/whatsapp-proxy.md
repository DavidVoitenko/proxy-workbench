---
layout: guide
lang: en
title: "Your own proxy for WhatsApp or Signal"
description: "Check the plan on Linux, start the proxy in Docker, scan the QR and remove the container."
entrance: proxies
order: 35
---

# Your own proxy for WhatsApp or Signal

[Русский](whatsapp-proxy.ru.md)

Run `proxy-workbench chat-proxy` on your own Linux server, locally or over an existing SSH session. You need Docker Engine on amd64 or arm64, access to the local Docker socket at `/var/run/docker.sock` and the Docker CLI at `/usr/bin/docker` or `/usr/local/bin/docker`. Use a private terminal. Anyone who can reach the published ports can use that messenger's proxy. Limit access to trusted devices at the server or network boundary **before** starting it.

| App | Server address | TCP ports | Forwarding |
| --- | --- | --- | --- |
| [WhatsApp](../start/whatsapp.md) | Private IPv4 on a trusted network | 443 for chat, 587 for media | `g.whatsapp.net` and `whatsapp.net`. Calls and statistics are excluded. |
| [Signal](../start/signal.md) | Assigned private or public IPv4 and a domain pointing to it | 443 for TLS | Only the Signal domains in the plan. Unknown names are refused. |

Use different addresses to run both at once. The server uses Docker's network to reach the messenger. Workbench does not start a VPN for the container or set up port forwarding on the router.

## Review, start and share

Replace the example addresses. Run the line for **one** app. Without `--confirm` the command only prints the plan, even if Docker is unavailable.

```sh
proxy-workbench chat-proxy whatsapp --host 192.168.40.2 --confirm
proxy-workbench chat-proxy signal --host 192.168.40.3 --domain relay.example.org --confirm
```

1. Check the address, ports, destinations and image digest. Type `yes` to pull the image from Docker Hub and start the container. Any other answer cancels. Interactive `--confirm` requires a terminal (`stdin` and `stdout`) and cannot be combined with `--json` (otherwise it returns `plan_id_required`). On non-Linux systems it stops with `linux_docker_required` before prompting.
2. Save the printed removal command. Scan the QR or open the link on your phone. Confirm the settings in the app. The link and QR reveal the server address. Opening a WhatsApp link can send that address to `wa.me`. Share privately.
3. Check that messages arrive. The command waits up to 60 seconds for WhatsApp's Docker health check or verifies the Signal TLS certificate at the local address. Neither check proves the phone can reach the server.

For scripts, get the plan with `--json`, review it and repeat with `--json --confirm PLAN_ID`. Substitute the full `plan_id`. The output includes `container`, `link` and `qr_svg`. Keep it out of shared logs.

## Signal certificate and updates

Use a lower-case domain and an existing, trusted certificate for that name. Docker mounts only `fullchain.pem` and `privkey.pem` from `/etc/letsencrypt/live/relay.example.org/` read-only. Substitute your domain. The command does not obtain or renew certificates. After renewal remove the container and start it again to load the new files.

The [Signal configuration](https://github.com/signalapp/Signal-TLS-Proxy/tree/bd3ab46affee53a4628c2881ccb5fdbb3fb28e95) and Nginx image are pinned by SHA-256. Workbench checks the included relay configuration and runs both TLS and forwarding in one container. The inner port 4433 listens on loopback only. No Certbot or port 80 is needed by this command. Check [Signal's updates](https://github.com/signalapp/Signal-TLS-Proxy) at least monthly.

## Stop and remove

Turn off the proxy on your phone. Run the saved command or replace `CONTAINER_ID` with the full ID from `--status` for the same service, address and domain.

```sh
proxy-workbench chat-proxy whatsapp --host 192.168.40.2 --status
proxy-workbench chat-proxy whatsapp --host 192.168.40.2 --stop CONTAINER_ID
proxy-workbench chat-proxy signal --host 192.168.40.3 --domain relay.example.org --status
proxy-workbench chat-proxy signal --host 192.168.40.3 --domain relay.example.org --stop CONTAINER_ID
```

This removes the matching container, its temporary configuration and port bindings. The shared Docker image cache, your certificates and copies of the link stay in place. There is no automatic restart.

For `plan_changed`, check a fresh plan on the server. For `certificate_mismatch`, check the domain, certificate chain and expiry. For `docker_failed`, check permissions, the image download, available ports and certificate paths. On a failed start Workbench tries to remove the container it just created. After an interruption, `outcome_unknown` or `cleanup_unconfirmed`, check `--status` and the exact name from the plan in Docker before retrying.

## WhatsApp with a local image and a private setup file

Use `proxy-workbench whatsapp-proxy` to run the [official WhatsApp Chat
Proxy](https://github.com/WhatsApp/proxy) on a Linux computer you administer.
The proxy serves devices that can already reach your chosen private IPv4
address. It publishes only TCP 443 for chat and TCP 587 for media. It leaves
the statistics port unpublished. The phone needs no VPN client. WhatsApp
calls do not go through this proxy.

Choose a trusted network. The container has no Workbench password or
client allowlist. Other devices reaching those ports can use the service.
The Docker network must be able to reach WhatsApp. Do not expose the ports
through public forwarding. Workbench never changes router settings,
configures the firewall or adds a user to the Docker group.

### Review and start

1. Use a native Linux Docker Engine with a working default bridge, the local
   Unix socket at `/var/run/docker.sock` and the Docker CLI at `/usr/bin/docker`
   or `/usr/local/bin/docker`. The operator must already have permission to
   use that daemon. Use one address assigned to the host in an RFC 1918
   network with both ports free.
2. Run the offline preview below. Replace the example address throughout.
   To preview on another machine, add `--arch arm64` or `--arch amd64`.
   Use the architecture of the Linux host that will actually run the container.

   ```sh
   proxy-workbench whatsapp-proxy plan --host 192.168.40.2
   ```

3. Review the host, ports, platform, exact official image reference and
   image ID. Independently check the version against the
   [publisher's repository](https://hub.docker.com/r/facebook/whatsapp_proxy).
   If needed, obtain the approved image on the Linux host. Replace
   `IMAGE_REFERENCE` below with the complete `image` field including its
   platform manifest digest. This separate Docker action contacts Docker Hub.

   <!-- {% raw %} -->

   ```sh
   docker pull IMAGE_REFERENCE
   docker image inspect --format '{{.Id}}' IMAGE_REFERENCE
   ```

   <!-- {% endraw %} -->

   Compare the result with `image_id`. Stop if it differs. Workbench uses
   the local image ID and refuses to pull an image automatically.
4. Choose a new filename in a private local folder. Replace `PLAN_ID` with
   the full `plan_id` from the reviewed plan. Run these commands on the
   Linux host, locally or in your existing SSH session.

   ```sh
   proxy-workbench whatsapp-proxy start --host 192.168.40.2 --confirm PLAN_ID \
     --output phone.html
   proxy-workbench whatsapp-proxy status --host 192.168.40.2
   ```

   With `--output`, start waits for Docker health for up to 60 seconds
   before writing the file. Look for `ready: true` and `written: true`.
   Keep the returned `container` ID for later. For a server without a
   browser, use `--output phone.txt` instead. This saves only the setup
   link. Both files are owner-only. The command keeps the link out of
   console output. Transfer the file privately to a trusted device.

   Start creates a dedicated container and verifies the image, command,
   label and port bindings. A name conflict never replaces a container.
   It sets a 65,536 file descriptor limit inside the container for HAProxy.
   No Docker log driver or automatic restart is enabled. The service can
   remain active after closing the terminal. Use `status` to see the full
   container ID, process state and Docker health. Omit `--output` to
   start without waiting. The status `starting` does not confirm
   connectivity.

### Share privately and stop

If you started without a file or need another copy, wait for `status` to
show `ready: true`. Use the current 64-character ID for `CONTAINER_ID`
and choose a new `.html` or `.txt` filename in a private local folder.

```sh
proxy-workbench whatsapp-proxy guide --host 192.168.40.2 \
  --container CONTAINER_ID --output another-phone.html
```

Open the HTML file locally. Its QR is rendered offline. Scanning the QR or
opening the [setup link format](https://github.com/WhatsApp/proxy/issues/282)
can disclose the address to `wa.me`. Check the details on the phone.
If the client does not recognize the link, follow the
[WhatsApp setup instructions](https://faq.whatsapp.com/520504143274092)
and enter the host, chat port 443 with TLS and media port 587 manually.
Do not post the page or QR publicly. Docker health alone cannot prove
that a particular phone can connect or deliver messages.

To stop the service and remove the specific container, check its ID again.

```sh
proxy-workbench whatsapp-proxy stop --host 192.168.40.2 --container CONTAINER_ID
```

Docker can force termination after ten seconds. Stopping does not remove
the image, revoke saved copies of the address or change the phone's settings.
Disable the proxy on the phone when finished.

### Recover after an interruption

- For `plan_changed`, review the plan for the current host and architecture.
- For `docker_failed`, check the local daemon, image ID, container name and
  port availability. A missing container can also cause this result.
- For `outcome_unknown` or `cleanup_unconfirmed`, run `status` before any
  retry. Inspect the exact name from the plan in Docker if needed. A previous
  command may already have created a stopped container.
- For `container_changed` or `bindings_changed`, review the container
  directly in Docker. Workbench will not operate on a mismatched identity.
- If `start --output` reports `not_ready`, the Docker health check timed
  out. `startup_failed` indicates an early exit. Check the host's network,
  DNS and Docker configuration. To observe startup, start without
  `--output` and use `status`.
- `guide_format_required` means the output filename does not end in `.html`
  or `.txt`. `guide_not_written` can mean the file already exists, its
  directory is unavailable, or the path uses `..`, a network path or a symlink
  in a parent directory. Use a new local filename ending in `.html` or `.txt`.
  Workbench never replaces a file. If startup or file creation fails after
  `start` creates a container, it tries to remove that new container.
  Running `guide` separately leaves the service in place even on failure.
  If `guide` reports `not_ready`, check `status` before retrying.

### Verification scope

A disposable Linux ARM64 guest with no external network adapter loaded
the official image pinned by Workbench. Docker Engine 28.5.2 created the
container, reported the two private bindings and refused an unrelated
ID. The initial guest default of 4,096 file descriptors prevented HAProxy
from starting. With the container limit raised to 65,536, the official
image reached healthy status against local DNS and TCP fixtures.
The CLI saved a private setup link during startup and generated an HTML
guide for that same container. The QR decoded from the guest's guide
matched the link. Using the settings in that link, a test client exchanged
synthetic bytes in both directions through TCP 443 (TLS 1.3) and TCP 587
with local fixtures on ports 5222 and 443 respectively. Stopping removed
the container and released both ports.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
