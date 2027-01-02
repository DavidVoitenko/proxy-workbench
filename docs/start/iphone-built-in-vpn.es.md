---
layout: guide
lang: es
title: "VPN integrada en iPhone: qué puede y qué no puede hacer"
description: "Instale un perfil de VPN Gate en Safari, cambie de servidor a mano o elimine el perfil. Vea cuándo usar su propio servidor IKEv2."
entrance: open
order: 14.9
---

# VPN integrada en iPhone: qué puede y qué no puede hacer

[English](iphone-built-in-vpn.md)

Si puede instalar una aplicación, pruebe primero el [perfil automático](iphone-auto-switch.es.md): cambia de servidor cuando uno deja de funcionar. También puede usar [su propio servidor IKEv2](iphone-own-server.es.md). La opción de VPN Gate de abajo no necesita ni aplicación ni cuenta de desarrollador.

## Transferir su propio perfil IKEv2 con un código QR

1. Conecte el iPhone y el ordenador a la misma red de casa. En Proxy Workbench abra **Teléfono y otros dispositivos → iPhone y Apple TV → VPN integrada**.
2. Si ya tiene configurado un servidor IKEv2 en la aplicación, elija su dispositivo. Si no, elija su archivo `.mobileconfig` existente en formato XML de hasta 256 KB. Los perfiles pueden contener contraseñas y certificados: use únicamente un archivo de su propio servidor.
3. Pulse **Mostrar código QR** y no comparta el código. En un plazo de 5 minutos, use la cámara para abrirlo en Safari. Si el navegador muestra un aviso sobre el certificado, compare la dirección y la huella digital SHA-256 con la pantalla del ordenador. Cancele si no coinciden o si no puede comprobarlas. El enlace se cierra tras la primera descarga.
4. Permita la descarga, abra **Ajustes → Perfil descargado** y compruebe la dirección del servidor, los certificados y las reglas bajo demanda. Instale el perfil en menos de 8 minutos y active la VPN. A partir de ahí, ya puede apagar el ordenador.

Pulse **Cancelar descarga** para anular el enlace. Para quitar un perfil instalado, abra **Ajustes → General → VPN y gestión de dispositivos**, elija el perfil y pulse **Eliminar perfil**.

## Antes de conectarse a VPN Gate

Los voluntarios que mantienen los servidores de [VPN Gate](https://www.vpngate.net/en/) son desconocidos. Pueden ver las direcciones de los sitios y el tráfico sin cifrar. VPN Gate [guarda registros de conexión durante al menos tres meses](https://www.vpngate.net/en/about_abuse.aspx). L2TP/IPsec usa un cifrado antiguo y una clave compartida que todos conocen. Evite enviar contraseñas o datos bancarios por esta conexión.

Cuando activa esta VPN, el perfil pide al teléfono que envíe todo el tráfico por el servidor elegido. Si se corta la conexión, el tráfico puede salir sin VPN. El teléfono no cambia de servidor ni actualiza esta lista automáticamente.

## Instalar y elegir un servidor

1. En **Safari**, abra [Sin aplicaciones ni App Store](https://proxyworkbench.com/iphone.es.html#builtin). Despliegue el apartado y pulse **Ver la última comprobación**. Compruebe la fecha y los países. Si el perfil no está disponible, vea la configuración manual más abajo.
2. Pulse **Descargar perfil VPN**. Si Safari guarda `iphone-builtin.mobileconfig`, ábralo en Descargas. Pulse **Permitir**. En menos de [8 minutos](https://support.apple.com/102400), abra **Ajustes → Perfil descargado**.
3. El perfil no está firmado. Compruebe que «Proxy Workbench · VPN Gate» incluya únicamente conexiones VPN, sin certificados ni gestión del dispositivo. Pulse **Instalar** y confirme con el código del iPhone.
4. Abra **Ajustes → General → VPN y gestión de dispositivos → VPN**. Elija VPN Gate 01 y active la VPN. Para cambiar de servidor a mano, desactívela, elija otra entrada y vuelva a conectarse. Las letras indican el país de salida durante la comprobación.

Para desconectarse, desactive la VPN. Para quitar todas las entradas de este perfil, vaya a **Ajustes → General → VPN y gestión de dispositivos**, seleccione «Proxy Workbench · VPN Gate» y pulse **Eliminar perfil**.

## Si no ha funcionado

- **No hay perfil o la fecha es antigua.** El comprobador usa la [lista de VPN Gate](https://www.vpngate.net/api/iphone/) y omite los servidores marcados solo para uso académico. Comprueba dos veces la dirección de salida, el país, la respuesta web y la velocidad, con un minuto entre rondas. Si menos de tres servidores pasan la prueba, sigue disponible el perfil anterior. Un servidor puede dejar de responder después. Para actualizar la lista en el teléfono, descargue e instale el nuevo perfil.
- **Configurar una conexión a mano.** En [VPN Gate](https://www.vpngate.net/en/), busque un servidor público marcado como L2TP/IPsec y lea las condiciones del operador. En la lista de VPN, pulse **Añadir configuración VPN**, elija **L2TP** e introduzca la dirección del servidor. El [usuario, la contraseña y el secreto compartido públicos](https://www.vpngate.net/en/howto_l2tp.aspx) son todos `vpn`. Elija si quiere enviar todo el tráfico por la VPN y guarde los cambios.
- **No hay conexión.** Algunas redes bloquean L2TP/IPsec o IKEv2. Pruebe con otro servidor, el [proxy Wi-Fi](iphone-dns-proxy.es.md) o una [aplicación para iPhone](iphone.es.md) (consulte también las [apps gratuitas para iPhone](iphone-apps.es.md)). VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC y WireGuard necesitan una aplicación. El DNS cifrado por sí solo no es una VPN.

## Qué admite iOS

[Apple enumera](https://support.apple.com/guide/platform-support/sup7e57396ba/web) L2TP, IPsec e IKEv2. De iOS 17 a iOS 27, el [esquema de perfiles de Apple](https://github.com/apple/device-management/blob/release/mdm/profiles/com.apple.vpn.managed.yaml) permite varias entradas VPN (`com.apple.vpn.managed`) en un solo perfil instalado a mano. Una comprobación en Linux no garantiza que su iPhone logre conectarse.

Para L2TP sobre IPsec, [Apple documenta](https://support.apple.com/guide/deployment/depae3d361d0/web) una contraseña MS-CHAPv2 y un secreto compartido. El teléfono negocia el cifrado con el servidor: el perfil L2TP no puede elegir un cifrado concreto. El comprobador usa AES-128 o AES-256 con SHA-1. Apple no confirma de forma explícita **Conectar a petición** para esta configuración L2TP, así que conéctese a mano.

Para conexiones automáticas, use un perfil IKEv2 compatible de un servidor de confianza. Para configurarlo a mano, elija **IKEv2** en **Añadir configuración VPN** e introduzca la dirección del servidor, el ID remoto y el usuario. Use AES y SHA-2 en sistemas recientes. A partir de iOS 26, Apple eliminó DES, 3DES y SHA-1 de los ajustes del perfil IKEv2.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
