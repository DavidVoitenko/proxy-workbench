---
layout: guide
lang: es
title: "¿Es seguro?"
description: "Quién ve los sitios que abre, qué puede hacer con un servidor ajeno y qué hacer si ya escribió una contraseña."
entrance: open
order: 4
---

# ¿Es seguro?

[English](is-it-safe.md)

Un servidor de otra persona sirve para páginas y vídeos. No lo use para contraseñas, el banco, el trabajo ni documentos.

Otras personas administran los servidores y proxies gratuitos. No las conocemos y no podemos responder por ellas. La aplicación obtiene sus direcciones de listas públicas de internet. Nadie sabe por qué alguien deja un servidor abierto para todo el mundo; incluso podría ser un proxy que quedó abierto por error.

## Quién ve qué

<!-- who-sees -->

| Forma de conexión | Quién ve los sitios que abre | Sirve para | No sirve para |
| --- | --- | --- | --- |
| **Servidor gratuito** | Su propietario, una persona desconocida. También ve su dirección. | Páginas y vídeos sin iniciar sesión | Contraseñas, banco, trabajo, documentos y torrents |
| **Proxy gratis** | Su propietario, una persona desconocida, que también ve su dirección. Su proveedor de internet también: la conexión al proxy casi nunca está cifrada. | Páginas públicas y ver un sitio como se ve desde otro país | Contraseñas, banco, trabajo, documentos y torrents |
| **Proxy o VPN de pago** | El vendedor, que también ve su dirección y normalmente sabe quién pagó. Con un proxy sin cifrado, también los ve su proveedor de internet. | Lo que confiaría al vendedor | El banco y los documentos, salvo que confíe plenamente en el vendedor |
| [**Su propio servidor**](own-server.es.md) | La empresa de alojamiento ve adónde va el tráfico del servidor y normalmente sabe quién lo paga. No hay desconocidos. | Cuentas, correo y tareas cotidianas. El banco podría rechazar la dirección del servidor. | Compartirlo con desconocidos: lo que hagan parecerá que lo hizo usted |
| **Sin servidor** | Su proveedor de internet, como siempre. | Todo lo que hace con su conexión habitual, incluido entrar en el banco | Ocultar su dirección: los sitios la ven |

Una clave que alguien publica para todo el mundo en un chat o canal también da acceso a un servidor gratuito: lo administra otra persona. La aplicación no puede distinguir esa clave de una propia y la trata como si fuera suya.

Una clave gratuita de WARP es distinta: en ese caso, Cloudflare, una empresa, ocupa el lugar del propietario y también ve su dirección.

¿Por qué no usar torrents? Todas las personas que comparten el mismo archivo ven la dirección del servidor y su propietario recibe las quejas. Además, un programa de torrents podría saltarse la conexión y mostrar su dirección real.

## Qué le protege

- **Cifrado de los sitios: `https://`.** Con él, el propietario del servidor ve el nombre del sitio, pero no lo que usted lee ni escribe. Cualquier página que el navegador marque como «No es seguro» se puede leer y modificar. Si el navegador le avisa del certificado, cierre la página.
- **Comprobación de certificados.** Antes de conectarse, la aplicación abre un sitio real a través del servidor y comprueba su certificado. No usa servidores que lo sustituyan.
- **Páginas sin cifrar.** La aplicación no permite abrir páginas normales `http://` mediante los servidores y proxies gratuitos que encuentra: su propietario podría leerlas y modificarlas. En el teléfono puede permitirlas hasta que se desconecte: **Más → Para usuarios con experiencia → Qué está protegido ahora**. Sí se abren si usa una clave que añadió usted.
- **Dos servidores.** La conexión puede pasar por dos servidores seguidos. El primero ve su dirección, pero no los sitios; el segundo ve los sitios, pero no su dirección. Es más lento. No ayuda si los dos pertenecen a la misma persona o si el segundo es un proxy sin cifrado. También está **Sellada**, en un ordenador en **Todas las opciones y ajustes → Protección: normal, estricta o doble** y en Android en **Más → Protección**: un servidor con Cloudflare WARP detrás, para que el propietario del servidor no vea los sitios que visita y Cloudflare no vea su dirección. [Más información](../vpn/double-protection.md)

## Lo que la aplicación no puede hacer

- Averiguar quién administra un servidor gratuito ni qué registra. La comprobación confirma que funciona, no que sea de confianza.
- Comprobar todos los sitios. Un servidor podría falsificar uno que no se haya comprobado; entonces solo le avisará el navegador.
- Vigilar un proxy que haya copiado en otro programa. Estas comprobaciones no funcionan allí.
- Ocultarle a un sitio quién es si ha iniciado sesión.
- Protegerle de un virus en un archivo ni de un sitio falso.
- Ocultarle a su proveedor de internet que usa una VPN.

## Si ya ha escrito algo a través de un servidor desconocido

1. Desconéctese. Haga lo demás con su conexión habitual. Si el sitio no se abre, use su propio servidor o una VPN de confianza.
2. Cambie la contraseña de ese sitio y de cualquier otro donde use la misma.
3. Active el acceso en dos pasos: una contraseña y un código.
4. En los ajustes de la cuenta, cierre la sesión en los demás dispositivos.
5. ¿Introdujo los datos de una tarjeta? Llame al banco al número impreso en ella.

Si la dirección del sitio era correcta y el navegador no lo marcó como «No es seguro» ni le mostró una advertencia, lo más probable es que nadie viera la contraseña. Aun así, es mejor cambiarla.

## Qué depende de usted

- **La ley.** Las leyes sobre VPN y proxies varían de un país a otro. Infórmese sobre las de su país: usted es responsable del uso que haga de la aplicación ([¿Es legal una VPN donde vive?](is-vpn-legal.es.md)).
- **En el trabajo.** El uso comercial e interno está permitido según nuestras licencias; pregunte primero a su administrador de TI ([¿Puedo usarla en el trabajo?](use-at-work.es.md)).
- **Sin cuenta ni anuncios.** La aplicación no requiere registro, anuncios ni documentos ([VPN sin registro, sin anuncios y sin documentos](no-account-no-ads.es.md)).
- **Los servidores de otras personas.** No los use para ataques, correo basura, intrusiones ni descargas enormes. También los usan otras personas.
- **Sin garantía.** La aplicación es gratuita y no tiene garantía, tal como indican sus licencias: [la del ordenador](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE) y [la de Android](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE). Esta página no es asesoramiento legal. [Términos de uso](../terms.md)

## Dónde encontrar esta información en la aplicación

- **En el ordenador:** **Internet → Todas las opciones y ajustes → ¿Es seguro?** También hay un enlace en la pregunta que aparece antes de usar servidores gratuitos y debajo de la lista de proxies.
- **En un teléfono Android:** **Más → Ayuda → ¿Es seguro?**

## Si tener una VPN en el teléfono le pone en riesgo

En Android, abra **Más → Una aplicación discreta**:

- **Icono y nombre en la pantalla principal.** Elija Calculadora, Notas, Tiempo o Reloj para la pantalla principal y Android TV. Los avisos se vuelven neutros y permanecen ocultos en la pantalla de bloqueo. El botón de ajustes rápidos y el widget de la pantalla principal también quedan neutros, o puede quitarlos. Android sigue mostrando el nombre real en sus ajustes, el icono de VPN en la barra de estado mientras está conectada y el aviso que exige el sistema.
- **Bloqueo de la aplicación.** Exija la huella, la cara, el PIN o el patrón del teléfono para abrirla, al instante o después de 1 o 5 minutos en segundo plano. Las páginas nunca aparecen en la lista de aplicaciones recientes. La conexión, el botón de ajustes rápidos y los botones del aviso siguen funcionando para que siempre pueda desconectarse.
- **Borrar todo.** Tras una confirmación, elimina del teléfono todas las conexiones, los ajustes, las listas y los informes guardados, y cierra la aplicación, dejándola como recién instalada.

¿No sabe qué necesita? [Proxy, VPN, Tor o DNS](vpn-proxy-tor-dns.es.md). ¿Quiere quitar una VPN? [Desactívela o elimínela](turn-off-vpn.es.md) y [cancele el pago](cancel-vpn-subscription.es.md).

¿Prefiere no usar servidores de desconocidos? Elija [un proxy o una VPN de alguien de confianza](i-have-a-key.es.md), o configure [su propio servidor](own-server.es.md). En [Privacidad](../privacy.md) encontrará las direcciones a las que se conecta la aplicación.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
