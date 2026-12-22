---
layout: guide
lang: en
title: Rotating proxy for the n8n HTTP Request node, free and self-hosted
description: Add a rotating proxy to the n8n HTTP Request node. Working proxy URLs for desktop and Docker, plus fixes for ECONNREFUSED, 407 and a proxy that seems ignored.
---

# Rotating proxy for the n8n HTTP Request node, free and self-hosted

The HTTP Request node has a **Proxy** option that takes one address. It can't rotate a list or skip dead proxies.

If that one address is a local rotating gateway, the node doesn't need to. [Proxy Workbench](https://davidvoitenko.github.io/proxy-workbench/) finds free proxies, checks them against your site and serves the working ones behind a single address. It runs next to self-hosted n8n. n8n Cloud can't reach a program on your computer.

Request only sites you are allowed to.

## The short version

1. In the HTTP Request node choose **Add option → Proxy**.
2. Enter the full address, including `http://`:

| Where n8n runs | Proxy value |
| --- | --- |
| Same computer, no Docker | `http://127.0.0.1:8899` |
| Docker Desktop on Windows or Mac, gateway on the host | `http://host.docker.internal:8899` |
| Docker on Linux, gateway in Compose | `http://workbench:PASSWORD@gateway:8899` |

Leave the `http://` in place even when the page you request is `https://`. It describes how to talk to the proxy, not to the site. A missing scheme is a known reason for n8n to [show your real IP instead of the proxy's](https://community.n8n.io/t/http-request-node-proxy-not-working/229560).

## Without Docker, or with Docker Desktop

Install on the computer where n8n runs:

```sh
pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@v3.3.3
proxy-workbench run --url https://example.com/ --check-as-collected --want 20 --watch 30
```

Use the site your workflow requests. Leave this running and start the gateway in a second terminal:

```sh
proxy-workbench gateway
```

Test it before you open n8n:

```sh
curl -x http://127.0.0.1:8899 -I https://example.com/
```

If you use the desktop app instead, start **Rotating Gateway** and copy the address from there. It includes a password.

## With Docker on Linux

Inside a container, `127.0.0.1` is the container itself, and a gateway that listens only on the host's loopback can't be reached from outside. Run the gateway in Docker as well and put both on one network.

```sh
git clone --branch v3.3.3 https://github.com/DavidVoitenko/proxy-workbench.git
cd proxy-workbench
```

Create `.env` with two different random strings:

```text
PROXY_WORKBENCH_API_TOKEN=first-long-random-string
PROXY_WORKBENCH_GATEWAY_TOKEN=second-long-random-string
```

Tell the checker which site to test in `compose.override.yml`:

```yaml
services:
  check:
    command: ["run", "--url", "https://example.com/", "--want", "20", "--watch", "30"]
```

Start it and connect your n8n container, here called `n8n`:

```sh
chmod 600 .env
docker compose up -d --build
docker network connect proxy-workbench_default n8n
```

Repeat the last command if you recreate the n8n container.

The proxy value in n8n is `http://workbench:PASSWORD@gateway:8899`, where `PASSWORD` is the gateway string from `.env`. If it contains characters such as `@`, `:` or `/`, encode them or choose letters and digits only.

In version 3.3.3 the Compose gateway doesn't have the built-in block list for banking and sign-in domains. Don't send logins or payments through it.

[Full Docker guide](docker.md)

## Keep one IP for several nodes

By default each new connection gets the next proxy. For steps that belong together, put a session name in the user name:

```text
http://session-run1:x@127.0.0.1:8899
```

A fixed session name on the standard desktop/CLI pool associates eligible connections with one upstream. Its default idle lifetime is 600 seconds and is renewed by reuse, but expiry or upstream failure can change the route. Use the documented `workbench` login for the 3.3.3 Compose gateway; don't rely on named-session behavior there.

## Settings that help

Free proxies are slower and fail more often, so change two things on the node:

- **Options → Timeout:** 30000 ms.
- **Options → Batching:** 1 to 5 items per batch with a pause, so the site isn't flooded.

Leave **Settings → Retry On Fail** off. The gateway already tries up to four proxies when one can't connect. n8n's own retry repeats after any error, including a 403 or 429, where you should stop.

Leave **Ignore SSL Issues** off. A certificate error through a free proxy can mean someone is reading the traffic.

## Common errors

| Error | Likely cause | Fix |
| --- | --- | --- |
| `ECONNREFUSED 127.0.0.1:8899` | n8n is in Docker and looks inside its own container, or the gateway is stopped | Use the address from the table above |
| `ECONNREFUSED 127.0.0.1:80` | The proxy value has no usable host and port | Enter the full `http://host:port` |
| 407 | Wrong or missing gateway password | Use `workbench` and the gateway password |
| 502 | No working proxy right now | Check that the checker is running and has found matches |
| 403 at once, on a bank or sign-in page | The desktop app and the `gateway` command keep those domains out of the public pool | Use a direct connection or your own proxy |
| 403 from the site itself | The site refused the request | Stop and check that you are allowed to request it |
| 429 | The site is limiting you | Stop, wait, then slow down with Batching |

## Next

- [n8n community nodes for monitoring the gateway and checking your own proxies](n8n.md)
- [Check which proxies open your site](check-proxies-against-website.md)
- [What each proxy error means](free-proxies-not-working.md)
