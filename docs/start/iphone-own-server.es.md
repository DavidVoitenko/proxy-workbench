---
layout: guide
lang: es
title: "Su propio servidor IKEv2 para dispositivos Apple"
description: "Su propio servidor IKEv2 para dispositivos Apple · iPhone, iPad, Mac, Apple TV · strongSwan, Debian / Ubuntu, SSH, UDP 500/4500"
entrance: open
order: 14.95
---

# Su propio servidor IKEv2 para dispositivos Apple

[English](iphone-own-server.md)

iPhone · iPad · Mac · Apple TV

## 1. Debian / Ubuntu · systemd · SSH · UDP 500/4500

Compare la huella con la del panel de alojamiento. Sustituya la dirección, la ruta de la clave SSH y la clave pública del servidor. Revise el plan antes de confirmar la instalación.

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

Escanee el código en la misma red wifi y no lo comparta. Conéctese desde los ajustes de VPN. Para conectarse solo a mano, añada `--no-always` al crear el perfil.

```sh
proxy-workbench unblock ikev2 profile iPhone --page
```

Si su servidor IKEv2 le da un archivo `.mobileconfig`, ábralo en **Safari** (otros navegadores solo guardan el archivo), pulse **Permitir** y, en menos de 8 minutos, abra **Ajustes → Perfil descargado → Instalar** ([Apple](https://support.apple.com/102400)).

- Mac · `proxy-workbench unblock ikev2 add Mac --platform mac --output mac.mobileconfig` → System Settings → General → Device Management
- Apple TV · `proxy-workbench unblock ikev2 add TV --platform appletv --output tv.mobileconfig` → Apple Configurator / MDM

## 3. VPN · iPhone

```sh
proxy-workbench unblock ikev2 status
proxy-workbench unblock ikev2 devices
```

Para revocar el acceso del iPhone, desconecte la VPN, elimine el perfil y ejecute el último comando.

```sh
proxy-workbench unblock ikev2 revoke iPhone
```

[VPN integrada en iPhone: qué puede y qué no puede hacer](iphone-built-in-vpn.es.md) · [VPN para iPhone que cambia de servidor automáticamente](iphone-auto-switch.es.md)

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
