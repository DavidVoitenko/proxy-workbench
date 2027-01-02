---
layout: guide
lang: es
title: "VPN para iPhone que cambia de servidor automáticamente"
description: "Añada un perfil una sola vez a una app gratuita. A partir de ahí, la app actualiza la lista y cambia a un servidor que responda."
entrance: open
order: 14.05
---

# VPN para iPhone que cambia de servidor automáticamente

[English](iphone-auto-switch.md)

Un servidor gratuito puede dejar de responder en cualquier momento. Con nuestro perfil, la app puede elegir entre un máximo de 48 servidores comprobados. Los prueba y cambia a uno que funcione. El perfil se actualiza solo.

## Desde un ordenador

Abra **Teléfono y otros dispositivos → iPhone y Apple TV → VPN con cambio automático de servidor**. Instale la aplicación gratuita sing-box en el iPhone o iPad. Ábrala y pulse **Install Network Extension** la primera vez. Después elija **Nuevo perfil → Escanear código QR**. [Escanee el código en el iPhone o iPad](phone-iphone.es.md), guarde el perfil y, si quiere, [transfiéralo al Apple TV](apple-tv.es.md). En un Mac, pulse **Copiar enlace** y péguelo en un perfil de tipo «Remote». Tras la configuración puede apagar el ordenador.

## Cómo configurarla

Abra la [página de la VPN para iPhone](https://proxyworkbench.com/iphone.es.html) en Safari.

1. Pulse **Instalar sing-box desde el App Store**. Si ya tiene la app, pase al siguiente paso.
2. Mantenga la opción **Todos los países** o pulse **Elegir país**. Pulse **Añadir a sing-box**, luego **Abrir** y confirme la importación. En sing-box, pulse **Import** y luego **Create**.
3. La primera vez, pulse **Install Network Extension** en sing-box, luego **Permitir**, e introduzca el código del iPhone. Seleccione el perfil nuevo y pulse ▶︎. En la página de configuración, pulse **Comprobar VPN**.

¿Quiere elegir un país para determinados sitios o bloquear anuncios? En el paso 2, mantenga la opción **Todos los países** y marque **Perfil con opciones**. La casilla está desmarcada de forma predeterminada. La página comprueba la lista en GitHub. Si falta el perfil, se mantiene seleccionado el perfil normal. Desmarque la casilla para volver al perfil normal.

También puede elegir Karing, Hiddify o Clash Mi. El botón mostrará el nombre de la app. El perfil con opciones está disponible para sing-box y Clash Mi.

## Cambiar los ajustes sin cambiar de perfil

En sing-box 1.14, abra **Groups**. En Clash Mi, abra los grupos de proxies. El perfil normal sigue disponible sin cambios en la dirección anterior. Si elige el perfil con opciones, la app comprueba más servidores y descarga de GitHub una lista de direcciones publicitarias a través de la VPN. Si la lista no está disponible, el primer inicio puede fallar.

- **País**. La opción inicial es **El más rápido**. Cada bandera representa al menos dos servidores en ese país. La app elige entre ellos. Los nombres de los países ahora aparecen en el idioma del perfil. Si tras una actualización aparece **El más rápido** en lugar del código anterior, elija el país por su nombre. Los grupos de sitios pueden volver a **Como todos**.
- **Sitios**. Hay grupos separados para YouTube, Instagram y Facebook, TikTok, X, Telegram, ChatGPT y otras IA, películas y vídeos, música y juegos. Elija un país o vuelva a **Como todos**.
- **Anuncios y rastreo**. La opción inicial es **Mostrar**. Elija **Bloquear** para impedir conexiones a las direcciones de la lista. Los anuncios integrados en los vídeos pueden seguir apareciendo.
- **Bancos y tiendas**. La opción inicial es **Por VPN**. Si elige **Directo** aquí o en un grupo de sitios, esos sitios verán su dirección IP. Las listas solo incluyen nombres de dominio conocidos. Las demás direcciones y las apps que se conectan por IP siguen usando la VPN.
- **Doble protección**. Está desactivada al principio. Abra **Mode** en el panel principal de sing-box o el grupo **Doble protección** en Clash Mi. Al activarla, las nuevas conexiones pasan por dos servidores en países distintos. Se suspenden la elección de país y las excepciones de acceso directo. En sing-box también se suspende el bloqueo de anuncios. Los sitios no se cargan hasta que hay dos servidores disponibles para formar la pareja. Buscamos indicios de que ambos servidores tengan el mismo propietario, pero no podemos confirmar a quién pertenece cada uno.

Tras cambiar de modo, cierre las conexiones abiertas y vuelva a abrir el sitio. Para recuperar los ajustes iniciales, desactive la doble protección y elija la primera opción de cada grupo. Para detener las comprobaciones adicionales y la descarga de la lista, vuelva al perfil normal.

## Cómo activar la VPN automáticamente

En sing-box, abra **Settings** → **On Demand Rules** y elija **Always On**. El iPhone volverá a activar la VPN al salir del reposo y al cambiar de red. Consulte [cómo iniciar la VPN automáticamente](iphone-auto-vpn.es.md).

## Conviene saber

- Si el servidor falla mientras la VPN está activa, los sitios dejan de cargarse hasta que se restablece la conexión. La única excepción son los sitios para los que haya elegido **Directo**.
- La impresora y el televisor de su red wifi siguen accesibles.
- Los servidores están en manos de desconocidos que ven qué sitios visita. No introduzca contraseñas ni acceda a su banco a través de ellos. Las apps son de otros desarrolladores.

## Si no funciona

- **¿El mismo país?** El servidor puede estar en su país. Compruebe el perfil y el interruptor de la VPN en sing-box. Elija otro país y vuelva a pulsar **Comprobar VPN**.
- **¿Sin conexión?** Conéctese a una red wifi o active los datos móviles y pulse **Comprobar VPN**.
- **¿La lista tiene más de un día?** Pulse **Actualizar lista** y actualice el perfil en sing-box.
- **No se abre nada al pulsar el botón.** Instale primero la app y vuelva a pulsarlo.
- **La página no carga la lista.** Al final de la página, abra el apartado **¿No funciona el botón?** y copie la dirección del perfil en la app.
- **La app conserva los servidores anteriores.** Abra el perfil en sing-box y active **Auto Update**.

Estas direcciones son solo para el perfil normal de todos los países. Para usar un país o el perfil con opciones, elíjalo primero y copie el enlace de la página de configuración.

La dirección del perfil para sing-box, Karing y Hiddify es `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/iphone.json`. Para Clash Mi es `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/iphone.yaml`.

Consulte también [VPN en el iPhone sin ordenador](iphone-without-computer.es.md) · [apps gratuitas para iPhone](iphone-apps.es.md).

Para detenerla, desactive la VPN en sing-box. Si vuelve a conectarse, desactive **Conectar a petición** en los ajustes de VPN.

[Añadir Proxy Workbench a la pantalla de inicio](iphone-home-screen.es.md) · [Sin aplicaciones ni App Store](iphone-built-in-vpn.es.md) · [Telegram](iphone-telegram.es.md)

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
