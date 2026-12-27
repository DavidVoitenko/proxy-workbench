---
layout: guide
lang: pt
title: "Usar a internet de casa em viagens"
description: "Deixe o computador ligado. Substitua HOST por um endereço acessível de fora. A prévia não abre portas. Com CGNAT, talvez seja preciso um intermediário."
entrance: open
order: 34.3
---

# Usar a internet de casa em viagens

[English](home-exit.md)

O IPv4 passa por casa. O IPv6 pode sair diretamente. Configure o encaminhamento, o NAT e o DNS em casa.

`0.0.0.0/0` · DNS `10.66.0.1`

## 1. WireGuard · UDP 51820

Deixe o computador ligado. Substitua HOST por um endereço acessível de fora. A prévia não abre portas. Com CGNAT, talvez seja preciso um intermediário.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset home_exit --endpoint HOST:51820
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

[VPN para a casa inteira: console, TV, iPhone](home-gateway.pt.md) · [Configure seu próprio servidor](own-server.pt.md)

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
