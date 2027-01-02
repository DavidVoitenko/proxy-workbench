---
layout: guide
lang: es
title: "Compruebe la velocidad y la dirección"
description: "Con un botón verá la velocidad del servidor, qué dirección ven los sitios y si algo se sale de la VPN."
entrance: open
order: 13
---

# Compruebe la velocidad y la dirección

[English](check-connection.md)

¿Ya está conectado y quiere saber si el servidor es bueno? Con un botón obtendrá respuesta a tres preguntas: si va rápido, si los sitios aceptan su dirección y si algo se sale de la VPN.

**El botón que necesita: Velocidad y limpieza**

## Comprobar la conexión en este navegador

Abra [¿VPN activa?](https://proxyworkbench.com/vpn-check.es.html). El botón **Run deeper check** es opcional. Comprueba el DNS mediante bash.ws, WebRTC mediante Cloudflare STUN y su dirección visible mediante Cloudflare. Esos servicios ven la dirección usada para la prueba. Cierre la página para terminar. El resultado del navegador no puede confirmar cómo se conecta otra aplicación.

En el ordenador, **Por la dirección de salida** significa que la aplicación comprobó la dirección que ven los sitios. **De la lista** y **Por el nombre o dirección del servidor** son solo pistas. Fíjese en la hora de la comprobación. **Aún sin comprobar** significa que no hay ninguna medición.

## En un ordenador

1. Abra Proxy Workbench y elija **Internet** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://proxyworkbench.com/download.es.html) y [ábrala con seguridad](../program/download-warnings.md#if-your-system-warns-about-a-download). Pulse **Conectar**.
2. Pulse **Velocidad y limpieza**. Aparecerán tres tarjetas una tras otra, normalmente en menos de medio minuto.
3. ¿Sale mal una tarjeta? Pulse **Otro servidor** dentro de ella. La aplicación pasa al siguiente y vuelve a comprobarlo.

<img src="../assets/screenshots/open/speed-check.es.webp" alt="Tres tarjetas: velocidad, dirección limpia y fugas" width="440">

## En un teléfono Android

1. En [Workbench VPN](phone-android.es.md), espere a que aparezca **Conectado** y pulse **Más** y **Velocidad y dirección**. La tarjeta con el tráfico de la página principal abre la misma página.
2. Pulse **Comprobar**. Tarda alrededor de medio minuto y usa hasta 25 MB. Si está con datos móviles, la aplicación le pregunta antes.
3. ¿El resultado es malo? Pulse **Otro servidor** y elija otro país o servidor.

## Qué significan los resultados

- **Velocidad.** **Excelente** (en el ordenador) o **Rápida** (en Android) basta para ver vídeo en 4K; **Buena**, para vídeo en alta definición; **Lenta**, solo para páginas y mensajes.
- **Dirección limpia.** ¿La dirección del servidor aparece en listas negras? ¿Los sitios la reconocen como VPN? Con un servidor gratuito es frecuente: ChatGPT y las tiendas podrían pedirle que demuestre que no es un robot. Si aparece en listas negras, pruebe otro servidor.
- **Fugas.** ¿Los sitios pueden ver su dirección real pese a la VPN? Si aparece **Hay una fuga**, vuelva a conectarse. ¿Sigue igual? Pruebe otro servidor.
- **No se pudo averiguar, no está claro o no se ha comprobado.** No significa que el servidor falle: puede que un servicio no haya respondido o que dos servicios no coincidan. Vuelva a probar más tarde.

**Un detalle importante.** Una dirección limpia no convierte en honrada a una persona desconocida: no use servidores gratuitos para contraseñas ni para entrar en el banco. La aplicación pregunta por la dirección del servidor a servicios externos. Puede ver cuáles en la página [Privacidad](../privacy.md).

## Si no funciona

- **Todo va lento, con cualquier servidor.** Desconéctese y vuelva a comprobarlo. Así la aplicación mide su conexión habitual.
- **Un sitio no le deja entrar aunque la dirección esté limpia.** Puede que rechace todas las direcciones de centros de datos. [Su propio proxy](own-proxy.es.md) con una dirección residencial suele ayudar más.
- **Llamadas en el navegador.** La comprobación del teléfono no detecta fugas dentro del navegador. La del ordenador solo comprueba el navegador donde abre la página.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
