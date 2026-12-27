---
layout: guide
lang: es
title: "Su iPhone: una opción que le sirve"
description: "Responda como máximo tres preguntas cortas y obtenga una forma clara de abrir sitios bloqueados en un iPhone o iPad, con todos los pasos."
entrance: open
order: 2.5
styles:
  - iphone.css
scripts:
  - iphone.js
---

# Su iPhone: una opción que le sirve

[English](iphone.md)

No tenemos una aplicación propia en el App Store. Añade nuestro perfil a la aplicación gratuita sing-box o usa la VPN integrada. No nos hacemos responsables de los servidores de terceros.

[sing-box · Perfil con opciones](iphone-auto-switch.es.md) · [Sin aplicaciones ni App Store](iphone-built-in-vpn.es.md) · [Añadir Proxy Workbench a la pantalla de inicio](iphone-home-screen.es.md)

<div class="caution iphone-intro-caution" role="note"><p><strong>Sobre los servidores gratuitos:</strong> los gestionan desconocidos y ven qué sitios abre. No abra su banco ni escriba contraseñas a través de servidores gratuitos.</p></div>

<div class="iphone-stage" data-cable-home data-progress-tpl="Pregunta {done} de {total}" data-done-label="Su opción está lista" data-next-tpl="Probar {way}" data-announce-tpl="Opción recomendada: {way}" data-reset-announce="Respuestas borradas. Empiece por la primera pregunta." markdown="1">
<section class="iphone-picker plate" aria-label="Elija una opción para su iPhone" hidden markdown="0">
    <div class="iphone-bar">
      <div class="iphone-progress">
        <span class="iphone-dots" aria-hidden="true">
          <i class="lamp"></i>
          <i class="lamp"></i>
          <i class="lamp"></i>
        </span>
        <span class="iphone-progress-text">Pregunta 1 de 2</span>
      </div>
      <button type="button" class="station iphone-reset" hidden>Empezar de nuevo</button>
    </div>

    <fieldset class="iphone-q" data-question="pc">
      <legend><i class="lamp" aria-hidden="true"></i><span>¿Tiene un ordenador a mano?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">Sí</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">No</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="key" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>¿Tiene su propia clave o servidor?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">Sí</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">No</button>
        <button type="button" class="station" data-value="idk" aria-pressed="false">No sé qué es eso</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="open" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>¿Qué quiere abrir?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="browser" aria-pressed="false">Sitios en el navegador</button>
        <button type="button" class="station" data-value="apps" aria-pressed="false">Todas las aplicaciones</button>
      </div>
    </fieldset>

    <p class="iphone-prompt">Pulse una respuesta arriba para ver el siguiente paso.</p>
    <i class="iphone-cable-out" data-cable="down 34" aria-hidden="true"></i>
</section>

<span class="site-hidden iphone-live" role="status" aria-live="polite"></span>

<div class="iphone-ways" markdown="1">
<section class="iphone-way" id="hiddify" data-short="Hiddify con nuestra lista" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>La mejor opción para usted</span></p>

## Hiddify con nuestra lista en un toque

Funciona para todas las aplicaciones en su iPhone o iPad, sin necesidad de ordenador. Instala una aplicación gratuita desde el App Store y añade nuestra lista abierta de servidores (revisada cada 3 horas).

1. Instale **Hiddify Proxy & VPN** desde el [App Store](https://apps.apple.com/app/id6596777532), desarrollador Holistic Resilience. Es gratis y necesita iOS o iPadOS 15.5 o posterior.
2. Abra Hiddify. En el primer inicio, elija el país en el que se encuentra ahora en **Region**, u **Other** si no aparece, y pulse **Start**.
3. En el iPhone, pulse el botón de abajo para añadir nuestra lista completa de servidores (o abra la [página de servidores](https://proxyworkbench.com/servers.es.html) y pulse **Hiddify** en la fila de cualquier país que no sea el suyo). Permita abrir Hiddify.

   <p class="actions"><a class="button" href="hiddify://import/https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt">Añadir nuestra lista a Hiddify</a></p>

4. Hiddify pregunta **Add profile?**. Pulse **OK** y espere hasta que se añada la lista.
5. Pulse el botón redondo grande **Toca para conectar** (Tap to connect). Hiddify elige por sí solo el servidor más rápido.
6. El iPhone le pregunta por una configuración VPN: pulse **Permitir**, después introduzca el código del iPhone. Solo lo hace una vez.
7. Espere a que aparezca **Conectado** (Connected) y abra el sitio o la aplicación que necesite.

Si un sitio sigue sin abrirse, puede que Hiddify haya elegido un servidor en su propio país: pulse la tarjeta del servidor debajo del botón grande y elija uno de otro país.

Si el enlace de un toque no hace nada, abra la [página de servidores](https://proxyworkbench.com/servers.es.html), pulse **Copiar enlace** (o mantenga pulsado y copie el enlace **espejo** de al lado), luego en Hiddify pulse **+** arriba a la derecha y **Portapapeles** (Clipboard). Para obtener una lista nueva más adelante, pulse el botón con dos flechas en la tarjeta del perfil. Hiddify lo hacen otras personas y este proyecto no lo controla.

<div class="caution" role="note"><p>Estos servidores gratuitos los gestionan desconocidos y ven qué sitios abre. No escriba contraseñas ni abra su banco a través de ellos.</p></div>

Más detalles: [Una VPN gratis en un iPhone sin ordenador](iphone-without-computer.es.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">¿No funciona?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Probar la siguiente opción</button>
    <button type="button" class="station iphone-prev" hidden>Opción anterior</button>
    <a class="iphone-alt-link" href="it-does-not-work.es.html" hidden>Abrir la guía de ayuda</a>
  </div>
</div>
</section>

<section class="iphone-way" id="karing" data-short="Karing" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>La mejor opción para usted</span></p>

## Karing (la segunda aplicación cuando Hiddify no funciona)

Use **Karing** si Hiddify no está en su App Store, no se conecta o si quiere la automatización de Atajos del iPhone de abajo. Karing es gratis (desarrollador Supernova Nebula LLC, iOS o iPadOS 15.0 o posterior).

1. Instale [Karing](https://apps.apple.com/app/id6472431552) desde el App Store.
2. Abra la [página de servidores](https://proxyworkbench.com/servers.es.html) en el iPhone y pulse **Copiar enlace** en la fila del país que quiera (evite su propio país). Si GitHub no abre, mantenga el dedo sobre el enlace **espejo** de al lado y cópielo en su lugar.
3. Abra Karing y pulse **Accept & Continue**. Elija su idioma y pulse **Next** arriba a la derecha. En **Country Or Region**, elija dónde está ahora. Pulse **Next** y después **Done** en la última pantalla sin cambiar nada más. El menú para añadir una lista se abre solo.
4. Pulse **Import From Clipboard** y permita pegar si el iPhone lo pide.
5. En la pantalla **Add Profile Link**, la dirección ya está rellenada. Si **Remark** está vacío, escriba cualquier nombre. Pulse la marca de verificación arriba a la derecha, espere a **Added successfully** y pulse **Ok**.
6. Pulse la flecha arriba a la izquierda para volver a la pantalla principal y luego pulse el botón redondo con el escudo rojo abajo. Cuando el iPhone pregunte por una configuración VPN, pulse **Permitir** e introduzca su código.
7. Cuando el escudo se ponga verde, abra el sitio o la aplicación que necesite.

Para apagar la VPN, pulse el mismo escudo. Karing actualiza la lista solo cada 12 horas. Para actualizarla a mano, abra **My Profiles** y pulse la nube con una flecha. Compruebe el nombre del desarrollador en el App Store (Supernova Nebula LLC) para no instalar una copia de pago parecida.

<div class="caution" role="note"><p>Estos servidores gratuitos los gestionan desconocidos y ven qué sitios abre. No escriba contraseñas ni abra su banco a través de ellos.</p></div>

Más detalles: [Una VPN gratis en un iPhone sin ordenador](iphone-without-computer.es.md#si-hiddify-no-está-en-su-app-store).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">¿No funciona?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Probar la siguiente opción</button>
    <button type="button" class="station iphone-prev" hidden>Opción anterior</button>
    <a class="iphone-alt-link" href="it-does-not-work.es.html" hidden>Abrir la guía de ayuda</a>
  </div>
</div>
</section>

<section class="iphone-way" id="own-key" data-short="su propia clave" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>La mejor opción para usted</span></p>

## Su propia clave o servidor

Si ya tiene un enlace de servidor (`vless://`, `vmess://`, `ss://`, `trojan://`, `hysteria2://`, `tuic://`, `anytls://`, `wireguard://`) o una suscripción `https://`, añádalo directamente en el iPhone. Funciona sin ordenador y sigue funcionando cuando sale de casa.

1. Copie toda la línea, de la primera letra a la última.
2. Instale **Hiddify Proxy & VPN** desde el [App Store](https://apps.apple.com/app/id6596777532) (desarrollador Holistic Resilience). Si no está en su App Store, instale [Karing](https://apps.apple.com/app/id6472431552) (desarrollador Supernova Nebula LLC).
3. En Hiddify, pulse **+** arriba a la derecha y **Portapapeles** (Clipboard) (permita pegar si se lo pide). En Karing, abra **My Profiles** (o el menú de añadir), pulse **Import From Clipboard**, escriba un nombre en **Remark** si está vacío y pulse la marca de verificación arriba a la derecha.
4. Pulse el botón grande de conexión (en Karing, el escudo redondo). Cuando el iPhone pregunte por una configuración VPN, pulse **Permitir** e introduzca su código.
5. Abra el sitio o la aplicación que necesite.

**¿Tiene un proxy de pago con usuario y contraseña o prefiere que el ordenador prepare el código QR?** Abra Proxy Workbench en el ordenador, elija **Internet**, pulse **Tengo mi propio proxy**, pegue la línea y pulse **Comprobar y conectar**. Luego pulse **Todas las opciones y ajustes**, **Conectar un teléfono, televisor, consola o router**, **iPhone y Apple TV** y **Con mi servidor**. Escanee el código con la cámara del iPhone y siga la página.

Mantenga su enlace en privado: cualquiera que lo tenga puede usar su servidor. La empresa de hosting o el vendedor del proxy ve adónde va el tráfico. Guías: [Conectar su propio servidor](i-have-a-key.es.md) · [Conectar con mi propio proxy](own-proxy.es.md) · [Configurar su propio servidor](own-server.es.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">¿No funciona?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Probar la siguiente opción</button>
    <button type="button" class="station iphone-prev" hidden>Opción anterior</button>
    <a class="iphone-alt-link" href="it-does-not-work.es.html" hidden>Abrir la guía de ayuda</a>
  </div>
</div>
</section>

<section class="iphone-way" id="wifi" data-short="ordenador en el mismo Wi-Fi" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>La mejor opción para usted</span></p>

## A través del ordenador en el mismo Wi-Fi (un código QR)

No necesita ninguna aplicación en el iPhone. Su ordenador permanece encendido y comparte su conexión VPN con Safari y la mayoría de las aplicaciones por su Wi-Fi doméstico. ¿Aún no tiene Proxy Workbench? [Descárguelo para su ordenador](https://proxyworkbench.com/download.es.html).

1. En el ordenador, abra Proxy Workbench, elija **Internet**, pulse **Conectar** y espere a que aparezca **Está conectado**.
2. Pulse **Todas las opciones y ajustes**, luego **Conectar un teléfono, televisor, consola o router**, **iPhone y Apple TV** y **Sin aplicaciones, por esta Wi-Fi**. Verá un código QR.
3. Apunte la cámara del iPhone al código y abra la página. En esa página, pulse **Copiar la dirección**.
4. En el iPhone, abra **Ajustes → Wi-Fi** y pulse la “i” junto a su red.
5. Abajo del todo, abra **Configurar proxy**, elija **Automático**, pegue la dirección en **URL** y pulse **Guardar**.
6. Vuelva a la página del teléfono y pulse **Comprobar**.

**Conviene saber:** las llamadas, los juegos, el correo y algunas aplicaciones de mensajería pasan fuera del ordenador (Telegram tiene su propio botón en la misma página). Se pueden conectar hasta 8 dispositivos a la vez. Si el ordenador se apaga o pierde la conexión durante alrededor de minuto y medio, el iPhone vuelve en silencio a internet directo. **Cuando termine, vuelva a poner Configurar proxy en No** para que los sitios no se queden cargando cuando apague el ordenador.

<div class="caution" role="note"><p>Si el ordenador usa servidores gratuitos, los gestionan desconocidos y ven qué sitios abre. No escriba contraseñas ni abra su banco a través de ellos.</p></div>

Más detalles: [Conecte un iPhone: tres maneras](phone-iphone.es.md#2-sin-aplicaciones-con-esta-red-wi-fi).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">¿No funciona?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Probar la siguiente opción</button>
    <button type="button" class="station iphone-prev" hidden>Opción anterior</button>
    <a class="iphone-alt-link" href="it-does-not-work.es.html" hidden>Abrir la guía de ayuda</a>
  </div>
</div>
</section>

<section class="iphone-way" id="home-gateway" data-short="la pasarela doméstica" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>La mejor opción para usted</span></p>

## La pasarela doméstica (todas las apps, sin app en el iPhone)

Esto es para un ordenador Linux que se queda encendido en casa y conectado al router con un cable Ethernet (un NAS, una Raspberry Pi o un miniordenador con Docker; consulte los [requisitos](home-gateway.es.md#me-sirve-este-método)). El Wi-Fi en el ordenador Linux no sirve, y Docker en Windows y Mac no puede asignar a un contenedor una dirección propia en su red doméstica. No se instala nada en el iPhone y todo el tráfico IPv4 de cada aplicación pasa por la pasarela mientras esté en el Wi-Fi de casa (desactive IPv6 en el router para que el tráfico no se salga de ella).

1. Descargue [compose.gateway.yml](../../compose.gateway.yml) en una carpeta de su equipo Linux.
2. Cree un archivo `.env` junto a él usando los valores de `ip route` (ponga los valores entre comillas simples):

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   ¿Tiene su propia clave o suscripción? Escríbala en `PW_VPN_KEY='...'` y borre `PW_VPN_STRANGERS`.
3. Inicie el contenedor: `docker compose -f compose.gateway.yml up -d`.
4. Espere hasta que `docker compose -f compose.gateway.yml ps` muestre `healthy`.
5. Muestre los números exactos para su iPhone:

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

   Si su router entrega IPv6, desactive primero IPv6 en los ajustes del router; de lo contrario parte del tráfico se saltará la VPN.

6. En el iPhone, abra **Ajustes → Wi-Fi** y pulse la “i” junto a su red doméstica. Abra **Configurar IP**, elija **Manual**, introduzca la **Dirección IP**, la **Máscara de subred** y el **Router** de la salida anterior y pulse **Guardar**. Luego abra **Configurar DNS**, elija **Manual**, borre las entradas DNS anteriores, añada la dirección **DNS** de la salida y pulse **Guardar**.

Cuando salga de casa o quiera volver a internet normal, vuelva a poner **Configurar IP** y **Configurar DNS** en **Automático**. Si no responde ningún servidor VPN, el tráfico IPv4 se detiene en vez de salir directamente (con IPv6 desactivado en el router, nada sale directamente).

<div class="caution" role="note"><p>Con <code>PW_VPN_STRANGERS='yes'</code>, desconocidos gestionan los servidores y ven qué sitios abre (bancos, servicios de pago, cuentas de vendedores y servicios públicos de nuestra lista van directamente salvo que ocultar dirección esté activo). No escriba contraseñas ni abra su banco a través de servidores gratuitos.</p></div>

Más detalles: [VPN para toda la casa: consola, televisor, iPhone](home-gateway.es.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">¿No funciona?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Probar la siguiente opción</button>
    <button type="button" class="station iphone-prev" hidden>Opción anterior</button>
    <a class="iphone-alt-link" href="it-does-not-work.es.html" hidden>Abrir la guía de ayuda</a>
  </div>
</div>
</section>
</div>
</div>

<section class="iphone-auto" id="turn-on-by-itself" markdown="1">

## Encenderse sola

Puede hacer que su iPhone inicie la VPN al abrir una aplicación elegida usando la aplicación **Atajos** de Apple y **Karing**. Conéctese primero una vez de forma manual en Karing para que iOS guarde la configuración VPN.

1. Abra la aplicación **Atajos** en su iPhone y vaya a la pestaña **Automatización** abajo.
2. Pulse **+** para crear una nueva automatización y elija **App**.
3. Elija la aplicación que quiera, deje marcado **Se abre**, seleccione **Ejecutar inmediatamente** y pulse **Siguiente**.
4. Pulse **Nueva automatización en blanco**, busque **Karing**, añada su acción para activar la VPN y ponga el interruptor **ON** encendido.
5. Pulse **OK**. Ahora, al abrir esa aplicación, Karing intentará conectarse. Para apagar la VPN al salir de la aplicación, cree una segunda automatización con **Se cierra** y el mismo interruptor apagado.

**Mantenerla conectada todo el tiempo (Conectar a petición):** Karing también admite **Conectar a petición** (Connect On Demand) de iOS. Abra **Ajustes → VPN**, pulse la “i” junto a **Karing** y active **Conectar a petición** (o **Always keep connected** dentro de Karing).

**Sobre Hiddify:** Hiddify no ofrece una acción de Atajos de iOS para iniciar la VPN al abrir una aplicación, porque su túnel de iOS se inicia desde dentro de la propia aplicación (sus ajustes solo incluyen **Always-on VPN** para reconectar tras un corte). Si quiere que la VPN se inicie al abrir una aplicación concreta, use **Karing**. Tenga en cuenta que en algunas versiones de iOS el interruptor de Karing en Atajos puede no actualizar el estado: si ocurre, active el escudo dentro de Karing.

</section>

Más guías de iPhone: [las cinco aplicaciones gratuitas](iphone-apps.es.md) · [iPhone antiguo (iOS 12–14)](iphone-old.es.md) · [inicio automático por Wi-Fi o por app](iphone-auto-vpn.es.md) · [saltarse la VPN para una app](iphone-exclude-app.es.md) · [no funciona tras actualizar iOS](iphone-after-update.es.md) · [DNS cifrado y proxy Wi-Fi](iphone-dns-proxy.es.md).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
