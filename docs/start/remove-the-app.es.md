---
layout: guide
lang: es
title: "Desinstalar la aplicación"
description: "Un botón devuelve al ordenador sus propios ajustes. Después puede borrar el programa."
entrance: both
order: 5
---

# Desinstalar la aplicación

[English](remove-the-app.md)

¿Ya no necesita Proxy Workbench? Primero deje que devuelva al ordenador sus propios ajustes y después borre la aplicación.

**El botón que necesita: Quitar todo de este ordenador**

## En un ordenador

1. Abra la aplicación y elija **Internet** a la izquierda. Pulse **Todas las opciones y ajustes** y después **Quitar todo de este ordenador**.
2. Pulse **Restaurar todo**. La aplicación se desconecta, devuelve los ajustes de internet, cierra el acceso de otras personas y deja de iniciarse con el ordenador. Comprueba cada uno de estos puntos.
3. Espere a que aparezca **El ordenador está configurado como antes**. Una línea sin marcar indica lo que queda por hacer.
4. ¿Tampoco necesita ya sus servidores, contraseñas ni resultados? Marque **Entiendo que no se puede recuperar nada** y pulse **Eliminar todo y cerrar la aplicación**. No podrá recuperarlos.
5. ¿Activó Telegram aquí? En Telegram, elija **Ajustes → Avanzado → Tipo de conexión** y **Desactivar proxy**.
6. Cierre la aplicación y borre el programa.
   - **Windows:** abra **Configuración → Aplicaciones → Aplicaciones instaladas**, busque **Proxy Workbench** y pulse **Desinstalar**. ¿Usa la versión portátil? Borre su carpeta.
   - **Mac:** en **Aplicaciones**, arrastre **Proxy Workbench** a la Papelera. ¿No está ahí? Entonces lo instaló mediante un comando: en el Finder pulse `Shift + Command + G` y escriba `~/Applications`.
   - **Linux:** borre el archivo AppImage.

¿La aplicación configuró un servidor para usted? Antes del paso 1, pulse **Quitar del servidor**, [como se explica aquí](own-server.es.md#si-no-ha-funcionado). Después cancele el alquiler en la web de alojamiento o seguirá pagando.

## En un teléfono

- **Android:** abra Workbench VPN y pulse **Desconectar**. Después, desinstálela como cualquier otra aplicación.
- **iPhone:** borre la aplicación que instaló desde la App Store. ¿Usó el método sin aplicaciones? Abra **Ajustes → Wi-Fi**, pulse la «i» junto a su red y después **Configurar proxy** y **No**.

## Si algo no funciona

- **Se ha quedado sin internet.** Vuelva a instalar la aplicación, ábrala y deje que [devuelva los ajustes](it-does-not-work.es.md#se-ha-quedado-sin-internet-del-todo). Después, vuelva a borrarla.
- **Ya borró el programa.** Vuelva a instalarlo, haga los pasos 1 a 3 y bórrelo otra vez.
- **Telegram no se conecta.** El proxy sigue activado: haga el paso 5.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
