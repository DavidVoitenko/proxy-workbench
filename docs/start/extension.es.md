---
layout: guide
lang: es
title: "Extensión para el navegador con un botón"
description: "Cargue la extensión en Chrome, Edge, Brave, Opera o Firefox para conectar solo este navegador mediante proxies gratuitos comprobados, su propio proxy o la pasarela local."
entrance: open
order: 12
---

# Extensión para el navegador con un botón

[English](extension.md)

La extensión sirve para un ordenador donde no se pueden instalar programas. Cambia la dirección solo para este navegador y no necesita permisos de administrador.

**El botón que necesita: Conectar**

## Descargue el archivo ZIP

- Para Chrome, Edge, Brave y Opera: [proxy-workbench-extension-chrome.zip](https://proxyworkbench.com/assets/extension/proxy-workbench-extension-chrome.zip)
- Para Firefox 109 o posterior, incluido Firefox 115 ESR: [proxy-workbench-extension-firefox.zip](https://proxyworkbench.com/assets/extension/proxy-workbench-extension-firefox.zip).

Las tiendas de los navegadores todavía no tienen la extensión, así que debe cargarla manualmente. No necesita Python ni ningún otro programa. Si la descarga no comienza, consiga los mismos archivos [en GitHub](https://github.com/DavidVoitenko/proxy-workbench/tree/main/docs/assets/extension).

## Instalar en Chrome, Edge, Brave y Opera

1. Descomprima el archivo ZIP en una carpeta que vaya a permanecer en su sitio, por ejemplo, en sus documentos. El navegador lee la extensión desde allí, así que no borre ni mueva la carpeta.
2. Abra la página de extensiones: `chrome://extensions`, `edge://extensions`, `brave://extensions` u `opera://extensions`.
3. Active **Modo de desarrollador**.
4. Pulse **Cargar extensión sin empaquetar** y elija la carpeta que contiene `manifest.json`.
5. Fije Proxy Workbench en la barra de herramientas.

Una versión nueva no llega sola. Vuelva a descargar el archivo ZIP, sustituya los archivos en la misma carpeta y pulse la flecha circular de la tarjeta de la extensión.

### Otros navegadores de escritorio

| Navegador | Qué necesita |
| --- | --- |
| Edge | Archivo de Chrome, modo de desarrollador en `edge://extensions`. |
| Opera | Archivo de Chrome, `opera://extensions`. Compruebe el acceso a los sitios que necesita. La VPN o las herramientas de proxy integradas pueden bloquear el control del proxy. |
| Brave | Archivo de Chrome, `brave://extensions`. Compruebe qué extensión controla el proxy. |
| Yandex Browser | Pruebe el archivo de Chrome en `browser://extensions` si está disponible cargar una carpeta. |
| Vivaldi | Archivo de Chrome, `vivaldi://extensions`. |
| Safari | Ningún archivo sirve. Safari necesita una compilación distinta con otro modo de controlar la red y firma de Apple. |

Las variantes de Chrome necesitan Manifest V3 y permiso para controlar el proxy. El inicio de sesión con contraseña necesita Chrome 108 o un navegador compatible con `webRequestAuthProvider`. Mantenga activas las protecciones del navegador y del administrador si lo impiden.

## Instalar en Firefox

El mismo archivo ZIP sirve para Firefox 115 ESR en Windows 7, 8 y 8.1 y en Mac antiguos. Firefox concede acceso a todos los sitios al instalarla para que la extensión pueda enviar las solicitudes por el proxy. No tiene que activar el acceso sitio por sitio. El proxy permanece apagado hasta que pulse **Conectar**.

1. Descomprima el archivo ZIP en una carpeta.
2. Abra `about:debugging#/runtime/this-firefox`.
3. Pulse **Cargar complemento temporal…** y elija `manifest.json` de esa carpeta.

Firefox conserva un complemento cargado de esta forma solo hasta que cierre el navegador. Después de cada inicio, vuelva a cargar `manifest.json`. Seguirá así hasta que la extensión esté en la tienda.

Para actualizarla, desconéctese, sustituya los archivos en la misma carpeta y pulse **Recargar** en la tarjeta de la extensión en `about:debugging#/runtime/this-firefox`. Mantenga el mismo perfil del navegador y deje el complemento instalado para conservar sus ajustes y listas de sitios.

## Cómo usarla

1. Pulse el icono de la extensión y elija una fuente:
   - **Gratuitos comprobados**: proxies HTTP y SOCKS5 que GitHub Actions comprueba cada tres horas para este proyecto, con fuentes alternativas.
   - **Mi proxy**: servidor, puerto y, si hace falta, usuario y contraseña. Si el proxy requiere un inicio de sesión, pulse **Permitir acceso al proxy**.
   - **Pasarela local**: Proxy Workbench en este ordenador (`127.0.0.1:8899` de forma predeterminada).
2. Para los proxies gratuitos, elija **País** (al principio está seleccionado **El más rápido**) y pulse **Conectar**.
3. Antes de usar el primer proxy gratuito, la extensión mostrará un aviso. Léalo y pulse **Entendido, conectar**.
4. La extensión comprueba los candidatos en orden, hasta 12 direcciones con un límite de 6 s para cada una, y muestra el progreso: **Comprobando proxy 3 de 12**.
5. Cuando el indicador muestre **ON**, abra el sitio. Al terminar, pulse **Desconectar**.

## Qué sitios pasan por el proxy

**Todos los sitios** es la opción predeterminada. `localhost`, las direcciones privadas y las entradas de **Omitir proxy** van directamente. Las reglas de dominio incluyen los subdominios.

**Al elegir un sitio, una lista o una pestaña, el resto del tráfico va directamente sin la protección de este proxy.** Las imágenes y los vídeos pueden usar otros dominios. La comprobación de conexión sigue usando el proxy. En Chrome esto incluye todas las solicitudes HTTPS a `www.gstatic.com`, porque el navegador oculta la ruta de la página.

1. Abra una página web normal y pulse el icono de la extensión. Elija **Solo este sitio** para enviar por el proxy el dominio mostrado en todas las pestañas. En Chrome, `activeTab` permite leer la dirección actual al abrir la ventana emergente.
2. En Firefox, **Solo esta pestaña** sigue la navegación en esa pestaña. Las demás pestañas y las solicitudes sin identificador de pestaña van directamente.
3. Revise su elección, pulse **Conectar** y recargue la página. Pulse de nuevo la opción antes de conectar para cancelarla. **Desconectar** restaura los ajustes anteriores del navegador. Cerrar una pestaña seleccionada también desconecta el proxy.
4. Para una lista guardada, abra **Ajustes → Solo los sitios de la lista**. Elija **Vídeo**, **IA**, **Redes sociales** o servicios individuales. Añada sus propios dominios, uno por línea, y pulse **Guardar**. Los cambios se aplican en la siguiente conexión. Para volver a la normalidad, elija **Todos los sitios** y revise las excepciones.

## Elegir un país para un sitio o una pestaña

En **Gratuitos comprobados**, pulse **Actualizar lista**. El menú **País** muestra códigos de dos letras junto a los nombres. El país refleja la última comprobación de la lista; la salida puede haber cambiado desde entonces.

1. Abra **Ajustes → País por sitio**. Escriba un dominio, un espacio y un código de país. Use una línea por dominio, hasta 20 dominios.
2. Pulse **Guardar**. Las reglas se aplican en la siguiente conexión e incluyen los subdominios. Un subdominio más concreto tiene prioridad. **Omitir proxy** tiene prioridad sobre ambos.
3. En **Solo los sitios de la lista**, los dominios con país también usan el proxy. **Solo este sitio** y **Solo esta pestaña** usan el país principal elegido. Para quitar una regla, borre su línea y guarde.
4. Chrome y Edge aplican las reglas de dominio a todas las pestañas. En Firefox, conéctese en el modo **Todos los sitios**, abra una pestaña y pulse el icono de la extensión. Elija **País para esta pestaña** y recargue la página. Puede usar países distintos para el mismo sitio en dos pestañas.

En Firefox, el indicador muestra el código de país elegido para la pestaña. Las solicitudes con ese identificador de pestaña usan su país por delante de cualquier regla de sitio. Las excepciones siguen aplicándose. Las solicitudes sin identificador de pestaña siguen las reglas generales. Elija **Usar los ajustes del sitio y del navegador** para deshacer el cambio. Cerrar la pestaña o desconectarse también borra la elección. Puede configurar hasta 20 pestañas a la vez.

El navegador recibe hasta cuatro direcciones del mismo país para un sitio o una pestaña. Si fallan, la página puede dejar de cargar. La extensión no ofrece una conexión directa ni otro país para esa regla. Si una nueva elección de pestaña no tiene direcciones, la extensión avisa del problema y mantiene la elección anterior.

## Usar la pasarela de escritorio

Si la pasarela HTTP ya está en marcha en Proxy Workbench, elija **Pasarela local**, compruebe que el servidor y el puerto coinciden con los de la aplicación de escritorio y pulse **Conectar** en la extensión. La extensión no busca ni inicia la aplicación por su cuenta. Cambie la salida en los ajustes de la pasarela. Pulse **Desconectar** para restaurar los ajustes del navegador.

## Pasar reglas de SwitchyOmega o ZeroOmega

1. En la extensión antigua elija "Import/Export -> Make backup". Mantenga ese archivo en privado.
2. En Proxy Workbench elija **Ajustes → Importar reglas** y seleccione un archivo `.bak` (JSON de esquema 2) o una lista AutoProxy en UTF-8 o Base64. Los límites son 1 MiB, 256 perfiles y 4096 reglas contando la lista existente.
3. Revise el modo propuesto, los dominios con proxy y las excepciones. Las entradas omitidas muestran el número de línea o los números de perfil y regla, como `#2/3`. Se admiten dominios simples, incluidos `*.example.org`, `||example.org^` y excepciones como `@@||example.org^`. Los dominios de distintos perfiles usan todos el único proxy elegido. Rutas, patrones complejos, servidores, contraseñas, suscripciones y scripts quedan fuera de la importación.
4. Pulse **Añadir a la lista**, revise los campos y pulse **Guardar**. Añadir dominios con proxy selecciona **Solo los sitios de la lista**. Las entradas anteriores se conservan. **Cancelar** en la vista previa deja todo igual. Después de guardar, borre las líneas añadidas y recupere el modo anterior para deshacer el cambio.

## Usar un proxy de Workbench en Omega

Haga primero una copia de seguridad de Omega. En la aplicación de escritorio revise la dirección y el puerto de su pasarela HTTP activa. En SwitchyOmega o ZeroOmega cree un perfil "Proxy", escriba HTTP, `127.0.0.1` y ese puerto, aplique los cambios y seleccione el perfil. Solo una extensión debe controlar el proxy.

En ZeroOmega puede [descargar un perfil de pasarela](../gateway/omega-profile.md#download-from-desktop) en "Pasarela -> Herramientas para desarrolladores -> ZeroOmega". Elija conservar los ajustes actuales, revise los cambios y cargue el nuevo archivo con "Import/Export -> Restore from file". Al restaurar se sustituyen los ajustes. Para volver atrás, restaure la copia original y elija el perfil anterior.

## Contraseñas de proxy en Chrome

En **Mi proxy**, elija HTTP y escriba el servidor, el puerto, el usuario y la contraseña. Pulse **Permitir acceso al proxy**. El acceso a todos los sitios permite que el navegador avise de las peticiones de inicio de sesión del proxy para cualquier destino. La extensión responde solo al servidor y puerto de proxy elegidos, una vez por solicitud. Si se rechaza, revise sus datos. Chrome no admite este método de inicio de sesión para SOCKS5.

El perfil del navegador guarda estos datos. Para mantener la contraseña en la aplicación de escritorio, use **Pasarela local** con un puerto local privado que no pida contraseña. Mantenga ese puerto cerrado a otros dispositivos.

## Qué ven los sitios

Abra **Qué ven los sitios** para ver la zona horaria y los idiomas del navegador. La extensión no los cambia. **Comprobar IP y WebRTC** contacta con `api64.ipify.org`. El servicio ve la IP de la solicitud de la página de la extensión. En modo de sitio, lista o pestaña, esta solicitud puede ir directamente, así que la página elegida podría mostrar otra dirección.

La comprobación de WebRTC busca direcciones locales sin servidor externo. El navegador puede mostrar un nombre `.local` u ocultar las direcciones. Un resultado vacío no garantiza protección. **Limitar WebRTC al conectar** controla el ajuste del navegador para todas las pestañas. Desmarque la casilla para quitar la restricción de la extensión.

Firefox también ofrece **Desactivar WebRTC durante la conexión. Las llamadas pueden cortarse.** Esto afecta a todas las pestañas, incluidas las excepciones. Empieza sin marcar. Desmárquela o desconéctese para recuperar el ajuste anterior. Chrome y Edge permiten que la extensión limite el tráfico WebRTC por UDP.

Si su navegador no ofrece control sobre WebRTC, la extensión sustituye esa casilla por una breve explicación.

## Qué debe saber

- **Solo este navegador.** No cambia la conexión de todo el ordenador ni es una VPN del sistema. Los demás programas se conectan directamente.
- **Servidores de desconocidos.** Los proxies gratuitos pertenecen a otras personas. Su propietario ve qué sitios visita. No introduzca contraseñas ni abra su banco a través de ellos.
- **Solo HTTPS.** Solo `https://` y `wss://` pasan por un proxy gratuito. Las páginas `http://` sin cifrar en los sitios elegidos se bloquean.
- **WebRTC.** Con la casilla marcada, la extensión establece `webRTCIPHandlingPolicy` en `disable_non_proxied_udp` si el navegador lo permite. Si una política del navegador bloquea este ajuste, WebRTC aún puede mostrar su dirección real.
- **Etiquetas de país.** Los países proceden de `proxies/countries.json` o de etiquetas individuales de cada dirección. Los totales por país por sí solos no bastan para identificar un proxy en el país elegido.
- **Almacenamiento local.** Los ajustes y reglas se quedan en el navegador. Las listas y comprobaciones usan servicios externos.

## Si no funciona

- **El modo de desarrollador no puede activarse.** Quien administre este ordenador lo ha prohibido, y la extensión no se puede cargar allí.
- **No se encontró ningún proxy que funcione.** La extensión probó hasta 12 direcciones y desactivó el proxy. Pruebe otro país, pulse **Actualizar lista** o inténtelo más tarde.
- **No se pudo cargar la lista de proxies de GitHub ni de sus fuentes alternativas.** Esta red bloquea GitHub y sus fuentes alternativas. Use **Mi proxy** o **Pasarela local**.
- **El proxy dejó de funcionar mientras se usaba.** La extensión busca un proxy gratuito de repuesto. El indicador muestra `...` mientras busca, `ON` al estar conectado y `X` si falla la conexión inicial. Si ningún repuesto funciona, `STOP` indica que el tráfico por el proxy principal está en pausa. La extensión lo vuelve a intentar cada minuto. Las reglas de país y las excepciones siguen aplicándose. Pulse **Desconectar** para restaurar los ajustes del navegador. Su propio proxy y la pasarela local nunca recurren a un servidor ajeno.
- **No funciona su banco o un sitio local.** Añada su dominio a **Omitir proxy** y pulse **Guardar**.
- **Falla su propio proxy con contraseña.** Compruebe el usuario y la contraseña y pulse **Permitir acceso al proxy**.
- **Necesita una VPN para todo el ordenador.** Use la aplicación de escritorio Proxy Workbench: [Abrir sitios bloqueados con un botón](connect.es.md).

## Constrúyalo usted mismo

Los archivos ZIP se crean a partir de la carpeta [extensions/browser](https://github.com/DavidVoitenko/proxy-workbench/tree/main/extensions/browser). Si quiere crearlos usted mismo, obtenga el código fuente y ejecute este comando con Python 3.11 o posterior. Si al archivo le faltan los nuevos botones, compílelo desde el código fuente actual.

```sh
python3 packaging/build_extension.py --target all --out dist/extension --unpack
```

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
