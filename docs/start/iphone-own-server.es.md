---
layout: guide
lang: es
title: "Su propio servidor IKEv2 para dispositivos Apple"
description: "Configure strongSwan IKEv2 en su servidor Linux e instale un perfil VPN .mobileconfig listo para usar sin aplicaciones adicionales."
entrance: open
order: 14.95
---

# Su propio servidor IKEv2 para dispositivos Apple

[English](iphone-own-server.md)

Quiere una VPN en su iPhone, iPad, Mac o Apple TV usando solo la opción integrada **Ajustes → VPN** de Apple, sin instalar ninguna aplicación del App Store. Un solo comando instala strongSwan IKEv2 desde los paquetes del sistema en su propio servidor Debian o Ubuntu y crea un perfil `.mobileconfig`.

- **Qué necesita:** un servidor Linux sencillo (Debian o Ubuntu con systemd), acceso con clave SSH y los puertos UDP 500 y 4500 abiertos en el panel de alojamiento. Si quiere un certificado de Let's Encrypt, apunte también un dominio al servidor y abra el puerto TCP 80.
- **Dos opciones de certificado:** `--cert ca` crea su propia autoridad certificadora en su ordenador (su clave privada nunca sale de él) y funciona con una dirección IP o con un dominio. `--cert letsencrypt --domain vpn.example.org` obtiene un certificado público de Let's Encrypt y configura la renovación automática.
- **Límite real:** IKEv2 no disfraza el tráfico. En redes que bloquean protocolos VPN (UDP 500/4500), puede quedarse conectando o cortarse. En ese caso, use un servidor con tráfico disfrazado: consulte [Su iPhone: una opción que le sirve](iphone.es.md) y [VPN integrada en iPhone](iphone-built-in-vpn.es.md).

## 1. Previsualizar e instalar el servidor

Primero consulte la clave pública del servidor y compare su huella digital con la del panel de alojamiento:

```sh
proxy-workbench unblock server host-key YOUR_SERVER_IP
```

Revise todos los cambios sin modificar todavía el servidor:

```sh
proxy-workbench unblock ikev2 preview \
  --host YOUR_SERVER_IP --identity ~/.ssh/id_ed25519 \
  --host-key "ssh-ed25519 AAAA..." --device iPhone --platform iphone
```

Instale strongSwan y guarde su primer perfil `.mobileconfig` (le pedirá confirmación antes de cambiar nada):

```sh
proxy-workbench unblock ikev2 install \
  --host YOUR_SERVER_IP --identity ~/.ssh/id_ed25519 \
  --host-key "ssh-ed25519 AAAA..." --device iPhone --platform iphone \
  --output iphone.mobileconfig
```

Para usar Let's Encrypt, añada `--cert letsencrypt --domain vpn.example.org`.

Cada perfil envía todo el tráfico por la VPN (`IncludeAllNetworks`, manteniendo accesibles los dispositivos de la red de casa) y se activa automáticamente cuando hace falta. Añada `--except-wifi "Home"` para omitir su red Wi-Fi de casa, o `--no-always` para conectarse solo a mano.

## 2. Instalar el perfil en dispositivos Apple

Para enviar el perfil por la Wi-Fi local mediante un código QR, ejecute:

```sh
proxy-workbench unblock ikev2 profile iPhone --page
```

- **iPhone e iPad:** abra el enlace en **Safari** (otros navegadores solo guardan el archivo), pulse **Permitir** y, en menos de 8 minutos, abra **Ajustes → Perfil descargado → Instalar** ([Apple](https://support.apple.com/102400)). Active la VPN en **Ajustes → VPN**.
- **Mac:** abra el archivo `.mobileconfig`, vaya a **Ajustes del Sistema → General → Gestión de dispositivos** e instálelo. Active la VPN en **Ajustes del Sistema → Red → VPN**.
- **Apple TV:** tvOS no tiene navegador para descargar perfiles directamente. Instale el archivo `.mobileconfig` con Apple Configurator o mediante una dirección de perfil MDM y active la VPN en **Ajustes → General → Red → VPN**.

## 3. Añadir o revocar un dispositivo

Cada dispositivo recibe su propio usuario y contraseña, así que perder un teléfono no afecta a los demás:

```sh
proxy-workbench unblock ikev2 add iPad --platform ipad --output ipad.mobileconfig
proxy-workbench unblock ikev2 devices
proxy-workbench unblock ikev2 revoke iPad
```

Al revocar un dispositivo se actualiza el servidor y se cierra al instante solo la sesión activa de ese dispositivo.

## 4. Comprobar o eliminar por completo

Compruebe que strongSwan está en marcha y escuchando en UDP 500 y 4500:

```sh
proxy-workbench unblock ikev2 status
```

Elimine la configuración, las reglas del cortafuegos y NAT, restaure el reenvío y desinstale solo los paquetes añadidos por este comando:

```sh
proxy-workbench unblock ikev2 remove
```

En cada dispositivo Apple, abra **Ajustes → General → VPN y gestión de dispositivos** y pulse **Eliminar perfil**.

## Si no ha funcionado

- **La VPN se queda conectando.** Compruebe que los puertos UDP 500 y 4500 estén abiertos en el panel de alojamiento. Si la red filtra IKEv2, cambie a un protocolo disfrazado en [Su iPhone: una opción que le sirve](iphone.es.md).
- **Let's Encrypt falla.** Asegúrese de que su dominio apunte a la dirección IP del servidor y de que el puerto TCP 80 esté libre y abierto. Si no, use `--cert ca`.
- **El perfil descargado ha desaparecido.** Ábralo en **Safari** y, en menos de 8 minutos, vaya a **Ajustes → Perfil descargado**.

[VPN integrada en iPhone: qué puede y qué no puede hacer](iphone-built-in-vpn.es.md) · [VPN para iPhone que cambia de servidor automáticamente](iphone-auto-switch.es.md)

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
