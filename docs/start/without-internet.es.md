---
layout: guide
lang: es
title: "Pase la aplicación sin internet"
description: "Pase la aplicación y los servidores en una memoria USB, por Bluetooth o por el mismo Wi-Fi. Compruebe un archivo firmado para cuatro sistemas."
entrance: open
order: 15
---

# Pase la aplicación sin internet

[English](without-internet.md)

La otra persona no puede abrir la página de descarga. Llévele la aplicación y servidores que funcionen.

> **¿Le pasan la aplicación a usted?** Acéptela solo de alguien que conozca. Un programa de un desconocido puede hacer cualquier cosa en su dispositivo.

**El botón que necesita: Comparta la aplicación**

Para preparar en un clic un paquete de viaje con el país elegido, los instaladores, los perfiles para iPhone y una nota recordatoria, consulte [Prepárese antes de viajar](before-a-trip.es.md).

## Un archivo para cuatro sistemas

Un archivo `.pwpack` incluye los instaladores para Windows, Mac, Linux y Android y una lista de servidores públicos comprobados por el proyecto. Cualquiera puede copiarlo por USB, Bluetooth o por una red local. Puede comprobarlo sin internet. Una VPN sigue necesitando una conexión a internet que funcione.

A partir de la siguiente actualización después de 4.8.0, el proyecto publica el inicio firmado (`one/head`) y la lista de servidores (`one/fresh.txt`) en la rama `spare`. Quien pueda abrir GitHub puede montar el archivo `.pwpack` completo con `python -m proxy_workbench.delivery.offline_pack make --output proxy-workbench.pwpack --allow-network` (o preparar un [kit de viaje](before-a-trip.es.md)). Las compilaciones estándar a partir de 4.8.0 ya incluyen la clave pública de actualizaciones del proyecto; `--public-key-file publisher.pub` solo hace falta para una clave propia. Nunca use una clave ni un programa de comprobación que vengan junto a un archivo desconocido.

1. Copie el archivo en el ordenador. Estos comandos usan el nombre `one.pwpack`. Compruebe las firmas, la fecha de caducidad y las sumas SHA-256 antes de pasarlo.

   ```sh
   python -m proxy_workbench.delivery.offline_pack verify one.pwpack --public-key-file publisher.pub
   ```

2. Busque `"ok": true`. El campo `bytes` indica el tamaño total. Revise los nombres en `files` para elegir el procesador correcto. Para guardar los instaladores en una carpeta nueva llamada `apps`, ejecute:

   ```sh
   python -m proxy_workbench.delivery.offline_pack unpack one.pwpack --public-key-file publisher.pub --output apps
   ```

   No se inicia nada automáticamente. [Abra el archivo correspondiente de forma segura](../program/download-warnings.md#step-3-open-the-file). Para Android, copie el archivo APK correspondiente en el teléfono.

3. Cuando vuelva internet, puede probar los servidores en el ordenador que los recibió. Esto requiere el componente de red de Workbench.

   **Las comprobaciones se hacen fuera de la VPN de Workbench.** Los servidores públicos pueden ver su dirección. Solo si está de acuerdo, ejecute:

   ```sh
   python -m proxy_workbench.delivery.offline_pack check-servers one.pwpack --public-key-file publisher.pub --allow-network
   ```

   Solo los servidores que respondan aquí pueden entrar en la reserva pública. El comando se detiene si la aplicación está usando el perfil o si las reglas de protección impiden las comprobaciones. Mantenga su protección activada.

El archivo caduca tres días después de que el proyecto firmara la lista de servidores. Si la comprobación falla, revise la hora del equipo y pida un archivo nuevo. Use siempre el mismo perfil de Workbench para que recuerde las versiones y listas más recientes.

### Si prepara el archivo o GitHub no está disponible

El editor coloca los instaladores de una misma versión, su `SHA256SUMS` y el archivo firmado `fresh.txt` en una sola carpeta. En el código fuente, ejecute `python packaging/offline_pack.py --help` para ver las opciones. Indique la versión publicada y una suma SHA-256 de `SHA256SUMS` verificada por separado. Omita `--output` para ver el tamaño exacto antes de firmar. Solo el editor necesita firmar. Todos los demás pueden compartir el mismo archivo.

Los comandos opcionales `fetch-list` y `fetch-update` necesitan `--allow-network` para descargar fuera de la VPN de Workbench. Por ejemplo, para obtener una nueva lista firmada en la carpeta actual, ejecute:

```sh
python -m proxy_workbench.delivery.offline_pack fetch-list --output fresh.txt --allow-network --allow-backup
```

Con `--allow-backup`, el comando prueba primero GitHub y luego las direcciones alternativas configuradas por el proyecto. Conserva el cambio durante una hora si funciona. También puede indicar su propia dirección con `--mirror https://…` (esto activa automáticamente `--allow-backup`). Omita la opción para usar solo GitHub. Si no hay ninguna dirección alternativa configurada, solo está disponible GitHub. Una firma incorrecta detiene la descarga. Para Windows y Mac, `python -m proxy_workbench.delivery.offline_pack fetch-update --help` muestra las opciones para guardar una actualización firmada. Necesita la versión y una suma SHA-256 de `updates.json` verificada por separado.

### Ubicaciones de respaldo en escritorio y Android

Sin ningún ajuste, la aplicación lee las listas de servidores desde GitHub y, si no responde, desde sus copias en jsDelivr y otros sitios. De forma predeterminada, las actualizaciones solo llegan desde GitHub. Las ubicaciones de respaldo añaden `raw.githubusercontent.com`, `cdn.jsdelivr.net` y su propia dirección HTTPS para actualizaciones, y `proxyworkbench.com` y su propia dirección para listas de servidores.

A partir de la siguiente actualización después de 4.8.0, cuando GitHub no responde, la aplicación busca también allí una versión nueva. Cada lugar guarda solo una nota breve firmada con la clave específica de actualizaciones del proyecto (separada de la clave de listas de servidores). Incluye la versión más reciente, la suma de cada archivo y de cada parte, y las versiones retiradas. La aplicación confía solo en esta nota y nunca ofrece una versión antigua o retirada. Si esos sitios también están bloqueados, pida el archivo a alguien con acceso a GitHub, o páselo [por Wi-Fi](#están-en-la-misma-habitación-por-wi-fi) o [en una memoria USB](#llévela-en-una-memoria-usb).

- **En escritorio:** abra **Cómo funciona → Actualizaciones → Ubicaciones de descarga alternativas**, active el interruptor y, si quiere, introduzca su propia dirección HTTPS. Nuestras listas desde otra dirección solo se aceptan con nuestra firma. Una actualización solo se acepta con la firma del proyecto y la suma SHA-256 correcta. Los archivos grandes llegan en partes verificadas y una descarga cortada continúa con la siguiente parte. **Diagnóstico** muestra de dónde proceden la última lista y la última actualización (su propia dirección nunca se escribe en un paquete de diagnóstico).
- **En Android:** abra **Más → Para usuarios con experiencia → Actualización → Más detalles → Ubicaciones de descarga alternativas**. La aplicación acude a las direcciones del proyecto solo cuando GitHub no responde, o cuando GitHub indica una versión nueva pero no entrega el archivo. Consulta su propia dirección en cada comprobación. Todo sitio consultado ve su dirección IP. Un archivo solo se acepta con la firma de nuestra aplicación. El origen de las últimas listas de servidores y actualizaciones aparece en **¿Todo está bien?** y en su informe de texto sin formato (sin su propia dirección).

## Están en la misma habitación: por Wi-Fi

1. Abra Proxy Workbench y elija **Internet** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://proxyworkbench.com/download.es.html) y [ábrala de forma segura](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Pulse **Todas las opciones y ajustes** y después **Comparta la aplicación**. Abra **¿No se abre GitHub?** y pulse **Compartir sin internet**.
3. En **Añadir la aplicación para**, elija el sistema del otro dispositivo.
4. Pulse **Compartir por Wi-Fi**. Verá un código QR y un número.
5. La otra persona se conecta a la misma red Wi-Fi, apunta la cámara al código QR y abre la página. El navegador puede avisar del certificado: es normal, la página está en su ordenador. Después escribe el número.
6. Descarga la aplicación desde esa página y la abre.

<img src="../assets/screenshots/open/handoff-page.webp" alt="Código y número para el otro dispositivo" width="440">

Desde un teléfono Android es más sencillo: pulse **Más**, luego **Compartir la aplicación**, **¿No puede abrir GitHub?** y **Compartir por Wi-Fi**. El Wi-Fi no necesita internet; basta con el punto de acceso de un teléfono.

## Llévela en una memoria USB

1. Descargue la aplicación para el otro ordenador desde la [página de descarga](https://proxyworkbench.com/download.es.html). [Compare su suma de comprobación](../program/download-warnings.md#step-2-compare-the-checksum) (en inglés) y copie el archivo en la memoria.
2. Abra Proxy Workbench, elija **Internet**, luego **Todas las opciones y ajustes** y **Comparta la aplicación**. Abra **¿No se abre GitHub?**, pulse **Compartir sin internet** y elija los servidores en **Qué servidores dar**.
3. Pulse **Crear un archivo**. Aparecerá un archivo cuyo nombre termina en `.pwopen` y una contraseña.
4. Copie el archivo en la memoria USB. Apunte la contraseña en un papel y guárdelo por separado.
5. En el otro ordenador, copie los dos archivos de la memoria y [abra la aplicación de forma segura](../program/download-warnings.md#step-3-open-the-file) (en inglés).
6. En la aplicación de ese ordenador, abra la misma sección: **Comparta la aplicación → ¿No se abre GitHub? → Compartir sin internet**. Pulse **Me han dado un archivo**, elija el archivo que termina en `.pwopen` y escriba la contraseña.
7. Pulse **Comprobar el archivo** y después **Añadir los servidores y guardar los archivos**. Ahora pulse **Conectar**.

<!-- screenshot: ../assets/screenshots/open/handoff-saved.png | alt: El archivo está guardado y la aplicación muestra la contraseña -->

**Tenga en cuenta.** Quien reciba sus servidores podrá usarlos como usted. Compártalos solo con personas de confianza.

## Si no ha funcionado

- **No encuentra el archivo guardado.** Pulse **Copiar** junto a la ruta. En Mac, pulse Cmd+Mayús+G en Finder y pegue la ruta. En Windows, péguela en la barra de direcciones de una carpeta, borre el nombre del archivo al final y pulse Intro.
- **El otro ordenador dice que falta una parte de la aplicación.** Probablemente la haya quitado un antivirus: [qué hacer](../program/download-warnings.md#the-antivirus-removes-only-the-network-component). O pulse **Tomarlo de un archivo** y elija el archivo `.pwopen`, si incluyó en él la aplicación para ese sistema.
- **La contraseña no coincide.** Compárela con lo que apuntó, grupo por grupo. No contiene las letras I, L, O ni U.
- **El navegador avisa del certificado de la página.** Es normal: la página está en su ordenador. Compare el número.
- **La otra persona tiene un iPhone.** Consulte [Conectar un iPhone](phone-iphone.es.md).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
