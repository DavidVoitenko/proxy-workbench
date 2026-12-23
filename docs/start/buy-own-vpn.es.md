---
layout: guide
lang: es
title: "Una VPN segura propia: qué comprar y dónde"
description: "Qué servidor elegir, cuánto cuesta, cómo pagarlo y qué hacer después. Precios, fecha y enlaces a vendedores."
entrance: open
order: 7.5
---

# Una VPN segura propia: qué comprar y dónde

[Русский](buy-own-vpn.ru.md)

<!-- {% comment %} El sitio muestra aquí su propio aviso sobre la versión. -->
> **Necesita una versión posterior a la 3.3.3.** El número aparece al pie de la página de la aplicación. Si en la [lista de versiones](https://github.com/DavidVoitenko/proxy-workbench/releases) no hay ninguna posterior, estos botones aún no están en la aplicación.
<!-- {% endcomment %} -->

Alquile un servidor pequeño y Proxy Workbench lo convertirá en una VPN solo para usted. El alquiler cuesta unos 2–7 dólares o euros al mes; la aplicación es gratuita. No necesita usar el terminal en su ordenador. Quizá tenga que pegar uno o dos comandos preparados en la consola del servidor, en el sitio de la empresa de alojamiento.

**El botón que necesita: Una VPN propia y segura**. Está en **Herramientas** y en **Internet → Todas las opciones y ajustes**.

## ¿La necesita?

| | Servidores gratuitos | Su propio servidor | VPN de pago ya preparada |
| --- | --- | --- | --- |
| Precio | 0 | unos 2–7 $ o 2–7 € al mes | consulte al vendedor |
| Configuración | un botón | contratarlo con una empresa de alojamiento y tres pasos en la aplicación | normalmente, su aplicación y una cuenta |
| Quién ve los sitios que abre | el propietario del servidor, una persona desconocida | la empresa de alojamiento puede ver a qué direcciones se conecta el servidor | la empresa; solo sabe qué registra por lo que ella misma cuenta |
| Quién más usa la dirección | cualquiera | solo usted y las personas a quienes dé una clave | otros clientes |
| Cuántos países | muchos, aunque no siempre | uno por servidor | normalmente, muchos |
| Qué puede pasar | el servidor puede desaparecer cualquier día | pueden bloquear la dirección y necesitará otra | los sitios reconocen la dirección compartida y la rechazan |

¿Aún no lo tiene claro? Pruebe el botón gratuito **Conectar**. No use servidores gratuitos para contraseñas, el banco ni el trabajo: para eso necesita su propio servidor o una empresa de confianza.

Su propio servidor no le vuelve invisible. La empresa de alojamiento sabe quién paga. Los sitios donde inicia sesión saben quién es. La dirección siempre es la misma y solo suya, por eso los sitios pueden reconocerle.

## Qué comprar

Se llama VPS o «servidor virtual». Al contratarlo, elija estas opciones:

- **Memory:** 1 GB es suficiente; 512 MB también sirve. No hace falta pagar más.
- **Sistema:** Ubuntu o Debian sin añadidos. No elija una imagen con programas ya instalados (WordPress, LEMP o Plesk): su servidor web ocupa el puerto que necesita la VPN. En Amazon Lightsail, elija la pestaña **OS Only**.
- **Dirección:** una dirección IPv4 propia. Los planes más baratos a veces solo tienen IPv6 y no sirven.
- **Tráfico:** 500 GB al mes suelen bastar para una persona. El vídeo de alta definición consume varios gigabytes por hora. Algunos vendedores suman los datos que recibe el servidor y los que envía; en ese caso, de 1 TB le queda la mitad. Averigüe qué pasa si supera el límite: algunos reducen la velocidad y otros cobran más. En Amazon Lightsail, cada gigabyte extra cuesta desde 0,09 $; 100 GB salen más caros que el propio servidor.
- **Duración:** por horas o un mes. No pague un año entero por adelantado.
- **Clave SSH:** pegue la línea que le da la aplicación. El botón **Crear una clave para el servidor** la prepara.

No necesita paneles de control, copias de seguridad, licencias ni una segunda dirección.

## Qué país elegir

- **Cuanto más cerca, más rápido.** Normalmente, es mejor un país vecino que otro continente.
- **Los sitios que necesita deben abrirse allí.** Los servicios de IA y vídeo no funcionan en todos los países.
- **¿Quiere ocultar en qué país está?** Elija un servidor de otro país.
- **Las leyes varían.** Compruebe qué está permitido donde vive y donde está el servidor. Usted responde por lo que se haga a través de su servidor.

Algunos sitios, y a veces también los bancos, reconocen las direcciones de los centros de datos y las rechazan, aunque el servidor sea solo suyo. Por eso, contrátelo primero por horas o por un mes y compruebe los sitios que necesita.

## Cómo pagar y qué datos le pedirán

- La mayoría acepta tarjetas y PayPal. No todas aceptan criptomonedas.
- Puede que su banco rechace el pago en el extranjero. Antes de escribir los datos, consulte en el sitio del vendedor qué métodos acepta.
- A veces rechazan las tarjetas virtuales y prepago.
- A los clientes nuevos quizá les pidan confirmar el teléfono o mostrar un documento. Dé sus datos reales: podrían cancelar un pedido hecho con datos inventados o de otra persona.
- Desactive la VPN y el proxy mientras hace el pedido. Algunos vendedores lo piden.

## Cómo probarlo por poco dinero

1. Elija el pago por horas. Un servidor para una tarde cuesta unos céntimos.
2. Configúrelo y abra los sitios que necesita.
3. ¿No le sirve? **Eliminar** el servidor en el sitio de la empresa de alojamiento. Si solo lo apaga, seguirá pagando.

¿No ofrecen pago por horas? Lea si devuelven el dinero y contrate un mes.

## Empresas que alquilan servidores

**No recibimos dinero por esto ni recomendamos a ninguna en particular.** Los enlaces son normales y no nos dan nada. Los vendedores aparecen en orden alfabético.

La tabla incluye vendedores conocidos que, el día de la comprobación, cumplían todos estos requisitos:

- el precio aparece en su propio sitio y se puede consultar sin tener una cuenta;
- tienen un plan de hasta 7 $ o 7 € al mes, antes de impuestos, con al menos 512 MB de memoria, Ubuntu o Debian y una IPv4 propia;
- ese es el precio de un mes, sin compromiso anual;
- su sitio indica cómo se puede pagar.

Que una empresa no aparezca en la tabla no quiere decir que sea mala. Consultamos sus sitios, pero no compramos nada.

<!-- sellers: day -->

El 23 de diciembre de 2026 consultamos los precios y las condiciones en los sitios de los vendedores. Pueden haber cambiado: revise el sitio del vendedor antes de pagar.

<!-- /sellers: day -->

<!-- sellers: servers -->

| Vendedor | Plan más barato que sirve | Ubicación | Formas de pago | Qué piden | Cómo probarlo |
| --- | --- | --- | --- | --- | --- |
| [Akamai Cloud (Linode)](https://www.akamai.com/cloud/pricing/cpu), EE. UU. [2](https://techdocs.akamai.com/cloud-computing/docs/understanding-how-billing-works) [3](https://techdocs.akamai.com/cloud-computing/docs/manage-payment-methods) [4](https://techdocs.akamai.com/cloud-computing/docs/getting-started) [5](https://techdocs.akamai.com/cloud-computing/docs/how-to-choose-a-data-center) [6](https://techdocs.akamai.com/cloud-computing/docs/create-a-compute-instance) | Nanode 1 GB: 1 GB de memoria, 1 TB de tráfico. **5 $** al mes; 0,0075 $ por hora | EE. UU., Canadá, 7 países europeos, India, Indonesia, Japón, Singapur, Australia y Brasil | Tarjetas, PayPal y Google Pay | Un teléfono: envían un código por SMS | Por horas. Devuelven el saldo de la cuenta si lo solicita: todo si cierra la cuenta en los primeros 7 días; después, menos 5 $ |
| [Amazon Lightsail](https://aws.amazon.com/lightsail/pricing/), EE. UU. [2](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-frequently-asked-questions-faq-billing-and-account-management.html) [3](https://docs.aws.amazon.com/accounts/latest/reference/manage-acct-creating.html) [4](https://docs.aws.amazon.com/lightsail/latest/userguide/understanding-regions-and-availability-zones-in-amazon-lightsail.html) [5](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-ssh-using-terminal.html) [6](https://docs.aws.amazon.com/lightsail/latest/userguide/understanding-firewall-and-port-mappings-in-amazon-lightsail.html) | Linux, 512 MB: 512 MB de memoria y 1 TB de tráfico, sumando entrada y salida. **5 $** al mes; 0,0067 $ por hora. El plan de 3,50 $ no tiene IPv4 y no sirve | EE. UU., Canadá, 6 países europeos, 8 ubicaciones en Asia y Australia, y Brasil | La mayoría de las tarjetas de crédito | Un teléfono con código, una dirección postal y un medio de pago | Por horas. AWS promete hasta 200 $ de saldo a los nuevos clientes |
| [Contabo](https://contabo.com/en/vps/cloud-vps-10/), Alemania [2](https://contabo.com/blog/kb/103000269311-which-currencies-are-accepted-by-contabo/) [3](https://contabo.com/blog/kb/103000280031-can-i-cancel-or-revoke-my-new-contabo-product/) [4](https://help.contabo.com/en/support/solutions/articles/103000271271-how-do-i-connect-to-my-contabo-server-for-the-first-time-) | Cloud VPS Core 4: 8 GB de memoria, sin límite fijo de tráfico, con «uso razonable». **6,40 €** al mes. Se suman 2 € una sola vez al pagar un mes; el impuesto depende de su país | Europa, América, Asia y Australia | Tarjetas y PayPal. En euros, también transferencia y Skrill. No acepta criptomonedas | No lo encontramos en las páginas consultadas | Los particulares pueden desistir durante los primeros 14 días |
| [DigitalOcean](https://www.digitalocean.com/pricing/droplets), EE. UU. [2](https://docs.digitalocean.com/platform/billing/manage-payment-methods/) [3](https://docs.digitalocean.com/support/can-i-have-a-refund/) [4](https://docs.digitalocean.com/platform/regional-availability/) [5](https://docs.digitalocean.com/products/droplets/how-to/connect-with-ssh/) | Basic Droplet 512 MiB: 512 MB de memoria y 500 GB de tráfico. **4 $** al mes; 0,00595 $ por hora | EE. UU., Canadá, Países Bajos, Alemania, Reino Unido, India, Singapur y Australia | Tarjetas, PayPal, Google Pay, Apple Pay y Alipay; no todos pueden usar monedas estables. No acepta tarjetas virtuales ni prepago | Un método de pago. Con PayPal, un pago de prueba de 5 $ | Por segundos. No devuelve el dinero |
| [Hetzner](https://www.hetzner.com/cloud/regular-performance/), Alemania [2](https://www.hetzner.com/cloud/) [3](https://docs.hetzner.com/accounts-panel/accounts/payment-faq/) [4](https://docs.hetzner.com/general/security-and-identify/fraud-prevention-faq/) [5](https://docs.hetzner.com/cloud/billing/faq/) [6](https://docs.hetzner.com/cloud/servers/getting-started/connecting-to-the-server/) [7](https://docs.hetzner.com/cloud/servers/faq/) | CPX02: 1 GB de memoria y 20 TB de tráfico; 500 GB en Singapur. **5,49 €** al mes; 0,0088 € por hora. Con IPv4, sin IVA, en Finlandia. En Alemania cuesta 6,49 € y en Singapur, 7,99 €. Ese día, los planes Cost-Optimized aparecían como «no disponibles» | Alemania, Finlandia y Singapur; en EE. UU. cuesta más | Tarjetas, PayPal, débito SEPA y transferencia. No acepta Apple Pay ni criptomonedas | Puede pedir pasaporte o documento de identidad, o un pago por adelantado con su propia tarjeta. Pide registrarse sin VPN | Por horas |
| [IONOS](https://www.ionos.com/servers/vps-usa), Alemania [2](https://www.ionos.com/servers/vps) | VPS S+: 2 GB de memoria y tráfico sin límite. **6 $** al mes. Precio del sitio de EE. UU.; podrían añadir impuestos | EE. UU., Reino Unido, Alemania y España | Visa, Mastercard, American Express, Discover y PayPal (en el sitio de EE. UU.) | No lo encontramos en las páginas consultadas | Devuelve el dinero durante 30 días. Puede cancelar cuando quiera |
| [Kamatera](https://www.kamatera.com/pricing/), EE. UU. e Israel [2](https://www.kamatera.com/faq/answer/which-payment-methods-do-you-accept/) [3](https://www.kamatera.com/faq/answer/do-you-accept-paypal/) [4](https://www.kamatera.com/faq/answer/how-many-ip-addresses-can-i-add-to-my-server/) [5](https://www.kamatera.com/tos/) | Basic 1 GB: 1 GB de memoria y 5 TB de tráfico. **4 $** al mes | EE. UU., Canadá, 7 países europeos, Israel, Hong Kong, Japón, Singapur y Australia | Tarjetas a nombre del titular. PayPal después del primer pago con tarjeta | Una tarjeta con comprobación bancaria (3-D Secure). Sin ella, piden un depósito de 10 $ | 30 días gratis para un servidor, hasta 1 TB de tráfico; hace falta una tarjeta. Elimine el servidor antes de que termine el plazo o empezarán a cobrarle automáticamente. No devuelven el mes en curso |
| [LunaNode](https://www.lunanode.com/pricing), Canadá [2](https://www.lunanode.com/locations) [3](https://www.lunanode.com/terms) [4](https://dynamic.lunanode.com/info) [5](https://wiki.lunanode.com/index.php/Frequently_asked_questions) | m.1s: 1 GB de memoria y 1 TB de tráfico. **3,50 $** al mes; 0,00486 $ por hora | Canadá (Toronto) | Tarjetas, PayPal y Bitcoin | Pide registrarse sin VPN ni proxy. Permite usar una VPN propia, pero no una pública | Por horas y pagado por adelantado. Devuelve el saldo si lo solicita |
| [OVHcloud](https://www.ovhcloud.com/en-ie/vps/), Francia [2](https://us.ovhcloud.com/vps/) [3](https://docs.ovhcloud.com/en/guides/account-and-service-management/managing-billing-payments-and-services/manage-payment-methods) [4](https://docs.ovhcloud.com/en/guides/account-and-service-management/managing-billing-payments-and-services/ovh-orders) [5](https://docs.ovhcloud.com/en/guides/bare-metal-cloud/virtual-private-servers/starting-with-a-vps) [6](https://api.ovh.com/1.0/order/catalog/public/vps?ovhSubsidiary=IE) | VPS-1: 4 GB de memoria, tráfico sin límite o 500 GB en Asia. **4,49 €** al mes pagando mes a mes, sin IVA, para Irlanda. Los 3,81 € que aparecen en la página exigen comprometerse 12 meses (el enlace 6 es la lista pública de precios). Ese día no quedaban unidades | Europa, EE. UU., India, Singapur y Australia | Tarjetas y PayPal | Puede revisar el pedido manualmente y pedir documentos | Los particulares pueden desistir durante los primeros 14 días; se descuentan los días usados |
| [Vultr](https://www.vultr.com/pricing/), EE. UU. [2](https://api.vultr.com/v2/plans?type=vc2) [3](https://docs.vultr.com/support/platform/billing/what-payment-methods-do-you-accept) [4](https://docs.vultr.com/support/platform/billing/what-is-vultrs-refund-policy) [5](https://docs.vultr.com/platform/create-an-account) [6](https://docs.vultr.com/how-to-access-your-vultr-vps) | Cloud Compute 1 GB: 1 GB de memoria y 1 TB de tráfico. **5 $** al mes; 0,007 $ por hora. 512 MB con IPv4 cuesta 3,50 $, solo cerca de Nueva York. El plan de 2,50 $ no tiene IPv4. Las cifras vienen de la lista pública de planes (enlace 2): no pudimos abrir la página de precios | 31 ciudades en seis continentes | Tarjetas, PayPal, Alipay, UnionPay y criptomonedas mediante BitPay | Una dirección de correo y un método de pago | Por horas. No devuelve el dinero |
| [Webdock](https://webdock.io/en/pricing), Dinamarca [2](https://webdock.io/en/docs/webdock-control-panel/shell-users-and-sudo/working-default-admin-sudo-user) [3](https://webdock.io/en/docs/webdock-control-panel/getting-started/managing-shell-users) [4](https://webdock.io/en/docs/webdock-control-panel/shell-users-and-sudo/how-to-get-shell-access) | VPS Essential: 2 GB de memoria y 1 TB de tráfico de salida. **2,15 €** al mes | Dinamarca | Tarjetas y PayPal | No lo encontramos en las páginas consultadas | Un mes es el plazo mínimo. No devuelve el dinero |

<!-- /sellers: servers -->

Los números junto a cada nombre llevan a las otras páginas donde consultamos la información.

**Nombre de usuario.** La aplicación se lo pedirá. Según los sitios de los vendedores:

<!-- sellers: logins -->

- Amazon Lightsail: `ubuntu` o `admin` (Debian)
- Contabo: `root`
- DigitalOcean: `root`
- Hetzner: `root`. La consola del sitio pide una contraseña; **Rescue → Reset Root Password** genera una
- LunaNode: `ubuntu` o `debian`
- OVHcloud: `ubuntu` o `debian`
- Vultr: `root`
- Webdock: en un servidor vacío, cree usted el usuario en el panel (**Shell Users**): asígnele la clave y active **Passwordless Sudo**. `admin` solo está en imágenes con servidor web, que no sirven para este caso

<!-- /sellers: logins -->

Para los demás, consulte el correo sobre el servidor. Casi siempre es `root`.

## Señales de un vendedor poco fiable

- El precio está muy por debajo del de los demás de la tabla o prometen «para siempre por un solo pago».
- El sitio no indica el nombre de la empresa, la dirección ni las condiciones para devolver el dinero.
- Solo aceptan criptomonedas o una transferencia a una persona particular.
- Prometen «anonimato total», «todo está permitido» o «nunca se bloquea».
- Venden una clave lista o un «servidor VPN configurado», en vez de uno vacío: el vendedor conserva el acceso.
- Piden la contraseña del correo o el archivo de clave. A una empresa de alojamiento seria solo le hace falta la línea que empieza por `ssh-ed25519`.

## Después de comprarlo: tres pasos

1. **Contratarlo.** En la aplicación, abra **Todas las opciones y ajustes → Una VPN propia y segura** y pulse **Crear una clave para el servidor**. Copie la línea en el campo «SSH key» del pedido. ¿El servidor ya está creado o no aparece ese campo? Copie el comando y péguelo en la consola del servidor, en el sitio de alojamiento.
2. **Pegar la dirección.** Se parece a `203.0.113.5` y aparece en el panel de alojamiento o en el correo. Compruebe el nombre de usuario.
3. **Configurar.** La aplicación indica qué cambiará en el servidor y muestra su huella digital. Compárela con la del sitio de alojamiento. ¿No aparece allí? Junto a la huella hay un comando para verla en la consola. ¿Coinciden? Pulse **Configurar el servidor** y después **Conectar**.

Teléfono: al terminar la configuración, pulse **Mostrar el código en un teléfono** y apunte la cámara hacia él. Más información: [Android](phone-android.es.md) y [iPhone](phone-iphone.es.md).

## Si no funciona

- **«El servidor no dejó entrar a la aplicación».** Compruebe el nombre de usuario y la clave. Pulse otra vez **Crear una clave para el servidor**: será la misma. Pegue el comando en la consola del servidor. El nombre de la aplicación debe ser el que usó para entrar en la consola.
- **La consola pide una contraseña.** Está en el panel de alojamiento o en el correo del servidor; muchas veces puede restablecerla allí. ¿La consola no permite pegar texto? Escriba el comando.
- **«El servidor está configurado, pero no responde desde aquí».** El sitio de alojamiento tiene su propio cortafuegos. Abra allí los puertos que indica la aplicación. Al principio, Amazon Lightsail solo abre los puertos 22 y 80 para Ubuntu y Debian.
- **«Este servidor no sirve. Use un servidor virtual normal con Debian o Ubuntu»** o **«Another program on the server already holds a port the VPN needs, most often a web server. Install plain Ubuntu or Debian on the server again in the hosting panel (this erases it), then set it up once more».** Vuelva a instalar Ubuntu o Debian sin añadidos desde el panel de alojamiento. Se borrará todo lo que había en el servidor.
- **Un sitio que necesita no le deja entrar.** Pruebe otro país u otro vendedor. Para servicios de IA hay [una comprobación específica](ai-services.es.md).
- **Ya no lo necesita.** Elimine el servidor desde el sitio de alojamiento o seguirá pagando.

¿Tiene otras dudas? [Configure su propio servidor](own-server.es.md).

## Cómo mantenerlo seguro

- **Actualice el sistema una vez al mes.** La aplicación no lo hace. En la consola del servidor, escriba `sudo -i`, después `apt update && apt upgrade`, y reinicie el servidor desde el panel de alojamiento.
- **Proteja su cuenta de alojamiento.** Quien entre en ella tendrá el control del servidor. Use una contraseña que no utilice en ningún otro sitio y active el acceso en dos pasos.
- **No dé a nadie el archivo de clave ni la contraseña del servidor.** Para un amigo basta con el código o el enlace de la aplicación. Usted tendrá que responder por lo que haga esa persona a través de su servidor.

## Si necesita un proxy y no una VPN

Un proxy cambia la dirección de un programa o del perfil de un navegador. No cifra todo lo que hace el ordenador. El vendedor ve qué sitios abre a través de él. Compre proxies con usuario y contraseña: sin esos datos, cualquiera que conozca la dirección puede usarlos.

| Tipo | Qué es | Para qué sirve | Precio razonable |
| --- | --- | --- | --- |
| Centro de datos | La dirección de un servidor | Rápido y barato: consultar precios, usar scripts y abrir sitios con poca protección | Unos 0,5–2,5 $ al mes por una dirección propia; unos 3 $ por cien compartidas |
| Residencial | La dirección de una conexión doméstica | Sitios que rechazan direcciones de centros de datos | Unos 1–8 $ por gigabyte |
| Móvil | La dirección de una red móvil | Sitios con controles más estrictos; para los demás suele ser un gasto inútil | Desde 2 $ por gigabyte o unos 10 $ al día por una dirección |

Los proxies compartidos son más baratos, pero puede que un sitio ya los haya bloqueado por lo que hicieron otras personas. Los residenciales se cobran por gigabytes: ver vídeos con ellos sale caro. Pregunte al vendedor de dónde salen las direcciones domésticas y si sus propietarios dieron permiso.

### Vendedores de proxies

Aplicamos el mismo criterio: precio visible en el sitio sin abrir una cuenta, primer pedido pequeño sin llamada ni contrato y formas de pago indicadas en la página. No incluimos vendedores que afirman vender solo a empresas. **No recibimos dinero por esto ni recomendamos a ninguno en particular.**

<!-- sellers: proxies -->

| Vendedor | Centro de datos | Residencial | Móvil | Formas de pago | Qué piden | Cómo probarlo |
| --- | --- | --- | --- | --- | --- | --- |
| [DataImpulse](https://dataimpulse.com/) [2](https://dataimpulse.com/residential-proxies/) [3](https://docs.dataimpulse.com/billing/payment-methods) | 0,50 $ por GB | 1 $ por GB | 2 $ por GB | Tarjetas, Google Pay, Apple Pay y Alipay; criptomonedas tras comprobar la identidad | Un documento si paga con criptomonedas | Primer pedido de 5 $; los siguientes, desde 50 $. Prometen devolver el dinero del primero en 7 días; no devuelven las criptomonedas |
| [Decodo](https://decodo.com/proxies/residential-proxies/pricing) [2](https://decodo.com/proxies/datacenter-proxies/pricing) [3](https://decodo.com/proxies/mobile/pricing) | 100 compartidos por 3,50 $ al mes | 4 $ por GB | 8 $ por GB; 4 $ con el descuento de ese día | Tarjetas, PayPal, Google Pay, Apple Pay, Alipay y criptomonedas (no para todos los tipos) | No lo encontramos en las páginas consultadas | 3 días y 100 MB gratis; después, el plan se activa automáticamente. Devuelven el dinero en 14 días si usa como máximo el 20 % |
| [IPRoyal](https://iproyal.com/pricing/residential-proxies/) [2](https://iproyal.com/pricing/datacenter-proxies/) [3](https://iproyal.com/pricing/mobile-proxies/) [4](https://help.iproyal.com/en/articles/7222680-what-payment-methods-do-you-offer) [5](https://help.iproyal.com/en/articles/7215815-what-is-your-refund-policy-for-residential-proxies) | 5 propias por 9 $ durante 30 días | 7,35 $ por GB | 10,11 $ al día o 130 $ por 30 días para una dirección | Tarjetas, PayPal, Google Pay, Apple Pay, Alipay y criptomonedas | Con PayPal, una prueba de identidad | Para las residenciales, devolución en 24 horas si no funcionan y se han usado como máximo 100 MB. No devuelven las criptomonedas |
| [Oxylabs](https://oxylabs.io/pricing/residential-proxy-pool) [2](https://oxylabs.io/pricing/datacenter-proxies) [3](https://oxylabs.io/products/residential-proxy-pool) [4](https://developers.oxylabs.io/help-center/billing-and-payments/what-forms-of-payment-do-you-accept) [5](https://oxylabs.io/products/mobile-proxies/pricing) [6](https://oxylabs.io/kyc-and-safety) | 1 $ al mes por una dirección | 5 $ por GB | 7,50 $ por GB | Tarjetas, PayPal, Google Pay y Apple Pay. No acepta criptomonedas | Todos rellenan un formulario: empresa, datos de contacto y motivo. El vendedor dice que rechaza al menos una cuarta parte de las solicitudes | El plan más barato cuesta 15 $ al mes y no hay devoluciones. Prueba gratis solo si la solicita |
| [Proxy-Seller](https://proxy-seller.com/) [2](https://proxy-seller.com/price/) [3](https://proxy-seller.com/return/) | Desde 0,49 $ por dirección; el pedido indica la duración | 3,50 $ por GB | Desde 10 $ por dirección; el pedido indica la duración | Tarjetas, PayPal y criptomonedas | No lo encontramos en las páginas consultadas | Si no funciona, en 24 horas devuelven el dinero o dan otro proxy |
| [Rayobyte](https://rayobyte.com/pricing/) [2](https://portal.rayobyte.com/en/support/solutions/articles/64000256657-what-payment-methods-do-you-accept-) [3](https://portal.rayobyte.com/en/support/solutions/articles/64000256660-does-rayobyte-process-refunds-) | 2,50 $ al mes por una dirección de EE. UU.; piden al menos 5 | 3,50 $ por GB | Desde 250 $ al mes | Tarjetas y PayPal. No acepta criptomonedas | No lo encontramos en las páginas consultadas | Prueba gratis sin tarjeta. Para centros de datos, devuelve el dinero durante 2 días |
| [Webshare](https://www.webshare.io/pricing) | 100 compartidos por 2,99 $ al mes | 3,50 $ por GB | No encontramos precio | Tarjetas; Google Pay y Apple Pay en el teléfono | No lo encontramos en las páginas consultadas | 10 compartidos y 1 GB al mes gratis, sin tarjeta. Devuelve el dinero en 2 días si apenas se han usado |

<!-- /sellers: proxies -->

No inventamos los datos: «no lo encontramos» significa que no figuraba en las páginas consultadas. Podrían añadirse impuestos.

### Compruébelo antes de hacer un pedido grande

1. Compre lo mínimo: una dirección, un gigabyte o un día.
2. En el ordenador, pulse **Tengo mi propio proxy**; en Android, abra **Más → Mi servidor o proxy**. Pegue la línea del vendedor y pulse **Comprobar y conectar**.
3. En la página [Velocidad y limpieza](../vpn/speed-and-cleanliness.md), revise el país, la velocidad y las listas donde aparece la dirección.
4. Abra el sitio que necesita. ¿Funciona durante uno o dos días? Entonces compre más.

¿No funciona? Escriba enseguida al vendedor: muchas veces solo tiene uno o dos días para pedir el reembolso.

¿Algo no funciona? Pregúntele a una IA o [escriba al proyecto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
