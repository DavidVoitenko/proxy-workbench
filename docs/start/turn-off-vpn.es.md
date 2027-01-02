---
layout: guide
lang: es
title: "Cómo desactivar o eliminar cualquier VPN"
description: "Desactive o borre una VPN en iPhone, Android, Windows o Mac, y recupere internet si ha dejado de funcionar."
entrance: both
order: 6
---

# Cómo desactivar o eliminar cualquier VPN

[English](turn-off-vpn.md)

Desactivar una VPN la deja en el dispositivo. Eliminarla la borra por completo. En ambos casos, una suscripción de pago sigue activa: vea [cómo cancelarla](cancel-vpn-subscription.es.md). ¿El dispositivo es del trabajo o del centro de estudios? Pregunte primero a quien lo administra.

## iPhone y iPad

1. Abra **Ajustes → General → VPN y gestión de dispositivos**.
2. Para desactivar una VPN, desconéctela allí.
3. Para eliminarla, pulse la «i» que aparece al lado, después **Eliminar VPN**, y confirme ([Apple](https://support.apple.com/en-gb/guide/platform-support/sup7e57396ba/web)).
4. Borre también la aplicación de la VPN: mantenga pulsado su icono, elija **Eliminar app** y bórrela ([Apple](https://support.apple.com/en-us/101550)).

## La VPN del iPhone se activa sola

- **Conectar a petición.** Pulse la «i» junto a la VPN. Si ve **Conectar a petición**, desactívelo.
- **La aplicación.** Una aplicación de VPN puede volver a añadir la configuración. Desactive la conexión automática dentro de ella o borre la aplicación.
- **Un perfil.** En **Ajustes → General → VPN y gestión de dispositivos**, pulse el perfil que no quiera, después **Eliminar perfil**, y reinicie el iPhone. Los ajustes y las aplicaciones que llegaron con ese perfil también se borran ([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web)).

## Android

1. Abra **Ajustes → Red e Internet → VPN**. Los nombres cambian según el teléfono: si no lo encuentra, busque «VPN» en los ajustes.
2. Pulse el engranaje junto a la VPN. Desactive la VPN. ¿Está activada **VPN permanente**? Desactívela también.
3. Para eliminarla, pulse **Olvidar** ([Google](https://support.google.com/android/answer/9089766)).
4. ¿Vino con una aplicación? En **Google Play**, pulse su foto de perfil, **Gestionar apps y dispositivo**, **Gestionar**, elija la aplicación y pulse **Desinstalar** ([Google](https://support.google.com/googleplay/answer/13627402)).

## Windows

1. Para desactivarla, elija el icono de red en la barra de tareas y desactive la VPN. Las mismas VPN están en **Configuración → Red e internet → VPN** ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/connect-to-a-vpn-in-windows)).
2. Si la VPN tiene su propio programa: abra **Configuración → Aplicaciones → Aplicaciones instaladas**, búsquelo, pulse los tres puntos y **Desinstalar** ([Microsoft](https://support.microsoft.com/en-us/windows/uninstall-or-remove-apps-and-programs-in-windows-4b55f974-2cc6-2d2b-d092-5905080eaf98)).
3. Una conexión añadida a mano en Windows se puede quitar en PowerShell: `Get-VpnConnection` muestra los nombres y `Remove-VpnConnection -Name "el nombre"` borra una ([Microsoft](https://learn.microsoft.com/en-us/powershell/module/vpnclient/remove-vpnconnection)).

## Mac

1. Abra **Ajustes del Sistema** y haga clic en **VPN** a la izquierda. Desactive el interruptor.
2. Para eliminarla, haga clic en la «i» que hay al lado y después en **Eliminar configuración** ([Apple](https://support.apple.com/guide/mac-help/change-vpn-settings-on-mac-mchlp1579/mac)). **Conectar a petición** está en la misma pantalla: desactívelo si la VPN vuelve a activarse.
3. Un perfil: **Ajustes del Sistema → General → Gestión de dispositivos**, elíjalo y elimínelo ([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web)).
4. La aplicación: ejecute su desinstalador si lo tiene o arrástrela de **Aplicaciones** a la Papelera ([Apple](https://support.apple.com/en-us/102610)).

## No hay internet después de una VPN

Una VPN puede dejar configurado un proxy o un DNS. Reinicie primero el ordenador y después mire aquí. En un ordenador del trabajo estos ajustes pueden estar puestos a propósito.

- **Windows, proxy.** **Configuración → Red e internet → Proxy**: pulse **Configurar** junto a **Usar un servidor proxy**, desactívelo y pulse **Guardar**. Haga lo mismo con **Usar script de configuración** ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/use-a-proxy-server-in-windows)).
- **Windows, DNS.** **Configuración → Red e internet → Wi-Fi** o **Ethernet**, abra su red, pulse **Editar** junto a **Asignación de IP**, elija **Automático (DHCP)** y pulse **Guardar** ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/essential-network-settings-and-tasks-in-windows)). Anote primero los valores anteriores.
- **Mac, proxy.** **Ajustes del Sistema → Red**, su conexión, **Detalles → Proxies**: desactive los proxies que no configuró usted y pulse **Aceptar**.
- **Mac, DNS.** En esos mismos **Detalles**, abra **DNS**: seleccione un servidor que no añadió usted y pulse el botón menos ([Apple](https://support.apple.com/guide/mac-help/mh14127/mac)).

## Si la VPN era Proxy Workbench

- **Desconectar** devuelve los ajustes de internet que cambió la aplicación.
- Tras un fallo, vuelva a abrir la aplicación. Si avisa de que los ajustes no se han restaurado, pulse **Detalles** y después **Restaurar los ajustes**.
- ¿Activó el DNS cifrado para todo el ordenador? Pulse **Restaurar los ajustes anteriores**.
- Para quitarlo todo, siga [Eliminar la aplicación](remove-the-app.es.md).

La aplicación solo revierte sus propios cambios. Lo que dejó otra VPN tendrá que quitarlo a mano como se indica arriba.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
