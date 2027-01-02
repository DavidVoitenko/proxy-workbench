---
layout: guide
lang: es
title: "Jugar a Minecraft con un amigo"
description: "Jugar a Minecraft con un amigo: Java, Bedrock, LAN. Deje el equipo encendido. Con CGNAT puede necesitar un intermediario."
entrance: open
order: 34.5
---

# Jugar a Minecraft con un amigo

[English](minecraft-with-friend.md)

Para un mundo LAN, sustituya 51234 por el puerto que aparece en el chat del juego. Inicie el mundo antes de conectarse. Para servidores públicos, consulte [Minecraft](minecraft.es.md).

Java · `--preset minecraft_java` → `10.66.0.1:25565` (TCP)

LAN · `--port 51234` → `10.66.0.1:51234`

Bedrock · `--preset minecraft_bedrock` → `10.66.0.1:19132` (UDP)

## Desde la ventana de la aplicación

El camino más corto está en **Internet → Todas las opciones y ajustes → Juegos → Invita a un amigo a Minecraft**:

1. Elija **Minecraft Java** o **Minecraft Bedrock**. Si lo desea, introduzca un puerto LAN personalizado (por ejemplo, `51234`) y una dirección de WireGuard accesible (`host:port`).
2. Confirme el consentimiento y pulse **Crear invitación**. La ventana muestra la dirección para el juego (`10.66.0.1:port`), botones para copiar el enlace `wireguard://` y el perfil del cliente, y un código QR de WireGuard para su amigo (el enlace no se muestra en pantalla porque contiene una clave privada). Su amigo verá la dirección de este ordenador.
3. Guarde el perfil del host en este ordenador. Primero permita en el cortafuegos solo el puerto del juego para las direcciones `10.66.0.0/24` y después aplique el perfil en WireGuard. WireGuard por sí solo no limita los puertos. Sin esta regla, su amigo verá todo lo que este ordenador abra a la red. Envíe en privado a su amigo solo el enlace, el código QR o el perfil del cliente.
4. Verá la conexión de su amigo en la aplicación WireGuard. El estado **Amigo conectado** en la lista de invitaciones solo aparece si la conexión pasa por la pasarela local de la aplicación.
5. Al terminar de jugar, apague el túnel en WireGuard y pulse **Cerrar el acceso**. La aplicación revoca todas las invitaciones de Minecraft, pero no detiene un túnel que ya esté activo. Los modos de protección activos (interruptor de emergencia, «Ocultar siempre mi dirección», protección adicional o Tor) tienen siempre prioridad y bloquean las invitaciones.

**El túnel de WireGuard funciona aparte de la aplicación.** Cuando se acabe el tiempo o haya cerrado el acceso en la ventana, apague el túnel también en WireGuard o cargue allí el perfil nuevo: el anterior sigue funcionando hasta que lo elimine. Los demás puertos los cierra el cortafuegos de este ordenador, así que configúrelo antes de conectarse.

## 1. WireGuard · UDP 51820

Mantenga encendido el ordenador de casa, sin que entre en reposo. Sustituya HOST por una dirección de WireGuard accesible. Si está detrás de CGNAT, puede necesitar un servidor intermedio que ya exista (`--relay HOST:PORT` en lugar de `--endpoint`). La vista previa comprueba los datos introducidos sin abrir puertos ni probar si la dirección es accesible. Si no indica ninguna dirección, se usa por defecto una dirección local de este ordenador.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset minecraft_java --endpoint HOST:51820
```

## 2. CODE → WireGuard

En el mismo ordenador de casa y con la misma carpeta de datos, sustituya CODE por la confirmación de la vista previa antes de dos minutos. Ejecute los dos comandos en orden. Pegue la invitación de un solo uso cuando el segundo comando espere datos. Caduca a los 15 minutos por defecto.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

Envíe en privado solo el perfil de cliente resultante al otro dispositivo e impórtelo en WireGuard. Guarde en el ordenador de casa el perfil del host que genera el siguiente comando. Aplíquelo allí y limite el acceso con su cortafuegos antes de conectarse. Los comandos solo preparan los archivos: WireGuard, el enrutamiento y las restricciones de puertos deben configurarse aparte. Esta conexión directa funciona fuera de la VPN actual; déjela desactivada si entra en conflicto con su protección.

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

Apague el túnel, consulte el identificador y sustituya PEER_ID. Después de revocar o caducar el acceso, aplique el perfil de host actualizado o elimine el dispositivo en WireGuard. Una copia importada antes sigue activa hasta que se actualice.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

[Un servidor de Minecraft rechaza una VPN o un proxy](minecraft.es.md) · [Usar la conexión de casa al viajar](home-exit.es.md)

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
