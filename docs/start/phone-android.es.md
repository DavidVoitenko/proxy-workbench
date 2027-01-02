---
layout: guide
lang: es
title: "Abra sitios bloqueados en un teléfono Android"
description: "Instale una aplicación y pulse un botón. No necesita ordenador ni cuenta."
entrance: open
order: 2
---

# Abra sitios bloqueados en un teléfono Android

[English](phone-android.md)

El teléfono tiene su propia aplicación gratuita, Workbench VPN. No necesita ordenador ni cuenta. Está pensada para teléfonos y [tabletas](tablet.es.md) con Android 8 o posterior.

**El botón que necesita: Conectar**

## Qué hacer

1. En el teléfono, abra la [página de descarga](https://proxyworkbench.com/download.es.html#android) y pulse el archivo de Android, `.apk`. Descárguelo solo desde ahí, nunca desde un chat. El archivo principal (`ARM64`) sirve para casi todos los teléfonos. ¿No se instala? Vea [qué hacer](#does-not-install).
2. Abra el archivo. Android le preguntará si permite que el navegador instale aplicaciones. Permítalo y pulse **Instalar**.
3. Abra **Workbench VPN**, pulse **Empezar** y luego **Conectar**. La aplicación le informa sobre los servidores de desconocidos: pulse **Entendido, conectar**. Si no quiere que sus sitios pasen por ellos, pulse **Sin servidores de otras personas** en su lugar.
4. Android le avisará de que la aplicación puede supervisar su tráfico. Lo indica con todas las aplicaciones VPN, porque todo el tráfico pasa por ella. El dueño de un servidor gratuito puede ver qué sitios abre. Si le parece bien, acepte.
5. Cuando aparezca **Conectado**, abra el sitio que antes no se abría.

<img src="../assets/screenshots/open/android-on.webp" alt="Workbench VPN en un teléfono: conectado, país y velocidad" width="260">

**Tenga en cuenta.** Los servidores gratuitos pertenecen a desconocidos, y sus dueños pueden ver qué sitios abre. Puede usarlos para visitar sitios y ver vídeos; es mejor no usarlos para contraseñas ni para el banco. Cuando la aplicación usa una opción sin servidor, su proveedor de internet sigue viendo qué sitios visita.

## Qué más puede hacer la aplicación

<p><img src="../assets/screenshots/open/android-countries.webp" alt="La página Países: El más rápido y la lista; las barras indican la velocidad de respuesta de cada país" width="260"> <img src="../assets/screenshots/open/android-own-proxy.webp" alt="La página Mi servidor o proxy con el botón Compruebe y conecte" width="260"></p>

- **Elegir otro país.** Pulse **Países** abajo y elija uno. Al principio está seleccionado **El más rápido**. [Más información](choose-country.es.md)
- **Para qué.** Pulse **Para qué: todo** debajo del país en la página principal y elija **Todo**, **Vídeo** (primero, los servidores más rápidos), **Llamadas** (una voz estable), **Juegos** (la respuesta más rápida) o **IA** (los servicios de **Para servicios de IA**). La aplicación compara varios servidores. Con datos móviles, la prueba de velocidad de vídeo, de 1 MB como máximo por servidor, espera a que pulse para iniciarse. Su elección se mantiene cuando la aplicación cambia de servidor. Si no hay ninguno adecuado, conecta como siempre y se lo indica.
- **¿Es bueno este servidor?** Pulse **Más → Velocidad y dirección** y luego **Comprobar**. [Qué significan las palabras](check-connection.es.md)
- **Qué se abre con este servidor.** Pulse **Más** y luego **Qué se abre**. La aplicación comprueba YouTube, Telegram, Instagram, servicios de IA y otros. Pulse uno de los que no se abran para buscar un servidor que sí lo abra.
- **Protección.** Pulse **Más** y luego **Protección**. Elija **Estándar** (un servidor), **Sellada** (un servidor con Cloudflare WARP detrás, para que el dueño del servidor no vea los sitios que visita y Cloudflare no vea su dirección) o **Doble** (dos servidores en dos países). [Más información](../vpn/double-protection.md)
- **Redes donde solo se abren los sitios permitidos.** Pulse **Más** y luego **Redes restringidas**. Verá si está en una de estas redes y si la reserva de servidores está lista. [Más información](allowed-sites-only.es.md)
- **Compartir la VPN con un televisor o una consola.** Mientras esté conectado a través de un servidor, pulse **Compartir la VPN con un televisor** en la página principal (o **Más** y luego **Compartir la VPN**) para compartir la VPN del teléfono por Wi-Fi o por su punto de acceso con una PlayStation, una Switch, un portátil, una tableta o un televisor con menú de proxy. [Por qué un punto de acceso normal omite la VPN](android-hotspot-vpn.es.md) · [Más información](tv-console-router.es.md)
- **Dejar el banco fuera.** Pulse **Más** y después **Aplicaciones que usan la VPN**; desactive el banco en la lista. Están todas las aplicaciones del teléfono y el buscador las encuentra por nombre.
- **Android Auto, mensajes, llamadas por Wi-Fi y pagos.** Suelen fallar con una VPN activa. Tras conectarse, la página principal pregunta una vez si quiere dejarlos fuera de la VPN: pulse **Dejar fuera de la VPN**. Con **Solo los bloqueados** quedan fuera automáticamente. [Qué exactamente y cuándo](../phone/phone-extras.md#android-auto-messages-and-wi-fi-calls)
- **Juegos y llamadas.** Pulse **Más** y luego **Juegos y llamadas**. Verá el tiempo de respuesta del servidor y los paquetes perdidos para llamadas y juegos, podrá buscar un servidor con menos demora y menos pérdidas, y hacer que solo un juego elegido use la VPN. Una VPN rara vez reduce la latencia; ayuda cuando un juego o sus servidores están bloqueados.
- **Su propio proxy.** Pulse **Más** y después **Mi servidor o proxy**. Pegue la línea del vendedor y pulse **Compruebe y conecte**. [Más información](own-proxy.es.md)
- **ChatGPT y otros servicios de IA.** Pulse **Más** y después **Para servicios de IA**. Elija los que necesita; la aplicación busca un servidor que los acepte. [Más información](ai-services.es.md)
- **Activar la conexión automáticamente.** Pulse **Más** y después **Activar automáticamente**. La página muestra tres pasos en los ajustes de Android.
- **Activar la conexión en una red Wi-Fi ajena.** En **Más → Activar automáticamente → Activar en redes Wi-Fi ajenas** (desactivado de forma predeterminada), la VPN se conecta sola en todas las redes Wi-Fi que no estén marcadas como **Esta es mi red de casa**, usando el último país, la última protección y los últimos sitios elegidos. Las redes móviles tienen su propio interruptor. Las redes se reconocen sin permiso de ubicación ni nombres de Wi-Fi, así que vuelva a marcar **Esta es mi red de casa** si cambia de router. Si desactiva la VPN manualmente, permanecerá desactivada hasta que cambie de red. Una red Wi-Fi con una página de inicio de sesión espera hasta que inicie sesión. Con la aplicación cerrada, la VPN siempre activa de Android es más fiable; si no hay límites de batería, también puede iniciarse en segundo plano. Si Android lo impide, aparece una notificación con un único botón **Conectar**.
- **Pausar y desactivar automáticamente.** Mientras esté conectado, pulse **Pausa** para desactivar la VPN durante 5 minutos, 15 minutos o 1 hora y volver a activarla automáticamente, o elija **Desactivar en una hora**.
- **Botones en la notificación.** Mientras esté conectado, la notificación incluye **Desconectar**, **Otro servidor** y **Pausa** (15 minutos). En un teléfono bloqueado, **Desconectar** y **Pausa** requieren su PIN o huella digital (Android 12 y posteriores).
- **Botón en la pantalla de inicio.** Añada el botón 2x1 desde **Más → Activar automáticamente → Añadir botón a la pantalla de inicio** para ver el estado y activar o desactivar la VPN.
- **Países recientes.** En la página principal, pulse una de las banderas de los tres últimos países para conectarse allí. Manténgala pulsada para quitarla.
- **Compartir la aplicación con alguien cercano.** Pulse **Más** y después **Compartir la aplicación**. El otro teléfono necesita internet para usar el código. Sin internet, pulse en la misma página **¿No puedes abrir GitHub?** y después pulse **Compartir por Wi-Fi** o **Enviar como archivo**.
- **Pasar a otro teléfono.** Pulse **Más** y luego **Pasar a otro teléfono** (o **Ya tengo esta aplicación** en la primera página de una instalación nueva). Consulte la sección siguiente.
- **Ocultar siempre su dirección.** Pulse **Más → Para usuarios con experiencia → Sitios que usan la VPN** y active **Ocultar siempre mi dirección**. Así, los sitios solo se abren a través de un servidor. Si Android cierra la aplicación por su cuenta, volverán a ver su dirección. **Bloquear conexiones sin VPN** en los ajustes de VPN de Android lo impide.
- **¿Todo está bien?** Pulse **Más → Ayuda → ¿Todo está bien?** para comprobar el teléfono, la red y la aplicación con un solo toque y copiar un informe sin datos personales. [Más información](it-does-not-work.es.md#todo-está-bien)
- **Obtener nuevas versiones.** La aplicación se actualiza sola. A veces Android le pide confirmación. Encontrará todo lo relacionado en **Más → Para usuarios con experiencia → Actualización** (y en **Más → Actualización** cuando haya una actualización lista).
- **Proxies gratis para otra aplicación.** Pulse **Más** y después **Proxies gratis**. [Más información](find-free-proxies.es.md#en-un-teléfono-android)
- **Una aplicación discreta.** En **Más → Una aplicación discreta** puede elegir un icono y un nombre neutros para la pantalla de inicio (Calculadora, Notas, Tiempo o Reloj), activar un bloqueo con el PIN, patrón, huella o cara del teléfono, o pulsar **Borrar todo** para eliminar los datos guardados y cerrar la aplicación. Android seguirá mostrando el nombre real en sus ajustes, el icono de VPN en la barra de estado mientras esté conectada y el aviso del sistema que Android exige.
- **Su idioma.** La aplicación está en 24 idiomas y sigue el del teléfono. **Más → Idioma y tema** solo cambia el de la aplicación.

**Después de instalarla.** Quite el permiso del paso 2: en los ajustes del teléfono, busque «aplicaciones desconocidas», elija su navegador y desactive ese permiso.

**Qué puede hacer la aplicación.** Cámara: solo para escanear un código, y Android pregunta antes. Bloqueo del teléfono: solo cuando activa el bloqueo de la aplicación. Instalar aplicaciones: solo sus propias actualizaciones. No pide acceso a contactos, ubicación, archivos ni mensajes.

Abra **Más → Teléfono → Ajustes del teléfono**. Aquí puede desactivar cada opción.

- **Vista simple** deja un solo botón grande. Pulse **Todas las funciones** para volver.
- **Recordar un servidor para cada red** prueba primero el último servidor que funcionó. Al desactivarla, se borran las opciones guardadas.
- En **En ruta**, revise la lista antes de permitir **Mapas y música fuera de la VPN**. Estas aplicaciones ven su IP. Deje el interruptor desactivado para mantener sus reglas habituales. La protección más fuerte tiene prioridad.
- **Ahorrar datos móviles** pospone las actualizaciones automáticas hasta que haya Wi-Fi. Pulse **Actualizar listas de servidores ahora** para comprobarlas al momento.
- Para Tasker, primero autorice el acceso VPN en Android, luego active **Permitir que Tasker controle la VPN** y copie el código antes de salir de la pantalla. Desactive la opción para retirar el acceso.

## Pasar a otro teléfono

En un solo paso puede transferir sus servidores con sus nombres, el país elegido y el nivel de protección, los servidores marcados y ocultos, las reglas de aplicaciones y sitios, la rotación, el idioma y el tema. Las listas públicas, los resultados de comprobaciones, los registros y los registros de dispositivos (incluido Cloudflare) se quedan en el teléfono antiguo.

1. En el teléfono antiguo, abra **Más → Pasar a otro teléfono** (también está en **Más → Ayuda**), pulse **Enviar desde este teléfono** y elija **Código en pantalla**, **Archivo** o **Por Wi-Fi sin internet**. La aplicación genera una frase de un solo uso y solo la muestra una vez.
2. En el teléfono nuevo, pulse **Ya tengo esta aplicación** en la primera página (o abra **Más → Pasar a otro teléfono → Pasar a este teléfono**); después, escanee el código o abra el archivo e introduzca la frase.
3. Lea qué se transferirá y elija **Sustituir todo en este teléfono** o **Añadir a lo que ya hay**. La conexión no se activa sola después de la transferencia.

No envíe nunca el archivo junto con su frase. Una versión antigua de la aplicación del teléfono rechaza con un aviso los códigos de transferencia más recientes. También puede abrir el mismo archivo `.pwopen` en el programa del ordenador: importa sus propios servidores y omite los ajustes del teléfono sin mostrar ningún error.

<a id="does-not-install"></a>

## El archivo no se instala

Fíjese en lo que dice el teléfono.

- **«No se ha podido analizar el paquete».** Lo más habitual es que el teléfono sea demasiado antiguo. Abra **Ajustes** y luego **Información del teléfono**: hace falta Android 8 o posterior. En una versión anterior la aplicación no funcionará, pero el teléfono puede [conectarse a través de un ordenador](tv-console-router.es.md). Si la versión de Android es correcta, la descarga está incompleta: borre el archivo y descárguelo otra vez.
- **«La aplicación no se ha instalado porque no es compatible con tu teléfono».** Ese no es el archivo correcto. En la [página de descarga](https://proxyworkbench.com/download.es.html#android) pulse el botón grande: ese archivo sirve para casi todos los teléfonos. Si tampoco se instala y el teléfono es antiguo o es una TV Box, abra los otros archivos de abajo y elija `ARMv7`. Para un Chromebook o un emulador hace falta `x86-64`.
- **«La aplicación no se ha instalado debido a un conflicto con un paquete».** El teléfono ya tiene Workbench VPN de otro sitio. Desinstálelo e instale el archivo de nuestra página.
- **Un teléfono Samsung no deja instalar ni actualizar.** Su protección Auto Blocker lo impide. Abra **Ajustes**, luego **Seguridad y privacidad** y después **Auto Blocker**. Desactívela, instale la aplicación y vuelva a activarla.
- **El teléfono dice que esta fuente no puede instalar aplicaciones.** Pulse **Ajustes** en ese mensaje y permita que el navegador instale aplicaciones. Después retire el permiso.
- **El teléfono le hace esperar o bloquea una aplicación de fuera de la tienda.** Puede [instalar en el teléfono por cable](#by-cable) desde Proxy Workbench en un ordenador por USB.
- **No hay espacio suficiente.** Libere al menos 200 MB.

¿Nada ha funcionado? [Escríbanos](https://github.com/DavidVoitenko/proxy-workbench/issues/new/choose): indique el modelo del teléfono, la versión de Android y el texto que aparece en pantalla.

<a id="by-cable"></a>

## Instalar en el teléfono por cable

Google introdujo [Android Developer Verification](https://developer.android.com/developer-verification) (despliegue inicial en 2026 en regiones seleccionadas y ampliación global en 2027). Cuando Android pida verificar un `.apk` de fuera de Google Play, tiene dos opciones:

1. Si Android ofrece el flujo de instalación avanzado para aplicaciones no verificadas, complete la configuración única en Opciones para desarrolladores (incluido su periodo de espera) e instale el `.apk` desde nuestra página de descarga. Compruebe siempre allí el SHA-256 y no desactive nunca las alertas de malware.
2. Para instalar por cable USB desde un ordenador sin ese periodo de espera, siga los pasos siguientes. Google mantiene disponible la instalación por USB con `adb` como antes.

En Proxy Workbench en su ordenador, abra **Todas las opciones y ajustes → Conectar un teléfono, televisor, consola o router → Teléfono Android** y pulse **Instalar en el teléfono por cable**. La tarjeta observa el teléfono y muestra en qué paso está.

1. **Conecte el teléfono con el cable.** Use un cable USB con datos, no solo de carga.
2. **Active la depuración por USB.**
   - **Android:** **Ajustes → Información del teléfono** → toque **Número de compilación** 7 veces → vuelva a **Ajustes → Sistema → Opciones para desarrolladores** → active **Depuración por USB**.
   - **Samsung:** **Ajustes → Información del teléfono → Información de software** → toque **Número de compilación** 7 veces, luego **Opciones para desarrolladores → Depuración por USB** (si Samsung bloquea la instalación, desactive el **Bloqueador automático / Auto Blocker** en **Seguridad y privacidad**).
   - **Xiaomi:** **Ajustes → Información del teléfono** → toque **Versión del SO** 7 veces, luego **Ajustes adicionales → Opciones para desarrolladores** → active **Depuración por USB** e **Instalar vía USB**.
3. **Permita este ordenador en el teléfono.** Desbloquee la pantalla del teléfono y toque **Permitir** cuando pregunte por la depuración por USB.
4. **Pulse «Instalar».** El programa pregunta al teléfono el tipo de procesador, descarga el APK de la versión correspondiente solo después de que pulse el botón y comprueba tanto el SHA-256 como el certificado de firma del proyecto.

Si el ordenador no tiene Android Platform Tools (`adb`), la tarjeta muestra el enlace oficial de Google ([developer.android.com/tools/releases/platform-tools](https://developer.android.com/tools/releases/platform-tools)). Descargue el ZIP, descomprímalo en su carpeta **Descargas** (`Downloads`) para que `platform-tools` quede dentro y pulse **Revisar de nuevo** (o ponga `platform-tools` en la carpeta estándar del SDK de Android: `%USERPROFILE%\AppData\Local\Android\Sdk\` en Windows, `~/Library/Android/sdk/` en macOS, `~/Android/Sdk/` en Linux). El programa nunca descarga `adb` en silencio.

El teléfono necesita Android 8 o posterior. Si ya está instalada la misma versión o una más nueva, la tarjeta lo indica. Nunca se elimina automáticamente una copia firmada por otra persona. Cuando la aplicación se instale y se abra en el teléfono, vuelva a desactivar **Depuración por USB** en **Opciones para desarrolladores**.

## Si no ha funcionado

- **El teléfono avisa sobre el archivo.** «Desarrollador desconocido» es normal en una aplicación que no viene de la tienda. Si el teléfono indica que hay un virus o que la aplicación es peligrosa, deténgase y no desactive la protección.
- **«Aún sin conexión».** Pulse **Volver a intentarlo**. Si aparece el botón **Elegir otra red**, pruebe esa opción.
- **Un sitio no se abre.** Pulse **Más** y después **¿No se abre un sitio?**. Escriba su dirección.
- **Hay otra VPN activada.** Android solo permite una. Desactive la otra.
- **Android Auto no arranca o no llegan chats RCS ni llamadas por Wi-Fi.** Pulse **Más**, luego **Aplicaciones que usan la VPN** y desactive **Android Auto** o **SMS, chats RCS y llamadas por Wi-Fi** encima de la lista. [Más información](../phone/phone-extras.md#android-auto-messages-and-wi-fi-calls)
- **PayPal, eBay o un banco piden más comprobaciones o bloquean la cuenta.** No inicie sesión allí a través de un servidor gratuito. Active [**Bancos, pagos y cuentas de vendedor**](../phone/phone-extras.md#banks-payments-and-seller-accounts) para que estos sitios queden fuera.
- **Falta una aplicación en la lista.** Active **Mostrar aplicaciones del sistema** encima de la lista o escriba el nombre. [Más información](../phone/phone-extras.md#an-app-is-not-in-the-list)
- **Solo se abren algunos sitios, como los bancos.** Lea [Solo se abren los sitios permitidos](allowed-sites-only.es.md).

## Para usuarios con experiencia

- **Cambiar la dirección automáticamente.** En **Más → Para usuarios con experiencia → Cambiar la dirección automáticamente**, elija cada 10, 30 o 60 minutos. La aplicación busca otro servidor mientras mantiene la conexión y solo cambia si funciona.
- **Su propio servidor.** El campo de **Más → Mi servidor o proxy** también admite enlaces, por ejemplo `vless://…`. [Su propio servidor](i-have-a-key.es.md)
- **Sus servidores del ordenador.** En el ordenador, pulse **Todas las opciones y ajustes** y después **Conectar un teléfono, televisor, consola o router**; elija **Android** y enfoque el código con la cámara: así se instala la aplicación. Pulse **La aplicación está instalada**. Escanee el siguiente código, el de sus servidores, desde la propia aplicación: **Más → Mi servidor o proxy → Escanear un código QR**.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
