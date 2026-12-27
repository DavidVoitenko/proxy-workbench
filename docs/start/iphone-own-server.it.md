---
layout: guide
lang: it
title: "Un server IKEv2 personale per i dispositivi Apple"
description: "Un server IKEv2 personale per i dispositivi Apple · iPhone, iPad, Mac, Apple TV · strongSwan, Debian / Ubuntu, SSH, UDP 500/4500"
entrance: open
order: 14.95
---

# Un server IKEv2 personale per i dispositivi Apple

[English](iphone-own-server.md)

iPhone · iPad · Mac · Apple TV

## 1. Debian / Ubuntu · systemd · SSH · UDP 500/4500

Confronta l’impronta con quella nel pannello di hosting. Sostituisci indirizzo, percorso della chiave SSH e chiave pubblica del server. Leggi il piano prima di confermare l’installazione.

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

Scansiona il codice sulla stessa rete Wi-Fi e tienilo segreto. Connettiti dalle impostazioni VPN. Per collegarti solo a mano, aggiungi `--no-always` quando crei il profilo.

```sh
proxy-workbench unblock ikev2 profile iPhone --page
```

Se il tuo server IKEv2 ti fornisce un file `.mobileconfig`, aprilo in **Safari** (gli altri browser lo salvano soltanto), tocca **Consenti** e entro 8 minuti apri **Impostazioni → Profilo scaricato → Installa** ([Apple](https://support.apple.com/102400)).

- Mac · `proxy-workbench unblock ikev2 add Mac --platform mac --output mac.mobileconfig` → System Settings → General → Device Management
- Apple TV · `proxy-workbench unblock ikev2 add TV --platform appletv --output tv.mobileconfig` → Apple Configurator / MDM

## 3. VPN · iPhone

```sh
proxy-workbench unblock ikev2 status
proxy-workbench unblock ikev2 devices
```

Per revocare l’accesso all’iPhone, disconnetti la VPN, elimina il profilo ed esegui l’ultimo comando.

```sh
proxy-workbench unblock ikev2 revoke iPhone
```

[VPN integrata di iPhone: cosa sa fare e cosa no](iphone-built-in-vpn.it.md) · [Una VPN su iPhone che cambia server da sola](iphone-auto-switch.it.md)

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
