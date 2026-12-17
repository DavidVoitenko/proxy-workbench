# One application through your own SSH server

On Linux or macOS with `/usr/bin/ssh`, use Desktop or `ssh-port` as an ordinary user.
It exposes an authenticated SOCKS5 listener on `127.0.0.1` for one approved
TCP service. Use a server and destination that you own or have permission
to use. Clients outside that listener keep their normal network settings.
Workbench never creates cloud resources, installs software on the server
or changes the system proxy.

## Prepare the server and key files

Use a non-root account on a server that already permits local forwarding to
the selected destination. Have the administrator limit the dedicated account
to that destination. Use the same numeric public IPv4 and port for both
the server restriction and your review. Use TLS at the application layer
for the connection from the server to the service.

Keep the following two files on the local machine. Use absolute paths,
no symbolic links and only one link to each file.

- `--server-key` is the server's public Ed25519 host key in OpenSSH
  public-key format. Obtain it from the server administrator through
  a trusted channel. Confirm its SHA-256 fingerprint independently.
- `--identity` is a private OpenSSH client key owned by your login, mode
  `0400` or `0600`. Use a dedicated, narrowly authorized identity. The
  client uses batch mode and no agent. A key requiring a passphrase or a
  second interactive prompt cannot be used in this mode. Keep existing
  general-purpose keys protected.

The client uses [OpenSSH local forwarding](https://man.openbsd.org/ssh)
through a private Unix socket. It uses a pinned host key and ignores
personal SSH client configuration. No remote command, shell or agent
forwarding is requested.

## Desktop Gateway

Desktop on macOS and Linux reads profiles only from
`~/.proxy-workbench-ssh/` in the login account's home directory. This
location also applies to portable builds. The standalone GUI and public
API cannot start or manage these ports.

Prepare one folder per service. Use a short name such as `files`, starting
with a lowercase ASCII letter and continuing with lowercase ASCII letters,
digits, underscores or hyphens, up to 32 characters total. Use mode `0700`
for both `.proxy-workbench-ssh` and the profile folder. Your login must own
both folders and all three files. Keep the home directory free of group
and other write permissions. Avoid symlinks throughout the path.

Put exactly three regular files in `~/.proxy-workbench-ssh/files/`.

- `identity` contains the dedicated private client key described above.
- `host.pub` contains the pinned Ed25519 public key of the server. Keep
  group and other write permissions off.
- `profile.json` contains the five fields below. Set its mode and the
  identity file's mode to `0400` or `0600`.

```json
{
  "server": "192.0.2.10",
  "ssh_port": 22,
  "user": "workbench",
  "allow": "files.example.test=192.0.2.20:443",
  "seconds": 600
}
```

Replace the reserved examples with the public IPv4 addresses you verified.
Use one `IPV4:PORT` or `HOST=IPV4:PORT` in `allow` and a lifetime of 1–86,400
seconds. Enter the SSH login in `user`.

1. Disable Gateway LAN access. Open **Gateway → Private SSH port** and
   select **Load profiles**. Choose the profile and click **Review SSH
   connection**. These steps do not connect to the server.
2. Check both endpoints, login, duration and the server fingerprint against
   your trusted records. Confirm permission and click **Connect and open
   port** within 60 seconds. Any change requires a new review.
3. For an HTTPS service that accepts a request to its root, select
   **Check now · HTTPS GET / → 200**. Wait for the result next to the port.
   You can repeat the check while the reviewed session is open. The
   checker uses the temporary password internally.
4. Set the client to SOCKS5 on the displayed `127.0.0.1` port, username
   `workbench`. Select **Show temporary password**. Only the launching tab
   receives the generated password. For named services, forward the name
   through SOCKS5. Check the service response in your client.
5. Disconnect the client and select **Close port**. Closing or reloading
   the tab forgets the password. Reopen Gateway to check or stop the port,
   then start a new session if necessary. Only one Desktop SSH port can
   run at a time.

The port closes on timeout, Desktop exit, loss of the owner process, a
Gateway change, or a change to the reviewed files or folders. Leave these
folders unchanged during a session. The browser cannot provide SSH paths,
key material, server addresses or additional destinations.

## Review and connect

Replace all example values with your own approved values. Documentation
addresses below are reserved and deliberately fail input validation.
Set `--allow` to an exact `IPV4:PORT` or a lowercase
`HOST=IPV4:PORT`. Both ends require public IPv4. A name is an additional
check on the SOCKS request. The server receives the pinned numeric address.

```sh
proxy-workbench ssh-port --server 192.0.2.10 --ssh-port 22 --user workbench \
  --identity /private/keys/service --server-key /private/keys/host.pub \
  --allow files.example.test=192.0.2.20:443 --seconds 600
```

For a single HTTPS check after launch, include `--check-https` in both
the preview and the confirmed command. Adding or removing it requires a
fresh preview. Omit it for other TCP protocols.

1. The first call is offline. Check the server fingerprint, files, service
   and duration against your own records. Keep the confirmation private.
2. Within five minutes, repeat the same arguments with
   `--confirm-owner --confirm REVIEW`. Substitute the returned `confirm`
   value. Enter a new temporary SOCKS password in the hidden prompt. Use
   20–128 ASCII letters, numbers, underscores or hyphens. Automation can
   send one line through `--password-stdin` and close its private pipe.
   Never use your SSH private key or service password as this password.
3. When `state` is `listening`, point the client at the returned port on
   `127.0.0.1`. Use SOCKS5, username `workbench` and that temporary
   password. For a named service, let SOCKS receive the original name
   without local DNS resolution. Numeric access to a named destination
   is denied. Other names and ports are also denied.
4. Request the intended resource in your client and verify its response.
   The listener confirms a local SSH channel. A SOCKS success reply alone
   cannot confirm that the remote service accepted the connection.
   The initial listener event therefore reports `delivery: unverified`.
   With `--check-https`, look for a separate `state: https` event and
   `check.result: passed`. A failed check leaves the listener open. The
   CLI exit code describes the port lifecycle. If the port closes before
   a result arrives, treat the check as incomplete.
5. Close the client and press Ctrl+C. The default lifetime is 600 seconds
   with a maximum of 86,400. The listener accepts up to 16 simultaneous
   client connections. Each launch uses one SSH connection. A changed
   file, failed SSH session or lost owner ends the launch. Workbench has
   no automatic alternate exit or direct retry.

## Checking HTTPS with My proxies

The Desktop button and CLI option use the [My proxies](personal.md) HTTPS
checker inside the process that owns the open SOCKS5 port. There is no
import, saved credential, scheduled job or entry in proxy history. The
browser supplies only the active session ID for the check. Closing the port
discards its result.

Each check sends one `GET /` over verified TLS through the authenticated
loopback port, using the reviewed service port. For a named service the
name goes to SOCKS5 and is used for TLS and the HTTP Host field. SSH still
forwards to the pinned IPv4 address. A numeric service needs a certificate
valid for that IP. The checker performs no service DNS lookup, redirect,
exit lookup or direct retry. It sends no service login or cookies.

A pass requires HTTP 200 and a complete response within the My proxies
limits of eight seconds and 262,144 body bytes. The panel shows the verdict,
HTTP status when available, elapsed time, byte count and check time. A
redirect, login requirement, certificate error or large page can cause a
failed check even if SSH is working. A pass covers that root request at
that time. Verify other paths and signed-in actions in the intended client.

## Failure and verification scope

For `ssh_unavailable`, check the server address, login, pinned host
key and permission for the selected destination with the administrator.
Do not disable host verification. For `review_changed` repeat the preview
and examine the change. For `cleanup_unconfirmed`, stop using the port
and confirm that the child has exited before relaunching.

The local process list may show the SSH login, paths and approved addresses.
Keep the machine and other processes under your account trusted. The SOCKS
password is private to the local listener.

A disposable ARM64 Linux guest without a physical or virtual external
network adapter ran an OpenSSH server and a TCP service with ephemeral
keys. The CLI refused another name and a changed destination port.
The approved service received a random marker and sent back the expected
reply. Killing the CLI closed the connection and cleaned up the private
socket directory. Real VPS accounts, cloud costs and Windows were outside
this check.

Desktop unit tests use synthetic key data and a local Unix echo socket in place
of an SSH server. They exercise the Gateway controls, authenticated SOCKS5
on loopback, peer process checks, refusal of another name and teardown.
The HTTPS tests simulate the TLS stream and inspect the hostname and
certificate verification settings. They do not contact a live HTTPS site.

In a separate Linux ARM64 run, the packaged AppImage opened the Desktop
panel with an authenticated local session in an isolated guest. It loaded a
prepared profile and started a real OpenSSH connection after review. The
SOCKS5 port refused a different name and port, delivered a random marker
to the approved service, returned its reply and closed on the owner's
explicit stop. This used a disposable key and no external network adapter.
