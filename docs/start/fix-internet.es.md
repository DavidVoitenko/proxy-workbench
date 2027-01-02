---
layout: guide
lang: es
title: "Reparar internet después de una VPN"
description: "Encuentre qué dejó una VPN desactivada o eliminada en Windows, macOS o Linux, restaure los ajustes con su permiso y consulte los códigos de error de VPN en Windows."
entrance: both
order: 6.5
---

# Reparar internet después de una VPN

[English](fix-internet.md)

Desactivó o eliminó una VPN y los sitios dejaron de abrirse. Otro programa puede haber dejado configurado un proxy o una dirección DNS. Para desactivar o borrar primero una aplicación de VPN, vea [Cómo desactivar o eliminar cualquier VPN](turn-off-vpn.es.md).

**La tarjeta que necesita: Reparar internet después de una VPN**

## 1. Inspeccionar sin cambios

Abra la tarjeta **Reparar internet después de una VPN** y pulse **Inspeccionar**. La comprobación se queda en su equipo, no cambia nada y no abre ningún sitio.

Revisa lo siguiente:
- Proxy del sistema y selección automática de proxy (PAC o WPAD) en Windows, macOS y Linux.
- Direcciones DNS, incluidas las que apuntan a `127.0.0.1` o a una dirección que no sirve cuando no hay ningún servicio DNS activo en esa dirección.
- Rutas predeterminadas y adaptadores de red dejados por aplicaciones de VPN.
- Servicios en segundo plano de herramientas conocidas de VPN y proxy.
- Variables de entorno de proxy (`HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY`, `FTP_PROXY`, `NO_PROXY`).
- Proxy de servicios de Windows (WinHTTP) y reglas DNS de Windows (NRPT).
- Aplicaciones de inicio y tareas programadas que pueden volver a activar el proxy.

Los nombres de programas que aparecen junto a una fila son pistas. La causa real puede ser otra.

## 2. Reparar con su permiso y Deshacer

Tras la inspección, la aplicación muestra una lista de cambios seguros que puede hacer. No hay nada marcado por defecto.

1. Lea la lista y marque solo los pasos que quiera.
2. Pulse **Aplicar selección**. Antes de cada paso, la aplicación guarda el valor anterior en `~/.proxy-workbench/repair/undo.json`.
3. Para volver a dejar los ajustes como estaban, pulse **Inspeccionar**, marque los pasos guardados y pulse **Deshacer**.

Volver a ejecutar la comprobación nunca daña las copias guardadas. Si una herramienta externa cambió un ajuste después de la copia, la aplicación deja intactos tanto el ajuste como la copia.

**Equipo del trabajo o administrado.** Si hay directivas de grupo, perfiles MDM o reglas NRPT, la tarjeta pasa a solo inspección. Pregunte a su administrador.

**El propio Proxy Workbench.** Si la conexión, protección o recuperación de la propia aplicación está activa, la tarjeta solo inspecciona para no interferir con su restauración. Para quitar todo lo que cambió Proxy Workbench, vea [Eliminar la aplicación](remove-the-app.es.md).

## 3. El proxy vuelve a activarse solo

Algunos programas vuelven a activar el proxy del sistema al iniciar sesión o con un temporizador. La inspección señala:
- **Windows:** elementos de inicio y tareas programadas activadas cuyos nombres o comandos mencionan una VPN o una herramienta que cambia el proxy (`ProxyEnable`, `ProxyServer`, `AutoConfigURL`, `winhttp set proxy`, `Set-ItemProperty` o `reg add`).
- **macOS:** archivos plist activados en `~/Library/LaunchAgents`.
- **Linux:** archivos `.desktop` activados en `~/.config/autostart`.

Si una fila indica que modifica el proxy, significa que el comando parece cambiar los ajustes del proxy. Abra Inicio, Programador de tareas, Ítems de inicio o el inicio automático de su escritorio, busque ese nombre y desactive la configuración automática de proxy dentro del programa.

## 4. WSL 2 y Docker

Ambos ajustes se ofrecen por separado y solo se aplican si los marca.

- **WSL 2 (Windows 11 compilación 22621 o posterior):** añade `dnsTunneling=true` y `autoProxy=true` en `[wsl2]` dentro de `~/.wslconfig`, sin tocar comentarios, saltos de línea ni otras secciones. Guarde su trabajo y reinicie WSL tras aplicar o deshacer.
- **Docker:** crea `~/.proxy-workbench/repair/docker-proxy.list` para `docker run --env-file` apuntando a `http://host.docker.internal:<port>`. La aplicación nunca abre las credenciales de Docker. En Docker Engine de Linux, añada `--add-host=host.docker.internal:host-gateway`. Si definió `DOCKER_HOST`, `DOCKER_CONTEXT` o `DOCKER_CONFIG`, revise esos ajustes directamente en Docker.

## 5. Códigos de error de VPN en Windows

Escriba un código en el campo **Código de error de VPN en Windows** de la tarjeta de reparación, o ejecute este comando sin conexión:

```sh
proxy-workbench diagnose vpn-error 809
```

Códigos admitidos:

- **628:** El servidor cerró la conexión. Abra **Configuración → Red e internet → VPN**. Elija la conexión, compruebe la dirección y el tipo de VPN con su proveedor y vuelva a intentarlo.
- **691:** Se rechazó el inicio de sesión. En VPN, elija la conexión → **Opciones avanzadas** → **Borrar información de inicio de sesión**. Escriba sus datos otra vez. Si sigue igual, consulte su acceso con el administrador.
- **720:** Falló la negociación del protocolo de red. Pulse Win+R, escriba `ncpa.cpl` y abra las propiedades de la VPN → **Funciones de red**. Compruebe que el protocolo IPv4 o IPv6 que pide su proveedor esté activado.
- **789:** Falló la negociación de seguridad L2TP/IPsec. Abra las propiedades de la VPN → **Seguridad** → **Configuración avanzada**. Verifique con su administrador el método de autenticación, certificado o clave compartida.
- **806:** El servidor respondió, pero el túnel falló. Para PPTP, pida al administrador que compruebe GRE (protocolo 47). En los ajustes de VPN elija otro tipo si su proveedor lo admite.
- **809:** El servidor VPN no respondió a tiempo. Abra VPN → **Opciones avanzadas** → **Editar** y compruebe la dirección. Para IPsec, pida al administrador que revise los puertos UDP 500 y 4500.
- **868:** DNS no pudo resolver el nombre del servidor. Abra VPN → **Opciones avanzadas** → **Editar** y compruebe el nombre. Si es correcto, pulse **Inspeccionar** en la tarjeta de reparación y revise el DNS.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
