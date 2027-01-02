---
layout: guide
lang: es
title: "Configure su propio servidor"
description: "Alquile un servidor pequeño y la aplicación lo convertirá en una VPN que nadie más usa."
entrance: expert
order: 31
---

# Configure su propio servidor

[English](own-server.md)

Esta guía es para usuarios con experiencia. Alquile un servidor pequeño en otro país y la aplicación lo configurará. Nadie más lo usa y toda la velocidad será para usted.

> **Esta guía es más difícil que las demás.** Tendrá que escribir dos comandos y pagar a una empresa de alojamiento, es decir, una empresa que alquila servidores. ¿Nunca ha abierto una terminal? Pida a alguien que sepa hacerlo que se siente a su lado.

**El botón que necesita: Configurar el servidor**

## Primero, alquile el servidor

1. Abra Terminal en un Mac o PowerShell en Windows. Escriba `ssh-keygen -t ed25519` y pulse Intro hasta que deje de preguntar. Se creará un archivo que le permitirá abrir el servidor en lugar de usar una contraseña. Si le pregunta si quiere sobrescribirlo, escriba `n`: ya tiene uno.
2. Escriba `cat ~/.ssh/id_ed25519.pub`. Verá una línea que empieza por `ssh-ed25519`. Cópiela.
3. Contrate el servidor más pequeño en el extranjero con **Debian** o **Ubuntu**. Consulte primero el precio mensual y pague por meses, no por años. Pegue la línea cuando el pedido le solicite una clave SSH.

## Después, deje que la aplicación lo configure

1. Abra Proxy Workbench y elija **Internet** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://proxyworkbench.com/download.es.html) y [ábrala de forma segura](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Pulse **Todas las opciones y ajustes**, después **Para usuarios con experiencia** y **Configure su propio servidor**.
3. Pegue la dirección del servidor nuevo en **Dirección del servidor**. En **Archivo de clave SSH en este ordenador**, escriba `~/.ssh/id_ed25519`.
4. En **Sitio de camuflaje**, escriba la dirección de un sitio extranjero importante que se abra donde usted está. Las personas ajenas verán ese sitio en lugar de su servidor.
5. Pulse **Ver qué va a cambiar**. Compare la huella con la que aparece en la web de alojamiento. ¿Son distintas? Deténgase.
6. Pulse **Configurar el servidor** y espere hasta que aparezca **Listo**.
7. Pulse **Conectar**.

<!-- screenshot: ../assets/screenshots/open/own-server-review.png | alt: Lista de cambios en el servidor y su huella -->

**Algo que debe saber.** La empresa de alojamiento sabe quién paga, y la dirección puede bloquearse más adelante. El archivo `id_ed25519` permite acceder a su servidor: no se lo envíe nunca a nadie.

## Tres formas de conexión en un solo servidor

Elija esta instalación en lugar del botón anterior si quiere accesos de reserva para un ordenador y un teléfono Android. Una misma dirección aloja VLESS Reality con intercambio de claves ML-KEM-768 y X25519, Hysteria 2 con ofuscación Salamander y AmneziaWG. Cambiar de forma de conexión no ayuda si bloquean la dirección entera.

En su ordenador, abra la carpeta del código fuente de Proxy Workbench. Necesita Python 3.11 o posterior con los paquetes de `requirements.txt`, OpenSSH y la versión de Go indicada en `native/android-vpn/engine/go.mod`. Go solo hace falta para la instalación. El servidor necesita Debian o Ubuntu, un procesador x86-64 o ARM64, Python 3, systemd y nftables o iptables.

En la ventana 4.6, abra **Configure su propio servidor**. En **Método de instalación**, seleccione **Servidor propio con tres formas de conexión**. Si faltan Go o los archivos del código fuente, elija **Elegir la instalación estándar**.

1. Rellene los campos como en el apartado anterior. Pulse **Ver qué va a cambiar**. Con la VPN desconectada, la aplicación comprueba directamente el sitio de camuflaje y solicita la clave del servidor si la dejó en blanco.
2. Revise los puertos, los programas y la huella SSH. Si la huella coincide con la del panel de alojamiento, confirme los cambios y pulse **Configurar las tres formas de conexión**. La aplicación espera su confirmación antes de iniciar sesión.
3. Para el ordenador, pulse **Copiar las tres claves** y pegue la línea en el campo de claves. En el teléfono, escanee su código QR. Pulse **Ocultar las claves**. Ambos conjuntos se conservan en la carpeta que aparece en pantalla.

### Desde la terminal

Sustituya `SERVER` por la dirección del servidor y `COVER` por el nombre de un sitio de camuflaje sin `https://`. Ejecute este comando en su ordenador.

```sh
python3 -m proxy_workbench.unblock.servers.strong install SERVER --cover COVER
```

1. Compare la huella SSH con la del panel de alojamiento. Si coincide, escriba `yes`. Los valores predeterminados son `root`, puerto 22 y `~/.ssh/id_ed25519`. Para cambiarlos, añada `--user ubuntu`, `--ssh-port 2222` o `--identity PATH` con sus propios valores a cada comando. El usuario necesita permisos de administrador sin que se le pida contraseña.
2. Revise los cambios. Los puertos predeterminados son 443 para TCP y UDP, y 51820 para UDP. Para elegir otros, use `--port` y `--awg-port`. El programa ajusta el cortafuegos del servidor. Si su proveedor tiene un cortafuegos aparte, abra allí los mismos puertos. Escriba `yes` para instalar. El ordenador descarga los módulos de Go que falten y el servidor obtiene Mihomo desde GitHub. Ambos servicios se ejecutan con una cuenta independiente llamada `pwb-strong`.
3. Abra la carpeta indicada. Pegue la línea completa de `computer.txt` en el campo de claves de **Internet**. Para que cambie automáticamente, elija **El primero que funcione, por orden**. En Android, abra el escáner QR de Workbench VPN y escanee `phone.svg` en la pantalla del ordenador. Compruebe que tiene tres entradas y deje activada la selección automática. Si su lista ya contiene otros servidores, la aplicación también puede elegirlos.
4. Cada dispositivo recibe su propio conjunto. Sus archivos `.txt` y `.svg` dan el mismo acceso. Trátelos como contraseñas y no los guarde en carpetas compartidas.

### Cambiar puertos, sitio de camuflaje y claves

Elija dos puertos libres nuevos y sustituya `NEW-COVER` por el nombre de otro sitio.

```sh
python3 -m proxy_workbench.unblock.servers.strong rotate SERVER --cover NEW-COVER --port 8443 --awg-port 51821
```

Las entradas anteriores siguen abiertas. Añada los conjuntos nuevos a ambos dispositivos y pruebe las entradas nuevas una por una. Las claves antiguas siguen siendo válidas hasta que las retire. Después elija un comando:

- Para retirar las entradas antiguas y conservar las nuevas, ejecute `python3 -m proxy_workbench.unblock.servers.strong finish SERVER`.
- Para conservar solo las entradas anteriores, ejecute `python3 -m proxy_workbench.unblock.servers.strong rollback SERVER`.

### Actualizaciones y eliminación

Las actualizaciones automáticas están desactivadas. Ejecute `python3 -m proxy_workbench.unblock.servers.strong updates-on SERVER` para comprobar cada día en la lista del proyecto en GitHub si hay una nueva versión de Mihomo. El servidor verifica las sumas SHA-256 del archivo y del programa y comprueba la configuración. Al reiniciar, las conexiones de Reality y Hysteria 2 pueden interrumpirse. Si el núcleo nuevo no logra abrir los puertos, se restaura la versión anterior. Una instalación nueva vuelve a compilar AmneziaWG por separado. Para desactivar las actualizaciones, ejecute `python3 -m proxy_workbench.unblock.servers.strong updates-off SERVER`.

Ejecute `python3 -m proxy_workbench.unblock.servers.strong remove SERVER` para quitar del servidor los servicios, el temporizador, los archivos, las reglas del cortafuegos y la cuenta de esta instalación. Borre las entradas y los archivos antiguos de sus dispositivos y cierre los puertos que abrió en el panel de alojamiento. El cargo por el servidor continúa hasta que cancele el alquiler.

## Si no ha funcionado

- **«No se pudo trabajar con el servidor».** Compruebe la dirección. Algunas empresas usan otro nombre en lugar de `root`, por ejemplo, `ubuntu`: escríbalo en **Usuario**.
- **Solo le han dado una contraseña.** Abra la consola del servidor en la web de alojamiento e inicie sesión. Ejecute este comando sustituyendo `LINE` por la línea del paso 2: `umask 077; mkdir -p ~/.ssh; echo 'LINE' >> ~/.ssh/authorized_keys`
- **La web de alojamiento no muestra ninguna huella.** En la misma consola, ejecute `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`.
- **«Este sitio no sirve como camuflaje».** Escriba la dirección de otro sitio importante.
- **Funcionaba y luego dejó de hacerlo.** Pulse **Comprobar el servidor**. Si funciona, puede que hayan bloqueado su dirección: pida otra a la empresa de alojamiento.
- **Ya no lo necesita.** Pulse **Quitar del servidor**. Después elimine el servidor en la web de alojamiento o seguirá pagando.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
