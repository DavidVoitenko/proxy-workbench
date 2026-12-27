---
layout: guide
lang: es
title: "VPN universitaria y Proxy Workbench juntos"
description: "Mantenga la VPN del campus activa para los sitios de estudio mientras Proxy Workbench abre otros sitios en el navegador."
entrance: open
order: 38
---

# VPN universitaria y Proxy Workbench juntos

[English](university-vpn.md)

Necesita mantener abierta la VPN de su universidad para los portales del campus y las revistas de la biblioteca, y a la vez abrir otros sitios mediante Proxy Workbench sin que las dos VPN se estorben.

1. Revise primero las normas de red de su universidad ([¿Puedo usar Proxy Workbench en el trabajo?](use-at-work.es.md)). Conecte la VPN de su universidad como de costumbre.
2. Abra Proxy Workbench y vaya a **Internet → Todas las opciones y ajustes → Elegir qué sitios pasan por la conexión**.
3. Elija **Navegador y la mayoría de los programas** y deje desactivado **Todo el ordenador**. Así Proxy Workbench usa el proxy del sistema y deja intacto el túnel universitario.
4. Elija **Todos excepto**, escriba los dominios de su universidad uno por línea (portal, correo, biblioteca) y pulse **Guardar**. Esos sitios irán directamente por la VPN de su universidad.
5. Vuelva a **Internet** y pulse **Conectar**. Si probó **Todo el ordenador** y vio un conflicto, pulse **Conectar solo el navegador**. Si un aviso advierte sobre otra VPN, pulse **Indique los sitios de trabajo** para revisar su lista.

Mantenga desactivado **Ocultar siempre mi dirección** mientras use excepciones de sitios: cuando está activado, las excepciones se ignoran.

Nunca envíe cuentas universitarias, exámenes ni recursos internos por servidores gratuitos de desconocidos ([¿Es seguro?](is-it-safe.es.md)). En Windows y Linux también puede excluir una aplicación de escritorio en **Programas sin VPN** ([Un programa a través de la VPN](one-program.es.md)); en macOS use la lista de sitios anterior.

## Si no ha funcionado

- **El portal del campus pide iniciar sesión de nuevo o rechaza la dirección.** Añada todos los subdominios de la universidad en **Todos excepto**, guarde y recargue la página.
- **Su VPN universitaria bloquea los cambios del proxy local.** Pregunte al servicio de soporte informático del campus. No intente saltarse las políticas de red gestionadas.
- **Sigue habiendo conflicto.** Siga [Mantener otra VPN activada al navegar](../vpn/connection-control.md#keep-another-vpn-on-while-browsing) o consulte [Conectado, pero no se abre nada](connected-but-nothing-opens.es.md).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
