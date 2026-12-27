---
layout: guide
lang: es
title: "Windows 7: compartir una VPN desde un ordenador más nuevo"
description: "Envíe el tráfico del navegador de un PC con Windows 7 a través de Proxy Workbench ejecutándose en un ordenador más nuevo de casa."
entrance: open
order: 40
---

# Windows 7: compartir una VPN desde un ordenador más nuevo

[English](windows-7.md)

Proxy Workbench no funciona en Windows 7, así que un ordenador antiguo con Windows 7 puede usar en su lugar la VPN de un ordenador más nuevo en la misma red doméstica.

1. En un ordenador más nuevo con Windows, macOS o Linux en la misma red doméstica, abra Proxy Workbench, vaya a **Internet** y pulse **Conectar**.
2. Abra **Todas las opciones y ajustes → Conectar un teléfono, televisor, consola o router → Televisor y consola → Consola o televisor con ajustes de proxy**, y luego pulse **Mostrar dirección y puerto**. Anote **Dirección** y **Puerto** (normalmente `8888`, `8080` o `3128`).
3. Conecte el PC con Windows 7 al mismo router doméstico (por Wi-Fi o cable, no a una red de invitados).
4. En Windows 7, abra **Panel de control → Red e Internet → Opciones de Internet → Conexiones → Configuración de LAN**.
5. Marque **Usar un servidor proxy para la LAN**, escriba la **Dirección** y el **Puerto** del ordenador más nuevo, marque **Omitir el servidor proxy para direcciones locales** y haga clic en **Aceptar** dos veces.
6. Abra una página web en Windows 7 (puede fallar la primera vez), pulse **Sí, permitir** en el ordenador más nuevo y recargue la página.

[Microsoft finalizó las actualizaciones de seguridad de Windows 7](https://learn.microsoft.com/en-us/lifecycle/products/windows-7) en enero de 2020. No use Windows 7 para banca en línea, contraseñas de correo ni cuentas importantes, y no envíe credenciales por servidores gratuitos de desconocidos ([¿Es seguro?](is-it-safe.es.md)).

Algunos programas ignoran los ajustes de proxy LAN de Windows. En Firefox, seleccione **Usar la configuración de proxy del sistema** o introduzca la misma dirección y puerto. Cuando el ordenador más nuevo esté apagado o deje de compartir la conexión, desmarque **Usar un servidor proxy para la LAN** en Windows 7 para volver a tener acceso a internet.

## Si no ha funcionado

- **El ordenador más nuevo no pide permiso.** Asegúrese de que ambos equipos están en la misma red que no sea de invitados. Si el cortafuegos del ordenador más nuevo pregunta por conexiones entrantes, permítalas.
- **Funcionaba y dejó de funcionar tras reiniciar.** Es posible que el router haya asignado otra dirección al ordenador más nuevo. Compruebe la página y actualice la dirección en Windows 7.
- **Sin internet al detenerlo.** Desmarque **Usar un servidor proxy para la LAN** en **Configuración de LAN** de Windows 7.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
