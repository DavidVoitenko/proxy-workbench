---
layout: guide
lang: es
title: "Use Safari en un Mac a través de Proxy Workbench"
description: "Envíe Safari a través de Proxy Workbench con los ajustes de proxy del sistema de macOS, sin extensión del navegador."
entrance: open
order: 41
---

# Use Safari en un Mac a través de Proxy Workbench

[English](safari-mac.md)

Navega con Safari en un Mac y quiere que pase por Proxy Workbench, porque nuestra extensión del navegador funciona en Chrome y Firefox, no en Safari.

¿Necesita la aplicación? [Instálela en su Mac](mac.md).

1. Abra Proxy Workbench en su Mac, elija **Internet** a la izquierda y pulse **Conectar**.
2. Espere a que aparezca **Está conectado** o **Activado, sin servidor**. En el modo predeterminado **Navegador y la mayoría de los programas**, Proxy Workbench configura el proxy HTTP y HTTPS de macOS en su servicio de red activo, y Safari lo usa automáticamente ([ajustes de proxy de Apple](https://support.apple.com/guide/mac-help/mchlp2591/mac)).
3. Si macOS le pide su contraseña de administrador para cambiar los ajustes de proxy de la red, confírmelo en la ventana del sistema.
4. Abra Safari y compruebe qué dirección ven los sitios ([Compruebe la velocidad y la dirección](check-connection.es.md)). Cuando la aplicación muestra **Activado, sin servidor**, los sitios siguen viendo su propia dirección.
5. Cuando termine, pulse **Desconectar** en la aplicación o en la barra de menús del Mac junto al reloj. Proxy Workbench restaura los ajustes de proxy anteriores de macOS.

No introduzca contraseñas ni abra la banca en línea a través de servidores gratuitos de desconocidos ([¿Es seguro?](is-it-safe.es.md)).

## Si no ha funcionado

- **Safari ignora el proxy o muestra su país anterior.** Compruebe [Relay privado de iCloud](https://support.apple.com/en-us/102602) en **Ajustes del Sistema → Cuenta de Apple → iCloud → Relay privado** y póngalo en pausa mientras usa Proxy Workbench, o active [**Todo el ordenador**](whole-computer.es.md).
- **Quiere comprobar qué aplicó macOS.** En Safari, abra **Safari → Ajustes → Avanzado → Proxies → Cambiar ajustes** ([Apple](https://support.apple.com/guide/mac-help/mchlp2591/mac)).
- **Ya hay otra VPN activada.** Desconéctela o siga [Mantener otra VPN activada al navegar](../vpn/connection-control.md#keep-another-vpn-on-while-browsing).
- **No hay internet tras un cierre inesperado.** Vuelva a abrir Proxy Workbench para que restaure los ajustes, o consulte [Reparar internet después de una VPN](fix-internet.es.md).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
