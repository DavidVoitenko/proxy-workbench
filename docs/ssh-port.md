# One application through your own SSH server

On Linux or macOS with `/usr/bin/ssh`, run `ssh-port` as an ordinary user.
It exposes an authenticated SOCKS5 listener on `127.0.0.1` for one approved
TCP service. Use a server and destination that you own or have permission
to use. Clients outside that listener keep their normal network settings.
This command never creates cloud resources, installs software on the server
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
   The result therefore reports `delivery: unverified`.
5. Close the client and press Ctrl+C. The default lifetime is 600 seconds
   with a maximum of 86,400. The listener accepts up to 16 simultaneous
   client connections. Each launch uses one SSH connection. A changed
   file, failed SSH session or lost owner ends the launch. Workbench has
   no automatic alternate exit or direct retry.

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
