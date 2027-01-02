---
layout: guide
lang: es
title: "VPN para toda la casa: consola, televisor, iPhone"
description: "Conecte una PlayStation, Xbox, Switch, Apple TV, televisor o teléfono mediante un solo contenedor Docker en Linux, cambiando solo Puerta de enlace y DNS."
entrance: open
order: 34
---

# VPN para toda la casa: consola, televisor, iPhone

[English](home-gateway.md)

## ¿Me sirve este método?

**Lo que necesita:**

- Un ordenador Linux siempre encendido y conectado al router con un **cable Ethernet** (una Raspberry Pi con sistema de 64 bits, un miniordenador o un NAS que ejecute Docker con `macvlan`).
- Kernel de Linux **4.11 o posterior**, `/dev/net/tun` y `nf_tables` (necesario para el modo cerrado predeterminado). Muchos NAS antiguos, incluidos muchos modelos Synology, pierden `/dev/net/tun` al reiniciar o usan el kernel 4.4 y no cumplen estos requisitos. Compruébelo primero en el ordenador Linux:

  ```sh
  uname -r; ls /dev/net/tun /proc/sys/net/ipv4/ip_unprivileged_port_start
  ```

  La versión del kernel debe ser `4.11` o superior y ambas rutas deben existir.
- El Wi-Fi en el ordenador Linux no sirve para este modo (`macvlan` necesita una tarjeta por cable), y Docker en Windows y Mac no puede asignar a un contenedor una dirección propia en su red doméstica.

**Cuándo es mejor otra opción:**

Si no tiene un ordenador Linux conectado por cable y encendido todo el tiempo, la pasarela de Docker no le sirve. Aun así, puede ejecutar la [pasarela web en Mac o Windows](#sin-linux-en-mac-o-windows) para dispositivos concretos (HTTP y HTTPS con nombre de sitio visible), o usar el [modo solo DNS para un televisor](#si-solo-puede-cambiar-el-dns) si el televisor solo permite cambiar el DNS. También existen otras opciones:

- [Xbox](xbox.es.md): un punto de acceso móvil de Windows, un cable Ethernet desde un ordenador Windows o un router.
- [PlayStation](playstation.es.md) y [Nintendo Switch](nintendo-switch.es.md): un proxy desde un teléfono Android o un ordenador.
- [Android TV y Google TV](android-tv.es.md): instale Workbench VPN directamente en el televisor.
- Samsung, LG y Apple TV: un cable HDMI, duplicación de pantalla completa o un router ([televisor, consola o router](tv-console-router.es.md)).

Ejecute un contenedor en ese ordenador Linux y cambie solo **IP**, **Puerta de enlace** y **DNS** en el dispositivo. No se instala nada en la consola ni en el televisor, y el router sigue igual.

> **Límites reales:** los servidores gratuitos pertenecen a desconocidos y sus dueños ven qué sitios abre su casa (bancos, servicios de pago, cuentas de vendedores y servicios públicos [de nuestra lista](../vpn/finance-domain-sources.md) van directamente salvo que active ocultar dirección). Los servidores gratuitos sirven para la tienda, vídeo y descargas, **no** para juegos en línea con amigos: son lentos para jugar y a menudo no pasan UDP. Para jugar en línea o para uso diario en casa, es mejor [su propio servidor](i-have-a-key.es.md).

### Si solo puede cambiar el DNS

En un ordenador Mac o Windows puede ejecutar un modo sencillo solo DNS para un televisor que solo permita cambiar el DNS:

```sh
python -m proxy_workbench.vpn.home.desktop tv --host 192.168.1.10 --device 192.168.1.60 --port 19101 --site example.com --router-dns 192.168.1.1 --allow-direct
```

Cómo funciona:

- Solo reciben respuesta los dispositivos indicados con `--device`. No es un resolvedor abierto, y cada petición tiene límites estrictos de tamaño y frecuencia.
- Para cada sitio indicado con `--site` (y sus subdominios), el DNS responde con la dirección de este ordenador y rechaza los atajos de IPv6 y HTTPS/SVCB.
- Las conexiones HTTPS con nombre de sitio visible (SNI) se envían sin modificar por el puerto fijo de su servidor personal (`--port`). Ese puerto debe apuntar a su propio servidor TLS, Reality o WireGuard con ocultar dirección desactivado y protección simple activada.
- Los demás sitios y su DNS salen directamente por `--router-dns`. Debe pasar `--allow-direct` para confirmarlo de forma explícita.

Límites reales:

- Solo se admite HTTPS con nombre de sitio visible. Encrypted ClientHello (ECH) y las aplicaciones con su propio DNS no se capturan.
- Si está activada una protección más fuerte (corte sin VPN, ocultar dirección, doble protección o Tor), el programa se niega a iniciarse.
- Para volver atrás, detenga el comando con `Ctrl+C` y vuelva a poner el DNS del televisor en **Automático**.

En el contenedor Docker de Linux sigue sin existir un modo solo DNS. También puede [usar un router con su propio servidor](home-router.es.md). Para aplicaciones con campos de proxy, usuario y contraseña, consulte [Home Assistant](home-assistant-vpn.es.md).

### Si usa Starlink

Necesita un puerto Ethernet en el router o un adaptador compatible. Conecte el ordenador por cable. El televisor debe poder alcanzarlo en la misma red doméstica. Una red de invitados aislada puede impedir que el televisor abra la página de comprobación. Use las direcciones de su propia red como se muestra abajo. Deje el router en su modo normal. No hace falta activar el modo Bypass ni abrir puertos hacia internet.

## Configuración

1. Descargue [compose.gateway.yml](../../compose.gateway.yml) en una carpeta de su ordenador Linux conectado por cable (Raspberry Pi, miniordenador o NAS compatible).
2. Cree un archivo `.env` junto a él con su tarjeta de red por cable, su subred doméstica, la dirección del router y una dirección libre para el contenedor (escriba los valores entre comillas simples):

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   El comando `ip route` en este ordenador muestra estos datos. En la línea `default via 192.168.1.1 dev eth0`, el router aparece después de `via` y la tarjeta después de `dev`. `PW_NET_CARD` debe ser la interfaz Ethernet por cable conectada al router, no Wi-Fi. Para el contenedor elija una dirección que nadie use, mejor cerca del final de la subred.

   ¿Tiene una clave o suscripción? Escríbala en `PW_VPN_KEY='...'` y borre `PW_VPN_STRANGERS`.
3. Inicie el contenedor: `docker compose -f compose.gateway.yml up -d`.
4. Espere hasta que `docker compose -f compose.gateway.yml ps` muestre `healthy`.
5. Muestre los números y pasos exactos para cada dispositivo, además del país y la latencia del servidor activo:

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

6. En su PlayStation, Xbox, Switch, Apple TV, televisor (Android TV, Google TV, Samsung o LG), iPhone, Android o Windows, abra los ajustes de red, elija IP y DNS **Manual** (o **Estático**) e introduzca los cuatro valores del comando anterior: dirección IP del dispositivo, máscara de subred (o longitud de prefijo), puerta de enlace (router) y DNS. En un iPhone, pulse primero **Guardar** en **Configurar IP**, luego abra **Configurar DNS**, borre las entradas anteriores, añada la dirección DNS y pulse **Guardar**.

## Pasos para un televisor

Los nombres de los menús varían ligeramente según el modelo y el año. Introduzca los cuatro números que muestra el comando `steps` (IP del dispositivo, máscara de subred o longitud de prefijo, puerta de enlace y DNS). Tanto en **Puerta de enlace** como en **DNS** va la dirección del contenedor.

- **Android TV / Google TV:** si el televisor permite instalar archivos APK, es más sencillo instalar [Workbench VPN directamente en el televisor](android-tv.es.md) sin ordenador Linux. Para usar la pasarela doméstica, abra **Ajustes → Red e Internet → su red Wi-Fi o Ethernet → Configuración de IP → Estática**. Introduzca la IP del dispositivo, la puerta de enlace, la longitud de prefijo (por ejemplo `24`) y DNS 1.
- **Samsung (Tizen):** abra **Ajustes → General (o Conexión) → Red → Estado de red → Config. IP**. Cambie **Config. IP** a **Introducir manualmente** (y **Config. DNS** a **Introducir manualmente** si aparece aparte), luego rellene Dirección IP, Máscara de subred, Puerta de enlace y Servidor DNS.
- **LG (webOS):** abra **Ajustes (icono de engranaje) → Todos los ajustes → General → Red** (en versiones antiguas de webOS: **Todos los ajustes → Red**). Elija **Conexión por cable (Ethernet)** o **Conexión Wi-Fi → Otros ajustes Wi-Fi → Ajustes avanzados de Wi-Fi → Editar**. Desactive **Establecer automáticamente**, rellene Dirección IP, Máscara de subred, Puerta de enlace y Servidor DNS y pulse **Conectar**.
- **Roku:** la pasarela no se puede usar aquí. La [configuración de red de Roku](https://support.roku.com/en-us/article/connect-to-wifi) pide solo cable o Wi-Fi, la red y la contraseña, sin campos de puerta de enlace ni DNS. Use un router con su propio servidor o una [zona Wi-Fi de Windows](tv-samsung-lg.es.md#through-a-windows-computer).

## ¿De verdad mi consola pasa por la VPN?

**En un dispositivo con navegador** (televisor, teléfono, ordenador) abra `http://` y la dirección del contenedor, por ejemplo `http://192.168.1.250`. En unos segundos la página dirá una de estas cosas:

- *Este dispositivo pasa por la VPN*, con el país y la latencia.
- *Este dispositivo no pasa por la VPN*, y qué debe escribir.
- *Ningún servidor funciona ahora*, y si el dispositivo está bloqueado o sale directamente.

La página solo informa. No hay nada que pulsar y solo se abre en dispositivos autorizados a usar el contenedor.

La marca verde «VPN is working» aparece cuando el navegador ha accedido a la página interna de la pasarela tanto por dirección como por nombre y la pasarela está conectada a la VPN. Esto comprueba la configuración del navegador. No verifica todas las aplicaciones ni IPv6. Para compartir el resultado, recorte una captura solo con el recuadro de la marca y los tres pasos. La dirección del dispositivo queda fuera.

**Para una consola sin navegador**, pregunte al contenedor qué ruta usó cada dispositivo en los últimos diez minutos:

```sh
docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container devices
```

```text
Ahora: la VPN funciona, latencia 48 ms.

Dispositivos de los últimos 10 minutos:

  Dispositivo    Por la VPN      Directo        Rechazado
  192.168.1.50   hace 5 s        -              -
  192.168.1.70   -               hace 1 min     -   (siempre directo)
  192.168.1.99   -               -              hace 2 min
```

La dirección de la consola aparece en sus ajustes de red. Abra la tienda en ella y vuelva a mirar: el tiempo en **Por la VPN** debe actualizarse. **Rechazado** también puede indicar una conexión sin cifrar: con servidores gratuitos el contenedor la detiene porque el dueño del servidor podría leerla. La lista se guarda en memoria durante diez minutos y no almacena sitios.

## Reglas distintas para distintos dispositivos

Todos los ajustes van en el archivo `.env`. Cada dispositivo se indica por su dirección; varias se separan con comas. Así que asigne a ese dispositivo una **dirección fija**: introdúzcala a mano en el dispositivo o resérvela en el router. Tras un cambio ejecute `docker compose -f compose.gateway.yml up -d`.

### El televisor sigue funcionando cuando falla la VPN

```sh
PW_VPN_DIRECT_WHEN_DOWN='192.168.1.70'
```

Mientras funcione un servidor, el televisor pasa por la VPN como los demás. Cuando no funcione ninguno, sale a internet directamente y los demás dispositivos quedan bloqueados. El cambio tarda hasta un minuto y, en cuanto vuelve un servidor, el televisor regresa a él. Mientras sale directamente, los sitios ven su dirección real y lo que esté bloqueado no se abrirá.

Un dispositivo que también figure en `PW_VPN_DEVICES` permanece bloqueado: esa lista significa «solo por la VPN». Si se apaga el contenedor, ningún dispositivo que lo use tendrá internet.

### Modo infantil

```sh
PW_VPN_KIDS='192.168.1.60, 192.168.1.61'
```

Para estos dispositivos el contenedor bloquea sitios para adultos: unos 48 000 nombres de la [lista pública de Steven Black](https://github.com/StevenBlack/hosts), con todo lo que dependa de ellos. Descarga la lista por la VPN y la renueva una vez por semana. Si la actualización falla, sigue vigente la lista anterior. Si no hay ninguna lista, como en el primer inicio, estos dispositivos se quedan **sin internet** hasta que se descargue.

**Es una ayuda, no una garantía.** Solo conoce los nombres de la lista, así que un sitio nuevo puede pasar, igual que imágenes en buscadores, mensajería y redes sociales. Un menor puede saltárselo con datos móviles, otra VPN o proxy en el dispositivo, otra dirección o puerta de enlace en los ajustes de red, IPv6 si sigue activo en el router o un navegador que oculte los nombres de los sitios. El contenedor tampoco puede activar el filtro familiar de un servicio DNS para un solo dispositivo, porque usa un único DNS para todos. Configure también el control parental del teléfono, la consola o el televisor.

### Menos anuncios

```sh
PW_VPN_BLOCK_ADS='yes'
```

Para todos los dispositivos el contenedor bloquea nombres de anuncios y rastreadores, con la misma lista que el interruptor **Bloquear anuncios y rastreadores** en la aplicación de ordenador. Ayuda en televisores, donde no se puede instalar un bloqueador. Los anuncios que llegan desde la misma dirección que el vídeo, como en YouTube, se mantienen. Si alguna aplicación deja de funcionar, elimine la línea.

### Juegos

```sh
PW_VPN_UDP='yes'
```

Los juegos y la voz necesitan UDP, y muchos servidores gratuitos no lo admiten. Con este ajuste el contenedor prueba hasta ocho servidores activos tras conectarse y se queda con el que admita UDP con menor latencia. Tarda alrededor de medio minuto y las descargas pueden cortarse mientras tanto. No cambia de servidor mientras alguien juega. `devices` y `steps` muestran la latencia.

## Compruebe IPv6

El contenedor solo gestiona IPv4. Si su router entrega IPv6, los dispositivos conservan la dirección IPv6 y el DNS IPv6 del router, así que parte de su tráfico sale directo por el router saltándose la VPN, incluso cuando no responde ningún servidor VPN.

- **Cómo notarlo:** los detalles de red del dispositivo muestran una dirección IPv6 o un DNS IPv6 (direcciones largas con dos puntos `:`), un sitio para comprobar IP muestra su dirección o país habitual en lugar del país de la VPN o los sitios siguen abriéndose aunque no responda ningún servidor VPN.
- **Cómo arreglarlo:** desactive primero IPv6 en los ajustes del router (la mayoría de los televisores, consolas y teléfonos no tienen un interruptor propio de IPv6). En Windows también puede desactivar **Protocolo de Internet versión 6 (TCP/IPv6)** en las propiedades del adaptador de red.

## Sin Linux: en Mac o Windows

Si no tiene un ordenador Linux siempre encendido, puede ejecutar en primer plano una pasarela web IPv4 en un ordenador Mac o Windows normal para dispositivos concretos:

```sh
python -m proxy_workbench.vpn.home.desktop gateway --host 192.168.1.10 --device 192.168.1.60 --port 19101 --ipv4-only
```

- `--host` es la dirección de este ordenador en una red doméstica privada (no en un Wi-Fi público ni en un adaptador virtual).
- `--device` es la dirección de cada dispositivo autorizado a usar la pasarela (repita `--device` para añadir más, hasta 16).
- `--port` es un puerto fijo de su servidor personal abierto en Proxy Workbench (su propio servidor TLS, Reality o WireGuard, nunca un servidor ajeno).
- `--ipv4-only` confirma que IPv6 está desactivado en el dispositivo.

Qué permanece seguro:

- El programa no cambia rutas, reglas de cortafuegos, proxy del sistema ni ARP en este ordenador, y no activa el reenvío de paquetes. Compartir Internet debe estar desactivado.
- Cuando lo detiene con `Ctrl+C`, o si el programa falla, la red de este ordenador queda exactamente como estaba antes.
- Si el puerto del servidor VPN se detiene, cambia o deja de estar disponible, la pasarela se detiene y no envía el tráfico web del dispositivo directamente.

Qué necesita y límites reales:

- Los puertos 53, 80 y 443 deben estar libres en `--host` (en macOS, abrir puertos por debajo de 1024 requiere permisos de administrador, por ejemplo `sudo`).
- Este modo solo admite HTTP y HTTPS por IPv4 con nombre de sitio visible (SNI). No admite UDP, juegos en línea ni SNI oculto (ECH).
- En cada dispositivo elija IPv4 **Manual** (o **Estático**). Conserve su propia dirección IP y su máscara de subred. Ponga solo en **Puerta de enlace** y **DNS** la dirección del ordenador (`--host`). Para devolver un dispositivo a internet normal, vuelva a cambiar su IP y DNS a **Automático**.

## Tráfico nocturno de los dispositivos de casa

Puede ver qué dispositivo de casa descarga cuánto entre medianoche y las 06:00 y hacia dónde, contado solo en memoria en este ordenador. Está desactivado de forma predeterminada, se conserva como máximo 24 horas (o hasta el día natural siguiente), tiene un límite de 512 filas, nunca se guarda en un archivo y nunca se envía fuera. Solo funciona en el modo de pasarela para toda la casa, no en el modo solo DNS para televisor.

- En Mac o Windows, añada `--night` al comando `gateway` anterior. Los totales se muestran al pulsar `Ctrl+C`.
- En la pasarela Docker de Linux, inicie el comando del contenedor con `python -m proxy_workbench.vpn.home.night --gateway` y consulte los totales actuales con `python -m proxy_workbench.vpn.home.night show`.

## Cuando un servidor se detiene y cómo volver atrás

El contenedor debe seguir en marcha todo el tiempo que los dispositivos lo usen. En el modo cerrado predeterminado, el bloqueo se activa desde el primer momento en que arranca el contenedor (salvo uno o dos segundos mientras inicia): mientras no responda ningún servidor VPN, el tráfico **IPv4** de esos dispositivos se detiene en vez de salir directamente. Con IPv6 desactivado en el router o en el dispositivo, nada sale directamente.

Para devolver un dispositivo a internet normal, cambie sus ajustes de IP y DNS otra vez a **Automático** (en LG: vuelva a activar **Establecer automáticamente**).

¿Solo el televisor debe seguir conectado, o todos? Consulte [el televisor sigue funcionando cuando falla la VPN](#el-televisor-sigue-funcionando-cuando-falla-la-vpn). `PW_VPN_WHEN_DOWN='direct'` permite que todos los dispositivos salgan directamente.

Todos los ajustes y cómo funciona por dentro: [despliegue con Docker](../automation/docker.md#home-gateway).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
