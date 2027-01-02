---
layout: guide
lang: es
title: "Prepárese antes de viajar"
description: "Guarde la aplicación, una reserva de servidores y los archivos sin conexión mientras su internet habitual funcione."
entrance: open
order: 35
---

# Prepárese antes de viajar

[English](before-a-trip.md)

Va a viajar a un lugar donde la página de descarga o los servidores habituales pueden estar bloqueados, así que conviene tener listos la aplicación y unos servidores que funcionen antes de salir.

## Crear un paquete de viaje en un clic

1. Abra **Herramientas** y pulse **Paquete de viaje**.
2. Elija el país de destino, el formato de salida (**Archivo ZIP** o **Carpeta**), los instaladores que necesite (Windows, Mac, Linux, Android) y mantenga marcada la opción **Añadir archivos de configuración para iPhone** si lleva un iPhone.
3. Pulse **Mostrar tamaño y contenido**. La aplicación muestra el tamaño total, el tamaño de la descarga y el método de verificación antes de descargar nada. Los instaladores ya comprobados en este ordenador se reutilizan sin volver a descargarlos.
4. Pulse **Crear paquete**. La aplicación:
   - guarda listas de servidores recientes y firmadas (`servers/`) dando prioridad al país elegido, además de un archivo cifrado `.pwopen` (la contraseña se muestra aparte y **no** se guarda dentro del paquete);
   - descarga los instaladores elegidos, los compara con las sumas de comprobación SHA-256 de la versión y comprueba el tipo de cada archivo (`installers/`);
   - añade perfiles para iPhone (`iphone/`: JSON de sing-box y YAML de Clash);
   - escribe una breve nota en su idioma (`README-<lang>.html` y `README-<lang>.txt`) además de `SHA256SUMS.txt`.
5. Anote la contraseña del archivo `.pwopen` aparte en papel y copie la carpeta o el ZIP en una memoria USB o en el teléfono.

El mismo asistente funciona desde la línea de comandos (sustituya `XX` por el código ISO de dos letras del país):

```sh
proxy-workbench unblock tripkit plan XX --platform windows-x64 --format zip --lang en
proxy-workbench unblock tripkit build XX --platform windows-x64 --format zip --lang en --yes
proxy-workbench unblock tripkit verify path/to/kit.zip
```

Si ya tiene un archivo `.pwpack` ([Pase la aplicación sin internet](without-internet.es.md)), añada `--pack file.pwpack` para crear el paquete sin volver a descargar nada.

## Pasos manuales

1. Actualice Proxy Workbench en el ordenador y en el teléfono Android mientras aún tenga internet normal. Guarde el instalador en una memoria USB o en el teléfono desde la [página de descarga](https://proxyworkbench.com/download.es.html) y [compare su suma de comprobación](../program/download-warnings.md).
2. Abra **Internet → País** (en Android: **Países**), compruebe un par de países que pueda necesitar y toque la estrella en los servidores que funcionen para que la aplicación los pruebe primero ([Elija un país](choose-country.es.md)).
3. Prepare una reserva con Wi-Fi normal: en el ordenador, pulse **Conectar** una vez y permita los servidores gratuitos con **Entendido, conectar** para que la aplicación guarde hasta 200 servidores; en Android, abra **Más → Redes restringidas** y pulse **Preparar** ([Solo se abren los sitios permitidos](allowed-sites-only.es.md)).
4. Si tiene su propio servidor, añádalo en **Tengo mi propio proxy** y compruebe que conecta ([Conecte su propio servidor](i-have-a-key.es.md)). Los servidores gratuitos aparecen y desaparecen, y no son seguros para contraseñas ni para el banco.
5. Cree un archivo de copia de seguridad `.pwopen` para usar sin conexión en **Todas las opciones y ajustes → Comparta la aplicación → ¿No se abre GitHub? → Compartir sin internet → Crear un archivo**, y anote la contraseña aparte en papel ([Pase la aplicación sin internet](without-internet.es.md)).
6. Si quiere protección automática en el Wi-Fi de cafeterías y hoteles, abra **Todas las opciones y ajustes → Elegir qué sitios pasan por la conexión → Redes desconocidas** y active **Activar la VPN en las redes que no he marcado como mías**. Antes de viajar, compruebe las normas locales ([¿Es legal una VPN donde vive?](is-vpn-legal.es.md)).

## Si no ha funcionado

- **La reserva está vacía o desactualizada.** Permita los servidores gratuitos una vez con Wi-Fi normal en el ordenador, o vuelva a pulsar **Preparar** en Android antes de salir.
- **La página de descarga no se abre al llegar.** Instale la aplicación desde su memoria USB o archivo `.pwopen`, o compártala desde otro dispositivo por Wi-Fi ([Pase la aplicación sin internet](without-internet.es.md)).
- **Su destino restringe el uso de VPN.** Revise primero las leyes locales y mantenga la aplicación desactivada donde sea obligatorio ([¿Es legal una VPN donde vive?](is-vpn-legal.es.md)).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
