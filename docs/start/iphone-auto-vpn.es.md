---
layout: guide
lang: es
title: "Iniciar la VPN automáticamente en iPhone: Wi-Fi desconocidas y aplicaciones elegidas"
description: "Cree un botón de VPN en Atajos y conéctese al abrir una aplicación o al entrar en una red Wi-Fi desconocida."
entrance: open
order: 14.1
---

# Iniciar la VPN automáticamente en iPhone: Wi-Fi desconocidas y aplicaciones elegidas

[English](iphone-auto-vpn.md)

En su iPhone o iPad, configure [sing-box](iphone-auto-switch.es.md) o [su propio perfil IKEv2](iphone-built-in-vpn.es.md). Conéctese una vez, permita la configuración VPN y compruebe que aparece en **Ajustes → VPN**. El perfil de proxy Wi-Fi no crea una conexión VPN.

## Un botón para conectarse o cambiar de VPN

1. Abra **Atajos**, pulse **+**, busque VPN y elija **Configurar VPN**. Esta acción del sistema está disponible desde iOS 16.4. Elija **Conectar** y la VPN guardada. Use **Conectar** en los inicios automáticos para que, si se ejecuta una segunda vez, la VPN siga activa.
2. Llame al atajo «Iniciar VPN». Pulse su botón de reproducción y compruebe el estado de la VPN en **Ajustes**. Si la aplicación no aparece en la lista, ábrala e inicie la conexión una vez. Con [Karing](https://apps.apple.com/app/id6472431552) también puede usar su propia acción ajustada en **ON**.
3. Para conectarse con un solo toque, abra el menú del atajo y elija **Añadir a pantalla de inicio**. Para un botón manual de encendido y apagado, duplique el atajo y elija **Alternar** en lugar de **Conectar**. Un segundo toque puede desconectarlo y mostrar su dirección real. Mantenga este botón separado de las automatizaciones.
4. Para cambiar a otra VPN guardada, duplique «Iniciar VPN» y elija la otra configuración. Para cambiar de servidor dentro de sing-box, elija un perfil en la aplicación. El perfil automático puede cambiar de servidor por sí solo.

## Al abrir una aplicación

1. En **Atajos → Automatización**, pulse **+**, elija **App** y seleccione una o varias aplicaciones.
2. Elija **Se abre** y **Ejecutar inmediatamente** si aparece esa opción. Pulse **Siguiente** y elija «Iniciar VPN». Si aparece una automatización vacía, añada **Ejecutar atajo** y seleccione «Iniciar VPN».
3. Guárdela, abra una aplicación elegida y compruebe **Ajustes → VPN**. Esto activa la VPN para todo el dispositivo. Puede tardar un momento en conectarse, así que conéctese antes de abrir la aplicación si necesita que incluso la primera petición pase por la VPN.

## Al conectarse a una Wi-Fi desconocida

1. En **Atajos → Automatización**, pulse **+**, elija **Wi-Fi**, luego al conectarse a una red y **Cualquier red**. Elija **Ejecutar inmediatamente** si está disponible.
2. Abra **Nueva automatización vacía** y añada **Obtener detalles de la red**. Elija **Wi-Fi** y **Nombre de la red**. Permita el acceso cuando se lo pida para que el atajo pueda leer el nombre.
3. Añada **Si**. Si **Nombre de la red** coincide exactamente con el nombre de su Wi-Fi de casa, use **Detener este atajo**. En **Si no**, añada **Ejecutar atajo** → «Iniciar VPN». Guárdela. Así se respeta la conexión que ya tenga en casa. Si también quiere VPN en casa, ejecute «Iniciar VPN» al conectarse a cualquier red Wi-Fi sin añadir la condición.
4. Pruébelo en otra red de confianza. El nombre de una red se puede copiar. Si no aparece la opción **Cualquier red**, elija redes concretas o active la VPN al salir de su red de casa. En versiones anteriores es posible que deba confirmar cada ejecución.

[Guía de Apple sobre disparadores de automatización](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios) · [Conectar a petición](https://support.apple.com/guide/platform-support/sup7e57396ba/web)

## Desactivarla

Abra **Atajos → Automatización**, elija la regla y desactívela, o deslícela hacia la izquierda para eliminarla. Esto deja encendida una VPN que ya esté activa. Desconéctese desde la aplicación o en **Ajustes → VPN** cuando quiera volver a su conexión normal. Si la VPN se vuelve a conectar sola, revise **Conectar a petición** en los ajustes de la VPN o [elimine la configuración](turn-off-vpn.es.md).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
