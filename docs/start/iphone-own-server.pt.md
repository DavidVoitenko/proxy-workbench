---
layout: guide
lang: pt
title: "Servidor IKEv2 próprio para dispositivos Apple"
description: "Servidor IKEv2 próprio para dispositivos Apple · iPhone, iPad, Mac, Apple TV · strongSwan, Debian / Ubuntu, SSH, UDP 500/4500"
entrance: open
order: 14.95
---

# Servidor IKEv2 próprio para dispositivos Apple

[English](iphone-own-server.md)

iPhone · iPad · Mac · Apple TV

## 1. Debian / Ubuntu · systemd · SSH · UDP 500/4500

Compare a impressão digital com a do painel de hospedagem. Substitua o endereço, o caminho da chave SSH e a chave pública do servidor. Confira o plano antes de confirmar a instalação.

```sh
proxy-workbench unblock server host-key SERVER_IP
```

**1.** `preview`

```sh
proxy-workbench unblock ikev2 preview --host SERVER_IP --identity ~/.ssh/id_ed25519 --host-key "ssh-ed25519 AAAA..."
```

**2.** `install` · strongSwan

```sh
proxy-workbench unblock ikev2 install --host SERVER_IP --identity ~/.ssh/id_ed25519 --host-key "ssh-ed25519 AAAA..." --output iphone.mobileconfig
```

## 2. iPhone / iPad · QR

Leia o código na mesma rede Wi-Fi e não o compartilhe. Conecte-se nos ajustes de VPN. Para se conectar só manualmente, adicione `--no-always` ao criar o perfil.

```sh
proxy-workbench unblock ikev2 profile iPhone --page
```

Se o seu servidor IKEv2 fornece um arquivo `.mobileconfig`, abra-o no **Safari** (outros navegadores apenas salvam o arquivo), toque em **Permitir** e, em até 8 minutos, abra **Ajustes → Perfil Baixado → Instalar** ([Apple](https://support.apple.com/102400)).

- Mac · `proxy-workbench unblock ikev2 add Mac --platform mac --output mac.mobileconfig` → System Settings → General → Device Management
- Apple TV · `proxy-workbench unblock ikev2 add TV --platform appletv --output tv.mobileconfig` → Apple Configurator / MDM

## 3. VPN · iPhone

```sh
proxy-workbench unblock ikev2 status
proxy-workbench unblock ikev2 devices
```

Para revogar o acesso do iPhone, desconecte a VPN, remova o perfil e execute o último comando.

```sh
proxy-workbench unblock ikev2 revoke iPhone
```

[VPN nativa do iPhone: o que ela faz e o que não faz](iphone-built-in-vpn.pt.md) · [VPN para iPhone que troca de servidor automaticamente](iphone-auto-switch.pt.md)

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
