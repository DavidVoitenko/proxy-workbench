---
layout: guide
lang: pt
title: "Acesso remoto ao computador de casa"
description: "Deixe o computador ligado. Substitua HOST por um endereço acessível de fora. A prévia não abre portas. Com CGNAT, talvez seja preciso um intermediário."
entrance: open
order: 34.4
---

# Acesso remoto ao computador de casa

[English](home-pc-remote.md)

Moonlight · `--preset moonlight` → `10.66.0.1`

Steam Link · `--preset steam_link` → `10.66.0.1`

TCP · `--preset single --port 3389 --protocol tcp`

## 1. WireGuard · UDP 51820

Deixe o computador ligado. Substitua HOST por um endereço acessível de fora. A prévia não abre portas. Com CGNAT, talvez seja preciso um intermediário.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset moonlight --endpoint HOST:51820
```

## 2. CODE → WireGuard

No mesmo computador, substitua CODE pelo código de confirmação em até dois minutos. Quando o segundo comando aguardar a entrada, cole o convite de uso único.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

Envie em particular apenas o perfil do cliente para o outro dispositivo. Aplique o perfil seguinte em casa. Configure o WireGuard e o firewall dos dois lados. A conexão direta passa fora da VPN.

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

Desative o túnel. Substitua PEER_ID pelo ID do dispositivo. Após a revogação ou o vencimento, aplique o novo perfil em casa.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

[Usar a internet de casa em viagens](home-exit.pt.md) · [Jogar Minecraft com um amigo](minecraft-with-friend.pt.md)

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
