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

No tiene que cambiar los proxies a mano. Introduzca una dirección en su programa, solo una vez. Cada conexión nueva pasa por el siguiente proxy que funciona, y la aplicación se salta los que fallan.

Primero [encuentre proxies gratis](find-free-proxies.es.md) o [compruebe su propia lista](check-my-list.es.md): la aplicación necesita al menos uno que funcione.

**El botón que necesita: Copiar dirección**

## Qué hacer

1. Abra Proxy Workbench y elija **Pasarela rotativa** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://davidvoitenko.github.io/proxy-workbench/download.es.html) y [ábrala de forma segura](../download-warnings.md#if-your-system-warns-about-a-download). Arriba verá **En línea** y una dirección, normalmente `127.0.0.1:8899`.
2. ¿Aparece **Sin conexión**? Pulse **Iniciar el proxy rotatorio**.
3. Pulse **Copiar dirección**.
4. Abra los ajustes de proxy de su programa y elija **SOCKS5** o **HTTP**.
5. Escriba `127.0.0.1` como dirección y `8899` como puerto, o los valores que muestra la aplicación. Si su programa pide un nombre de usuario y una contraseña, cópielos de esa misma página.
6. En ese programa, abra una página que muestre su dirección IP. La dirección no debería ser la suya.

![La página Pasarela rotativa antes de iniciarla, con el botón Iniciar el proxy rotatorio](../assets/screenshots/gateway-dark.png)

Deje Proxy Workbench abierto mientras usa su programa. Puede cerrar la página en el navegador. Esta dirección solo está disponible desde este ordenador.

**Tenga en cuenta.** Otras personas mantienen los proxies gratuitos. No configure esta dirección en el navegador que usa a diario ni abra su correo o el banco a través de ella.

## Si necesita algo más

- **Otra dirección si un sitio la rechaza, o cada pocos minutos.** Consulte [Cambiar la salida automáticamente](../exit-rotation.md) (en inglés).
- **Mantener la misma dirección durante un tiempo.** Ponga un nombre de sesión en el usuario. Consulte [el manual](../manual.en.md#gateway) (en inglés).
- **Un puerto para cada país o tarea.** Consulte [Puertos de grupo](../group-ports.md) (en inglés).
- **Añadir también proxies propios y de pago.** Añádalos en [Mis proxies](../personal.md) (en inglés) y actívelos [en esos mismos ajustes](../exit-rotation.md) (en inglés).

## Si no ha funcionado

- **«Proxies en el grupo» muestra 0.** Ahora mismo no funciona ningún proxy. Vuelva a buscarlos o a comprobarlos.
- **El programa no consigue conectarse.** Compare la dirección y el puerto con los que muestra la aplicación. Pruebe el otro tipo: HTTP o SOCKS5.
- **Unos sitios se abren y otros no.** Un proxy puede abrir un sitio y estar bloqueado en otro. Compruebe los proxies con el sitio que necesita.
- **Su programa es un script.** Consulte ejemplos listos para [varios lenguajes](../clients-other-languages.md) (en inglés) o [conéctelo a la API](api-mcp-n8n.es.md).
- **Quiere volver a como estaba antes.** Desactive el proxy en los ajustes de su programa.
