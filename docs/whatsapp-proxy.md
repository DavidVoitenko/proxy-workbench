# WhatsApp on a private Linux Docker host

Use `proxy-workbench whatsapp-proxy` to run the [official WhatsApp Chat
Proxy](https://github.com/WhatsApp/proxy) on a Linux computer you administer.
The proxy serves devices that can already reach your chosen private IPv4
address. It publishes only TCP 443 for chat and TCP 587 for media. It leaves
the statistics port unpublished. This workflow does not provide VPN service
or test calls.

Choose a trusted network. The container has no Workbench password or
client allowlist. Other devices reaching those ports can use the service.
The Docker network must be able to reach WhatsApp. Do not expose the ports
through public forwarding. Workbench never changes router settings,
configures the firewall or adds a user to the Docker group.

## Review and start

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

   ```sh
   docker pull IMAGE_REFERENCE
   docker image inspect --format '{{.Id}}' IMAGE_REFERENCE
   ```

   Compare the result with `image_id`. Stop if it differs. Workbench uses
   the local image ID and refuses to pull an image automatically.
4. Replace `PLAN_ID` with the full `plan_id` from the reviewed plan.

   ```sh
   proxy-workbench whatsapp-proxy start --host 192.168.40.2 --confirm PLAN_ID
   proxy-workbench whatsapp-proxy status --host 192.168.40.2
   ```

   Start creates a dedicated container and verifies the image, command,
   label and port bindings. A name conflict never replaces a container.
   It sets a 65,536 file descriptor limit inside the container for HAProxy.
   No Docker log driver or automatic restart is enabled. The service can
   remain active after closing the terminal. Use `status` to see the full
   container ID, process state and Docker health. Startup can take time.
   The status `starting` does not confirm connectivity.

## Share privately and stop

Once `status` shows `ready: true`, use the current 64-character ID for
`CONTAINER_ID` and choose a new HTML filename in a private local folder.

```sh
proxy-workbench whatsapp-proxy guide --host 192.168.40.2 \
  --container CONTAINER_ID --output phone.html
```

Open the file locally. Its QR is rendered offline. Scanning the QR or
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

## Recover after an interruption

- For `plan_changed`, review the plan for the current host and architecture.
- For `docker_failed`, check the local daemon, image ID, container name and
  port availability. A missing container can also cause this result.
- For `outcome_unknown` or `cleanup_unconfirmed`, run `status` before any
  retry. Inspect the exact name from the plan in Docker if needed. A previous
  command may already have created a stopped container.
- For `container_changed` or `bindings_changed`, review the container
  directly in Docker. Workbench will not operate on a mismatched identity.
- For `not_ready`, check the host's network and Docker health and retry
  `status` before generating a guide. `guide_not_written` can mean a file
  already exists. The command never replaces it.

## Verification scope

A disposable Linux ARM64 guest with no external network adapter loaded
the official image pinned by Workbench. Docker Engine 28.5.2 created the
container, reported the two private bindings and refused an unrelated
ID. The initial guest default of 4,096 file descriptors prevented HAProxy
from starting. With the container limit raised to 65,536, the official
image reached healthy status against local DNS and TCP fixtures.
The CLI generated the private guide and removed its container on stop.
A separate test decoded the QR and matched it against the setup link.
The real messaging service and a physical phone were not part of this test.
