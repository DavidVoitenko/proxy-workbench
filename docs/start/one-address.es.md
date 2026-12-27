---
layout: guide
lang: es
title: "Una sola dirección para mi programa"
description: "Introduzca una dirección en su programa y la aplicación irá cambiando los proxies que hay detrás."
entrance: proxies
order: 22
---

# Una sola dirección para mi programa

[English](one-address.md)

Esta opción es para un programa que tiene sus propios ajustes de proxy. Para abrir sitios en el navegador, es más fácil [pulsar un botón](connect.es.md). Proxy Workbench le da una dirección. Introdúzcala una vez: cada conexión nueva pasa por el siguiente proxy que funciona y se omiten los que fallan.

Primero [encuentre proxies gratis](find-free-proxies.es.md) o [compruebe su propia lista](check-my-list.es.md): la aplicación necesita al menos uno que funcione.

**El botón que necesita: Copiar**

## Qué hacer

1. Abra Proxy Workbench y elija **Pasarela** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://proxyworkbench.com/download.es.html) y [ábrala de forma segura](../program/download-warnings.md#if-your-system-warns-about-a-download). Arriba verá **Activada** y debajo una dirección, normalmente `127.0.0.1:8899`.
2. ¿Aparece **Desactivada**? Active el interruptor de al lado.
3. Pulse **Copiar** junto a la dirección.
4. Abra los ajustes de proxy de su programa y elija **SOCKS5** o **HTTP**. Normalmente sirven los dos.
5. ¿Su programa tiene un solo campo para todo? Pegue lo que copió en el paso 3: ya incluye el usuario y la contraseña. ¿Tiene varios campos? Escriba la dirección `127.0.0.1` y el puerto `8899`, o los valores que muestra la aplicación, y copie el usuario y la contraseña de esa misma página. La dirección no funciona sin ellos.
6. En ese programa, abra una página que muestre su dirección IP. La dirección no debería ser la suya.

![La página con la dirección para sus programas](../assets/screenshots/open/gateway.webp)

Deje Proxy Workbench abierto mientras usa su programa. Puede cerrar la página en el navegador. Esta dirección solo está disponible desde este ordenador. La contraseña no cambia al reiniciar, así que solo tiene que introducirla una vez. ¿La conoce otra persona? Pulse **Nueva contraseña**, junto a ella, e introduzca la nueva en su programa.

**Tenga en cuenta.** Otras personas mantienen los proxies gratuitos. No configure esta dirección en el navegador que usa a diario ni abra su correo o el banco a través de ella.

## Si necesita algo más

- **Otra dirección si hay errores, cada pocos minutos o cuando usted lo pida.** Consulte [Cambiar la salida automáticamente](../gateway/exit-rotation.md) (en inglés).
- **Mantener la misma dirección durante un tiempo.** Ponga un nombre de sesión en el usuario. Consulte [el manual](../program/manual.en.md#gateway) (en inglés).
- **Un puerto para cada país o tarea.** Consulte [Puertos de grupo](../gateway/group-ports.md) (en inglés).
- **Añadir también proxies propios y de pago.** Añádalos en [Mis proxies](../proxies/personal.md) (en inglés) y actívelos [en esos mismos ajustes](../gateway/exit-rotation.md) (en inglés).

## Si no ha funcionado

- **«Proxys en el pool» muestra 0.** Lo verá en **Más ajustes**. Ahora mismo no funciona ningún proxy: vuelva a buscarlos o a comprobarlos.
- **El programa no consigue conectarse.** Compare la dirección, el puerto, el usuario y la contraseña con los que muestra la aplicación, y compruebe si **Pasarela** está activada. Pruebe el otro tipo: HTTP o SOCKS5.
- **Unos sitios se abren y otros no.** Un proxy puede abrir un sitio y estar bloqueado en otro. Compruebe los proxies con el sitio que necesita.
- **Su programa es un script.** Consulte ejemplos listos para [varios lenguajes](../automation/clients-other-languages.md) (en inglés) o [conéctelo a la API](api-mcp-n8n.es.md).
- **Los nombres de la izquierda son distintos.** Está activado el modo **Avanzado**. Púlselo arriba para volver a la vista sencilla que explica esta página.
- **Quiere volver a como estaba antes.** Desactive el proxy en los ajustes de su programa.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
