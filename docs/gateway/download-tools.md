# Download tools through the local gateway

Use a running Proxy Workbench listener at `http://127.0.0.1:8899` with
**GNU wget, curl, aria2, or yt-dlp**. These examples are for a POSIX shell
(Linux/macOS). Use only URLs and media you are authorised to download; a
proxy does not grant permission to access content. See
[Gateway setup](gateway-daily.md) and
[developer client settings](dev-clients.md) for other clients.

Before starting, confirm that the gateway is running on port 8899 and
that `PROXY_WORKBENCH_GATEWAY_TOKEN` contains the **gateway password**,
not `PROXY_WORKBENCH_KEY` or an API token. If the GUI generated its own
password, copy it from **Gateway → Password** and set the variable in your
shell without saving it to shell history. The proxy user is `workbench`.

```sh
: "${PROXY_WORKBENCH_GATEWAY_TOKEN:?Set the gateway password first}"
# Replace this URL with a file you own or have permission to download.
DOWNLOAD_URL='https://example.org/your-authorised-file.bin'
```

**Credential warning:** Inline `--proxy-password`, `--proxy-user`,
`--all-proxy-passwd`, or a `user:password@` proxy URL causes the expanded
password to appear in the process arguments. Other local users and process
monitors may be able to read it even when it came from an environment
variable. The examples below show those flags for clarity, followed by
**private-file alternatives** that do not pass the expanded password on
the command line. Avoid pasting expanded secrets into tickets, logs,
screenshots, or source control. File permissions protect against ordinary
other-user reads, not root/administrators or malware in your account.
Do not overwrite an existing client configuration without reviewing it.

## GNU wget

**Single run (password visible in process arguments):**

```sh
wget --execute use_proxy=on \
  --execute http_proxy=http://127.0.0.1:8899 \
  --execute https_proxy=http://127.0.0.1:8899 \
  --proxy-user=workbench \
  --proxy-password="$PROXY_WORKBENCH_GATEWAY_TOKEN" \
  --output-document=allowed.bin "$DOWNLOAD_URL"
```

**Keep the setting privately:** GNU wget reads `~/.wgetrc`. Add these
values to that existing file, or use a separate private config as below.
Setting `WGETRC` in a shell startup file makes wget use the separate
config in future shells without putting the password into the startup file.

```sh
mkdir -p "$HOME/.config/proxy-workbench"
( umask 077
  printf 'use_proxy = on\nhttp_proxy = http://127.0.0.1:8899\nhttps_proxy = http://127.0.0.1:8899\nproxy_user = workbench\nproxy_password = %s\n' \
    "$PROXY_WORKBENCH_GATEWAY_TOKEN" > "$HOME/.config/proxy-workbench/wgetrc"
)
chmod 600 "$HOME/.config/proxy-workbench/wgetrc"
wget --config="$HOME/.config/proxy-workbench/wgetrc" \
  --output-document=allowed.bin "$DOWNLOAD_URL"
# For future runs: export WGETRC="$HOME/.config/proxy-workbench/wgetrc"
```

**SOCKS5:** GNU wget does **not** natively support a SOCKS5 proxy.
Use this gateway's HTTP proxy interface instead.

## curl

**Single run (password visible in process arguments):**

```sh
curl -q --proxy http://127.0.0.1:8899 \
  --proxy-user "workbench:$PROXY_WORKBENCH_GATEWAY_TOKEN" \
  --fail --location --output allowed.bin "$DOWNLOAD_URL"
```

Put `-q` first to ignore an existing `~/.curlrc` for this one run.
For an **interactive single run without a password in arguments**, omit
the token and supply only `--proxy-user workbench`; curl prompts for the
gateway password on a terminal.

**Keep the setting privately:** curl reads `~/.curlrc` by default.
Merge the following settings into a private `~/.curlrc`, or write an
isolated file and select it only when needed:

```sh
mkdir -p "$HOME/.config/proxy-workbench"
( umask 077
  printf 'proxy = "http://127.0.0.1:8899"\nproxy-user = "workbench:%s"\n' \
    "$PROXY_WORKBENCH_GATEWAY_TOKEN" > "$HOME/.config/proxy-workbench/curl.conf"
)
chmod 600 "$HOME/.config/proxy-workbench/curl.conf"
curl -q --config "$HOME/.config/proxy-workbench/curl.conf" \
  --fail --location --output allowed.bin "$DOWNLOAD_URL"
```

If you use `~/.curlrc` instead, run ordinary `curl` commands without
`-q` to apply it. For a token containing quotes or backslashes, escape
them correctly in the curl config rather than inserting the raw string.

**SOCKS5:** Supported. Replace the proxy URL with
`socks5h://127.0.0.1:8899` to have the gateway resolve destination
hostnames; curl can also use `socks5://` with client-side resolution.
The same `--proxy-user` credentials apply.

## aria2 (aria2c)

**Single run (password visible in process arguments):**

```sh
aria2c --all-proxy=http://127.0.0.1:8899 \
  --all-proxy-user=workbench \
  --all-proxy-passwd="$PROXY_WORKBENCH_GATEWAY_TOKEN" \
  --dir=. --out=allowed.bin "$DOWNLOAD_URL"
```

**Keep the setting privately:** aria2 reads `~/.aria2/aria2.conf` by
default (or the XDG config location when the legacy file is absent).
Merge these settings into the appropriate private config, or select the
separate private file below with `--conf-path`:

```sh
mkdir -p "$HOME/.config/proxy-workbench"
( umask 077
  printf 'all-proxy=http://127.0.0.1:8899\nall-proxy-user=workbench\nall-proxy-passwd=%s\n' \
    "$PROXY_WORKBENCH_GATEWAY_TOKEN" > "$HOME/.config/proxy-workbench/aria2.conf"
)
chmod 600 "$HOME/.config/proxy-workbench/aria2.conf"
aria2c --conf-path="$HOME/.config/proxy-workbench/aria2.conf" \
  --dir=. --out=allowed.bin "$DOWNLOAD_URL"
```

**SOCKS5:** aria2's native `--all-proxy` setting supports HTTP-style
proxies, **not SOCKS5**. Use the gateway's HTTP proxy interface.

## yt-dlp

Use a URL for a video you own or may download. Unlike curl and aria2,
yt-dlp expects proxy credentials in the proxy URL rather than separate
proxy-user and proxy-password flags.

**Single run (password visible in process arguments):**

```sh
VIDEO_URL='https://example.org/your-authorised-video'
yt-dlp --proxy "http://workbench:${PROXY_WORKBENCH_GATEWAY_TOKEN}@127.0.0.1:8899" \
  --output 'download.%(ext)s' "$VIDEO_URL"
```

**Keep the setting privately:** Put the proxy setting in the user
configuration `~/.config/yt-dlp/config` (or the platform-specific yt-dlp
config path). Do not overwrite existing settings. A separate private file
is useful if you want to use the proxy only for selected downloads:

```sh
mkdir -p "$HOME/.config/proxy-workbench"
( umask 077
  printf '%s\n' "--proxy http://workbench:${PROXY_WORKBENCH_GATEWAY_TOKEN}@127.0.0.1:8899" \
    > "$HOME/.config/proxy-workbench/yt-dlp.conf"
)
chmod 600 "$HOME/.config/proxy-workbench/yt-dlp.conf"
yt-dlp --config-locations "$HOME/.config/proxy-workbench/yt-dlp.conf" "$VIDEO_URL"
```

The examples above assume a **URL-safe gateway password**. If your
password contains reserved URL characters such as `@`, `/`, `#`,
`%` or `:`, percent-encode the password portion before embedding it
in the proxy URL. Do not percent-encode the whole URL or the `workbench`
user name. The password is still sensitive after encoding.

**SOCKS5:** Supported. Replace the URL scheme with `socks5h://` to
send destination hostnames through the gateway. `socks5://` is also
supported; prefer `socks5h://` when DNS resolution at the proxy matters.

## Proxy protocol support

| Tool | HTTP gateway | SOCKS5 gateway | Persistent configuration |
| --- | --- | --- | --- |
| GNU wget | Yes | No (native) | `~/.wgetrc` or `WGETRC` |
| curl | Yes | Yes (`socks5h://`) | `~/.curlrc` |
| aria2c | Yes | No (native) | `~/.aria2/aria2.conf` |
| yt-dlp | Yes | Yes (`socks5h://`) | `~/.config/yt-dlp/config` |

The gateway accepts HTTP and SOCKS5 on the same listener port; **the
client** decides which protocol to use. A shell command's `HTTP_PROXY`
or `HTTPS_PROXY` variables can still be overridden by a tool's own
settings. The proxy works only while the local gateway is running.

## Check and clean up

With your **own running gateway** and a file you are permitted to download,
run the relevant single-run command, confirm the resulting file, and check
gateway traffic under **Gateway → More settings**. Do not interpret a
successful command with an unavailable or wrong local listener as proof
that your traffic used Proxy Workbench. Record versions with:

```sh
wget --version | head -n 1
curl --version | head -n 1
aria2c --version | head -n 1
yt-dlp --version
```

Remove or rotate credentials after the test. If you enabled persistent
settings, remove them before stopping the gateway or using the affected
tool without a proxy. Keep private files out of repositories, shared
backups, and screenshots. Never disable TLS certificate verification to
make a proxy request work.
