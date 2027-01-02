---
layout: guide
lang: es
title: "Conecte un iPhone: tres maneras"
description: "Use sing-box, conéctese a su propio servidor IKEv2 o configure la red wifi de casa en un solo perfil."
entrance: open
order: 3
---

# Conecte un iPhone: tres maneras

[English](phone-iphone.md)

En Proxy Workbench, abra **Teléfono y otros dispositivos → iPhone y Apple TV** para configurar un iPhone o un iPad. Para sing-box solo necesita acceso a internet. Para transferir un perfil privado, conecte ambos dispositivos a la misma red doméstica. No hace falta una suscripción de pago de Apple Developer.

¿No tiene ordenador? [Configure una VPN gratis en un iPhone sin ordenador](iphone-without-computer.es.md). ¿No sabe qué opción le sirve? [Responda a tres preguntas breves](iphone.es.md).

**Primero, en el ordenador:** abra Proxy Workbench, elija **Internet**, pulse **Todas las opciones y ajustes** y después **Conectar un teléfono, televisor, consola o router** y **iPhone y Apple TV**. ¿Aún no tiene la aplicación? [Descárguela](https://proxyworkbench.com/download.es.html) y [ábrala de forma segura](../program/download-warnings.md#if-your-system-warns-about-a-download).

| | Qué necesita | Funciona fuera de casa |
| --- | --- | --- |
| [sing-box](#1-con-servidores-gratuitos) | Una aplicación gratuita | Sí, la lista se actualiza por internet |
| [VPN integrada](iphone-built-in-vpn.es.md) | Su servidor IKEv2 | Sí |
| [Red wifi de casa](#2-sin-aplicaciones-con-esta-red-wi-fi) | Un ordenador que permanezca encendido | No |
| [Con mi propio proxy](#3-con-mi-propio-proxy) | Un proxy que haya comprado | Sí |

## 1. Con servidores gratuitos

Elija sing-box. Instale la [aplicación gratuita](https://apps.apple.com/app/sing-box-mt/id6785326793), ábrala, pulse **Install Network Extension**, luego **Permitir**, e introduzca el código del iPhone. Después elija **Nuevo perfil** → **Escanear código QR**, escanee el código en el ordenador y pulse **Create**. La actualización automática ya está activada. Pulse ▶︎ para iniciar la VPN. La aplicación Cámara del iPhone también puede leer este código. Si el escáner no está disponible, [añada el perfil desde el teléfono](iphone-auto-switch.es.md). El [perfil cambia de servidor automáticamente](iphone-auto-switch.es.md) y se actualiza incluso lejos del ordenador.

En un Mac con macOS 13 o posterior, instale [sing-box for macOS](https://sing-box.sagernet.org/en/docs/clients/apple/). Pulse **Copiar enlace** en Proxy Workbench. Cree un perfil de tipo «Remote» en sing-box, pegue el enlace, guárdelo y active la VPN. Puede transferir el perfil al [Apple TV](apple-tv.es.md) desde un iPhone o un iPad.

Si tiene [su propio servidor IKEv2](iphone-built-in-vpn.es.md), elija **VPN integrada**. Una vez que instale el perfil, podrá conectarse sin ordenador ni aplicaciones adicionales. [Configure un inicio rápido con Atajos](iphone-auto-vpn.es.md).

### Una lista desde este ordenador para otra aplicación

1. En el ordenador, elija **Con servidores gratuitos** y pulse **Buscar servidores y mostrar el código**. El ordenador busca servidores gratuitos, los comprueba y muestra un código.
2. Apunte la cámara del iPhone al código y abra la página. Safari le avisará de que la conexión no es privada. Es normal, porque la página está en su ordenador: pulse **Mostrar detalles** y después **visitar este sitio web**.
3. La página se rellena sola. Si le pide un código, escriba el que muestra el ordenador y pulse **Recibir**.
4. Pulse **Instalar**, junto al nombre de la aplicación, y descárguela del App Store.
5. Vuelva a la página y pulse **Añadir a**, junto al mismo nombre.
6. En esa aplicación, active la conexión. El iPhone le preguntará si permite configurar una VPN; pulse **Permitir**.
7. Abra el sitio que antes no se abría.

<img src="../assets/screenshots/open/phone-qr.webp" alt="El ordenador muestra un código para el iPhone" width="440">

La lista del teléfono se actualiza mientras el ordenador está encendido y ambos siguen conectados a la misma red Wi-Fi. Fuera de casa, el teléfono conserva la última lista, pero los servidores gratuitos dejan de funcionar pronto.

Los servidores son de desconocidos, que pueden ver qué sitios abre. No escriba contraseñas ni entre en su banco a través de ellos.

## 2. Sin aplicaciones, con esta red Wi-Fi

### Instalar un solo perfil

1. Conecte el ordenador a través de un servidor para todos los sitios. Use este método únicamente en su propia red. Conecte el iPhone o iPad a la misma red wifi de casa. Elija **Red wifi de casa** en la ventana.
2. Escriba el nombre exacto de la red y la contraseña WPA2 o WPA3. Pulse **Mostrar código QR**. El perfil incluye la contraseña. Proxy Workbench no la guarda en el ordenador.
3. Use la cámara para abrir el código en Safari. No comparta el código, porque da acceso a la contraseña. El enlace permite una sola descarga en un plazo de cinco minutos. Si Safari muestra un aviso sobre el certificado, compare la dirección y la huella digital SHA-256 con las de la pantalla del ordenador. Cancele si son distintas o si no puede comprobarlas.
4. Permita la descarga. En un plazo de ocho minutos, vaya a Ajustes → Perfil descargado, compruebe el nombre de la red y pulse Instalar. En los ajustes de Wi-Fi, compruebe que Configurar proxy indique Automático. Abra un sitio en Safari. Para ver la lista de dispositivos en el ordenador, cierre y vuelva a abrir **Teléfono y otros dispositivos**.

Cuando el ordenador está apagado, los sitios en Safari suelen quedarse cargando o mostrar un error. Puede marcar la casilla para permitir el acceso directo si falla el proxy; en ese caso, los sitios podrán ver su dirección. Este permiso permanece en el dispositivo aunque cambie la protección en el ordenador más adelante. Para revocarlo, instale un perfil nuevo con la casilla desmarcada. Las aplicaciones que ignoran el proxy del sistema siguen conectándose directamente: use una VPN para ellas.

Pulse **Cancelar descarga** para anular el enlace antes de la descarga. Para deshacer la configuración después de instalarla, elimine el perfil en Ajustes → General → VPN y gestión de dispositivos. Es posible que deba volver a conectarse a la red Wi-Fi. **Dejar de compartir con todos los dispositivos** en el ordenador detiene el uso compartido, pero deja instalado el perfil en el dispositivo. Si cambia la dirección del ordenador o del teléfono, genere un código nuevo.

### Configurar manualmente con acceso directo si falla

1. En el ordenador, pulse **Conectar** y espere a que aparezca **Está conectado**.
2. Elija **Sin aplicaciones, por esta Wi‑Fi**. Aparecerá un código.
3. Escanéelo con el iPhone y pulse **Copiar la dirección** en la página.
4. En el iPhone, abra **Ajustes → Wi-Fi** y pulse la «i» junto a su red.
5. Abajo del todo, abra **Configurar proxy**, elija **Automático**, pegue la dirección en **URL** y pulse **Guardar**.
6. Vuelva a la página y pulse **Comprobar**.

Funciona con Safari y la mayoría de las aplicaciones. Las llamadas, los juegos, el correo y algunos servicios de mensajería no pasan por el ordenador. Telegram tiene su propio botón en la misma página. Funciona hasta que desactive la conexión compartida en el ordenador, en un máximo de ocho dispositivos a la vez: pulse **Otro teléfono** para añadir el siguiente. Si el ordenador está apagado o lleva sin conexión aproximadamente un minuto y medio, el iPhone no se lo avisa: se conecta directamente a internet y los sitios ven su dirección real. Cuando vuelva la conexión, la misma dirección volverá a funcionar. Solo necesita un código nuevo y una dirección nueva si el router le ha dado otra dirección al ordenador.

**Cuando termine,** elija **Desactivada** en el mismo sitio. De lo contrario, cuando el ordenador esté apagado, los sitios tardarán mucho en abrirse, no se abrirán o se abrirán directamente y verán su dirección real.

## 3. Con mi propio proxy

1. En el ordenador, [añada su proxy](own-proxy.es.md) y conéctese.
2. Pulse **Todas las opciones y ajustes** y después **Conectar un teléfono, televisor, consola o router**, **iPhone y Apple TV** y **Con mi servidor**. Aparecerá un código.
3. En el iPhone, siga los pasos 2 a 7 del apartado «Una lista desde este ordenador para otra aplicación».

Después, el teléfono funcionará sin el ordenador. El código da acceso a su proxy; no se lo enseñe a desconocidos. También puede pasar al teléfono un enlace de [su propio servidor](i-have-a-key.es.md) de la misma manera.

## Si no ha funcionado

- **La página no se abre en el teléfono.** Compruebe que está conectado a la misma red Wi-Fi. A menudo, una red para invitados separa los dispositivos.
- **El App Store no tiene la aplicación.** La selección depende del país de su cuenta. Pulse **Elegir otra aplicación** en el ordenador.
- **La aplicación le pide dinero enseguida.** Compare el nombre del desarrollador con el de la página: algunas se hacen pasar por otras. Otras aplicaciones legítimas también son de pago; elija otra.
- **El teléfono está conectado, pero los sitios no se abren.** Muestre el código de nuevo y pase una lista actualizada, o use la segunda opción.
- **Su propio proxy no es compatible.** El ordenador se lo indicará y explicará el motivo. Pulse **Elegir otra aplicación**.
- **No tiene ordenador.** Use la [guía para configurar una VPN gratis sin ordenador](iphone-without-computer.es.md). Para la tercera opción con su propio proxy, le basta con usar una vez el ordenador de alguien cercano.

Otras personas crean estas aplicaciones y este proyecto no las controla.

Vea también: [DNS cifrado en un archivo y proxy en Wi-Fi](iphone-dns-proxy.es.md) · [cinco aplicaciones gratuitas sin ordenador](iphone-apps.es.md).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
