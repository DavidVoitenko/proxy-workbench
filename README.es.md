<!-- Generated. Edit packaging/readme/es.yml and run python packaging/readme/build.py -->

<div align="center">

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.webp"><img src="docs/assets/hero-light.webp" alt="Una puerta de jardín abierta y un camino luminoso hacia un globo brillante, un portátil y un teléfono con un gran botón redondo de encendido" width="100%"></picture>

# Proxy Workbench

**VPN y proxies gratis en una sola aplicación. Un botón, sin cuenta.**

Pulse **Conectar**: la aplicación busca una opción que abra los sitios bloqueados y se conecta sola.

<a href="#download"><img src="docs/assets/readme/download.es.svg" alt="Descarga" height="56"></a>

Windows · macOS · Linux · Android · iPhone con una aplicación del App Store

<a href="#download"><img src="https://img.shields.io/github/v/release/DavidVoitenko/proxy-workbench?label=versi%C3%B3n&amp;color=0f9d6b" alt="versión" height="20"></a> <a href="#download"><img src="https://img.shields.io/github/downloads/DavidVoitenko/proxy-workbench/total?label=descargas&amp;color=0f9d6b" alt="descargas" height="20"></a> <a href="LICENSE"><img src="https://img.shields.io/static/v1?label=licencia&amp;message=MIT&amp;color=0f9d6b" alt="licencia" height="20"></a>

<sub><a href="README.md">English</a> · <a href="README.ru.md">Русский</a> · <a href="README.uk.md">Українська</a> · <a href="README.pl.md">Polski</a> · <a href="README.de.md">Deutsch</a> · <a href="README.fr.md">Français</a> · <b>Español</b> · <a href="README.pt.md">Português</a> · <a href="README.it.md">Italiano</a> · <a href="README.tr.md">Türkçe</a> · <a href="README.ja.md">日本語</a> · <a href="README.zh-CN.md">简体中文</a></sub>

</div>

<a id="download"></a>

## Descargar 4.0.0

Descargue el primer archivo de su fila. En Windows y Mac no hace falta instalar nada más. La primera vez que se conecte, la aplicación descarga por sí sola otro componente, de unos 20 MB, desde GitHub o una copia en SourceForge.

<details>
<summary>¿Windows o macOS le avisa sobre el archivo? Cómo comprobarlo y abrirlo</summary>

Las versiones 4.0.0 para Mac y Windows no tienen firma del editor, por eso el sistema muestra un aviso. Primero compruebe que nadie haya sustituido el archivo: su SHA-256, una huella de 64 caracteres, debe coincidir con la línea correspondiente de [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS). **No abra el archivo** si falta la suma de comprobación o no coincide. Que la suma coincida no confirma quién publicó el archivo.

Sustituya `FILE` por el nombre del archivo:

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`<br>
Linux · `sha256sum 'FILE'`

[Qué hacer paso a paso si el sistema le muestra un aviso](docs/download-warnings.md#if-your-system-warns-about-a-download). ¿Qué Mac tiene? En el menú de Apple, **Acerca de este Mac** indica el chip o el procesador. ¿Va a actualizar? [Guarde primero una copia de sus datos](docs/storage.md#move-to-another-computer): cierre la aplicación y copie usted mismo toda la carpeta de datos. La copia integrada no incluye sus enlaces VPN, servidores propios ni proxies guardados.

</details>

| Sistema | Descarga |
| --- | --- |
| **Windows** (x64, casi cualquier PC) | [Instalador](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe) · [ZIP portátil](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-portable.zip) |
| **Mac**, chip de Apple (M1 y posteriores) | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.zip) |
| **Mac**, procesador Intel | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.zip) |
| **Linux** | [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage) · [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-arm64.AppImage) |
| **Android** 10 o posterior (ARM64, la mayoría de los teléfonos) | [Workbench VPN (APK)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk) · [SHA-256](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk.sha256) |
| **iPhone** | [Tres formas de conectarse sin usar una aplicación nuestra](docs/start/phone-iphone.es.md) |
| Cualquier sistema con Python 3.11 o posterior | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy_workbench-4.0.0-py3-none-any.whl) · [Instalación](docs/manual.en.md#install) |

[Todas las descargas](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v4.0.0) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) · [Código fuente](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-v4.0.0.tar.gz)

¿GitHub no se abre? [Pase la aplicación sin internet](docs/start/without-internet.es.md).

<p align="center"><a href="docs/start/connect.es.md"><img src="docs/assets/screenshots/open/connected.webp" alt="La página Internet muestra la conexión, el país y el gran botón redondo" width="76%"></a> <a href="docs/start/phone-android.es.md"><img src="docs/assets/screenshots/open/android-on.webp" alt="Workbench VPN en un teléfono: conectada, el país y la velocidad" width="21%"></a></p>

<table>
<tr>

<td width="50%" valign="top">

### Abrir sitios bloqueados

Una VPN gratis para su ordenador y su teléfono.

**1.** Abra la aplicación y elija **Internet**.

**2.** Pulse **Conectar**. La aplicación le pregunta una vez si puede usar servidores gratuitos de otras personas.

**3.** Espere a que aparezca **Estás conectado** o **Activado, sin servidor** y entre en el sitio.

**[Cómo conectarse paso a paso →](docs/start/connect.es.md)**

</td>

<td width="50%" valign="top">

### Encontrar proxies que funcionen

Direcciones gratis para pruebas, scripts y programas.

**1.** Elija **Prueba** y escriba un sitio que tenga permiso para comprobar, o deje el campo vacío.

**2.** Pulse **Buscar**. La aplicación conserva solo los proxies que de verdad abren el sitio.

**3.** Pulse **Copiar** o configure su programa con una dirección que cambie de proxy automáticamente.

**[Cómo encontrar proxies paso a paso →](docs/start/find-free-proxies.es.md)**

</td>

</tr>
</table>

## Gratis o con su propio proxy o servidor

La aplicación es gratis en cualquier caso. Empiece con un botón. Si quiere una dirección fija, use un proxy que haya comprado. ¿Ha comprado una VPN? Use entonces la aplicación de esa VPN.

|  | Servidores gratuitos de otras personas | Su propio proxy | Su propio servidor, para personas con experiencia |
| --- | --- | --- | --- |
| **Precio** | Gratis | El precio que pida el proveedor | Alquiler de un servidor pequeño a una empresa de alojamiento |
| **Velocidad** | Cambia cada vez. La aplicación usa el más rápido que encuentra | Suele ser estable; depende del proveedor | Estable, nadie más lo comparte con usted |
| **Quién ve los sitios que visita** | Un desconocido que administra el servidor. Con un proxy gratis o sin servidor, también su proveedor de internet | El vendedor y su proveedor de internet | La empresa de alojamiento puede ver las direcciones y sabe quién paga |
| **Para qué sirve** | Sitios, noticias y vídeos. No para contraseñas ni para entrar en el banco | Uso diario, una dirección estable y el país que elija | Uso diario, correo y trabajo; también puede compartirlo con su familia |
| **Cómo empezar** | [Pulse un botón](docs/start/connect.es.md) | [Pegue la línea del vendedor](docs/start/own-proxy.es.md) | [Deje que la aplicación lo configure](docs/start/own-server.es.md) |

## Todo lo que puede hacer

| Qué puede hacer | En el ordenador | En un teléfono Android |
| --- | --- | --- |
| Abrir sitios bloqueados con un botón | ✓ | ✓ |
| Elegir el país | ✓ | ✓ |
| Conectarse mediante su propio proxy | ✓ | ✓ |
| Dejar el banco fuera de la VPN | ✓ | ✓ |
| Averiguar por qué no se abre un sitio | ✓ | ✓ |
| Encontrar una opción que acepten los servicios de IA | ✓ |  |
| Recuperar Telegram sin servidor | ✓ |  |
| Guardar una reserva de servidores para redes donde solo se abren sitios autorizados | ✓ | ✓ |
| Encontrar proxies gratis y probarlos con sus sitios | ✓ |  |
| Una dirección para programas, con proxies que van cambiando detrás | ✓ |  |
| Pasar la aplicación sin internet | ✓ | ✓ |
| Volver a conectarse después de reiniciar | ✓ | ✓ |
| Actualizarse sola | ✓ | ✓ |
| API, MCP, n8n y Docker | ✓ |  |

¿Le ha servido la aplicación? Deje una estrella en la parte superior de esta página para que otras personas también la encuentren.

<a href="https://github.com/DavidVoitenko/proxy-workbench"><img src="docs/assets/readme/star.svg" alt="Star" height="44"></a>

No GitHub account? Send somebody the [link to the website](https://davidvoitenko.github.io/proxy-workbench/).

### VPN en su ordenador

- **[Un botón](docs/start/connect.es.md).** La aplicación busca por sí sola una opción: sin servidor, mediante servidores gratuitos o proxies gratis comprobados.
- **[País](docs/start/connect.es.md).** El más rápido o cualquiera de la lista.
- **[Su propio proxy](docs/start/own-proxy.es.md).** Pegue la línea del vendedor y pulse **Comprobar y conectar**.
- **[Si un servidor deja de funcionar](docs/start/connect.es.md),** la aplicación pasa al siguiente que funcione. Si ha permitido usar servidores gratis, puede ser uno de ellos.
- **[Todo el ordenador o el navegador](docs/start/whole-computer.es.md).** Con un interruptor, todos los programas usan la VPN. Si no lo activa, la VPN protege el navegador y la mayoría de los programas.
- **[Qué sitios](docs/start/whole-computer.es.md).** Todos, solo los de su lista o todos salvo esos, como el banco.
- **[Sitios que deben abrirse](docs/start/connect.es.md).** Indique hasta ocho y la aplicación se conecta solo mediante una opción que los abra todos.
- **[Ocultar siempre mi dirección](docs/start/connect.es.md).** La aplicación descarta las opciones sin servidor. Si no activa **Todo el ordenador**, las llamadas del navegador y de algunos programas aún pueden saltarse la VPN.
- **[Quedarse sin conexión si se corta](docs/start/whole-computer.es.md).** Al principio está desactivado. Así, los sitios del navegador esperan a la VPN en vez de abrirse sin ella. Para todos los programas, active también **Todo el ordenador**.
- **[Conectarse de nuevo al reiniciar](docs/start/connect.es.md)** si marca **Conectar al encender el ordenador**. Si está activado **Todo el ordenador**, pulse usted **Conectar**: el sistema pide permiso cada vez.
- **[Menú junto al reloj](docs/start/connect.es.md)** en Mac. En Windows, active primero **Modo avanzado**; después, **Cómo funciona → La capa en segundo plano → Mostrar el icono de la bandeja del sistema**, y pulse **Aplicar**.
- **[Abrir un sitio sin servidor](docs/start/site-does-not-open.es.md).** La aplicación envía el nombre del sitio por partes y algunos filtros no lo detectan.
- **[Telegram](docs/start/telegram.es.md).** Recupere los mensajes sin servidor ni cuenta en ningún otro sitio.
- **[DNS cifrado](docs/manual.en.md#open).** La aplicación busca las direcciones de los sitios por un canal protegido. Si nadie responde, se lo pregunta a su red como antes.
- **[Otra dirección](docs/manual.en.md#open).** Use otro servidor o solicite una dirección nueva para su módem, proxy móvil o servidor en la nube.
- **[Por qué no se abre un sitio](docs/start/site-does-not-open.es.md).** Escriba la dirección y verá el motivo explicado con claridad y un botón que puede ayudarle.

### Android

- **[El mismo botón en el teléfono](docs/start/phone-android.es.md).** Una aplicación nuestra, sin ordenador ni cuenta.
- **[Países](docs/start/phone-android.es.md).** El más rápido o el que elija.
- **[Qué aplicaciones usan la VPN](docs/start/phone-android.es.md).** Deje fuera el banco y otras aplicaciones.
- **[Su propio proxy](docs/start/phone-android.es.md).** Pegue la línea del vendedor o escanee un código.
- **[¿No se abre un sitio?](docs/start/phone-android.es.md)** El teléfono encuentra el motivo por sí solo.
- **[Compartir con alguien cercano](docs/start/without-internet.es.md).** La aplicación pasa de un teléfono a otro, incluso sin internet.

La aplicación para Android se probó en un emulador con Android 10 y 14 y se conectó en un teléfono real. Todavía no se ha probado en una red con bloqueos reales.

<p><img src="docs/assets/screenshots/open/android-on.webp" alt="Workbench VPN en un teléfono: conectada, el país y la velocidad" width="30%"> <img src="docs/assets/screenshots/open/android-countries.webp" alt="Workbench VPN: la página Países, con barras que indican la rapidez de respuesta de cada país" width="30%"> <img src="docs/assets/screenshots/open/android-own-proxy.webp" alt="Workbench VPN: la página Mi propio proxy con el botón Comprobar y conectar" width="30%"></p>

### iPhone, tres formas

- **[Sin nada propio](docs/start/phone-iphone.es.md).** El ordenador encuentra servidores gratuitos y le da al teléfono una lista que se actualiza sola.
- **[Sin ninguna aplicación](docs/start/phone-iphone.es.md).** El iPhone se conecta a internet a través de su ordenador, por la misma red Wi-Fi.
- **[Con su propio proxy](docs/start/phone-iphone.es.md).** Tras escanear un código del ordenador, el teléfono funciona sin él.

Estas opciones se probaron sin un iPhone real.

### Servicios de IA

- **[Una comprobación real](docs/start/ai-services.es.md).** ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney y Mistral: ¿cada servicio acepta su dirección y su país?
- **[Buscar una opción y conectar](docs/start/ai-services.es.md).** Marque los servicios que necesita y la aplicación buscará una dirección que acepten todos.

### Redes donde solo se abren sitios autorizados

- **[Una comprobación](docs/start/allowed-sites-only.es.md).** Averigüe si su red es una de ellas. Por ahora, la aplicación solo conoce los sitios autorizados de un país. La guía explica cómo comprobarlo a mano.
- **[Guardar una reserva](docs/start/allowed-sites-only.es.md).** Mientras la red siga abierta, la aplicación guarda hasta 200 servidores activos para cuando ya no se pueda descargar nada.

Nadie puede garantizar una forma de salir de una red así. Depende del operador y de la región, y cambia cada día.

### Para otras personas

- **[Pasar la aplicación sin internet](docs/start/without-internet.es.md).** En una memoria USB, por Wi-Fi o con códigos en la pantalla.
- **[Con contraseña](docs/start/without-internet.es.md).** Puede llevarse los servidores que funcionan en un solo archivo protegido.
- **[Conectar un teléfono](docs/start/phone-iphone.es.md)** con un código QR.

### Proxies

- **[Listas gratuitas](docs/start/find-free-proxies.es.md).** Hay 112 listas públicas activadas desde el principio y puede añadir las suyas.
- **[Sus proxies, escritos de cualquier forma](docs/start/own-proxy.es.md).** Pegue una línea, una tabla, un mensaje del proveedor o un enlace.
- **[Conectar a una VPN mediante proxies gratuitos](docs/start/free-proxies-vpn.es.md).** La aplicación se conecta solo si sus sitios se abren a través del proxy.
- **[Comprobar sus sitios](docs/start/check-my-list.es.md).** Haga solicitudes reales tantas veces como quiera y compruebe que la respuesta sea la esperada.
- **[País, velocidad y tiempo de respuesta](docs/speed-test.md)** de cada proxy.
- **[Anonimato](docs/manual.en.md#check).** Compruebe si un proxy le revela su dirección al sitio.
- **[Certificados falsos](docs/start/free-proxies-vpn.es.md).** Se descarta un proxy si se detecta que sustituye el certificado de un sitio comprobado.
- **[Motivos](docs/manual.en.md#check).** Cada fallo se explica: no responde, la contraseña es incorrecta, el sitio lo rechaza y otros motivos.
- **[Historial](docs/manual.en.md#check).** Se guardan las comprobaciones anteriores para que vea qué proxies duran más.
- **[Programar comprobaciones](docs/schedule-cli.md).** La aplicación vuelve a comprobarlos cuando quiera, también desde un servidor doméstico.
- **[Cuentas de pago](docs/provider-adapters.md).** Importe su lista del proveedor y compare proveedores con sus propios sitios.
- **[Fácil con el router de casa](docs/start/find-free-proxies.es.md).** Si el router rechaza conexiones nuevas, la búsqueda va más despacio y vuelve a intentarlo.

<a href="docs/start/find-free-proxies.es.md"><img src="docs/assets/screenshots/open/quick-start-found.webp" alt="La aplicación ha encontrado proxies que funcionan y muestra el botón Copiar" width="100%"></a>

### Una dirección para sus programas

- **[Una dirección](docs/start/one-address.es.md),** `127.0.0.1:8899` con nombre de usuario y contraseña, acepta HTTP y SOCKS5 y usa un proxy que funciona para cada conexión.
- **[Cambiar automáticamente](docs/exit-rotation.md)** cuando falla la conexión o cada pocos minutos, si activa la opción. Si un sitio https:// lo rechaza, pulse **Cambiar ahora** o pida a su script que lo haga.
- **[También sus proxies propios y de pago](docs/exit-rotation.md)**, con un límite diario para los de pago.
- **[Proxies móviles](docs/exit-rotation.md).** La aplicación llama al enlace del proveedor y espera una dirección nueva.
- **[Mantener la misma dirección](docs/manual.en.md#gateway).** El nombre de sesión del inicio de sesión mantiene el mismo proxy durante el tiempo que indique.
- **[Grupos](docs/group-ports.md).** Un puerto para un país y otro para otra tarea.
- **[Su red doméstica](docs/manual.en.md#gateway).** Otros dispositivos pueden usar la dirección con una contraseña.

### Exportar

- **[Archivos](docs/manual.en.md#export).** TXT, CSV, JSON, una lista para proxychains, un archivo PAC o un formato propio.
- **[Navegadores antidetección](docs/antidetect.md).** AdsPower, Dolphin Anty, GoLogin, Multilogin, Octo Browser, Undetectable, Incogniton, MoreLogin y Kameleo.
- **[Clash y sing-box](docs/manual.en.md#export).** Perfiles listos para estos clientes.
- **[Su propio rango IPv6](docs/ipv6-prefix.md).** Un servidor alquilado se convierte en un proxy con una dirección nueva en cada conexión.

### Automatización

- **[API](docs/api.md).** Inicia comprobaciones y consulta los resultados por HTTP local.
- **[MCP](docs/mcp-status.md).** Un servidor local para agentes de IA. Solo lee datos hasta que le dé permiso para hacer más.
- **[n8n](docs/n8n.md).** Nodos comunitarios `n8n-nodes-proxy-workbench`.
- **[Docker](docs/docker.md).** Comprobaciones, API y puerta de enlace en un servidor o NAS.
- **[GitHub Action](docs/github-action.md).** Tests a list of proxies, or your own proxy server, in a repository and makes a badge with real numbers.
- **[Extensión para el navegador](docs/browser-extension.md)** para Chrome y Firefox. También hay archivos listos para [Home Assistant](docs/home-assistant.md), [Grafana](docs/group-metrics.md) y [Crawlee](docs/crawlee.md).
- **[Línea de comandos](docs/guide.md).** Casi todo funciona también en una terminal: `proxy-workbench --help` con el paquete de Python, `proxy-workbench-cli --help` con el instalador de Windows.

### Comodidad y privacidad

- **12 idiomas,** tema oscuro y claro.
- **[La aplicación se actualiza sola](docs/auto-update.md)** desde GitHub y comprueba el archivo primero. En Mac, el último paso lo hace usted; Android puede pedirle confirmación. Puede desactivar esta opción.
- **Sin cuenta** ni estadísticas de uso.
- **[Sus enlaces y resultados se quedan en su ordenador](docs/privacy.md),** en una carpeta junto con los ajustes.
- **[Pasar a otro ordenador](docs/start/new-computer.es.md).** Cierre la aplicación y copie usted mismo toda la carpeta de datos. La copia integrada no incluye sus enlaces VPN, servidores propios ni proxies guardados.

### Para usuarios con experiencia

- **[Conectar su propio servidor](docs/start/i-have-a-key.es.md).** Enlaces y suscripciones: VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC, AnyTLS, WireGuard y AmneziaWG.
- **[Configurar un servidor nuevo de una vez](docs/start/own-server.es.md).** Alquile uno con Debian o Ubuntu. La aplicación le muestra cada cambio y lo configura.
- **[Compartir su conexión a internet](docs/start/help-relatives.es.md).** Alguien cercano se conecta a través de su ordenador, con el límite diario que usted decida.
- **[Su propio servidor de entrada](docs/start/own-entry-server.es.md).** Son siete pasos y la dirección se comprueba antes de que pague más.
- **[Tor](docs/start/connect.es.md).** Necesita Tor Browser en el ordenador. Incluye puentes para redes que bloquean Tor.
- **[Cloudflare WARP](docs/start/connect.es.md).** La aplicación consigue un enlace gratis cuando acepta las condiciones de Cloudflare.
- **[Psiphon](docs/manual.en.md#open).** Funciona con el cliente de consola de Psiphon y su archivo de configuración, que debe aportar usted.
- **[Cuando nada más funciona](docs/manual.en.md#open).** Un túnel por DNS o un servidor para llamadas (TURN).
- **[Ayudar a otras personas a usar Tor](docs/manual.en.md#open).** Su ordenador retransmite tráfico cifrado durante las horas que elija.
- **[Contar qué funciona con su operador](docs/manual.en.md#open).** Un texto sin datos personales que puede leer antes de publicarlo.

No necesita nada de esto para empezar. Pruebe primero el botón.

<a id="where-it-works"></a>

## Where it works

There is no table yet. It appears when at least five people have written about the same kind of network in one country.

**[Tell whether it works in your network](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml)**: four choices, two minutes. What you post on GitHub is public and shows your GitHub name. If that can harm you, do not post: everything in the app works without it.

## Guías según lo que quiera hacer

¿No sabe por dónde empezar? [Cuatro preguntas le llevan a la página adecuada](docs/start/choose.es.md).

- **Abrir sitios:** [en este ordenador](docs/start/connect.es.md) · [en Android](docs/start/phone-android.es.md) · [en iPhone](docs/start/phone-iphone.es.md) · [con mi propio proxy](docs/start/own-proxy.es.md) · [servicios de IA](docs/start/ai-services.es.md) · [Telegram](docs/start/telegram.es.md) · [en todo el ordenador](docs/start/whole-computer.es.md)
- **Proxies:** [encontrar gratis](docs/start/find-free-proxies.es.md) · [conectarse a través de ellos](docs/start/free-proxies-vpn.es.md) · [comprobar una lista](docs/start/check-my-list.es.md) · [una dirección para un programa](docs/start/one-address.es.md) · [scripts, agentes de IA y n8n](docs/start/api-mcp-n8n.es.md)
- **Dar la aplicación a alguien:** [sin internet](docs/start/without-internet.es.md)
- **Problemas:** [no funciona](docs/start/it-does-not-work.es.md) · [no se abre un sitio](docs/start/site-does-not-open.es.md) · [solo se abren unos pocos sitios](docs/start/allowed-sites-only.es.md) · [pasar a otro ordenador](docs/start/new-computer.es.md) · [desinstalar la aplicación](docs/start/remove-the-app.es.md)
- **Para usuarios con experiencia:** [su propio servidor](docs/start/i-have-a-key.es.md) · [un servidor nuevo](docs/start/own-server.es.md) · [su propio servidor de entrada](docs/start/own-entry-server.es.md) · [compartir su internet](docs/start/help-relatives.es.md)

[Guía de usuario](docs/manual.en.md) · [Todos los documentos](https://davidvoitenko.github.io/proxy-workbench/guides.es.html) · [Sitio web](https://davidvoitenko.github.io/proxy-workbench/)

## Qué conviene saber antes de empezar

- Ninguna opción funciona en todas las redes. La aplicación prueba varias y, a veces, ninguna funciona.
- El proyecto no tiene servidores propios ni vende nada. Los servidores y proxies gratuitos son de otras personas: no escriba contraseñas ni entre en el banco a través de ellos.
- Una VPN oculta su dirección a los sitios, pero no a quien administra el servidor.
- Que una comprobación dé resultado solo indica cómo funciona ese sitio en ese momento.
- Las leyes sobre VPN y sitios bloqueados varían según el país. Infórmese de las que se aplican donde vive.
- La aplicación para Android se probó en un emulador con Android 10 y 14 y se conectó en un teléfono real. Todavía no se ha probado en una red con bloqueos reales.
- La VPN del ordenador se probó con un núcleo real, un servidor Ubuntu real y la red Tor real, pero tampoco en una red con bloqueos reales. [Qué se ha probado](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

## Privacidad

Sin cuenta, estadísticas de uso ni informes de fallos automáticos. Sus enlaces y resultados se quedan en su ordenador.<br>
Los sitios, servidores y proxies a los que se conecta ven sus solicitudes. [Dónde se guarda cada dato](docs/privacy.md)

## Para desarrolladores

Python 3.11 o posterior, una interfaz web local y una aplicación nativa para Android. [Cómo se organiza y prueba el código](CONTRIBUTING.es.md) · [API](docs/api.md) · [MCP](docs/mcp-status.md) · [Planes](docs/next.es.md) · [Cambios](CHANGELOG.md)

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

<a id="help"></a>

## Help in 5 minutes

What you post on GitHub is public and shows your GitHub name. If that can harm you, do not post: everything in the app works without it.

- **1 minute.** [Vote for what comes next](https://github.com/DavidVoitenko/proxy-workbench/discussions/categories/ideas?discussions_q=category%3AIdeas+sort%3Atop): press the arrow beside an idea.
- **2 minutes.** [Tell whether it works in your network](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml): the country, the kind of network and what helped.
- **5 minutes.** [Correct a clumsy phrase](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=translation.yml) in your language.
- **5 minutes.** [Send a list](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=list.yml) of free proxies or servers that you have found or keep yourself.
- **Without a GitHub account.** Send the [link to the website](https://davidvoitenko.github.io/proxy-workbench/) to somebody who needs it. Votes and answers on GitHub need an account, the app does not.

Cuéntenos qué funciona en su país y qué no: [Debates](https://github.com/DavidVoitenko/proxy-workbench/discussions), en cualquier idioma. ¿Quiere programar? Elija una [tarea sencilla para empezar](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue); cada una indica los archivos y cómo comprobar el resultado. Los pasos están en [CONTRIBUTING.md](CONTRIBUTING.es.md).

Gracias a todas las personas que han ayudado:

<a href="https://github.com/olaf6630"><img src="https://avatars.githubusercontent.com/u/218727472?s=96&amp;v=4" alt="olaf6630" title="olaf6630" width="48" height="48"></a>
<a href="https://github.com/MuhammadArsalanSiddique"><img src="https://avatars.githubusercontent.com/u/354846928?s=96&amp;v=4" alt="MuhammadArsalanSiddique" title="MuhammadArsalanSiddique" width="48" height="48"></a>
<a href="https://github.com/offline20"><img src="https://avatars.githubusercontent.com/u/125842988?s=96&amp;v=4" alt="offline20" title="offline20" width="48" height="48"></a>
<a href="https://github.com/nextammy"><img src="https://avatars.githubusercontent.com/u/211279635?s=96&amp;v=4" alt="nextammy" title="nextammy" width="48" height="48"></a>
<a href="https://github.com/Thejas10042001"><img src="https://avatars.githubusercontent.com/u/124007430?s=96&amp;v=4" alt="Thejas10042001" title="Thejas10042001" width="48" height="48"></a>
<a href="https://github.com/sapeyasapeya-create"><img src="https://avatars.githubusercontent.com/u/369740036?s=96&amp;v=4" alt="sapeyasapeya-create" title="sapeyasapeya-create" width="48" height="48"></a>
<a href="https://github.com/Ayuush2444"><img src="https://avatars.githubusercontent.com/u/100771119?s=96&amp;v=4" alt="Ayuush2444" title="Ayuush2444" width="48" height="48"></a>
<a href="https://github.com/m7wr"><img src="https://avatars.githubusercontent.com/u/191619217?s=96&amp;v=4" alt="m7wr" title="m7wr" width="48" height="48"></a>
<a href="https://github.com/gravion-ux"><img src="https://avatars.githubusercontent.com/u/257365443?s=96&amp;v=4" alt="gravion-ux" title="gravion-ux" width="48" height="48"></a>
<a href="https://github.com/epangar"><img src="https://avatars.githubusercontent.com/u/27685802?s=96&amp;v=4" alt="epangar" title="epangar" width="48" height="48"></a>
<a href="https://github.com/techkayacodes"><img src="https://avatars.githubusercontent.com/u/74741855?s=96&amp;v=4" alt="techkayacodes" title="techkayacodes" width="48" height="48"></a>
<a href="https://github.com/Preethikka12"><img src="https://avatars.githubusercontent.com/u/228422776?s=96&amp;v=4" alt="Preethikka12" title="Preethikka12" width="48" height="48"></a>
<a href="https://github.com/sapeya-dev"><img src="https://avatars.githubusercontent.com/u/371130022?s=96&amp;v=4" alt="sapeya-dev" title="sapeya-dev" width="48" height="48"></a>
<a href="https://github.com/vishwajeetbedse"><img src="https://avatars.githubusercontent.com/u/224478983?s=96&amp;v=4" alt="vishwajeetbedse" title="vishwajeetbedse" width="48" height="48"></a>
<a href="https://github.com/wilsonccccc"><img src="https://avatars.githubusercontent.com/u/6146503?s=96&amp;v=4" alt="wilsonccccc" title="wilsonccccc" width="48" height="48"></a>
<a href="https://github.com/dantebo3010"><img src="https://avatars.githubusercontent.com/u/307646199?s=96&amp;v=4" alt="dantebo3010" title="dantebo3010" width="48" height="48"></a>
<a href="https://github.com/ds0008"><img src="https://avatars.githubusercontent.com/u/174370393?s=96&amp;v=4" alt="ds0008" title="ds0008" width="48" height="48"></a>
<a href="https://github.com/Pushkar-33"><img src="https://avatars.githubusercontent.com/u/311401442?s=96&amp;v=4" alt="Pushkar-33" title="Pushkar-33" width="48" height="48"></a>

## Licencia

[MIT](LICENSE). La aplicación de Android tiene su propia licencia, [GPL-3.0](native/android-vpn/LICENSE).
