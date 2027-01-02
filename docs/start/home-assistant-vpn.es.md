---
layout: guide
lang: es
title: "Home Assistant como proxy VPN"
description: "Cree una aplicación local de Home Assistant y conecte un dispositivo con ajustes de proxy HTTP o SOCKS5 a su propio servidor VLESS."
entrance: open
order: 34.2
---

# Home Assistant como proxy VPN

[English](home-assistant-vpn.md)

Úselo en Home Assistant OS con Supervisor en un ordenador Intel, AMD o ARM de 64 bits. El dispositivo o la aplicación necesita campos para proxy, usuario y contraseña. Solo las peticiones enviadas a este proxy pasan por él. Otras aplicaciones, DNS y UDP pueden seguir saliendo directamente. Si su televisor solo tiene campos de puerta de enlace y DNS, use la [pasarela Linux con cable](home-gateway.es.md).

Esta aplicación local usa la misma imagen de contenedor que la pasarela. Supervisor le asigna una red interna. No modifica las rutas ni el DNS de Home Assistant. El [panel de supervisión](../automation/home-assistant.md) es una aplicación aparte.

## Instalación local

1. En un ordenador con Proxy Workbench instalado, ejecute este comando en una carpeta donde pueda guardar archivos. Elija un nombre de carpeta nuevo.

   ```sh
   python -m proxy_workbench.vpn.home_assistant pw_home
   ```

2. Copie toda la carpeta, incluidos `.dockerignore` y `translations`, en `/local_apps/pw_home` (antes `/addons/pw_home`) en Home Assistant, por ejemplo mediante Samba. No guarde claves en esta carpeta.
3. Abra **Ajustes → Aplicaciones → Tienda de aplicaciones** (antes **Complementos**). Busque actualizaciones en el menú, localice **Proxy Workbench Home** en las aplicaciones locales y seleccione **Instalar**. La compilación necesita la imagen publicada para su versión. Consulte las [instrucciones de Supervisor](https://developers.home-assistant.io/docs/apps/tutorial/).
4. Abra **Configuración**. En `server`, pegue un enlace personal VLESS con TLS o Reality. En `password`, defina una nueva contraseña aleatoria de 12 a 255 caracteres ASCII imprimibles sin espacios. Proteja el acceso a los ajustes y a las copias de seguridad: contienen ambos secretos.
5. Solo en una red doméstica de confianza, configure el puerto del host para `7890/tcp` en `7890` si está libre. Active `enabled`, guarde y pulse **Iniciar**. La aplicación se inicia manualmente y en cada inicio descarga el componente VPN en una carpeta temporal limpia.

## Conectar una aplicación y comprobar

Elija proxy HTTP o SOCKS5 en el cliente. Use la dirección local de Home Assistant, el puerto elegido, el usuario `workbench` y su nueva contraseña. Con SOCKS5, elija DNS remoto si está disponible. La contraseña viaja por la red local sin cifrar. Mantenga el puerto cerrado hacia internet. Desactive en el cliente el paso automático a una conexión directa.

[Compruebe la dirección](check-connection.es.md) en esa aplicación. Detenga la aplicación de Home Assistant y abra una página nueva. Si carga, revise si su cliente cambia a una conexión directa.

## Deshacer

Restaure los ajustes de proxy anteriores del cliente. Detenga la aplicación, desactive `enabled`, borre el puerto del host y guarde. Elimine los secretos o desinstale la aplicación si ya no la necesita.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
