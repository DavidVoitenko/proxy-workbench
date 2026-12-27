---
layout: guide
lang: es
title: "VPN gratis para Linux sin registro"
description: "Use Proxy Workbench en Linux con AppImage, instalación en un comando o CLI, con reglas por aplicación y soporte para servidores sin pantalla."
entrance: open
order: 64
---

# VPN gratis para Linux sin registro

[English](free-vpn-linux.md)

Proxy Workbench es una VPN gratuita y de código abierto (AGPL-3.0-only) para escritorios y servidores Linux, sin cuenta y sin anuncios. Use el AppImage, el instalador de un solo comando o la CLI de terminal para enviar su navegador, un programa o todo el equipo por la conexión.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.es.html">Descargar Proxy Workbench</a></p>

## Cómo instalar y conectarse en Linux

1. Descargue el AppImage de Linux desde la [página de descarga](https://proxyworkbench.com/download.es.html) y compruébelo con `sha256sum 'FILE'`. O instálelo con un solo comando: `curl -fsSL https://proxyworkbench.com/install.sh | sh` ([detalles](connect.es.md#one-command)).
2. Si usa el AppImage directamente, ejecute `chmod u+x 'FILE'` y ábralo. La aplicación se abre en su navegador.
3. Elija **Internet** a la izquierda y pulse **Conectar**.
4. Lea la nota inicial sobre los servidores gratuitos y elija **Entendido, conectar**, o **Solo sin servidores ajenos** para omitirlos.
5. Para herramientas de terminal y aplicaciones que ignoran el proxy del sistema, active [**Todo el ordenador**](whole-computer.es.md) y confirme el aviso de `polkit`/`pkexec`.

Los servidores gratuitos los gestionan desconocidos: evite contraseñas, banca y claves de trabajo en ellos ([¿Es seguro?](is-it-safe.es.md)). Si prefiere una ventana de escritorio para WireGuard, consulte [WireGuard en Linux con ventana](wireguard-linux-window.es.md).

## ¿Funciona en un servidor Linux sin pantalla?

Sí. Con kernel 5.12 o superior, `sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5` envía todo el servidor a través de su dirección y mantiene accesible el puerto SSH. Pasos completos y configuración de `systemd`: [Enviar todo Linux por una sola dirección](linux-whole-system.es.md).

## ¿Puedo enviar solo un programa de Linux por la VPN?

Sí. En la aplicación de escritorio elija **Solo estos programas por la VPN** en **Elegir qué sitios pasan por la conexión → Programas** y active **Todo el ordenador**. En la terminal, pase `--device --only-app /path/to/program` ([detalles](whole-computer.es.md#solo-algunos-programas)).

## ¿Cómo desinstalo Proxy Workbench de forma limpia?

Ejecute `curl -fsSL https://proxyworkbench.com/install.sh | sh -s -- --uninstall` para eliminar la aplicación conservando sus datos, después de restaurar los ajustes de proxy del sistema. Consulte [Eliminar la aplicación](remove-the-app.es.md) si queda algún ajuste que limpiar manualmente.

## Si no ha funcionado

- **El interruptor Todo el ordenador está oculto.** Instale `polkit` (`pkexec` en algunas distribuciones) y reinicie la aplicación.
- **Hay otra VPN (WireGuard, Tailscale) activa.** `--device` se niega a sobrescribirla; desconéctela primero o use el modo solo navegador.
- **El AppImage no arranca.** Compruebe `chmod u+x 'FILE'` y si su sistema admite FUSE, o pruebe la CLI de terminal.
- **Los servidores gratuitos se caen a menudo.** Para servidores diarios o equipos de trabajo, [su propio servidor](own-server.es.md) es más estable.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
