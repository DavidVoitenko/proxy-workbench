---
layout: guide
lang: es
title: "VPN gratis para Linux sin registro"
description: "Inicie el AppImage sin FUSE, instale con pipx, muestre un icono en la bandeja de Wayland y restaure los ajustes de proxy en GNOME y KDE Plasma."
entrance: open
order: 64
---

# VPN gratis para Linux sin registro

[English](free-vpn-linux.md)

Puede ejecutar Proxy Workbench sin cuenta y sin instalarlo. En Ubuntu, Debian, Fedora, Arch Linux, Linux Mint y openSUSE, empiece con el AppImage. Basta con un navegador para abrir la interfaz.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.es.html">Descargar Proxy Workbench</a></p>

## Iniciar el AppImage sin FUSE

1. Elija el archivo para su procesador en la [página de descarga](https://proxyworkbench.com/download.es.html). Ejecute `uname -m` para comprobarlo. Elija x86_64 para `x86_64` o ARM64 para `aarch64`.
2. Guárdelo en una carpeta suya en la que pueda escribir. Los ejemplos usan el nombre `Workbench.AppImage`. Compare la salida de `sha256sum Workbench.AppImage` con la suma de comprobación publicada para su descarga.
3. Abra una terminal en esa carpeta y ejecute estos comandos con su usuario habitual.

```sh
chmod u+x Workbench.AppImage
APPIMAGE_EXTRACT_AND_RUN=1 ./Workbench.AppImage
```

El primer comando solo hace falta una vez. El segundo descomprime el programa para esta ejecución. Si FUSE está disponible, puede abrir el archivo directamente. Sus datos se guardan junto a él en `Workbench.AppImage.profile`. Conserve ambos nombres al mover los dos juntos.

¿Prefiere instalarlo? Pruebe el [instalador de un solo comando](connect.es.md#one-command). Para Python 3.11 o superior con pipx, ejecute `pipx install proxy-workbench` y luego `proxy-workbench`.

## Conectarse y restaurar los ajustes

1. En **GNOME**, inicie la aplicación como de costumbre. Use una cuenta normal con permiso para cambiar los ajustes de GNOME. El AppImage necesita los comandos `gsettings` y `gdbus`.
2. En **KDE Plasma**, el proxy del sistema empieza desactivado. Para activarlo, cierre la aplicación por completo e iníciela con el comando de abajo. Con pipx, use `PROXY_WORKBENCH_SYSTEM_PROXY=1 proxy-workbench`.

   ```sh
   PROXY_WORKBENCH_SYSTEM_PROXY=1 APPIMAGE_EXTRACT_AND_RUN=1 ./Workbench.AppImage
   ```

3. Abra **Internet** y pulse **Conectar**. Lea el aviso. Para usar únicamente sus propios servidores, elija **Solo sin servidores ajenos**. Quienes gestionan servidores gratuitos pueden ver los destinos y los datos sin cifrar. [Lea sobre los riesgos](is-it-safe.es.md).
4. **Desconectar** restaura los ajustes anteriores. En KDE, omita `PROXY_WORKBENCH_SYSTEM_PROXY=1` la próxima vez que abra la aplicación para dejar esta opción desactivada.

El proxy del sistema solo afecta a las aplicaciones que respetan los ajustes de HTTP y HTTPS del escritorio. Las excepciones de sitios se mantienen. Otras aplicaciones y las consultas DNS pueden seguir saliendo directamente. KDE necesita la carpeta habitual `~/.config` sin un proxy ya configurado ni políticas de administrador. Reinicie cualquier aplicación que siga usando la dirección anterior.

Tras un cierre inesperado, un proceso independiente intenta restaurar sus ajustes. Si sigue apareciendo un aviso, abra la misma copia con la misma cuenta de usuario. Para una conexión hecha a través de **Pasarela**, seleccione **Comprobar recuperación** si aparece y después **Restaurar ajustes anteriores**. La aplicación conserva los cambios manuales. Revíselos en los ajustes de red del escritorio.

## Todo el ordenador y suspensión

Para herramientas de terminal y aplicaciones con ajustes propios, abra **Internet → Todas las opciones y ajustes → [Todo el ordenador](whole-computer.es.md)** y confirme el aviso del sistema. Necesita `pkexec` y un diálogo de polkit. Ejecute la aplicación de escritorio con su usuario habitual. Si hay otra VPN instalada, compruebe su estado antes de cambiar.

Compruebe la conexión tras reactivar el equipo o cambiar de Wi-Fi. Para protegerse durante los cortes, active antes **No salir a internet si se corta la conexión**. En un servidor sin pantalla, empiece con la [prueba de cinco minutos](linux-whole-system.es.md). Para un archivo de WireGuard, consulte [WireGuard en Linux con ventana](wireguard-linux-window.es.md).

## Enviar solo una aplicación por la VPN

En los ajustes de rutas, elija **Programas → Solo estos programas por la VPN**, añada el archivo del programa y active **Todo el ordenador**. En la terminal, pase `--device --only-app /path/to/program`. El resto de aplicaciones y sus consultas DNS salen directamente. [Lea cómo elegir aplicaciones](whole-computer.es.md#solo-algunos-programas).

## Icono en la bandeja en Wayland

Si quiere el icono, instale con `pipx install --system-site-packages 'proxy-workbench[tray]'`. Así la aplicación puede usar las bibliotecas de Python del sistema. Necesita GTK 3, PyGObject, AppIndicator y un panel compatible con StatusNotifier. En **Cómo funciona**, marque **Mostrar el icono de la bandeja del sistema** y pulse **Aplicar**. Sin panel, vuelva a abrir la interfaz con el mismo archivo o comando.

## Actualizar o desinstalar

- Antes de actualizar, desconéctese y cierre la aplicación. Haga una copia de seguridad del AppImage y de su carpeta `.profile` juntos. Para actualizar en una carpeta aparte, use los [comandos que comprueban ambas copias](../program/portable.md#manage-a-linux-appimage-without-a-python-installation). Para una instalación estándar con pipx, ejecute `pipx upgrade proxy-workbench`.
- Antes de desinstalar, [restaure los ajustes de su ordenador](remove-the-app.es.md). Después borre el AppImage o ejecute `pipx uninstall proxy-workbench`. Si usó el instalador de un solo comando, ejecute `curl -fsSL https://proxyworkbench.com/install.sh | sh -s -- --uninstall`. Puede conservar los datos aparte.

## Si no ha funcionado

- **El AppImage no se abre.** Compruebe el espacio libre y el permiso para ejecutar archivos tanto en la carpeta de la aplicación como en la carpeta temporal. Para una comprobación sin conexión, ejecute `APPIMAGE_EXTRACT_AND_RUN=1 ./Workbench.AppImage doctor --json --api-port 0 --gateway-port 0`.
- **Solo fallan los nombres de sitios.** Compruebe qué servicio gestiona el DNS. Use `resolvectl status` para systemd-resolved o `nmcli device show` para NetworkManager. Estos comandos solo muestran el estado. No comparta la salida completa en público.
- **Los servidores gratuitos se caen a menudo.** Para un uso habitual, puede conectar [su propio servidor](own-server.es.md).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
