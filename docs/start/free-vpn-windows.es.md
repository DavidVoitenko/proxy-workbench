---
layout: guide
lang: es
title: "VPN gratis para Windows sin registro"
description: "Instale Proxy Workbench en Windows 10 u 11 sin cuenta ni anuncios, compruebe el archivo y conéctese con un botón."
entrance: open
order: 61
---

# VPN gratis para Windows sin registro

[English](free-vpn-windows.md)

Proxy Workbench es una VPN gratuita y de código abierto para Windows 10 y 11 (64 bits) sin cuenta, sin anuncios y sin documentos. Pulse **Conectar** y la aplicación buscará un servidor o proxy que funcione, manteniendo los ajustes del navegador fáciles de restaurar.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.es.html">Descargar Proxy Workbench</a></p>

## Cómo conectarse en Windows

1. Abra **Configuración → Sistema → Información → Tipo de sistema**. En la [página de descarga](https://proxyworkbench.com/download.es.html), elija un archivo con `windows-x64` para un procesador x64. Para ARM, elija `windows-arm64` si la versión lo incluye. Windows 11 en ARM también puede ejecutar la versión x64 mediante emulación. Windows 10 en ARM no puede.
2. [Compruebe la suma SHA-256](../program/download-warnings.md) de ese mismo archivo. Ejecute el instalador terminado en `setup.exe` desde su propia cuenta. Deje la carpeta sugerida. La instalación no necesita permisos de administrador. También puede [instalarlo con un solo comando](connect.es.md#one-command).
3. Abra Proxy Workbench, elija **Internet** a la izquierda y pulse **Conectar**.
4. Lea el aviso inicial sobre servidores gratuitos: los gestionan desconocidos y ven qué sitios abre. Pulse **Entendido, conectar**, o **Solo sin servidores ajenos** para omitirlos.
5. Espere a ver **Está conectado** o **Activado, sin servidor**. Para aplicaciones fuera del navegador, active [**Todo el ordenador**](whole-computer.es.md). Pulse **Desconectar** cuando termine.

Los servidores gratuitos pertenecen a desconocidos: sirven para páginas públicas y vídeo, no para contraseñas, banca ni documentos de trabajo ([¿Es seguro?](is-it-safe.es.md)). El código fuente es abierto bajo la licencia AGPL-3.0-only.

## ¿Por qué avisa Windows SmartScreen sobre el instalador?

SmartScreen puede mostrar «Editor desconocido» para un programa sin firmar. Si la suma de comprobación coincide, confía en la fuente y el único aviso es sobre un editor desconocido, elija **Más información → Ejecutar de todas formas**. Si su antivirus indica una amenaza, deténgase y [compruebe el aviso](../program/download-warnings.md). Mantenga la protección activada.

## Cómo ejecutar el archivo ZIP sin instalar

Elija **Extraer todo** y abra `proxy-workbench-gui.exe` en la carpeta extraída. Mantenga todos los archivos juntos, incluido el archivo de Mihomo. Si abre el programa dentro del ZIP, le pedirá que extraiga primero los archivos. De forma predeterminada, el ZIP y la aplicación instalada comparten los datos del usuario actual de Windows en `%LOCALAPPDATA%\proxy-workbench`. Otro usuario puede iniciar sesión en su propia cuenta de Windows para tener un perfil separado.

¿Quiere guardar los datos junto al programa? Antes del primer inicio, extraiga el ZIP en una carpeta local privada fuera de OneDrive. Abra PowerShell en esa carpeta y ejecute `.\proxy-workbench-cli.exe --portable`. La carpeta guardará también sus ajustes. Manténgala privada. Si OneDrive guarda los archivos solo en línea, descargue el ZIP completo y extráigalo de nuevo en una carpeta local vacía.

## Cómo actualizar o desinstalar

Al cerrar la pestaña del navegador, la aplicación sigue en ejecución. Guarde su trabajo y pulse **Desconectar** antes de actualizar. Si el instalador le pide cerrar la aplicación, **Sí** continúa la actualización y **No** deja la aplicación abierta. También puede elegir **Inicio → Quit Proxy Workbench**. Espere a que terminen los comandos en las terminales abiertas.

Al desinstalar desde **Configuración → Aplicaciones**, elija **No** cuando le pregunte si desea eliminar los datos si quiere conservar sus servidores y ajustes. Para eliminarlos también, primero [restaure los ajustes del ordenador y elimine sus datos](remove-the-app.es.md). Si usa la copia ZIP, después puede borrar la carpeta extraída.

## ¿Funciona en Windows 7 o con Smart App Control?

Un ordenador antiguo con Windows 7 puede usar una conexión compartida por un ordenador más nuevo en la misma red doméstica ([guía de Windows 7](windows-7.es.md)). Si Smart App Control bloquea la aplicación sin firmar, mantenga la protección activada y use otro ordenador o un [teléfono Android](phone-android.es.md).

## ¿Puedo enviar solo un programa de Windows por la VPN?

Sí. En **Todas las opciones y ajustes → Elegir qué sitios pasan por la conexión → Programas**, elija **Solo estos programas por la VPN**, añada el programa y active **Todo el ordenador, todos los programas (VPN)** ([detalles](one-program.es.md)).

## Si no ha funcionado

- **El antivirus elimina un archivo que empieza por `mihomo-`.** Compruebe [el nombre del archivo y el aviso](../program/download-warnings.md#the-antivirus-removes-only-the-network-component). Mantenga la protección antivirus activada.
- **Solo el navegador usa la VPN.** Active [**Todo el ordenador**](whole-computer.es.md) y confirme el diálogo de permiso de Windows.
- **Después del modo de reposo o de cambiar de Wi-Fi.** Espere a que la red se conecte y compruebe el estado en **Internet**. Si la red le pide iniciar sesión, siga las instrucciones de la aplicación. Mantenga activado el corte sin VPN mientras busca el problema.
- **Sin internet tras un fallo o un corte de luz.** Cuando cierra la sesión, reinicia o apaga el ordenador, la aplicación vuelve a dejar el proxy anterior por sí sola. Tras un fallo o un corte de luz, vuelva a abrir la misma copia con la misma cuenta de Windows. La aplicación intentará restaurar el proxy anterior de su conexión. Si muestra un aviso de recuperación, elija **Comprobar recuperación** y revise los ajustes antes de pulsar **Restaurar ajustes anteriores**. Si otro programa cambió el proxy, abra [Arreglar internet tras una VPN](fix-internet.es.md) y pulse **Inspeccionar**. Esto no cambia nada. ¿Ya no tiene la aplicación? En Windows abra **Configuración → Red e internet → Proxy → Usar un servidor proxy**. Si allí aparece `127.0.0.1`, desactive el proxy.
- **La aplicación no se inicia con Windows.** Vuelva a activar [el inicio al iniciar sesión](../program/windows-login.md) en la aplicación, aunque lo hubiera desactivado en el Administrador de tareas.
- **Proxy del trabajo e IPv6.** Deje sin tocar los ajustes de la empresa y el IPv6. Si una política o un script de configuración controla el proxy, pregunte a su administrador cómo usar una VPN en esa red.
- **Los sitios se abren en Windows, pero fallan en WSL 2.** En Windows 11 compilación 22621 o posterior puede [aplicar los ajustes de WSL 2](fix-internet.es.md#4-wsl-2-y-docker) por separado y revertirlos con **Deshacer**. Guarde su trabajo y reinicie WSL tras cualquiera de los dos cambios.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
