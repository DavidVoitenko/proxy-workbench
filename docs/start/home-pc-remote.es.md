---
layout: guide
lang: es
title: "Acceso al ordenador de casa"
description: "Acceso remoto al ordenador de casa · WireGuard · moonlight"
entrance: open
order: 34.4
---

# Acceso al ordenador de casa

[English](home-pc-remote.md)

| Preajuste | Puertos permitidos | Qué permanece cerrado |
| --- | --- | --- |
| `desktop` | TCP `3389` (o un puerto propio, p. ej. `5900` para VNC) | Todos los demás puertos, red local de casa, internet |
| `files` | TCP `22` (o un puerto propio, p. ej. `445` para SMB) | Todos los demás puertos, red local de casa, internet |
| `single` | Un puerto que usted elija (`tcp`, `udp` o ambos) | Todos los demás puertos, red local de casa, internet |
| `moonlight` | TCP `47984, 47989, 48010`; UDP `47998, 47999, 48000` | Todos los demás puertos, red local de casa, internet |
| `steam_link` | TCP `27036`; UDP `27031, 27036` | Todos los demás puertos, red local de casa, internet |

Moonlight · `--preset moonlight` → `10.66.0.1`

Steam Link · `--preset steam_link` → `10.66.0.1`

TCP · `--preset single --port 3389 --protocol tcp`

## Gestionar desde la ventana

Abra **Internet → Todas las opciones y ajustes → Ordenador de casa desde otra ciudad** (o busque **Ordenador de casa** en la página **Herramientas**).

1. **Cerrado por defecto.** Hasta que revise una vista previa y active el acceso, la aplicación no crea ningún archivo de almacenamiento ni abre puertos.
2. **Elija qué abrir:** escritorio (`RDP · TCP 3389` o `VNC · TCP 5900`), archivos (`SFTP / SSH · TCP 22` o `SMB · TCP 445`), **Moonlight**, **Steam Link** o un puerto propio (`TCP`, `UDP` o ambos).
3. **Fije un tiempo de caducidad obligatorio.** No se puede activar el acceso sin una duración de entre 1 hora y 30 días (720 horas). Después la aplicación revoca el dispositivo y usted lo retira de WireGuard (paso 7).
4. **Revise la vista previa.** Seleccione **Ver qué va a cambiar**, compruebe los puertos, la duración, la nota sobre NAT y qué pueden ver los demás (su proveedor ve la dirección de casa y la conexión directa fuera de la VPN actual, mientras que el tráfico dentro de WireGuard va cifrado). Después seleccione **Activar el acceso y obtener un código**.
5. **Conecte su segundo dispositivo.** Envíe el código de un solo uso en privado o seleccione **Preparar perfil de WireGuard** e importe el archivo `.conf` (o el código QR) en WireGuard en su segundo dispositivo. También puede canjear un código de un solo uso existente desde la terminal en **Activar un código de un solo uso existente**.
6. **Cierre los demás puertos e inicie el túnel en casa.** Seleccione **Perfil para este ordenador**. Primero permita solo los puertos elegidos para las direcciones `10.66.0.0/24` en el cortafuegos de este ordenador y después aplique el perfil en WireGuard. WireGuard por sí solo no limita puertos. Sin esta regla, el segundo dispositivo ve todo lo que este ordenador abre a la red.
7. **Desactívelo.** **Desconectar** revoca un dispositivo; **Desactivar acceso** los revoca todos. Un túnel WireGuard en marcha no se entera del cambio: apáguelo o aplique el nuevo perfil para este ordenador. Haga lo mismo cuando se acabe el tiempo. La lista muestra qué dispositivos esperan activación y cuáles tienen acceso válido. Las conexiones a través del propio WireGuard no aparecen ahí: las ve en la aplicación WireGuard.

Los modos de protección activos (corte sin VPN, «Ocultar siempre», doble protección o Tor) hacen que la aplicación rechace accesos nuevos y detenga su propia sesión. Apague en WireGuard cualquier túnel que hubiera iniciado allí. Detrás del NAT del proveedor, las conexiones entrantes directas pueden fallar; en ese caso use su propio intermediario accesible (`HOST:PORT`).

## Desde la terminal

### 1. WireGuard · UDP 51820

Mantenga el ordenador de casa encendido y sin entrar en reposo. Sustituya HOST por una dirección de WireGuard accesible desde fuera. Detrás de CGNAT puede necesitar un intermediario existente (`--relay HOST:PORT` en lugar de `--endpoint`). La vista previa comprueba sus datos sin abrir puertos ni probar si es accesible. Sin dirección, el valor predeterminado es local a este ordenador.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset moonlight --endpoint HOST:51820
```

### 2. CODE → WireGuard

En el mismo ordenador de casa y con la misma carpeta de datos, sustituya CODE por el código de confirmación de la vista previa antes de dos minutos. Ejecute los dos comandos en orden. Pegue la invitación de un solo uso cuando el segundo comando espere datos. Caduca a los 15 minutos de forma predeterminada.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

Envíe en privado solo el perfil del cliente al otro dispositivo e impórtelo en WireGuard. Conserve el perfil del equipo de casa del siguiente comando en el ordenador de casa. Aplíquelo allí y limite el acceso con su cortafuegos antes de conectarse. Los comandos preparan archivos; WireGuard, el enrutamiento y las restricciones de puertos requieren una configuración aparte. Esta conexión directa pasa fuera de la VPN actual. Manténgala desactivada si entra en conflicto con su protección.

```sh
proxy-workbench peers wg-host
```

### 3. PEER_ID

Detenga el túnel, busque el identificador y sustituya PEER_ID. Tras revocar o caducar el acceso, aplique el perfil actualizado en casa o elimine el dispositivo en WireGuard. Una copia importada antes seguirá activa hasta que la actualice.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
