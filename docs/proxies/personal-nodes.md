# Check your own encrypted nodes and use one from an application

This workflow belongs to the source checkout. It requires the separately
[installed, pinned Mihomo core](../development/vpn-distribution.md) for node checks. Keep
the core and credentials on a trusted machine. Workbench never trusts
a node just because a link or subscription describes it as private.
Use only nodes and the HTTPS test service you operate.

## Prepare a private list

Keep one through eight nodes in a private local UTF-8 file with the
extension `.conf`. Use one link per line, a Base64 encoding of the complete
link list, a Clash or Mihomo list in [YAML](#import-a-clash-or-mihomo-yaml-list)
or [JSON](#import-a-clash-or-mihomo-json-list), a
[sing-box JSON list](#import-a-sing-box-json-list), an
[Xray or V2Ray JSON list](#import-an-xray-or-v2ray-json-list) or a
[Shadowsocks SIP008 list](#import-a-shadowsocks-sip008-list).
The limit is 16 KiB for the file and 4,096 ASCII characters per link.
[Desktop](#combine-several-private-files-in-desktop) and the
[CLI](#combine-several-private-files-in-the-cli) can combine several
local files within the same limits. You can also combine two to four
personal HTTPS subscriptions in
[Desktop](#check-private-https-subscriptions-in-desktop) or the
[CLI](#combine-private-https-subscriptions-in-the-cli).
To check up to eight services you operate, mix local files and subscriptions
in [Desktop](#mix-files-and-subscriptions-in-desktop) or the
[CLI](#mix-files-and-subscriptions-in-the-cli).
On macOS and Linux, use a regular file owned by you
with mode 0600 or 0400 and no extra hard links. On Windows use Python
3.13 or later on a fixed drive, absolute local paths and an owner-only
ACL. The system and local Administrators may also have access. Run
Workbench under your ordinary account.

Use a literal public IPv4 for each server. Applications use TCP to the approved HTTPS services.
For VLESS, VMess and Trojan, use TLS and a lower-case DNS name in
`sni` that matches the node certificate.

| Format | Required fields |
| --- | --- |
| [VLESS](https://wiki.metacubex.one/en/config/proxies/vless/) | `vless://UUID@IP:PORT?security=tls&type=tcp&encryption=none&sni=NAME` |
| [VMess](https://wiki.metacubex.one/en/config/proxies/vmess/) | `vmess://` followed by a Base64 JSON object with `add`, `port`, `id`, `net` set to `tcp`, `tls` set to `tls`, and `sni`. Use version 2, `aid` zero and `scy` auto. |
| [Trojan](https://wiki.metacubex.one/en/config/proxies/trojan/) | `trojan://PASSWORD@IP:PORT?security=tls&type=tcp&sni=NAME`. Percent-encode delimiters in a password of 12–128 printable non-space ASCII characters. |
| [Hysteria 2](https://v2.hysteria.network/docs/developers/URI-Scheme/) | `hysteria2://PASSWORD@IP:PORT/?sni=NAME&alpn=h3`. The `hy2://` spelling is also accepted. |
| [TUIC v5](https://wiki.metacubex.one/en/config/proxies/tuic/) | `tuic://UUID:PASSWORD@IP:PORT/?sni=NAME&alpn=h3`. Use a nonzero UUID with hyphens. |
| Shadowsocks AEAD | `ss://USERINFO@IP:PORT` with URL-safe Base64 of `METHOD:PASSWORD` as `USERINFO`. Use `aes-128-gcm`, `aes-256-gcm` or `chacha20-ietf-poly1305` and a unique random password of 12–128 printable non-space ASCII characters. |
| Shadowsocks 2022 | `ss://METHOD:KEY@IP:PORT`. Use `2022-blake3-aes-128-gcm` with a 16-byte key or `2022-blake3-aes-256-gcm` with a 32-byte key. Percent-encode the standard padded Base64 key. Leave the method and separating colon in plain text. |

Use the UUID or secret assigned by your server. Labels on URI links are ignored.
One malformed link, duplicate or unsupported transport rejects the whole
file. Certificate exceptions, plaintext or unauthenticated ciphers, plugins,
arbitrary core settings and legacy links that wrap the entire Shadowsocks
address in Base64 are unsupported. Never paste a link in command arguments,
logs or screenshots. The file contains credentials.

### Import a Shadowsocks SIP008 list

Save a [SIP008 version 1](https://shadowsocks.org/doc/sip008.html)
JSON object as a private `nodes.conf`. Use one to eight Shadowsocks
servers you operate. Replace the three placeholders with your own values.

```json
{
  "version": 1,
  "servers": [
    {
      "id": "<server UUID>",
      "remarks": "Office",
      "server": "<public IPv4>",
      "server_port": 443,
      "method": "aes-256-gcm",
      "password": "<private password>"
    }
  ]
}
```

All six server fields are required. Give each entry a unique nonzero
hyphenated UUID. `remarks` accepts up to 128 printable characters and
can be empty or repeated. Use a literal public IPv4 and an integer port
from 1 to 65535. Follow the [Shadowsocks rules above](#prepare-a-private-list)
for the five supported methods. Enter a literal password or a single
padded Base64 key for Shadowsocks 2022, using only JSON escaping.
Omit `plugin` and `plugin_opts` or set them to empty strings.

The only optional top-level fields are nonnegative integer byte counters.
Include `bytes_used` whenever you include `bytes_remaining`. Workbench
checks and discards both counters, IDs and remarks. Counters do not set a
local quota. A duplicate key, UUID or node, an extra setting or a single
invalid entry rejects the whole list with `invalid_node_list`.

Open **Gateway → Personal nodes**, enter the full path and your HTTPS
service name, then choose **Review nodes**. In the [CLI](#use-the-cli)
use `node-port --conf`. Check the numbered Shadowsocks rows in file
order before confirming. To [export a client profile](#export-a-local-port-for-mihomo-or-sing-box),
select the row number shown in the preview.

Your [pinned private HTTPS subscription](#fetch-a-pinned-private-subscription)
can return the same JSON. Keep only the URL in `source.conf`. Obtain
the SHA-256 separately and approve the fetch and node checks in separate
steps. Even a change to a counter requires a new digest and review.

#### Client check with a local SIP008 file

On macOS ARM64 and in an isolated Linux ARM64 guest, the
[client check](../../tests/native/test_sipclients187.py) read one local file with
the five supported methods. Each row passed the CLI check before export
to Mihomo 1.19.35 and sing-box 1.14.9. With each of the ten profiles,
both HTTP CONNECT and SOCKS5 reached the approved HTTPS service and
received HTTP 204. A second name, a different port and missing local
authentication were refused. The service received exactly three requests
per export, one from Workbench and two from the client. This test used
loopback and a temporary certificate authority. It does not cover an
external provider, phone or system tunnel.

### Import a Clash or Mihomo YAML list

Save the YAML as a private `nodes.conf` using the file permissions above.
In **Gateway → Personal nodes**, enter the absolute path and your HTTPS
test hostname, then choose **Review nodes**. For the [CLI](#use-the-cli),
pass the path to `node-port --conf`. Review the protocol and row number
before confirming ownership. Workbench omits labels and credentials
from previews.

Use one `proxies` list with one to eight rows. Replace the three
placeholders with your server address, certificate name and password.

```yaml
proxies:
  - name: 'Office'
    type: trojan
    server: '<public IPv4>'
    port: 443
    sni: '<certificate hostname>'
    password: '<private password>'
```

Use the [same fields and types as JSON](#import-a-clash-or-mihomo-json-list).
The YAML reader accepts a limited subset.

- Start each row with `- ` followed by its first field or a single-line
  mapping in braces. Use spaces for indentation and after each field
  colon. Align the dashes, and align fields within each row.
- Use unquoted decimal integers without leading zeros, and lowercase
  `true` or `false` for booleans. For QUIC, omit `alpn` or use `[h3]`.
- Quote names, passwords and keys so punctuation and digits stay literal.
  Use single quotes and double any embedded apostrophe, or use double
  quotes with JSON escapes. Keep each value on one line within 1,024
  characters including quotes and escapes. The field limits below apply
  to the decoded text. A space followed by `#` outside quotes begins a comment.
- An ambiguous value, repeated key, invalid row or extra setting rejects
  the entire list with `invalid_node_list`. Remove directives, document
  markers, anchors, aliases, merge keys, tags, providers, groups and rules.
  Only validated node fields enter the generated profile.

Your [pinned private subscription](#fetch-a-pinned-private-subscription)
can return the same UTF-8 YAML. Put only its HTTPS URL in `source.conf`.
Obtain the SHA-256 of the exact response independently. Even a comment
or line-ending change requires a new digest and review.

### Import a Clash or Mihomo JSON list

Save the JSON directly as a private `nodes.conf`. Use its absolute path
in **Gateway → Personal nodes** or pass the path to `node-port --conf`.
The same format works as the response from your
[pinned HTTPS subscription](#fetch-a-pinned-private-subscription).
Review the row numbers and protocols in file order before confirming
ownership. Keep the JSON out of command arguments, screenshots and logs.

The only top-level key is `proxies`. Its array contains one to eight
objects. Replace all three placeholders with your own values.

```json
{
  "proxies": [
    {
      "name": "Office",
      "type": "trojan",
      "server": "<public IPv4>",
      "port": 443,
      "sni": "<certificate hostname>",
      "password": "<private password>"
    }
  ]
}
```

Each row requires `type`, `server` as a public IPv4 string and `port`
as an integer from 1 to 65535. Use the following additional fields.
Use literal passwords and keys in JSON strings, with JSON escaping only.
The same UUID, hostname, password, cipher and key rules apply as for links.

| `type` | Additional required fields |
| --- | --- |
| `vless` | `uuid`, `servername`, `tls` set to `true` |
| `vmess` | `uuid`, `servername`, `tls` set to `true`, `alterId` set to integer `0`, `cipher` set to `"auto"` |
| `trojan` | `password`, `sni` |
| `hysteria2` | `password`, `sni` |
| `tuic` | `uuid`, `password`, `sni` |
| `ss` | `cipher`, `password` containing the AEAD password or padded Base64 key for Shadowsocks 2022 |

Optional fields are limited to the following values.

- Each row may have a unique `name` of 1–128 printable characters
  without leading or trailing spaces. Workbench checks names for
  duplicates, keeps them out of previews and uses its own internal label.
- `udp` can only be `false`. For all types except `ss`,
  `skip-cert-verify` can only be `false`.
- VLESS, VMess and Trojan accept `network` set to `"tcp"`.
  Hysteria 2 and TUIC accept `alpn` set to `["h3"]`.

Omitting these connection options uses the values above. A duplicate
key, repeated node even under a different name, unsupported setting or
invalid row rejects the whole file. Full core configurations,
provider URLs, routing rules, plugins and certificate exceptions are
unsupported. Workbench builds its own restricted configuration from
the validated rows.

### Import a sing-box JSON list

Save only the `outbounds` array inside a JSON object in a private
`nodes.conf`. Include one to eight nodes you operate. In **Gateway →
Personal nodes**, enter the absolute file path and your HTTPS service
name, then choose **Review nodes**. In the [CLI](#use-the-cli), pass
the same file to `node-port --conf`.

Your [pinned private HTTPS subscription](#fetch-a-pinned-private-subscription)
can return the same JSON. Keep only the publisher URL in `source.conf`
and obtain the SHA-256 of the exact response separately. Review the
numbered protocols before approving node checks.

Replace all three placeholders with your own values.

```json
{
  "outbounds": [
    {
      "type": "trojan",
      "tag": "Office",
      "server": "<public IPv4>",
      "server_port": 443,
      "password": "<private password>",
      "tls": {
        "enabled": true,
        "server_name": "<certificate hostname>",
        "insecure": false
      }
    }
  ]
}
```

Every row requires a `type`, a literal public IPv4 string in `server`
and an integer `server_port` from 1 to 65535. Use the UUID, password
and key rules for links above, with JSON escaping only.

| `type` | Additional required fields |
| --- | --- |
| `vless` | `tls`, `uuid` |
| `vmess` | `tls`, `uuid`, `security` set to `"auto"`, `alter_id` set to integer `0` |
| `trojan` | `tls`, `password` |
| `hysteria2` | `tls`, `password` |
| `tuic` | `tls`, `uuid`, `password` |
| `shadowsocks` | `method`, `password` containing the AEAD password or padded Base64 key for Shadowsocks 2022 |

- Use `tls.enabled` set to `true` and a lower-case certificate hostname
  in `tls.server_name`. Omit `tls.insecure` or set it to `false`.
  Hysteria 2 and TUIC also accept `tls.alpn` set to `["h3"]`.
  Omit the entire `tls` object for Shadowsocks.
- Omit `network` or set it to `"tcp"`. An optional `tag` must be unique
  within the list and contain 1–128 printable characters without leading
  or trailing spaces. Workbench discards tags after validation.

A duplicate key or node, an invalid row or any extra setting rejects the
entire list with `invalid_node_list`. This includes full client profiles,
inbounds, routing, DNS, selectors, detours, plugins and custom TLS options.
Workbench builds its own restricted configuration from the validated nodes.

### Import an Xray or V2Ray JSON list

Save a private `nodes.conf` with just one top-level key, `outbounds`.
Include one to eight entries you operate. Replace the three placeholders
in this VLESS example with your own values.

```json
{
  "outbounds": [
    {
      "tag": "Office",
      "protocol": "vless",
      "settings": {
        "vnext": [
          {
            "address": "<public IPv4>",
            "port": 443,
            "users": [{"id": "<private UUID>", "encryption": "none"}]
          }
        ]
      },
      "streamSettings": {
        "network": "tcp",
        "security": "tls",
        "tlsSettings": {
          "serverName": "<certificate hostname>",
          "allowInsecure": false
        }
      }
    }
  ]
}
```

Each entry describes one server with a literal public IPv4 `address`
and an integer `port` from 1 to 65535. For VLESS, VMess and Trojan,
include the TCP and TLS fields shown above. Use a lower-case certificate
hostname. You can omit `allowInsecure` or set it to `false`.

| `protocol` | Server in `settings` | Credential on that server |
| --- | --- | --- |
| `vless` | One object in `vnext` | One object in `users` with `id` and `"encryption": "none"`. TLS remains required. |
| `vmess` | One object in `vnext` | One object in `users` with `id`, `"alterId": 0` and `"security": "auto"` |
| `trojan` | One object in `servers` | A `password` string directly alongside `address` and `port`. Omit `users`. |
| `shadowsocks` | Directly in `settings` or one object in `servers` | `method` and `password`. Omit `streamSettings`. |

Use a nonzero hyphenated UUID for `id`. Enter Trojan passwords as 12–128
printable non-space ASCII characters with JSON escaping only. An optional
`tag` must be unique and contain 1–128 printable characters without outer
spaces. Workbench discards tags and builds its own restricted profile.

You can mix all four protocols in one `outbounds` array. For
[Xray Shadowsocks](https://xtls.github.io/en/config/outbounds/shadowsocks.html),
use an entry like this one.

```json
{
  "protocol": "shadowsocks",
  "settings": {
    "address": "<public IPv4>",
    "port": 443,
    "method": "aes-256-gcm",
    "password": "<private password>"
  }
}
```

For [V2Ray](https://www.v2fly.org/en_US/config/protocols/shadowsocks.html),
wrap that same server object in a one-element `settings.servers` array.
Use the [five supported methods](#prepare-a-private-list) and enter a
literal AEAD password or one padded Base64 key for Shadowsocks 2022.
Both forms accept optional server fields `"level": 0` and `email` (up
to 128 printable characters). Workbench discards both. Do not combine
the forms or add plugin fields, even empty ones.

In **Gateway → Personal nodes**, enter the full path and your HTTPS
service name, then choose **Review nodes**. In the [CLI](#use-the-cli),
use `node-port --conf` with the same file. Check the numbered protocols
before confirming ownership. Your [pinned private subscription](#fetch-a-pinned-private-subscription)
can supply the same JSON. Approve the download and checks separately.
The CLI labels Shadowsocks rows `ss`. Select the reviewed row number for
a [local client export](#export-a-local-port-for-mihomo-or-sing-box)
or a [checked subscription export](#export-a-checked-subscription-or-mixed-list-from-the-cli).

A duplicate key or node, missing field, extra setting or mixed sing-box
and Xray rows reject the entire list with `invalid_node_list`. Keep
different formats in [separate files](#combine-several-private-files-in-desktop).
Full profiles, routing, inbounds, plugins, flow settings, Reality, XTLS,
custom transports and certificate exceptions are unsupported.

#### Client check with a local Xray input

The [native client test](../../tests/vpn/test_xray_clients180.py) used one
three-row JSON file on macOS ARM64 and in an isolated Linux ARM64 guest.
On each platform `node-port` exported six profiles for Mihomo 1.19.35
and sing-box 1.14.9. Both HTTP CONNECT and SOCKS5 reached the approved
HTTPS fixture through each profile. The service returned 204. A
mismatched certificate name prevented export, and stopping the node
left the running clients unable to reach the service directly.
The test exercised Xray input syntax with two local clients and a
disposable CA. No Xray process or external subscription was used.

### Use a private QUIC server

For Hysteria 2 and TUIC v5, your connection to your own server must allow
UDP on the single configured port. The client negotiates QUIC with TLS,
checks the node certificate against `sni` and uses `h3`. Workbench
separately verifies the certificate of your HTTPS service through that
connection. Only the approved destination on TCP 443 can use the exported
client port. This does not enable forwarding UDP from other applications.

Use a 12–128 character printable ASCII password without spaces.
Percent-encode delimiters in the password. Use a lower-case DNS name for
`sni` and a single explicit server port. The optional `alpn` must be `h3`.
Only `insecure=0` is accepted if that field is present. A token-only TUIC
v4 link, another transport option, a port range, a duplicate field or an
insecure certificate setting rejects the list before a connection is made.
An identical `hy2` and `hysteria2` entry is a duplicate.

The CLI reports both Shadowsocks formats as `ss`. Desktop shows
**Shadowsocks · AEAD**. The shared secret authenticates encrypted data
between the client and your node. This hop uses no node certificate or SNI.
Workbench still verifies the HTTPS service certificate and hostname through
the node. A wrong secret or certificate prevents the port from opening and
blocks profile export. Use a different password for the local port.

## Check nodes in Desktop

1. Disable gateway LAN access. Open **Gateway → Personal nodes**.
   Enter the absolute path and the lower-case hostname of your own HTTPS
   endpoint. Use just the name. The endpoint must accept `HEAD /` on TCP
   port 443 and present a trusted certificate for that name.
2. Select **Check all nodes**. For one local file you can
   [prepare the next node early](#prepare-the-next-node-early).
   Choose **Review nodes**. Review the file path,
   hostname, row numbers, protocols and installed version. Nothing has been
   sent yet. Editing the settings cancels the review. Within one minute,
   confirm ownership and choose **Check all nodes** again.
3. Read the HTTP status and elapsed time or the [check stage](#read-the-check-stage).
   Only 2xx passes. A redirect, rate limit or other non-2xx reply ends the batch.
   Workbench loads trusted certificates once after the first successful CONNECT
   and again on continuation. Each attempt uses a new connection and verified TLS.
4. To connect an application, [choose a passed row](#choose-a-passed-node-and-verify-the-application-port)
   or choose **Check and open a port for row N** in the selector.
   Review and approve it separately. The selected row is
   tested again before its port becomes available. Use the displayed
   `127.0.0.1` port, username `workbench` and **Show temporary password**.
   Only the initiating tab receives the password. After reload, close and
   reopen the port if necessary.
   For an ordered choice of several nodes before one HTTPS check, see
   [Choose an available node before opening one port](#choose-an-available-node-before-opening-one-port).
5. Choose **Close port** or wait for expiry. Closing the tab alone leaves
   the session running. Exiting Desktop, changing any input file or
   denying the endpoint closes the port. A network hold or change detected
   by the Desktop host invalidates approval. Stop using the address in your
   application before another process can reuse it.

This port is separate from the main gateway. Use authenticated HTTP CONNECT
or SOCKS5 with the original hostname. Only TCP 443 to reviewed names is allowed.
Keep HTTPS and certificate checks enabled in your client. Workbench does not
inspect application TLS. To keep progress across restarts, [name the check](#resume-a-named-check-in-desktop).

### Read the check stage

**Gateway** and **Results** show where each attempted service check stopped.
The CLI reports `stage` on each new measurement, including a `timeout`.
The optional `reason` gives more detail. These fields cannot establish who closed a connection.

| CLI stage | What Workbench observed |
| --- | --- |
| `open` or `connect` | Opening the local connection or negotiating CONNECT failed before service TLS. |
| `tls_setup` | Workbench could not load its trusted certificates. |
| `tls` | The TLS handshake failed. `certificate_unverified` means verification of the service certificate failed. |
| `send_head` | Workbench could not finish sending the HEAD request. |
| `read_http` | Workbench could not read the HTTP response headers. Details may include `connection_closed` or `invalid_http`. |
| `response` | The service returned the displayed `http_status`, such as 204 or 429. |

A `timeout` or `path_unconfirmed` ends the row. A `target_refused` ends the batch,
including an out-of-range response code shown as `invalid_http`. No direct retries
occur. Saved checks retain stage details when available. Older entries can have
only a result. Measurements omit hostnames, addresses, credentials and error text.

### Combine several private files in Desktop

In **Gateway → Personal nodes**, enter the first full path as usual.
Under **Additional .conf files**, enter up to seven more full paths,
one per line. Use the same [private file permissions](#prepare-a-private-list)
for every file. The combined limit is **eight input rows and 16 KiB**
before removing duplicates. Each file can use a different supported
format. A repeated path, duplicate within a file or invalid input
rejects the whole selection. Keep paths within 4,096 characters each.
The Desktop request, including the paths and hostnames, must fit in
64 KiB of JSON. The files themselves stay on disk.

Choose **Review nodes**. Check the numbered paths and each node's
file and row. The first occurrence sets its combined row number.
**Also in** shows identical entries in later files. For example, if
file 2 repeats the first node from file 1, that node appears once and
is checked once per service. Use combined row numbers when opening a
port for one node or [choosing an order](#choose-an-available-node-before-opening-one-port).

Keep **all paths in the same order** to continue a check, review a
passed row from Results or export a profile. Re-enter the paths and
hostnames in Gateway after a reload. The results show only file and
row numbers for the sources. Editing or replacing even a file containing
only duplicates invalidates the review and stops a running port.
For URL files, use the [subscription controls](#check-private-https-subscriptions-in-desktop).
To include both kinds of files, use the [mixed check](#mix-files-and-subscriptions-in-desktop).

For **Android pool**, enter the combined row numbers of passed Trojan
nodes in import order. For **Split TUN**, choose one passed row. Check
the numbered paths and row locations again before approving the
download. Changing a path clears your approval. If a source file or
its permissions changed, run the check again. Desktop rechecks only
the selected rows before returning the file to the requesting tab.

## Check several services on the same node

In **Gateway → Personal nodes**, enter up to eight distinct HTTPS names
separated by commas without spaces. Use only services you operate.
For example, enter `status.example.test,assets.example.test`. Review
both names, the selected rows and the maximum request count before
confirming. To check several services from the command line, use
the same list with `--target`.

```sh
set -- node-port --data ./data --conf ./nodes.conf \
  --target status.example.test,assets.example.test
python -m proxy_workbench "$@"
```

Read the preview first. Pass its exact approval with `--confirm-owner`
and `--confirm "$APPROVAL"`. If you change the names, their order, the
file or the action, obtain a fresh preview. To check the nodes in a pinned
subscription, use the [two-step in-memory review](#check-and-resume-a-pinned-subscription-in-memory).
Each subscription has its own single publisher name. Keep the service
names in `--target` separate from the publisher names.

Each node must pass HTTPS `HEAD /` on port 443 for all services in order.
The CLI lists each attempt in `checks`. Desktop numbers the same services
from 1. The row shows the last attempted service’s status or failure stage.
For passing rows elapsed time is the sum of all checks. If interrupted
between services, [resume at the next service](#resume-at-the-next-service).

**Port mode.** The checks use a separate temporary listener and password.
Only after all checks pass does Workbench open the approved application
port. Both export formats restrict client requests to the reviewed names
on TCP 443. Changing one name in the denylist interrupts the live port.

**Split tunnel.** Enter one distinct public IPv4 per service in the same
order. For example, `--route-ip "$STATUS_IP,$ASSETS_IP"` pairs the first
IP with `status.example.test` and the second with `assets.example.test`.
Check every name-to-address pair in the preview. Each numeric destination
is tested with the corresponding TLS name. The exported profile contains
one /32 route per address. The node address itself is forbidden.
Another service at one of these IPs may also use port 443, so keep
certificate verification enabled in each application.

### Resume at the next service

For example, check one node against three HTTPS services you operate.
If you cancel after service 1 returns HTTP 204, the next review starts
at service 2 with up to two requests. If service 2 also passes before
another interruption, only service 3 remains. A request already sent
may finish while cancellation is in progress.

- In **Gateway → Personal nodes**, choose **Review unfinished rows**.
  Check the row, next service number, deadline and remaining request
  count. Confirm ownership again. An unnamed Desktop check stays in memory
  until you clear the results, replace the batch or quit.
- In the CLI, start the full check with [`--resumable`](#continue-a-cli-check).
  For automatic local saving use a [named check](#resume-a-named-cli-check).
  The interrupted report can have an empty `rows` array. Look for
  `partial.row`, `partial.checks` and `partial.next_service` (numbered
  from 1). Review the latest `resume` receipt with `--resume` and use
  the new approval. `requests` counts only remaining probes.
- For pinned subscriptions, approve both direct downloads again. The
  second preview shows the next service after verifying the lists.

Keep all sources, service names and their order, the network, core and
local policy unchanged. Finish within five minutes of the first review.
A timeout or an unconfirmed path ends that row as unsuccessful. A refusal
stops the entire batch. Only a row that passed every service becomes
available for selection. Opening a port or exporting a profile always
requires fresh checks of every service on the chosen node.

### Resume a named check in Desktop

1. In **Gateway → Personal nodes**, select **Check all nodes**, the HTTPS
   subscription check or the mixed check. Enter your sources and 1–8
   service names in order. Under **Check name (optional)**, enter a fresh
   public label such as `morning`. Use 1–32 lowercase ASCII letters, digits,
   underscores or hyphens, beginning with a letter. Keep secrets out of it.
2. Choose **Review and save progress**. Check the inputs and deadline,
   then approve the check. For subscriptions, approve the initial direct
   download separately. The first preview starts a five-minute window.
   Workbench saves signed progress as service results arrive.
3. After a stop or restart, use the same Desktop data directory. Select
   the same check mode and re-enter the name, paths, subscription hosts,
   SHA-256 values and service names in their original order. Choose
   **Review saved check**. For subscriptions, approve a fresh download
   to verify the lists. No previous approval carries over.
4. For unfinished checks, review the completed rows, next service and
   remaining request count. Approve the remaining checks, including the
   second download for subscriptions. For example, after service 1 of 2
   on row 1 of 2, up to three requests remain. The original deadline
   stays in effect.
5. A finished check restores its results without a new node request.
   Only then can you choose a passed row for a port or a supported
   export. Review the selection and approve fresh checks of every service
   on each selected row. These actions share one use of the saved check.

Desktop and the [CLI](#resume-a-named-cli-check) use the same label,
private progress file and one-use markers. For example, you can continue
an unfinished Desktop check with `--resume morning` using the same
`--data`. Keep the files, order, network, installed core, Workbench version
and local policy unchanged. The progress file contains signed results,
timing and a random identifier. It omits approvals, passwords, file paths,
addresses, URLs and source contents. Desktop does not restore a live port
or an old password. A refusal, an uncertain in-flight result or an expired
or unverifiable file requires a fresh check under a new name.

## See live results and continue a stopped check

**Gateway → Personal nodes** shows each completed row. **Cancel** stops new requests.
An in-flight request may finish and count toward progress. Keep paths and hostnames
unchanged, choose **Review unfinished rows** and approve only the remaining rows.
A refusal such as HTTP 429 ends the series even if the core exits at the same time.
Start a new review after changing networks, credentials, files, target, core or denylist.

In **Results**, select **Include my latest node checks**. The private
rows appear in the same table as ordinary proxies. They show the protocol,
response, elapsed time when available and local check time. Rows restored
from disk have no individual check time. Counts, page
selection, sorting, filters and bulk exports of public addresses stay
separate. To open a passed row, choose **Review this node in Gateway**.
The hosts and paths must still match. Re-enter them if you reloaded the tab.
Starting the port needs a new approval and a successful repeat check
of that row. A new check replaces the previous batch in memory.

Choose **Clear node results** in Gateway when the job and port are
stopped. This removes the in-memory results without editing your private
file. Quitting Desktop clears the session. Both actions leave named
progress files and one-use markers on disk. Previously approved TUN
files remain independent.

### Choose a passed node and verify the application port

1. In **Gateway → Personal nodes**, finish your [local](#combine-several-private-files-in-desktop),
   [subscription](#check-private-https-subscriptions-in-desktop) or
   [mixed](#mix-files-and-subscriptions-in-desktop) check. To come back after
   closing Desktop, [name the check](#resume-a-named-check-in-desktop) before
   starting. Restore it using the same inputs within five minutes of the
   first review. Several local files now have this five-minute deadline
   even for one service without a saved name. Subscriptions require new
   download approvals.
2. Set the port lifetime in Gateway. Compare the rows there or enable
   **Include my latest node checks** in **Results**. With several rows,
   select **Show passed rows first, fastest total time first**. Both views
   rank passing nodes by the sum of their HTTPS times. Ties use the original
   combined number. Failed rows follow in input order. Sorting makes no
   requests and keeps source locations, row numbers and export order intact.
3. Optionally select **Check the application port with one extra HTTPS HEAD
   to service 1**. Then choose **Review this node in Gateway** on a passed
   row. Check the original row number, source, services, lifetime and request
   count. The first hostname is the one used for the extra request.
   For subscriptions, review the publishers and approve the download
   separately before reviewing the node.
4. Confirm the selected row. Workbench rechecks all its services. With the
   option enabled, a two-service check allows up to three requests. The
   first two run on a temporary listener. The third uses the application
   port and its actual credentials to make one verified HTTPS `HEAD /`
   to service 1. A failure closes the port and withholds the password.
   There is no direct retry or switch to another node.
5. Read **Active row** and **Service 1 through this port** in Gateway.
   An HTTP 2xx there confirms the HTTPS response through that listener.
   The initial CONNECT acknowledgement alone cannot confirm this. Use
   the displayed loopback address and **Show temporary password** in the
   initiating tab. Close the port when finished. Opening it consumes the
   saved selection even if the final check fails.

## Use the CLI

Run the preview and execution with identical selection arguments. Copy
the returned `confirm` value to a private shell variable named `APPROVAL`.
The token is tied to the file, core, target, limits and output. It expires
after five minutes. These examples use POSIX shell syntax.

```sh
set -- node-port --data ./data --conf ./nodes.conf --target status.example.test
proxy-workbench "$@"
proxy-workbench "$@" --confirm-owner --confirm "${APPROVAL:?}"
```

For a single checked port, add `--serve 2 --seconds 600` to the selection
**before** preview and review the new token. The optional `--port 8899`
works only when that port is free. Omit it for an automatic port. Choose a
new temporary password at the hidden prompt, 20–128 letters, digits,
underscores or hyphens. Automation may deliver it over a private pipe
with `--password-stdin`. No password appears in the CLI output.
Stop with Ctrl+C. A refused check never opens a usable session.
Exit 0 indicates success, 1 indicates an unsuccessful check and 2 means
the input, approval, core or local runtime failed.

If you interrupt a CLI batch with Ctrl+C after at least one completed
attempt, the command exits with code 2 and reports `state` as
`interrupted`. The `rows` array includes completed attempts, including
an in-flight request that finished during cancellation. The same partial
report is available when the core stops or fails to start the next row.
Check `code` for the cause. A normal batch keeps no checkpoint.

### Prepare the next node early

For one private `.conf` file with several of your own nodes, you can
overlap the startup of two local Mihomo instances. This uses more memory
and helps most when starting the core takes a large part of each check.
With only one row left, Workbench starts a single instance. By default
it finishes each row before starting the next instance.

In **Gateway → Personal nodes**, choose **Check all nodes** and leave
**Additional .conf files** empty. Select **Prepare the next node while
checking this file** before **Review nodes**. Verify the rows, service
names, request count and the two-core option, then confirm ownership.
Changing this option requires another review.

In the CLI, include `--prepare-next` in both commands. Check that the
preview shows `"prepare_next":true`, the intended `target`, `rows` and
`requests`. Set `APPROVAL` privately to its `confirm` value before running
the second command.

```sh
set -- node-port --data ./data --conf ./nodes.conf \
  --target status.example.test --prepare-next
proxy-workbench "$@"
proxy-workbench "$@" --confirm-owner --confirm "${APPROVAL:?}"
```

Only local setup overlaps. Each listener uses a separate temporary
password. Workbench sends one HTTPS request at a time in the reviewed
row and service order, with the same limit of eight rows and eight
services. A refusal such as HTTP 429 stops the batch. Cancelling lets
an in-flight check finish and closes both local listeners. A prepared
row does not count as checked until it receives a result.

You can use [a named check](#resume-a-named-check-in-desktop) or
[a CLI continuation](#continue-a-cli-check) and choose either mode when
reviewing the remaining work. The original expiry still applies. Leave
the option off for multiple files, subscriptions, opening a port or
exporting profiles.

### Combine several private files in the CLI

Use one `--conf` and repeat `--add-conf` for each additional private
`.conf` file. Each can use a different format listed above. Keep the
**total across all files within eight input rows and 16 KiB**, including
duplicates. Use only your own nodes and HTTPS services.

```sh
set -- node-port --data ./data --conf ./office.conf \
  --add-conf ./lab.conf --add-conf ./home.conf --target status.example.test
proxy-workbench "$@" --resumable
```

Read the preview before approving. Workbench starts with `--conf`, then
reads each `--add-conf` in argument order. It keeps the first occurrence
of each node in file order. Matching connection settings and credentials
across files count as one node, even with different labels or formats.
Different credentials produce separate rows. A duplicate **within** a
file, a repeated path, an unreadable file or an unsupported setting
rejects the whole selection before any checks.

Use the combined `row` number for `--serve`. For example, `row` 3 with
`source` 2 and `source_row` 1 means the first node in `lab.conf`.
The optional `duplicates` array gives the other file and row numbers.
All numbers start at one. Reports omit file paths, labels and node
credentials. Workbench keeps the combined list in memory.

Set `APPROVAL` privately to the preview's `confirm` value, then run

```sh
proxy-workbench "$@" --resumable --confirm-owner --confirm "${APPROVAL:?}"
```

Keep the same files, paths and order to [continue an interrupted check](#continue-a-cli-check)
or [open one passed row](#open-one-passed-row-from-a-fresh-cli-check).
This includes files containing only duplicates. Replacing or editing
any file invalidates the review and receipts. Workbench also monitors
every file during a check or live port session. Start a fresh review
after any change.

Omit `--resumable` for an ordinary check, a separate `--serve` operation
or a profile export. For subscriptions use
[`--add-subscription`](#combine-private-https-subscriptions-in-the-cli) instead of `--add-conf`.

### Export selected rows from several files

Keep the same `--conf`, ordered `--add-conf` paths and `--target` as in
the combined preview. Choose one export and a new private output
directory. Use combined row numbers, including for a row that occurs
in more than one file. For example, if rows 3 and 1 are compatible
Trojan nodes, the following selection puts row 3 first on Android.

```sh
set -- node-port --data ./data --conf ./office.conf \
  --add-conf ./lab.conf --add-conf ./home.conf --target status.example.test \
  --android-pool 3,1 --output ./private-android
proxy-workbench "$@"
```

Check the source locations, order and request count. Add `--encrypt-android-pool`
to both commands to save encrypted `pool.pwb`. Without it, the TXT file
contains readable passwords. Neither format carries Desktop restrictions
on which services the device may reach. Set `APPROVAL`
to this export preview's `confirm` value and run within five minutes.

```sh
proxy-workbench "$@" --confirm-owner --confirm-credentials --confirm-device-pool --confirm "${APPROVAL:?}"
```

For a [local client profile](#export-a-local-port-for-mihomo-or-sing-box)
or a [split tunnel](#export-a-split-tunnel), include the same additional
paths in the corresponding example below and select one combined row.
Obtain a fresh approval for each export. Workbench rechecks the chosen
rows against all listed services and verifies every input file before
saving. A failed check or a changed source prevents the entire export.

### Choose an available node before opening one port

For one HTTPS service you operate, choose two to eight distinct rows in
preference order. For example, `2,1` tries row 2 first. Workbench moves to
row 1 only if the TCP connection to row 2 is refused, the host or network
is unreachable or the TCP attempt times out after three seconds. Hysteria 2
or TUIC may appear only last and goes straight to the HTTPS check. Once
the HTTPS check begins, no other row will be tried, even after an error.

**In Desktop**

1. In **Gateway → Personal nodes**, enter the absolute path of your private
   `.conf` file and one HTTPS hostname. Choose **Open one port in node order**.
2. Enter **Row numbers in priority order** separated by commas without
   spaces, then set the lifetime in seconds. Choose **Review nodes**. Verify
   the file, destination, core, order, protocols, TCP check limit and
   lifetime. No node or service has been contacted.
3. Confirm ownership and choose **Open one port in node order** within a
   minute. Any edit requires a new review. Only a verified 2xx reply to
   the single HTTPS `HEAD /` can open the application port.
4. Read **Active row** and the assigned port. **TCP unavailable** marks
   a failed connection and **Not tried** marks an unused candidate.
   HTTP CONNECT and SOCKS5 share the same local port. Use `workbench` and
   **Show temporary password** in the initiating tab. Reloading restores
   the active row and port but clears the password.
5. Use **Close port** to stop early. To change nodes or get a fresh
   password, close the port and review the selection again.

**On the command line**

Pass the same list to `--serve`.

```sh
set -- node-port --data ./data --conf ./nodes.conf --target status.example.test \
  --serve 2,1 --port 8899 --seconds 600
proxy-workbench "$@"
```

Review the ordered `rows`, `target`, port, lifetime and core. The preview
shows `selection` as `first_reachable`, a maximum of `max_tcp_checks` TCP
connections for selection and at most one HTTPS request. Set `APPROVAL`
privately to the preview's `confirm` value. Changing the order, file,
target, port or lifetime requires a new review.

```sh
proxy-workbench "$@" --confirm-owner --confirm "${APPROVAL:?}"
```

Enter a new temporary password at the hidden prompt. Workbench reserves
the application port and tries an empty TCP connection to each approved
TCP node address in order. Each unavailable row shows `node_unavailable`.

The first reachable candidate gets one verified `HEAD /` through pinned
Mihomo on a separate temporary listener. Only a 2xx response opens the
application port. Any failure at this stage, including a bad credential,
TLS error, timeout, redirect, HTTP 403 or 429, stops the operation.
If every candidate is unreachable, the service receives no request.

Wait for `state` to become `listening`. Check `active_row`, the attempted
`rows` and the count of untried rows in `skipped`. Both HTTP CONNECT
and SOCKS5 use `127.0.0.1` on the single port listed in `ports`, username
`workbench` and your temporary password. Send the hostname through the
proxy, keep certificate verification enabled and turn off direct retries
in your application. Only the approved service on TCP 443 is allowed.

The selected node stays fixed for the session. A lost connection or
service refusal cannot trigger a switch, replay or direct connection.
Use Ctrl+C to close the port early, then review again to select another
node. The maximum lifetime is 86,400 seconds.

### Continue a CLI check

For a full check of your own file, include `--resumable` from the first
preview. Review the rows and set `APPROVAL` to its `confirm` value.

```sh
set -- node-port --data ./data --conf ./nodes.conf --target status.example.test
proxy-workbench "$@" --resumable
proxy-workbench "$@" --resumable --confirm-owner --confirm "${APPROVAL:?}"
```

If the interrupted report includes `resume`, save that value privately as
`RECEIPT`. Keep the same arguments and replace `--resumable` with
`--resume`. Review `completed` and the remaining `rows`. Set `APPROVAL`
to the **new** preview’s `confirm` before proceeding.

```sh
proxy-workbench "$@" --resume "${RECEIPT:?}"
proxy-workbench "$@" --resume "${RECEIPT:?}" --confirm-owner --confirm "${APPROVAL:?}"
```

Each receipt is single-use. After another interruption, use only the latest
receipt. The final report and exit code include earlier attempts. A timeout
or unconfirmed path counts as a completed attempt. Any refusal ends the
series, including HTTP 429 during shutdown. A hard kill cannot print a
receipt. To keep progress across CLI restarts, start a
[named check](#resume-a-named-cli-check) instead. There is no continuation
for serving, snapshot downloads or TUN exports.

The whole series expires five minutes after the first preview
(`expires_at`, Unix seconds). Keep the original file, data directory,
target, denylist, Workbench and pinned core versions. Workbench compares
the local source addresses selected by the OS before and during checks.
An unavailable or different address set blocks continuation. Two networks
can use identical addresses. Start a fresh review after changing networks.

The receipt authenticates the completed results without including links,
passwords or addresses. Each approved run that reaches its first probe
creates one empty `.pwb-node-used-*` file under `--data` to prevent replay.
Keep that directory private and writable. Leave markers in place until
their series expires.

### Resume a named CLI check

Use `--checkpoint morning` in place of `--resumable` to save progress under
`--data` after each service. Choose a fresh public label of 1–32 lowercase
ASCII letters, digits, underscores or hyphens, beginning with a letter.
Keep credentials out of the label. For example, preview a two-file check
and use its `confirm` value as `APPROVAL`.

```sh
set -- node-port --data ./data --conf ./nodes.conf --add-conf ./more.conf \
  --target status.example.test,assets.example.test
proxy-workbench "$@" --checkpoint morning
proxy-workbench "$@" --checkpoint morning --confirm-owner --confirm "${APPROVAL:?}"
```

After Ctrl+C or a restart, repeat the same `set --` command and preview
`--resume morning`. Check `completed`, `partial.next_service` if present,
and the remaining `requests`. If work remains, use the new `confirm`
as `RESUME_APPROVAL`.
The original five-minute deadline still applies.

```sh
proxy-workbench "$@" --resume morning
proxy-workbench "$@" --resume morning --confirm-owner --confirm "${RESUME_APPROVAL:?}"
```

For [subscriptions](#combine-private-https-subscriptions-in-the-cli) or
[mixed sources](#mix-files-and-subscriptions-in-the-cli), make the same
substitution in each command. Approve the first download round to verify
the lists, then approve the second round only if checks remain. Keep
every original file, URL, publisher, SHA-256, service and their order.
Each response must match its pin before checks continue.

If the last result was saved before you lost the terminal output,
`--resume morning` returns `state` set to `restored`, with zero `requests`
and no `confirm`. Stop there. Read each verdict in `completed`. A successful
restore can include failed rows. Reading the results starts no core,
contacts no nodes and leaves the one-use selection available. A list
download still consumes its own approval.

During a check Workbench rereads the local denylist at each policy
check. It reuses the parsed rules only while the text stays identical
within that run. Resuming starts with a fresh policy check.

The `resume` and `checked_receipt` fields, when present, contain the label.
To [open a passed row](#open-one-passed-row-from-a-fresh-cli-check), use
`--from-check morning --serve 2` with your chosen number from `available_rows`.
This consumes the same progress as continuing. Review and approve the
port separately. The selected row must pass **all** services again.

Workbench writes a private `.pwb-node-check-morning.conf` containing a
signed receipt with ordered results, timing and a random identifier.
It omits paths, addresses, names, URLs, subscriptions and passwords.
A new check never overwrites an existing label. Leave the checkpoint
and empty `.pwb-node-used-*` markers in place until expiry. Each new
probe consumes the previous receipt before sending a request. If a
process exits between probes, you can recover the last saved result
even without the terminal output. If it exits with an unknown result,
a service refuses a request or the file cannot be verified, start a
new check with a fresh label.

### Open one passed row from a fresh CLI check

Check your own file with `--resumable`, or follow the
[pinned subscription check](#check-and-resume-a-pinned-subscription-in-memory).
Include all required service names in `--target` from the start. For
example, use `status.example.test,assets.example.test`. A resumed check
also includes the earlier completed rows.

Look for `available_rows` in the final or interrupted report. Each listed
row passed **every** service. Other rows can time out or remain untested.
A refusal such as HTTP 429 ends the whole series and prevents selection.
Keep the report's `checked_receipt` privately as `CHECKED`. On an interrupted
batch, `resume` and `checked_receipt` share one use. Choose to continue,
open a passed row or, for checks with subscriptions,
[export a split profile](#export-a-checked-subscription-or-mixed-list-from-the-cli).
After continuing, use the latest report.

Keep the original data directory, private file and service order. Replace
`--resumable` or `--resume` with `--from-check` and exactly one `--serve`
row from `available_rows`. For example, if row 2 passed in a local file,
preview it and use the new `confirm` value as `PORT_APPROVAL`.

```sh
set -- node-port --data ./data --conf ./nodes.conf \
  --target status.example.test,assets.example.test \
  --from-check "${CHECKED:?}" --serve 2 --seconds 600
proxy-workbench "$@"
proxy-workbench "$@" --confirm-owner --confirm "${PORT_APPROVAL:?}"
```

For a subscription, keep the private URL file, publisher and digest.
Review `selected_check`, the service order, port and lifetime before
approving the first direct GET with `GET_APPROVAL`. Then check the row
number, protocol and maximum request count. Use the second preview's
`confirm` as `PORT_APPROVAL` for a second direct GET and the node recheck.
Each GET verifies the exact response bytes. The second GET consumes the
receipt even if the download fails.

```sh
set -- node-port --data ./data --conf ./source.conf \
  --subscription-host profiles.example.test --fetch-sha256 "${EXPECTED_SHA256:?}" \
  --target status.example.test,assets.example.test \
  --from-check "${CHECKED:?}" --serve 2 --seconds 600
proxy-workbench "$@"
proxy-workbench "$@" --confirm-owner --confirm-credentials --confirm "${GET_APPROVAL:?}"
proxy-workbench "$@" --confirm-owner --confirm-credentials --confirm "${PORT_APPROVAL:?}"
```

Enter a fresh local password at the prompt. The five-minute deadline
still runs from the original batch preview. Changes to the source,
network addresses, core or local policy invalidate the review. Workbench
rechecks only the chosen row on a separate temporary listener, with
one verified HTTPS `HEAD /` per service. Any failure stops the attempt.
There is no fallback or retry. Wait for `listening` and verify `active_row`.
Use the reported loopback port for HTTP CONNECT or SOCKS5 with username
`workbench`. The approved lifetime starts when the application port opens.
Press Ctrl+C to close it early.

## Fetch a pinned private subscription

Put the single URL in a separate private `source.conf`. Use an HTTPS
hostname on port 443 and a simple absolute path with no query, fragment,
credentials in the authority or encoded characters. Protect the file if the
path contains a secret. For a [temporary server](../gateway/ssh-port.md#start-a-temporary-private-server),
enter `HOST:PORT` exactly as reviewed. A port from 1024 to 65535 is
allowed only with the generated `/profiles/` path and 43-character
access token. Use this authority in Desktop, `--subscription-host`,
`--add-subscription` or the download-only `--target`. Keep the HTTPS
destination for node checks on TCP 443. Obtain the expected SHA-256 of the response bytes
from the publisher independently. The public DNS answer is checked before
one direct GET. The server sees your direct IP. The request uses no
ambient proxy, cookies, redirect, automatic retry or decompression.

```sh
set -- node-port --data ./data --conf ./source.conf --target profiles.example.test \
  --fetch-sha256 "${EXPECTED_SHA256:?}" --output ./new-list
proxy-workbench "$@"
proxy-workbench "$@" --confirm-owner --confirm-credentials --confirm "${APPROVAL:?}"
```

Use a new folder name under a private local directory. Only a complete
matching supported file is saved as `new-list/nodes.conf`. No connections
to nodes occur during download. Inspect the new list before selecting it
for checks. A later update needs a fresh review and its own output folder.

### Check private HTTPS subscriptions in Desktop

In **Gateway → Personal nodes**, disable gateway LAN access. Choose
**Check nodes from HTTPS subscriptions** to check one to four lists
without opening an application port. Use only subscriptions you host,
your own nodes and HTTPS services you operate.

1. Enter the full path to a [private .conf file](#prepare-a-private-list)
   containing one URL as described above. Enter its exact publisher
   hostname and the SHA-256 of the expected response, obtained separately
   as 64 lowercase hexadecimal digits. Use **Add subscription** for
   each additional file, hostname and digest. Different paths on the same
   server are allowed. Repeated files or URLs are rejected.
2. Enter up to eight HTTPS service names separated by commas. Choose
   **Review subscription**. Check the numbered file paths, publishers,
   digests, targets, core and direct GET count. This step is offline.
3. Confirm ownership and choose **Fetch lists for review** (**Fetch
   list for review** for one list). Each publisher sees your IP once
   per list. Desktop verifies all responses in file order. Check the
   combined row numbers, original file and row, protocols and maximum
   number of HTTPS checks. No nodes have been contacted yet.
4. Confirm separately and choose **Fetch again and check nodes**.
   Desktop fetches and verifies every list again before any node check.
   Only the first occurrence of a node is checked. **Also in** identifies
   duplicates in later lists. The total limit is **eight input rows and
   16 KiB** before removing duplicates. A duplicate within a list, invalid
   response, changed digest or denied node stops the operation.

Choose **Cancel** to stop after an in-flight operation. If at least one
service check finished and more remain, **Review unfinished rows** repeats both
approvals for the remaining checks. To use a passed row instead, set the
port lifetime in seconds and choose **Review this node in Gateway** beside
that row. Review the combined number, approve the direct downloads, then
confirm **Fetch again and open checked port**. The node must pass every
service again. Follow the [application setup steps](#check-nodes-in-desktop).

Keep all paths, hostnames, digests and targets in order. Re-enter them
after a reload. Each approval lasts up to one minute. The original
five-minute window includes continuation and port opening. Continuing
and opening a passed row share one opportunity. Starting the second
download round for either action consumes it. A service refusal ends
the series. Changing a source, network, core or local policy requires
a fresh check. A running port monitors even files contributing only
duplicates. Remote contents are checked only at approved downloads.
Desktop keeps progress in memory unless you [name the check](#resume-a-named-check-in-desktop).
To [download a split profile](#download-from-desktop), choose **Split TUN**
on a passed row within the same five minutes. Its first new service check
consumes the shared opportunity. The subscription list stays in memory.

### Mix files and subscriptions in Desktop

In **Gateway → Personal nodes**, disable gateway LAN access. Choose
**Check local files and HTTPS subscriptions together**. Use only your
own nodes, subscriptions and HTTPS services.

1. Enter the full path to your first [private .conf file](#prepare-a-private-list).
   For a URL file, select **The first file contains a subscription URL**.
   In **Your HTTPS hostname**, enter one to eight distinct service names
   separated by commas without spaces, for example
   `status.example.test,assets.example.test`. Keep publisher names separate.
2. Use **Add local node file** and **Add subscription** in the order you
   want. Include at least one local node file and one to four subscriptions.
   Keep each [HTTPS URL](#fetch-a-pinned-private-subscription) inside a
   separate private file. For each subscription, enter its exact hostname
   and the SHA-256 of the expected response from a trusted source as 64
   lowercase hex digits. Local node files and responses together must
   fit in eight input rows and 16 KiB, including duplicates.
3. Choose **Review sources**. Verify the numbered paths, hostnames, digests,
   services and direct GET count before approving the downloads. Each
   publisher sees your IP. Desktop verifies every response before showing
   the combined rows. The first occurrence sets a node's number. **Also in**
   identifies later copies by file and row. No nodes have been contacted.
4. Check the protocols, row numbers, service order and maximum HTTPS
   request count. Approve **Fetch again and check nodes**. Desktop verifies
   all inputs again. A changed response stops the check before any node
   receives traffic. Each distinct node must pass every service in order.
   A service refusal ends the series.
5. After an interruption, choose **Review unfinished rows** and approve
   the downloads again. Review the next service number and remaining
   request count before confirming. For example, if the first service
   passed on row 2, [continue at service 2](#resume-at-the-next-service)
   on that row. Earlier successes on the same row are retained.
6. To use a passed row, set the port lifetime and choose **Review this
   node in Gateway** beside that row in Gateway or Results. Approve both
   steps again. **Fetch again and open checked port** rechecks every service
   on that row alone. Only if all pass can you [connect your application](#check-nodes-in-desktop)
   to the temporary loopback port. [Android pool](#export-a-checked-mix-of-files-and-subscriptions-in-desktop)
   lets you select Trojan/TLS rows that passed every listed service.

Keep the same files, order, digests, service names, core, network and local
policy. Re-enter the inputs after a reload. Each approval lasts up to
one minute within the original five-minute window. If a download is
cancelled before the next probe, review again with fresh approvals.
Completed rows remain visible. For named checks, finish all rows before
selecting one for a port or export. The first new probe consumes the shared
opportunity to continue, open a port, export the Android pool or
[download a split profile](#download-from-desktop). A live
port monitors every input file, even one contributing only duplicates.
Desktop does no background refresh.

You can [verify service 1 through the application port](#choose-a-passed-node-and-verify-the-application-port)
as part of opening the selected row. Verify any remaining services in
your client. An HTTP CONNECT acknowledgement can
arrive before the core checks the destination. Treat an early 200 as a
tunnel acknowledgement only. In an isolated Linux test, both HTTP CONNECT
and SOCKS5 carried the expected HTTPS 204. A different TLS destination
failed the handshake without a request reaching that service.

### Open a subscription port in Desktop

In **Gateway → Personal nodes**, disable gateway LAN access and choose
**Open a port from an HTTPS subscription**. Use only a subscription,
nodes and a target HTTPS service you operate. For multiple lists, use
**Add subscription** as [above](#check-private-https-subscriptions-in-desktop)
and enter combined row numbers. Each approval covers one direct GET
per list. The steps below describe one list.

1. Enter the full path to the private `source.conf` described above.
   Keep the URL in that file. In **Subscription hostname**, enter just
   the publisher's lowercase name. Enter the independently obtained
   SHA-256 as 64 lowercase hexadecimal digits. **Your HTTPS hostname**
   is the single target service that must accept `HEAD /` on port 443.
2. Enter one row number or up to eight distinct numbers in priority
   order, such as `2,1`. Only the final candidate can use Hysteria 2
   or TUIC. Set the lifetime in seconds and choose **Review subscription**.
   Check the file, both hostnames, digest, order, lifetime and core.
   This preview sends no traffic.
3. Within one minute, confirm ownership and choose **Fetch list for review**.
   This authorizes one direct HTTPS GET. The publisher sees your IP.
   Desktop verifies the exact response and shows the selected rows
   and protocols in the requesting tab. No nodes are contacted yet.
4. Check the selection. Within one minute of this new review, confirm
   separately and choose **Fetch again and open checked port**. This
   authorizes one more direct GET and a fresh digest check before
   [node selection](#choose-an-available-node-before-opening-one-port).
   At most one HTTPS HEAD is sent. A 2xx reply opens the port. Use
   **Show temporary password** in this tab and follow the
   [application setup steps](#check-nodes-in-desktop).

Editing a field, cancelling, changing networks or losing the review
requires a new preview. A failed download consumes its approval. Cancel
stops further work after any in-flight request returns. Both approvals
and opening the port must fit within five minutes of the first preview.
The port lifetime starts when it opens. Choose **Close port** to stop it
early. Reloading leaves a live port running and loses the password.

The list and its credentials stay in memory. Desktop saves no snapshot,
performs no periodic fetch and offers no profile export or continuation
from these results. The private URL file remains on disk. Each approved
download leaves an empty one-use marker in the Desktop data directory.

### Open a local port from a subscription without saving the list

From a checkout, the CLI can serve a [single row or an ordered selection](#choose-an-available-node-before-opening-one-port)
for one HTTPS service you own. Use a private `source.conf` containing the
HTTPS list URL as above. Obtain the exact response SHA-256 independently.
The list and its credentials are processed in memory. The URL file remains
on disk, as do empty one-use approval markers in the data directory.

1. Set the target, publisher, digest, row order and lifetime before the
   first preview. This step makes no network requests.

   ```sh
   set -- node-port --data ./data --conf ./source.conf \
     --subscription-host profiles.example.test --fetch-sha256 "$EXPECTED_SHA256" \
     --target status.example.test --serve 2,1 --seconds 600
   proxy-workbench "$@"
   ```

2. Review the publisher and target. Use the returned `confirm` value as
   `GET_APPROVAL` to allow one direct GET to the publisher. The request
   reveals your network address. No node is connected yet.

   ```sh
   proxy-workbench "$@" --confirm-owner --confirm-credentials --confirm "$GET_APPROVAL"
   ```

3. Check `rows` and `max_tcp_checks` in the new preview. Use its new
   `confirm` value as `PORT_APPROVAL`. The CLI downloads the same list again,
   verifies the digest and asks for a new temporary loopback password.
   For automation, `--password-stdin` is available only at this step.

   ```sh
   proxy-workbench "$@" --confirm-owner --confirm-credentials --confirm "$PORT_APPROVAL"
   ```

Only a verified 2xx response opens the shared HTTP CONNECT and SOCKS5
port. A service refusal stops the operation. If the publisher, network,
digest, order, target, file or timing changes, start with a new preview.
A download consumes its approval even if it fails. Both approvals share
the initial five-minute window. The approved listener lifetime starts
when the port opens. The listener continues checking the network, file
and denylist. Use Ctrl+C to stop. There is no automatic subscription
refresh while serving. Do not combine this mode with `--output`,
`--resume`, `--resumable` or a profile export.

In a disposable Linux ARM64 guest without an external adapter, the first
TCP node refused the connection and the second passed the HTTPS check.
Both HTTP CONNECT and SOCKS5 clients reached the test service on that one
port. The wrong password and another hostname were rejected. In a second
run, an HTTP 429 ended the check without a retry or listener.

### Check and resume a pinned subscription in memory

Use this CLI mode only for a subscription, nodes and HTTPS test service
you operate. Prepare the private URL file and independent SHA-256 as
above. Supply the publisher name separately with `--subscription-host`.
Here `--target` is the service the nodes should reach. Omit `--output`.
The same eight-node limit, encryption rules and public destination checks apply.

1. Preview the two hostnames and the direct download. This step sends no
   requests. Save the `subscription_preview` response’s `confirm` privately
   as `GET_APPROVAL`.

   ```sh
   set -- node-port --data ./data --conf ./source.conf --subscription-host profiles.example.test \
     --fetch-sha256 "${EXPECTED_SHA256:?}" --target status.example.test
   proxy-workbench "$@" --resumable
   ```

2. Approve one direct GET. Workbench checks the exact response bytes,
   validates the whole list and shows the remaining rows without starting
   a node. Review the protocols and row numbers. Save this preview’s new
   `confirm` as `CHECK_APPROVAL`.

   ```sh
   proxy-workbench "$@" --resumable --confirm-owner --confirm-credentials --confirm "${GET_APPROVAL:?}"
   ```

3. Approve a second direct GET and the reviewed checks. The list stays
   in memory. A changed response, even an extra newline, stops the check
   before any node connection.

   ```sh
   proxy-workbench "$@" --resumable --confirm-owner --confirm-credentials --confirm "${CHECK_APPROVAL:?}"
   ```

If interrupted with a `resume` receipt, keep the same selection and repeat
all three commands with `--resume "${RECEIPT:?}"` in place of `--resumable`.
Obtain both approvals again. Check `completed` and the remaining `rows`
after the first GET. If `partial` is present, verify the
[next service](#resume-at-the-next-service) before continuing. Only
unfinished checks run after the second GET.

The five-minute deadline starts at the first offline preview. Keep the
same private source file, SHA-256, network, target, data directory, core
and local policy. Each approved GET consumes its approval before traffic
and leaves one empty replay marker. The second GET also consumes the
receipt, even if the download fails. If that happens, start a new series.
To use a passing row, [review a separate port operation](#open-one-passed-row-from-a-fresh-cli-check)
or [export a split profile](#export-a-checked-subscription-or-mixed-list-from-the-cli).

### Combine private HTTPS subscriptions in the CLI

Use this mode only for **two to four subscriptions you host**, your own
encrypted nodes and your own HTTPS services. Store each full HTTPS URL
in a separate [private .conf file](#prepare-a-private-list). Follow the
[URL restrictions](#fetch-a-pinned-private-subscription) above. Obtain
the SHA-256 of each exact response independently as 64 lowercase hex
digits. Do not put the URL itself on the command line.

Specify the first URL file, publisher and digest as usual. Append
`--add-subscription PATH HOST SHA256` once per additional list. The
hostname must exactly match the URL in that file. Distinct paths on
one hostname work. A repeated URL or file is rejected. Keep this
selection in the same order for all steps.

```sh
set -- node-port --data ./data --conf ./office-url.conf \
  --subscription-host office.example.test --fetch-sha256 "${OFFICE_SHA256:?}" \
  --add-subscription ./lab-url.conf lab.example.test "${LAB_SHA256:?}" \
  --target status.example.test
proxy-workbench "$@" --resumable
```

1. Read the offline `subscription_preview`. Verify `subscription_hosts`
   in file order, `target`, the core and the number of direct requests.
   Save its `confirm` privately as `GET_APPROVAL`. Each publisher will
   see your direct IP. Approve one GET per list.

   ```sh
   proxy-workbench "$@" --resumable --confirm-owner --confirm-credentials --confirm "${GET_APPROVAL:?}"
   ```

2. Review the combined `rows`, protocols, `direct_gets` and maximum
   HTTPS checks in `requests`. No nodes have been contacted. The first
   occurrence sets the combined `row`. Its `source` and `source_row`
   identify the subscription and original row, both starting at one.
   `duplicates` lists later occurrences across subscriptions. Review
   those locations too. Save the new `confirm` privately as `CHECK_APPROVAL`.

   ```sh
   proxy-workbench "$@" --resumable --confirm-owner --confirm-credentials --confirm "${CHECK_APPROVAL:?}"
   ```

3. Workbench fetches and verifies every list again before checking any
   node. The total limit is **16 KiB and eight input rows before removing
   duplicates**. One malformed list, duplicate within a list, denied
   node or changed digest stops the entire operation. A failed download
   consumes the approval. Lists and credentials stay in memory. Each
   approved round leaves one empty replay marker in the data directory.

For an interrupted check, repeat all three commands with
`--resume "${RECEIPT:?}"` in place of `--resumable`. Check `completed`
and the unfinished rows before the second approval. To
[open a passed row](#open-one-passed-row-from-a-fresh-cli-check),
use `--from-check "${CHECKED:?}" --serve 2 --seconds 600` instead,
using a combined row from `available_rows`. The two operations share
one receipt. The second round consumes it before the first GET.
A refusal ends the series. A passed row must pass every service again
before the authenticated loopback port opens.

For a [separate port review](#open-a-local-port-from-a-subscription-without-saving-the-list)
for one target, use `--serve 2 --seconds 600` in all three commands.
Review the selected combined row and enter a fresh password at the
final prompt. No periodic refresh or switching occurs while serving.

The original five-minute approval deadline applies throughout the check,
continuation and port opening. A change to any file, host, digest, order,
network, core or local policy requires a fresh review. A running port
monitors every URL file, even one contributing only duplicates, along
with the network and local policy. Remote changes are checked only at
approved downloads. You can also use the receipt to
[export a split profile](#export-a-checked-subscription-or-mixed-list-from-the-cli)
for one passed row. The subscription lists stay in memory.
To include local files, follow the steps below.

### Mix files and subscriptions in the CLI

Use only your own nodes, publishers and HTTPS services. Pass one to eight
distinct service names to `--target`, separated by commas without spaces.
Keep each subscription URL in a separate [private file](#prepare-a-private-list)
and obtain the SHA-256 of its exact response independently. Use one to
four subscriptions. The local node files and downloaded bodies together
must fit in 16 KiB and eight rows **before** removing duplicates.

Start with a local node file as `--conf`. Append each URL file with its
exact hostname and response digest. Use `--add-conf` for another local
node file. You can also start with a URL file by giving `--conf` its own
`--subscription-host` and `--fetch-sha256`.

```sh
set -- node-port --data ./data --conf ./office.conf \
  --add-subscription ./lab-url.conf lab.example.test "${LAB_SHA256:?}" \
  --add-conf ./home.conf --target status.example.test,assets.example.test
proxy-workbench "$@" --resumable
```

1. Review `sources` in the offline preview. Source 1 is `--conf`. The
   remaining sources follow the order of the two kinds of additions.
   Verify the service names and their order. Check each publisher against
   your private URL files and digests. Reports omit paths, URL resources
   and digests. Each publisher sees your direct IP when you approve the
   GETs. Save this preview's `confirm` privately as `GET_APPROVAL`.

   ```sh
   proxy-workbench "$@" --resumable --confirm-owner --confirm-credentials --confirm "${GET_APPROVAL:?}"
   ```

2. Review `rows`, `source`, `source_row` and `duplicates`. A node in
   both the office file and the lab subscription keeps its office row
   and is checked once per service. For three distinct rows and two
   services, `requests` is 6. Each row must pass both HTTPS checks on
   TCP 443. Save the new `confirm` as `CHECK_APPROVAL`. This approves
   another GET per subscription and the listed checks.

   ```sh
   proxy-workbench "$@" --resumable --confirm-owner --confirm-credentials --confirm "${CHECK_APPROVAL:?}"
   ```

3. If interrupted, save `resume` as `RECEIPT` and repeat all three commands
   with `--resume "${RECEIPT:?}"` in place of `--resumable`. Obtain fresh
   approvals and check `completed`. Workbench keeps earlier successes,
   timeouts and unconfirmed paths. For a partially checked row, the
   second preview shows `partial.next_service` and counts only remaining
   requests. If row 1 passed both services and row 2 passed the first,
   the example with three rows resumes on row 2 at service 2 with up to
   three requests. If a download is interrupted before the next probe,
   use the same receipt with fresh approvals.
4. To open a port, choose a row from `available_rows`, save
   `checked_receipt` as `CHECKED` and repeat all three commands with
   `--from-check "${CHECKED:?}" --serve 2 --seconds 600` in place of
   `--resumable`, substituting your row for 2. Enter a fresh password
   at the final prompt. The selected row must pass every service again,
   starting with the first name. Wait for `listening` before using the
   authenticated loopback port. It permits only the listed names on TCP 443.

Continuation, port selection and [split profile export](#export-a-checked-subscription-or-mixed-list-from-the-cli)
share one receipt, consumed at the first new probe. A service refusal
ends the series without switching nodes.
The original five-minute deadline applies. Keep the same network, core,
data directory, policy, source order, files, URLs, pins and ordered names.
Every input file remains under review during the port session, including
files contributing only duplicates. There is no background refresh.

## Send approved rows to Workbench VPN for Android

In **Gateway → Personal nodes**, check one or more local files or a
[mix of files and your own subscriptions](#mix-files-and-subscriptions-in-desktop).
Choose **Android pool**. Enter the combined numbers of up to eight
Trojan/TLS rows in import order, for example `2,1`. Every selected row
must have passed all your services. Both file formats contain VPN
credentials. The Android VPN can route other destinations because the
file carries no Desktop service restrictions.

**Encrypt the Android pool (pool.pwb)** is enabled by default. Choose
**Review Android pool**, then check the file order, rows and services. For
subscriptions, follow the
[additional approvals below](#export-a-checked-mix-of-files-and-subscriptions-in-desktop).
At the final review, confirm ownership, the device VPN scope and
credential export. Separately approve saving the encrypted file.

Enter a new, unique transfer passphrase twice in the masked fields.
Use 16–128 printable characters including at least one non-space
character. Spaces and case matter. Choose **Recheck and download
pool.pwb**. Only this final request sends the matching phrase to
your local Desktop. Desktop encrypts the pool in memory. All selected
rows must pass every service again before the browser gets the file.

Keep the phrase separate from the file. [Open the file on Android](../phone/personal-vpn-android.md#on-the-phone)
and enter the phrase, then delete the transfer copy. If you forget the
phrase, export again. Cancelling or changing the format or row order
clears the fields and requires a fresh review. A failed protected
export never produces a TXT file.

For compatibility, explicitly turn off **Encrypt the Android pool
(pool.pwb)** to select **Recheck and download pool.txt**. **This file
contains readable passwords.** For terminal instructions (the CLI
requires `--encrypt-android-pool` for `pool.pwb`) see
[Export from Workbench](../phone/personal-vpn-android.md#export-from-workbench).

### Export a checked mix of files and subscriptions in Desktop

1. Run the [mixed check](#mix-files-and-subscriptions-in-desktop) in
   **Gateway → Personal nodes** with one to eight HTTPS services you
   operate. Keep the same sources, pins and service order. Choose
   **Android pool** and enter the combined numbers of Trojan/TLS rows
   in import order, for example `2,1`. If the check was interrupted,
   only rows that already passed every service are eligible.
2. **Encrypt the Android pool (pool.pwb)** is enabled by default;
   `pool.txt` is available after explicitly turning it off. Choose
   **Review Android pool**. Verify the filename, order, numbered
   files, subscription hosts, SHA-256 values, services and direct GET count.
   Approve **Fetch lists for review** (**Fetch list for review** for
   one subscription). Each publisher sees your IP. This step checks
   the response digests and compatibility without contacting nodes.
3. Verify the selected rows, source locations and duplicates. Approve
   another direct GET per subscription and the displayed HTTPS checks.
   Confirm the Android VPN scope and credential export. For `pool.pwb`,
   approve encryption and enter the new passphrase twice as described
   above. Recheck and download the reviewed format. Desktop reads every
   source again and checks each selected node from the first service
   onward. For two nodes
   and two services, review up to four HTTPS checks. If any check
   fails, the tab receives no file.

The first new node probe consumes the original check even if the export
fails. Both approvals and the download must fit within the original
five-minute window. Keep the file private, [import it on your device](../phone/personal-vpn-android.md)
and delete the transfer copy.

### Export a checked mix of files and subscriptions from the CLI

Complete the [mixed CLI check](#mix-files-and-subscriptions-in-the-cli)
for one to eight HTTPS services you operate. Keep the same `"$@"`
arguments, including the exact `--target` order. Save `checked_receipt`
privately as `CHECKED` and choose compatible Trojan/TLS rows from
`available_rows`. Replace `2,1` with
their combined numbers in the order you want on Android. Choose a new
private output directory.

```sh
set -- "$@" --from-check "${CHECKED:?}" --android-pool 2,1 --output ./private-android
proxy-workbench "$@"
```

Verify the sources, ordered targets and `pool_rows`. Save the offline preview's
`confirm` as `GET_APPROVAL`. Approve one direct GET per subscription.

```sh
proxy-workbench "$@" --confirm-owner --confirm-credentials --confirm "${GET_APPROVAL:?}"
```

Check the selected rows, their source locations and duplicates. The
example with two rows and two services should show `requests` of 4,
plus one `direct_gets` request per subscription. Save the new `confirm`
as `POOL_APPROVAL`. Only proceed if you approve saving
plaintext VPN credentials without destination restrictions.

```sh
proxy-workbench "$@" --confirm-owner --confirm-credentials \
  --confirm-device-pool --confirm "${POOL_APPROVAL:?}"
```

Workbench reads all sources again, checks every response digest and
retests every service on each selected node in order. To save encrypted
`pool.pwb`, add `--encrypt-android-pool` from the first preview; otherwise,
only if all pass does it write `private-android/pool.txt`. It includes just the selected
Trojan/TLS entries, without subscription URLs, source paths, service
lists or routes. The first new probe consumes the receipt
for export, continuation and port selection. The original five-minute
deadline applies through publication.

## Export a local port for Mihomo or sing-box

Use this CLI option when a separate client should run the port. It needs
one of your own encrypted nodes and the hostnames you operate. Choose a free port
from 1024 through 65535 on the client machine and a new private output
directory. Start with a preview.

```sh
set -- node-port --data ./data --conf ./nodes.conf --target status.example.test \
  --export-port 2 --client sing-box --port 8899 --output ./private-client
proxy-workbench "$@"
```

Check the row, protocol, hostname, client and port. Set `APPROVAL` privately
to the preview's `confirm` value. Within five minutes run the same selection
with approval to include credentials.

```sh
proxy-workbench "$@" --confirm-owner --confirm-credentials --confirm "${APPROVAL:?}"
```

Workbench checks the selected row through the pinned Mihomo core on a
temporary port. A successful HTTPS check permits one private profile.
The preview does not reserve the client port. Changing the port, client,
file or output requires a fresh preview.

| CLI selection | File in the new directory | Where to read the generated local password |
| --- | --- | --- |
| `--client sing-box` | `personal-node.json` | `inbounds[0].users[0].password` |
| `--client mihomo` | `personal-node.yaml` | The part after `workbench:` in `authentication[0]` |

**The file contains both the node credential and a new local password.**
Keep it private. Load it as the complete configuration of a trusted core
in a separate working directory. Check that the core owns the selected
port before connecting an application. Use HTTP CONNECT or SOCKS5 at
`127.0.0.1`, username `workbench` and the generated local password. Pass the
original hostname through the proxy and keep HTTPS verification enabled.
Only TCP to the reviewed hostnames on port 443 is allowed. The profile has
no direct fallback. Disable direct retries in the application as well.

This profile starts no TUN and changes no system routes. The external
client controls the listener's lifetime. Workbench cannot revoke the
file, stop that client or apply subsequent denylist changes to it.
Stop the application and client when finished. If a copy escapes,
rotate the node credential and export a fresh profile.

## Export a split tunnel

This separate operation is for a service with a stable public IPv4 that
you control. The address must be different from the node address. The
test sends CONNECT to the numeric address and verifies the service's name
in TLS. Only a successful test allows the export. Choose `linux`, `macos`
or `windows` for the external client and review the exact IP and row.

### Download from Desktop

1. Set the browser to ask where to save files, or use a private download
   directory. The downloaded profile contains the selected node's credential.
2. After checking your list, choose **Split TUN** next to a passed row
   in **Gateway → Personal nodes**. In **Results**, enable **Include
   my latest node checks** to get the same action. Keep the original
   paths and hostnames in Gateway, or re-enter them after a reload.
3. Enter one distinct public IPv4 for each of your HTTPS services in
   the original order, separated by commas. Choose the client platform
   and select **Review split TUN**. Check the row, file paths, core
   version, platform and each service's /32 route. The initial preview
   sends no traffic. Editing a field cancels approval.
4. For [subscriptions](#check-private-https-subscriptions-in-desktop)
   or a [mixed list](#mix-files-and-subscriptions-in-desktop), keep the
   original check mode, sources, publisher names and independently obtained
   SHA-256 digests in order. Verify them in the preview and approve one
   direct GET per list. Check the selected row's protocol, source locations
   and request count. Each publisher sees your IP again at the next step.
5. Within one minute, confirm ownership, the routes and the private
   credential export. Choose **Recheck and download profile**. Desktop
   fetches and verifies any subscriptions again, then checks each
   numeric destination through the selected node with
   its original TLS name. If all checks pass and the reviewed inputs,
   core, network and local policy still match, save `personal-node.yaml`
   in your private directory. The browser controls the file permissions.
   Desktop never starts the tunnel or changes routes.

Only this download receives the profile. No copy is kept in Desktop
results or included in bulk exports. A cancelled download needs a fresh
review. If the batch is stale, check the nodes again. Clearing Desktop
results leaves downloaded files in place.

### Export from the CLI

For local node files, use a fresh preview and keep its `confirm` as `APPROVAL`.

```sh
set -- node-port --data ./data --conf ./nodes.conf --target status.example.test \
  --tun 1 --route-ip "${SERVICE_IPV4:?}" --platform linux --output ./private-route
proxy-workbench "$@"
proxy-workbench "$@" --confirm-owner --confirm-credentials --confirm-route --confirm "${APPROVAL:?}"
```

### Export a checked subscription or mixed list from the CLI

Start with a [single subscription](#check-and-resume-a-pinned-subscription-in-memory),
[several subscriptions](#combine-private-https-subscriptions-in-the-cli)
or a [mixed list](#mix-files-and-subscriptions-in-the-cli). Keep the original
`"$@"` arguments, including every path, publisher, SHA-256 and ordered
`--target`. Replace `--resumable`, `--checkpoint` or `--resume` with the
selection below. Keep `checked_receipt` privately as `CHECKED`. Replace
`1` with a combined number from `available_rows`. Set `SERVICE_IPS` to
one distinct public IPv4 per service in the same comma-separated order.
Choose a new private output directory.

```sh
set -- "$@" --from-check "${CHECKED:?}" --tun 1 \
  --route-ip "${SERVICE_IPS:?}" --platform linux --output ./private-route
proxy-workbench "$@"
```

In the offline preview, verify `selected_check.row`, each `target` and
`route` pair, the platform, publishers and GET count. Save `confirm` as
`GET_APPROVAL`. Approve one direct GET per subscription.

```sh
proxy-workbench "$@" --confirm-owner --confirm-credentials --confirm "${GET_APPROVAL:?}"
```

Review the row's protocol and source locations. Verify the routes again,
the number of new direct GETs and up to one HTTPS check per service.
Save the new `confirm` as `ROUTE_APPROVAL`. Approve both the exact routes
and saving this node's credential.

```sh
proxy-workbench "$@" --confirm-owner --confirm-credentials --confirm-route \
  --confirm "${ROUTE_APPROVAL:?}"
```

Workbench verifies all sources and hashes again. Every address must
pass with its matching TLS name through the selected node before
`private-route/personal-node.yaml` is written. The same rules apply to
Desktop downloads. Each GET approval is single-use. The first new service
check consumes the receipt for continuation, port opening and exports,
even on failure. Finish within five minutes of the original check preview.

### Using either profile

**The file contains the node credential.** Keep `personal-node.yaml`
private. Review it locally before loading
it in an external compatible client with permission to manage routes.
The client captures the selected IPv4 /32 routes. It permits TCP port 443 to
those addresses, blocks other captured traffic and opens no proxy or
controller port. Another service at the same IP can share that TCP port.
The profile has no system-wide kill switch. DNS, IPv6 and other addresses
keep their existing routes. A service that changes IP may go directly.
Stopping the client can also restore a direct route. This file is separate
from the administrator-installed default-route service.

### Linux test with private publishers

After 3.2.0, the CLI was exercised in three disposable Linux ARM64 guests
without external adapters. Each guest ran a private HTTPS publisher and
service in a separate network namespace. The unprivileged CLI used the
subscription URL file and pinned response digest, reviewed the list,
checked the services, then exported each selected row separately.
The final selection in each group included a local file with a duplicate.
A second export using the consumed receipt and a fresh destination was refused.

| Protocol | Exported profiles | Routes per profile |
| --- | ---: | ---: |
| VLESS, VMess and Trojan over TLS | 3 | 1 |
| Shadowsocks AEAD and Shadowsocks 2022 | 5 | 1 |
| Hysteria 2 and TUIC v5 | 2 | 2 |

The guest administrator loaded the exact ten files in Mihomo 1.19.35.
For each profile the approved route used the TUN interface. The server
itself and a control address stayed on the original interface. Each
of the twelve approved routes returned HTTP 204 over verified HTTPS.
Stopping the client restored the original route. The Windows and macOS
system tunnels, external publishers and public nodes were outside this test.
The CLI itself never changed system routes.

## Verification scope

The [early preparation tests](../../tests/vpn/clients/test_node_prepare165.py) cover
approval changes, the eight-row and eight-service limits, interrupted
checks, losing a listener, startup and cleanup errors, and Desktop
review in loopback Chrome. The native macOS ARM64 test used Mihomo
1.19.35, eight loopback Trojan/TLS listeners in sing-box 1.14.9 and one
local HTTPS service with a disposable CA. Each successful run delivered
eight HEAD requests with HTTP 204. A separate HTTP 429 stopped after one.

Two series of five paired runs timed the confirmed CLI operation,
including core verification and shutdown. Preview and fixture setup
were outside the timer. The median fell from 2.31 s (2.06–4.73 s)
to 1.73 s (1.32–3.63 s). Early preparation was faster in nine pairs.
The timings depend on local load and service latency.

On Linux ARM64 the same eight endpoints ran in a guest without an
external interface. The installed wheel ran as UID 1000 on Python 3.14.11.
The median of five pairs fell from 2.335 to 1.346 seconds. The client
also stopped on HTTP 429. Native Windows verification is outstanding.
For an isolated Linux test with the matching Linux binaries, add
`PWB_TEST_LINUX_CLIENTS=1` to the environment below. The fixture checks
listener ownership against the test child's open sockets in `/proc`.

To repeat a series on an Apple silicon Mac, set
`PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE` to the pinned local archive,
`PROXY_WORKBENCH_TEST_SING_BOX` to the test executable and
`PROXY_WORKBENCH_TEST_SING_BOX_SHA256` to its verified digest. Run from
the checkout with the test dependencies installed.

```sh
PROXY_WORKBENCH_TEST_NODE_TIMING=1 python -B -m unittest -v tests.vpn.clients.test_node_prepare165.Native
```

The [subscription split profile tests](../../tests/vpn/clients/test_nodetun158.py) use
simulated publishers, core and HTTPS checks. They compare CLI and loopback
Chrome downloads with the equivalent local profile and cover changed
routes, consent to export credentials, replay, refusal, expiry and policy changes.
They never activate a system tunnel.

The [Desktop selection tests](../../tests/vpn/clients/test_nodes323.py) compare both
sorted views and verify selection by the original row number. On macOS,
Chrome with Mihomo 1.19.35 and a loopback sing-box 1.14.9 peer resumed a
mixed check at service 2 after recreating the panel. A second restart
restored the completed rows. The selected Trojan node passed both services
again. The extra application-port check and separate HTTP CONNECT and
SOCKS5 clients each received HTTPS 204. Simulated HTTP 429 and a changed
denylist prevented password handoff.

The [CLI recovery tests](../../tests/proxies/checks/test_nodes321.py) interrupt a simulated
eight-node, eight-service check and count the remaining probes and rule
parses. They also cover a same-size denylist edit with an unchanged file
timestamp, completed checks, failed rows, subscription pins and one-use
selection after restoring results.

The [named Desktop tests](../../tests/vpn/clients/test_checkpoint245.py) cover a CLI
handoff, changed inputs, expiry, replay, an uncertain result, four
subscriptions and eight services. On macOS, Chrome uses a loopback
publisher and two services. The test recreates the owner panel twice
with the same data directory, continues a mixed check at service 2,
then restores the completed rows and downloads the selected Android
pool after fresh approvals and a full recheck.

The [named CLI tests](../../tests/vpn/clients/test_node243.py) restart a synthetic check
after a process exits without printing its receipt. They cover a changed
file, target order, subscription response, expiry, replay, storage failure
and an unknown probe outcome. On macOS the mixed loopback test resumes a
named check and rechecks both services before opening a local port.

The [mixed multi-service tests](../../tests/vpn/clients/test_nodes242.py) use a local
HTTPS publisher, Mihomo 1.19.35 and sing-box 1.14.9 on macOS. The CLI
and Chrome each resume at the second service and recheck both names
before opening a port on the selected Trojan row. HTTP CONNECT and
SOCKS5 clients receive HTTP 204 through the Desktop port. The test
fixture uses loopback addresses and a disposable CA. Simulated cases
cover eight names, changed responses, refusal, replay and the requirement
to keep the original service list for a mixed Android export.

The [multi-service Android export tests](../../tests/vpn/test_mobile244.py)
use the same loopback setup. The CLI and Chrome recheck two services on
the selected Trojan/TLS row. They verify the exact transfer file and
withhold it when the second service returns HTTP 429. Simulated checks
cover eight services, incomplete rows, timeouts and expiry. The tests
end at file delivery on the computer.

The [SIP008 tests](../../tests/vpn/clients/test_sipfiles186.py) use a loopback HTTPS
publisher, simulated core and service checks, the CLI and the Desktop
handler. They cover changed counters, invalid documents, separate approvals
and a single-use split profile download. On macOS ARM64, sing-box 1.14.9
accepted all five synthetic CLI exports with its offline `check` command.
No tunnel or client listener was started.

The [Xray and V2Ray import tests](../../tests/vpn/clients/test_xray_import179.py)
compare the three TLS protocols with equivalent links. The
[Shadowsocks tests](../../tests/vpn/clients/test_xjson190.py) compare both JSON forms
with SIP008 and exercise mixed lists through the CLI and Desktop handler
with a loopback publisher and simulated checks. On macOS ARM64, a separate
local file test exported all five methods to Mihomo 1.19.35 and sing-box
1.14.9. HTTP CONNECT and SOCKS5 each reached the approved HTTPS service
with status 204 through all ten profiles. No Xray or V2Ray process runs.

The [sing-box import tests](../../tests/vpn/clients/test_group240.py) compare all six
types with Clash rows and exported outbounds. They check the same mixed
batch through the CLI and Desktop handler with simulated downloads,
core and probes. A separate offline `sing-box check` with version 1.14.9
accepted a synthetic eight-row list including both Shadowsocks 2022 key
sizes. This check starts no server and sends no test requests.

The [mixed Android export tests](../../tests/vpn/clients/test_pool239.py) use loopback
Chrome with simulated downloads from publishers, core and node probes.
They verify the downloaded file, approval boundaries, tampering, replay
and refusal. They do not run an Android device.

The [mixed Desktop tests](../../tests/vpn/clients/test_mixpanel236.py) cover both source
orders, separate approvals, changes between downloads, interrupted
continuation and opening a passed row from Results in loopback Chrome.
Publishers, probes and the core are simulated.

The [service continuation tests](../../tests/vpn/clients/test_node241.py) interrupt a
loopback TLS check twice, verify one HEAD per service and exercise the
Desktop workflow in Chrome with a simulated core. They also cover pinned
lists, expired receipts, refusals and fresh checks before port opening.

The [mixed CLI tests](../../tests/vpn/clients/test_mix235.py) use simulated publishers,
core and probes. They cover interleaved sources, duplicate locations,
separate approvals, interruptions, replay, refusal and port selection.

The [Desktop subscription tests for multiple sources](../../tests/project/test_subscriptions232.py)
use simulated GETs and probes with local Chrome. They cover separate
approvals, source changes, deduplication, cancellation, continuation,
refusal and rechecking a passed row before opening a port.

The [multiple subscription CLI tests](../../tests/vpn/clients/test_remote231.py)
use a loopback HTTPS publisher and simulated downloads, core and probes.
They cover separate approvals, combined limits, duplicates, continuation,
selection, replay, refusal and changes before and during a live port.

The [multi-file export tests](../../tests/vpn/clients/test_node230.py) check Android
pool order, both local client formats and split routes through the CLI.
Chrome downloads a pool and a split profile from the same batch. The
tests simulate the core and HTTPS checks, including a refusal and a
change to a file containing only duplicates. They do not start a VPN.

The [Desktop multi-file tests](../../tests/desktop/updates/test_profile229.py) exercise
review in Chrome, duplicate locations, consent reset, results after
reload, interruption, continuation, selected rows and source changes
with simulated core and HTTPS checks.

The [multi-file CLI tests](../../tests/vpn/clients/test_nodes228.py) combine Base64 links,
JSON and YAML with simulated core and HTTPS checks. They cover duplicate
locations, input limits, interruption, continuation, selection of a passed
row, changed files, refused requests and single-use receipts.

The [CLI selection tests](../../tests/vpn/clients/test_selected226.py) use a loopback
HTTPS publisher, pinned Mihomo and a private sing-box peer on macOS.
They check two service names, open one reviewed row and exercise HTTP
CONNECT and SOCKS5. Simulated cases cover partial results, expiry,
changed inputs, replay and refusal.

The [Desktop subscription tests](../../tests/network/corporate/test_subdesktop225.py) use
Chrome, a loopback TLS publisher and the pinned Mac cores. They exercise
two separate approvals, exactly two downloads, a failed first candidate,
one successful target check, authenticated HTTP CONNECT, reload and
closure. Simulated tests cover cancellation during either GET, replay,
changed bytes, expiry and network changes.

The [ordered port tests](../../tests/vpn/clients/test_node223.py) exercise a closed first
node, a working alternative and an unused third candidate on macOS ARM64.
The CLI, Mihomo 1.19.35 and a local sing-box 1.14.9 peer serve authenticated
HTTP CONNECT and SOCKS5 on the same port. A temporary test CA and loopback
node addresses apply only to the fixture. HTTP 403, 429 and a mismatched
target certificate stop selection. The [Desktop tests](../../tests/vpn/clients/test_nodepanel223.py)
also run the ordered selection in Chrome with the same local cores.
They verify both client protocols, the selected and untried rows after a
reload, the one-time password display and closure of the listener.

The [YAML import tests](../../tests/vpn/clients/test_import227.py) compare all six types
with JSON. The offline CLI tests cover selection of one local row, the
two subscription approvals, changed response bytes, replay, invalid
snapshots and rejection of unsupported fields. The publisher, core and
HTTPS checks are simulated.

The [JSON import tests](../../tests/vpn/clients/test_node221.py) compare all six types
with their link equivalents. Chrome Desktop and a loopback HTTPS publisher
exercise the approval steps with simulated node checks. On macOS, the CLI
also read VLESS, VMess and Trojan from JSON and got HTTP 204 for each
through Mihomo 1.19.35 and a local sing-box 1.14.9 peer. The test allows
loopback node addresses and trusts a disposable CA in the test process.

In a separate isolated Linux ARM64 run with Hysteria 2 and TUIC v5,
a pinned subscription, authenticated HTTP CONNECT and SOCKS5 clients,
both exported client formats and split TUN profiles reached two owned
HTTPS services. Each service received 27 HEAD requests. Both routes were
present and an unrelated address stayed outside the tunnel. A 429 on the
second service prevented export. The [Desktop tests](../../tests/vpn/clients/test_multinode218.py)
also exercise review, results and a two-address download in Chrome with
the core and HTTP measurements simulated.

For Hysteria 2 and TUIC v5, a Linux ARM64 guest without an external
network adapter fetched a pinned subscription and checked both entries.
An isolated sing-box server accepted the [Mihomo](https://wiki.metacubex.one/en/config/proxies/hysteria2/)
and sing-box clients. Four exported client profiles passed authorized
HTTP CONNECT and SOCKS5 tests. The two Linux split TUN profiles selected
only the reviewed /32. An incorrect node secret, a mismatched node or
destination certificate name, and a 429 response prevented export.
The tests used temporary secrets and a local test CA.

On macOS ARM64, six native exports for Shadowsocks AES-256-GCM,
Hysteria 2 and TUIC v5 passed HTTP CONNECT and SOCKS5 tests in
Mihomo 1.19.35 and sing-box 1.14.9. The [loopback test](../../tests/vpn/clients/test_quicnodes217.py)
used a temporary CA. For QUIC, this Mihomo version did not recognize the
test CA in its global custom certificates at startup. The harness pinned
the non-leaf test CA and checked rejection of a wrong name. Workbench
does not add that pin to user exports. Use a certificate already trusted
by the chosen core. A private CA and system TUN on macOS remain unverified
in the ordinary configuration.

A disposable Linux ARM64 guest with no external adapter hosted the CLI.
A separate namespace provided the approved list, three real TLS listeners
and a private HTTPS endpoint. The pinned core passed all three protocols,
both authenticated local client protocols and the three exported Linux TUN
profiles. The target returned HTTP 204. Other hosts, missing port credentials
and a wrong TLS name failed. The test confirmed the target's /32 route
and checked that the node and an unrelated address remained outside it.
[Desktop and CLI tests](../../tests/vpn/clients/test_nodes201.py) cover review expiry,
changed inputs, rejection, cleanup and Chrome with a simulated core.
[Eight-row batch tests](../../tests/vpn/clients/test_batch206.py) simulate a core exit
after a response, a refusal during shutdown and a CLI interruption.
[CLI continuation tests](../../tests/vpn/clients/test_resumeprofile213.py) exercise
Ctrl+C, local CONNECT and verified TLS with a simulated core, changed
inputs, expiry and replay after refusal.
[Subscription continuation tests](../../tests/network/corporate/test_subscriptionhost214.py)
use a loopback HTTPS publisher with a test CA, simulated DNS, core and
node responses. They cover separate approvals, changed response bytes,
interruption, replay and refusal.
[Desktop download tests](../../tests/vpn/clients/test_desktopnode209.py) cover the
one-time approval, input changes during recheck and a Chrome download
with simulated node traffic.

[Native macOS tests](../../tests/vpn/test_personalclient215.py) run Mihomo
1.19.35 and sing-box 1.14.9 on Apple silicon. The test substitutes loopback
for public node addresses and adds a disposable CA to the test profiles
and test process. Both cores load the saved profiles unchanged. Each of
the six client and protocol combinations reaches the HTTPS fixture through
HTTP CONNECT and SOCKS5 with status 204. Other destinations, missing
credentials and loss of the node fail while the origin stays up.
A wrong node TLS name and HTTP 429 prevent export. No system trust or
routing settings are changed.

A second offline Linux ARM64 run exercised all five Shadowsocks methods
against a sing-box 1.14.9 server in a separate network namespace. The CLI
fetched a pinned snapshot and checked a subscription in memory with two
approvals. Mihomo 1.19.35 checked the saved file and served each row.
Both exported clients passed HTTP CONNECT and SOCKS5 with status 204
and rejected missing local credentials, another host and another port.
All five Linux split TUN profiles routed the approved /32 and returned
204 over verified HTTPS. A wrong node key, a mismatched HTTPS certificate
name and HTTP 429 each prevented profile export.
[Shadowsocks tests](../../tests/vpn/clients/test_node217.py) cover parsing, restricted
profiles, local policy, consent and Chrome review with a simulated core.

There is no public-node collection or automatic rotation.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
