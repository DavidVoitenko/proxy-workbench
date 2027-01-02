---
layout: guide
lang: es
title: "Familia y amigos"
description: "Un enlace de servidor para la familia, una nueva dirección en un solo mensaje, límites de invitados en un teléfono y servidores encontrados compartidos entre un teléfono y un ordenador por la red wifi de casa."
entrance: open
order: 15.5
---

# Familia y amigos

[English](family.md)

El panel **Familia y amigos** reúne herramientas para ayudar a personas de confianza. En el ordenador, abra **Internet**, elija **Todas las opciones y ajustes** y pulse **Familia y amigos**. En Android, abra **Más** → **Ayuda** → **Familia y amigos**.

Nada pasa por un servidor del proyecto. Los enlaces llevan los datos del servidor dentro y siempre verá qué va a cambiar antes de añadir nada.

## Añadir un enlace de alguien de confianza

1. Pegue el enlace en el campo de entrada o pulse **Abrir archivo con el enlace** para elegir un archivo `.txt`.
2. Pulse **Ver qué va a cambiar**. La aplicación comprueba el enlace, omite los servidores que ya están guardados y no cambia sus ajustes de protección.
3. Revise la dirección y pulse **Añadir a mi lista**. La VPN no se conecta ni se activa sola.
4. ¿Ha cambiado de opinión? Desconecte la VPN si está activa y pulse **Deshacer lo añadido** en los 10 minutos siguientes. El servidor añadido se elimina de **Mis servidores**.

En un teléfono o tableta Android el orden es el mismo. Escanee el código o pegue el enlace, revise lo encontrado y pulse **Añadir y conectar**. Para deshacerlo, desconecte la VPN, abra **Familia y amigos** y pulse **Deshacer lo añadido**. Funciona durante 10 minutos mientras el sistema mantenga abierta la aplicación. Los servidores que añada después se conservan.

En un teléfono Android, siga [la guía de Android](phone-android.es.md). En un iPhone, siga [la guía de iPhone](phone-iphone.es.md). Si no tiene acceso a internet para descargar la aplicación, vea [cómo pasar la aplicación sin internet](without-internet.es.md).

## Compartir un servidor o enviar otro de reemplazo

Abra **Compartir un servidor o enviar otro de reemplazo** dentro de **Familia y amigos**:

- Para un servidor personal que pueda compartir, elíjalo en la lista y pulse **Crear un enlace y un código QR**. Puede usar **Copiar enlace** o **Guardar archivo**. Solo se admiten servidores cifrados con protocolos compatibles y direcciones públicas.
- Para un servidor doméstico compartido con claves y límites propios para cada persona, pulse primero **Compartir mi internet** (vea [cómo compartir su internet](help-relatives.es.md)). Vuelva a **Familia y amigos**, elija a un invitado de la lista y consulte o cambie sus límites con **Cambiar los límites de este invitado**. Cuando cambie su dirección de casa, envíe a todos [un solo mensaje con la nueva dirección](#cambiar-a-todos-a-una-nueva-dirección-con-un-solo-mensaje). No hace falta mandar invitaciones nuevas.
- ¿Se equivocó con los límites? **Recuperar los límites anteriores** funciona durante 10 minutos y restablece el plazo anterior. El tráfico consumido por el invitado sigue contando.

El enlace, el código QR y el archivo contienen la clave. Envíelos solo en privado.

## Cambiar a todos a una nueva dirección con un solo mensaje

La dirección o el puerto de casa pueden cambiar y entonces las invitaciones anteriores dejan de funcionar. No hace falta repartir invitaciones nuevas.

1. El dueño abre **Compartir un servidor o enviar otro de reemplazo** y pulsa **Crear un mensaje con la nueva dirección**. La opción de compartir internet tiene que estar activa en ese momento.
2. La aplicación muestra cuántos invitados pueden usar el mensaje y cuántos necesitan una invitación nueva. Puede enviar el texto, el código QR o el archivo a un chat compartido.
3. Cada invitado pega el mensaje completo en **Familia y amigos** y pulsa **Ver qué va a cambiar**. En Android se puede pegar o escanear. La aplicación muestra la nueva dirección.
4. Tras pulsar **Cambiar la dirección**, el servidor conserva su sitio en la lista, su nombre, el acceso y los límites. Si la VPN está activa, pasa a la nueva dirección. **Recuperar la dirección anterior** funciona durante 10 minutos.

El mensaje va firmado con la clave del servidor, así que nadie puede poner otra dirección. No contiene claves. Solo los invitados que siguen teniendo acceso pueden leer la dirección. Si quitó el acceso a alguien, no podrá abrir el mensaje nuevo. Un mensaje antiguo no restaura una dirección anterior.

Seguirá haciendo falta una invitación nueva si cambió el sitio de camuflaje o generó claves nuevas. Envíe un enlace nuevo a los invitados que usen otras aplicaciones, por ejemplo en un iPhone: solo Proxy Workbench y nuestra aplicación de Android entienden este mensaje. Si su casa tiene un nombre permanente en vez de una dirección, no hace falta cambiar nada.

## Ver a los invitados en un teléfono o tableta

1. En el ordenador, abra **Compartir un servidor o enviar otro de reemplazo** y pulse **Ver a los invitados en un teléfono o tableta**.
2. Conecte el teléfono o la tableta a la misma red wifi de casa y escanee el código con la cámara. Sirve cualquier dispositivo con navegador, incluidos un iPhone y un iPad. El navegador avisará sobre el certificado de este ordenador. Es normal.
3. La página muestra el nombre, el tráfico de hoy, el plazo y los límites de cada invitado. Puede cambiar los límites y recuperar los anteriores.

La página se abre para un solo dispositivo y durante 15 minutos. No contiene claves, enlaces ni sitios visitados. Para cerrarla antes, pulse **Terminar** en el teléfono o **Desactivar** en el ordenador.

## Pedir ayuda

1. Pulse **Pedir ayuda**. La aplicación crea un informe breve de estado solo con recuentos y una categoría de una lista fija. No incluye direcciones de servidores, nombres ni claves.
2. Lea el texto y envíelo usted mismo con **Copiar informe** o **Guardar archivo**.
3. Cuando la persona que le ayuda le envíe un enlace nuevo o un archivo `.txt`, péguelo o ábralo en el mismo panel, revise los cambios y confirme cada vez.

## Compartir por la red wifi de casa los servidores encontrados

Dos dispositivos suyos en la misma red wifi de casa pueden pasarse servidores públicos que hayan funcionado hoy. Funciona entre dos ordenadores, entre un ordenador y un teléfono Android o entre dos teléfonos. Abra **Familia y amigos** y busque **Compartir por la red wifi de casa los servidores encontrados**.

1. Ambos dispositivos deben permitir el uso de servidores públicos. Nunca se envían servidores personales. Esta transferencia va directamente por wifi, fuera de la VPN, y no está disponible cuando hay ajustes estrictos de protección activados.
2. En el dispositivo que tiene servidores públicos que funcionan, pulse **Compartir una vez**. El acceso queda abierto durante 5 minutos para un máximo de 8 servidores públicos que hayan superado una prueba en el último día.
3. Pase el código al otro dispositivo. Un teléfono lo escanea con la cámara. Para un ordenador, envíese el código a sí mismo desde el teléfono por cualquier chat y péguelo. Después pulse **Recibir una vez y ver la lista**. Cada código sirve una sola vez y la transferencia va cifrada.
4. Revise la vista previa y pulse **Añadir a mi lista** si quiere guardar los servidores. Para detenerlo antes, pulse **Desactivar** en el ordenador o **Dejar de compartir** en el teléfono Android.

Descubra qué pueden ver distintos dueños de servidores en [¿Es seguro?](is-it-safe.es.md).

## Si no ha funcionado

- **El enlace fue rechazado.** Solo se admite un enlace cifrado completo de hasta 2048 caracteres con una dirección pública. Las listas, los proxies sin cifrar y las direcciones locales se rechazan.
- **No está disponible compartir por la red wifi de casa.** Compruebe que ambos dispositivos están en la misma red wifi de casa, permiten servidores públicos y no usan modos estrictos de protección.
- **El código de vinculación dejó de funcionar.** Los códigos caducan a los 5 minutos o tras un solo uso. Cierre el envío o pulse **Desactivar** y vuelva a pulsar **Compartir una vez**.
- **El mensaje con la nueva dirección no sirve para su servidor.** Pegue el mensaje completo. Si su acceso terminó o el dueño cambió las claves, pida una invitación nueva.
- **No puede deshacer lo añadido.** Detenga primero la VPN. Tampoco se puede deshacer si el servidor se desactivó, se reemplazó o se seleccionó después.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
