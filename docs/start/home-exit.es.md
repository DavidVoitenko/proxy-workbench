---
layout: guide
lang: es
title: "Usar la conexión de casa al viajar"
description: "Internet de casa al viajar · WireGuard · home_exit"
entrance: open
order: 34.3
---

# Usar la conexión de casa al viajar

[English](home-exit.md)

Cuando viaja, quizá prefiera que los sitios web vean la conexión de su casa en lugar del Wi-Fi de un hotel. La [guía de la pasarela doméstica](home-gateway.es.md) trata de los dispositivos que están dentro de su red doméstica. Esta página explica cómo salir de casa y hacer que su portátil o teléfono vuelva a pasar por el ordenador de su hogar.

Todo aquí empieza desactivado. Solo se activa cuando revisa la vista previa y lo confirma.

## En la ventana de la aplicación

Aquí no hacen falta comandos, permisos de administrador ni WireGuard. La aplicación abre un puerto en el router, entrega a cada dispositivo un código propio y muestra quién está conectado.

Necesita un ordenador de casa que permanezca encendido y sin entrar en reposo, además del teléfono o portátil que lleva de viaje. Empiece en casa, antes de salir.

1. Abra **Internet → Todas las opciones y ajustes → Para usuarios con experiencia → Salir a internet por su casa durante un viaje**.
2. Pulse **Comprobar la red de mi casa**. La aplicación pregunta la dirección de su casa al router y al servidor `stun.cloudflare.com`. La comprobación no abre nada. Si hay una VPN activa para todo el ordenador, apáguela primero.
3. Si se puede llegar a su casa desde fuera, ponga nombre al dispositivo y pulse **Ver qué va a cambiar**. La aplicación muestra los puertos. Después pulse **Activar**.
4. Aparecerá un código QR. En el teléfono, escanéelo con Workbench VPN u otra aplicación VPN compatible con VLESS. Para un portátil, pulse **Copiar invitación** y añádala en Proxy Workbench como clave propia.
5. Pruébelo antes de salir: apague el Wi-Fi del teléfono y conéctese con internet móvil. La ventana dirá entonces «Comprobado desde fuera».

Pulse **Añadir un dispositivo** para cada dispositivo adicional. Sus propios dispositivos no tienen límite de tráfico ni de tiempo. Un código funciona desde dos direcciones a la vez como máximo.

La lista muestra qué dispositivos están conectados, cuándo se conectó cada uno por última vez y cuántos datos ha transferido. La aplicación no muestra ni guarda los sitios que abre. Si pierde un teléfono, pulse **Quitar** junto a él y su código dejará de funcionar al momento. **Desactivar** desconecta a todos y cierra el puerto en el router. Los códigos se conservan para la próxima vez.

Marque **Activar automáticamente al iniciar la aplicación** si le preocupa un corte de luz. Tras un reinicio, la aplicación espera a la red y al router y vuelve a abrir el acceso. La aplicación debe iniciarse junto con el ordenador, lo cual se activa en sus ajustes.

### Qué ven los demás

- Los sitios web ven la dirección de su casa. Todo lo que hagan sus dispositivos parecerá hecho desde casa.
- Sus dispositivos no entran en la red doméstica, el router ni este ordenador. El puerto de correo 25 está cerrado.
- El tráfico pasa dos veces por su proveedor de casa: primero hacia su casa y después hacia el sitio web. La velocidad de subida de su internet de casa marca el límite.

### Cuando no se puede llegar a su casa

| Respuesta de la comprobación | Qué significa | Qué hacer |
| --- | --- | --- |
| El router no abre puertos por sí mismo | UPnP y NAT-PMP están desactivados en el router | Active uno de ellos y vuelva a comprobar. O abra el puerto a mano como se explica abajo |
| Muchas casas tras una sola dirección (CGNAT) | El proveedor no le ha dado una dirección IPv4 propia | Pida al proveedor una dirección IPv4 pública |
| Doble NAT | Su router está detrás de otro router o del módem del proveedor | Ponga el dispositivo exterior en modo puente o abra el puerto en los dos |
| Solo redes con IPv6 | No se puede llegar a su casa por IPv4, pero sí por IPv6 | Actívelo. Las redes sin IPv6, como muchos hoteles, no se conectarán |

Para abrir un puerto a mano, busque «Reenvío de puertos» (o «Port forwarding») en la página de su router. Introduzca el número de puerto y la dirección del ordenador que ha indicado la aplicación, con TCP y UDP. El número es el mismo fuera y dentro. Después marque «He abierto yo mismo el puerto en el router» en la ventana. En esa misma página del router, compare la dirección de internet (WAN) con la de la ventana. Si son distintas, su casa está detrás de la dirección del proveedor y abrir un puerto no servirá.

Si no puede cambiar la red, hay otras dos opciones. [Tailscale](#opción-2-nodo-de-salida-de-tailscale) atraviesa esas redes por sí mismo. [Un servidor propio](buy-own-vpn.es.md) no depende del internet de su casa, pero los sitios web ven la dirección del servidor y no la de su casa.

### Cuando cambia la dirección de su casa

Su proveedor puede asignarle otra dirección. Entonces los códigos antiguos dejan de funcionar y el dispositivo de la lista pide uno nuevo. Es difícil resolverlo durante un viaje, así que configure antes un nombre que siga a la dirección (DDNS): muchos routers permiten hacerlo. Escriba ese nombre en **Nombre de su casa en internet (DDNS), si lo tiene** antes de activar la salida.

## Opción 1: comandos para WireGuard

Puede usar la conexión de su ordenador de casa durante un viaje de dos maneras integradas:

El dispositivo de viaje envía el tráfico IPv4 a través del ordenador de su casa. Configure primero el reenvío, NAT y DNS en casa. IPv6 podría seguir saliendo directamente. Desactive el túnel para volver a su red habitual.

`0.0.0.0/0` · DNS `10.66.0.1`

## 1. WireGuard · UDP 51820

Mantenga el ordenador de casa encendido y sin entrar en reposo. Sustituya HOST por una dirección de WireGuard accesible desde fuera. Detrás de CGNAT puede necesitar un intermediario existente (`--relay HOST:PORT` en lugar de `--endpoint`). La vista previa comprueba sus datos sin abrir puertos ni probar si es accesible. Sin dirección, el valor predeterminado es local a este ordenador.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset home_exit --endpoint HOST:51820
```

## 2. CODE → WireGuard

En el mismo ordenador de casa y con la misma carpeta de datos, sustituya CODE por el código de confirmación de la vista previa antes de dos minutos. Ejecute los dos comandos en orden. Pegue la invitación de un solo uso cuando el segundo comando espere datos. Caduca a los 15 minutos de forma predeterminada.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

Envíe en privado solo el perfil del cliente al otro dispositivo e impórtelo en WireGuard. Conserve el perfil del equipo de casa del siguiente comando en el ordenador de casa. Aplíquelo allí y limite el acceso con su cortafuegos antes de conectarse. Los comandos preparan archivos; WireGuard, el enrutamiento y las restricciones de puertos requieren una configuración aparte. Esta conexión directa pasa fuera de la VPN actual. Manténgala desactivada si entra en conflicto con su protección.

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

Detenga el túnel, busque el identificador y sustituya PEER_ID. Tras revocar o caducar el acceso, aplique el perfil actualizado en casa o elimine el dispositivo en WireGuard. Una copia importada antes seguirá activa hasta que la actualice.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

## Opción 2: nodo de salida de Tailscale

Si ya usa Tailscale en sus propios dispositivos, se encarga de atravesar el NAT sin tocar el router:

1. Instale Tailscale en el ordenador de su casa e inicie sesión en su cuenta personal.
2. En los ajustes de Tailscale del ordenador de casa, active **Advertise exit node** (en Linux: `tailscale set --advertise-exit-node`).
3. Apruebe el ordenador de casa como nodo de salida en la consola de administración de Tailscale. Manténgalo personal y sin etiquetas si quiere gestionarlo con Workbench en Linux.
4. En su dispositivo de viaje:
   - **Linux con Proxy Workbench:** siga [Usar un nodo de salida personal de Tailscale](../gateway/tailnet-exit.md) o ejecute `proxy-workbench tailnet-exit list`, luego `preview` y después `apply --confirm`. También puede abrir **Pasarela → Salida doméstica mediante Tailscale** en la aplicación de escritorio.
   - **Windows, macOS, Android, iPhone:** abra la aplicación Tailscale, elija **Exit Node** y seleccione su ordenador de casa.
5. Cuando termine, desactive el nodo de salida en Tailscale (o ejecute `proxy-workbench tailnet-exit clear --node <NODE_ID> --confirm` en Linux).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
