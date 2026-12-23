---
layout: guide
lang: es
title: "Una sola dirección para mi programa"
description: "Ponga una sola dirección en su programa, y la aplicación irá cambiando los proxies que hay detrás."
entrance: proxies
order: 14
---

# Una sola dirección para mi programa

[English](one-address.md)

No tiene que cambiar de proxy a mano. Ponga una dirección en su programa, una sola vez. Cada conexión nueva pasa por el siguiente proxy que funciona, y la aplicación se salta los que fallan.

Primero [encuentre proxies gratis](find-free-proxies.es.md) o [compruebe su propia lista](check-my-list.es.md): la aplicación necesita al menos uno que funcione.

> **No ponga esta dirección en el navegador que usa a diario.** Los proxies gratis son de desconocidos. No abra nunca a través de ellos su correo, su banco ni las páginas del Estado.

**El botón que necesita: Copiar dirección**

## Qué hacer

1. Abra Proxy Workbench y elija **Pasarela rotativa** a la izquierda. Arriba verá **En línea** y una dirección, normalmente `127.0.0.1:8899`.
2. ¿Dice **Sin conexión**? Pulse **Iniciar el proxy rotatorio**.
3. Pulse **Copiar dirección**.
4. Abra los ajustes de proxy de su programa. Elija el tipo **SOCKS5** o **HTTP**. Escriba `127.0.0.1` como dirección y `8899` como puerto, o lo que muestre la aplicación.
5. En ese programa, abra cualquier página que muestre su dirección IP. No debería ser la suya.

![La página Pasarela rotativa antes de empezar, con el botón Iniciar el proxy rotatorio](../assets/screenshots/gateway-dark.png)

No cierre Proxy Workbench mientras su programa trabaja. La página del navegador sí puede cerrarla. Esta dirección solo se puede usar desde este ordenador.

## Si no ha funcionado

- **«Proxys en el pool» muestra 0.** Ahora mismo no funciona ningún proxy. Repita la búsqueda o la comprobación.
- **El programa no consigue conectarse.** Compare la dirección y el puerto con los que muestra la aplicación. Pruebe el otro tipo, HTTP o SOCKS5.
- **Unos sitios se abren y otros no.** Un proxy que abre un sitio puede estar bloqueado en otro. Compruebe los proxies con el sitio que necesita.
- **Su programa es un script.** Vea ejemplos listos para [varios lenguajes](../clients-other-languages.md) (en inglés) o [conéctelo a la API](api-mcp-n8n.es.md).
- **Quiere volver a como estaba antes.** Desactive el proxy en los ajustes de su programa.

¿No ha funcionado? Pregunte a una IA o escriba a la [ayuda del proyecto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
