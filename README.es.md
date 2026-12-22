<!-- Generated. Edit packaging/readme/es.yml and run python packaging/readme/build.py -->

<div align="center">

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.webp"><img src="docs/assets/hero-light.webp" alt="Una puerta de jardín abierta y un camino luminoso hacia un globo brillante, un portátil y un teléfono con un gran botón redondo de encendido" width="100%"></picture>

# Proxy Workbench

**VPN y proxies gratis en una sola aplicación. Un botón, sin cuenta.**

Pulsa **Conectar**: la aplicación busca una opción que funcione y se conecta sola para que puedas abrir sitios bloqueados en el navegador.

Windows · macOS · Linux · Android · iPhone con una aplicación del App Store

<sub><a href="README.md">English</a> · <a href="README.ru.md">Русский</a> · <a href="README.uk.md">Українська</a> · <a href="README.pl.md">Polski</a> · <a href="README.de.md">Deutsch</a> · <a href="README.fr.md">Français</a> · <b>Español</b> · <a href="README.pt.md">Português</a> · <a href="README.it.md">Italiano</a> · <a href="README.tr.md">Türkçe</a> · <a href="README.ja.md">日本語</a> · <a href="README.zh-CN.md">简体中文</a></sub>

</div>

<a id="download"></a>

## Descargar 4.0.0

Descarga el primer archivo de tu fila. En Windows y Mac no hace falta instalar nada más. La primera vez que te conectes, la aplicación descarga por sí sola otro componente de GitHub, de unos 20 MB.

<details>
<summary>¿Windows o macOS te avisa sobre el archivo? Cómo comprobarlo y abrirlo</summary>

Las versiones 4.0.0 para Mac y Windows no tienen firma del editor, por eso el sistema muestra un aviso. Primero comprueba que nadie haya sustituido el archivo: su SHA-256, una huella de 64 caracteres, debe coincidir con la línea correspondiente de [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS). **No abras el archivo** si falta la suma de comprobación o no coincide. Que la suma coincida no confirma quién publicó el archivo.

Sustituye `FILE` por el nombre del archivo:

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`<br>
Linux · `sha256sum 'FILE'`

[Qué hacer paso a paso si el sistema te muestra un aviso](docs/download-warnings.md#if-your-system-warns-about-a-download). ¿Qué Mac tienes? En el menú de Apple, **Acerca de este Mac** indica el chip o el procesador. ¿Vas a actualizar? [Guarda primero una copia de tus datos](docs/storage.md#copy-a-workspace-in-desktop).

</details>

| Sistema | Descarga |
| --- | --- |
| **Windows** (x64, casi cualquier PC) | [Instalador](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe) · [ZIP portátil](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-portable.zip) |
| **Mac**, chip de Apple (M1 y posteriores) | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.zip) |
| **Mac**, procesador Intel | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.zip) |
| **Linux** | [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage) · [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-arm64.AppImage) |
| **Android** 10 o posterior (ARM64, la mayoría de los teléfonos) | [Workbench VPN (APK)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk) · [SHA-256](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk.sha256) |
| **iPhone** | [Tres formas de conectarte sin usar una aplicación nuestra](docs/start/phone-iphone.es.md) |
| Cualquier sistema con Python 3.11 o posterior | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy_workbench-4.0.0-py3-none-any.whl) · [Instalación](docs/manual.en.md#install) |

[Todas las descargas](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v4.0.0) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) · [Código fuente](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-v4.0.0.tar.gz)

<table>
<tr>

<td width="50%" valign="top">

### Abrir sitios bloqueados

Una VPN gratis para tu ordenador y tu teléfono.

**1.** Abre la aplicación y elige **Internet abierto**.

**2.** Pulsa **Conectar**. La aplicación te pregunta una vez si puede usar servidores gratuitos de otras personas.

**3.** Espera a que aparezca **Conectado. Ya puedes abrir sitios** y entra en el sitio.

<a href="docs/start/connect.md"><img src="docs/assets/screenshots/open/connected.png" alt="La página Internet abierto muestra la conexión, el país y el gran botón redondo"></a>

**[Cómo conectarte paso a paso →](docs/start/connect.md)**

</td>

<td width="50%" valign="top">

### Encontrar proxies que funcionen

Direcciones gratis para pruebas, scripts y programas.

**1.** Abre **Escanear → Inicio rápido** y elige un objetivo, o escribe el sitio que quieras comprobar.

**2.** Pulsa **Buscar y comprobar**. La aplicación conserva solo los proxies que de verdad abren el sitio.

**3.** Pulsa **Copiar** o configura tu programa con una dirección que cambie de proxy automáticamente.

<a href="docs/start/find-free-proxies.es.md"><img src="docs/assets/screenshots/open/quick-start-found.png" alt="Inicio rápido ha encontrado proxies que funcionan y muestra el botón Copiar"></a>

**[Cómo encontrar proxies paso a paso →](docs/start/find-free-proxies.es.md)**

</td>

</tr>
</table>

## Gratis o con servidor propio

La aplicación es gratis en cualquier caso. Tú eliges de quién son los servidores que usa y puedes cambiarlo cuando quieras.

|  | Servidores gratuitos de otras personas | Una VPN o un proxy de pago | Tu propio servidor |
| --- | --- | --- | --- |
| **Precio** | Gratis | El precio que pida el proveedor | Alquiler de un servidor pequeño a una empresa de alojamiento |
| **Velocidad** | Cambia cada vez. La aplicación usa el más rápido que encuentra | Suele ser estable; depende del proveedor | Estable, nadie más lo comparte contigo |
| **Quién ve los sitios que visitas** | La persona que administra el servidor | El proveedor | La empresa de alojamiento puede ver las direcciones y sabe quién paga |
| **Para qué sirve** | Sitios, noticias y vídeos. No para contraseñas ni para entrar en el banco | Uso diario, una dirección estable y el país que elijas | Uso diario, correo y trabajo; también puedes compartirlo con tu familia |
| **Cómo empezar** | [Pulsa un botón](docs/start/connect.md) | [Pega el enlace](docs/start/i-have-a-key.es.md) o [el proxy](docs/start/own-proxy.md) | [Deja que la aplicación lo configure](docs/start/own-server.es.md) |

## Todo lo que puedes hacer

### VPN en tu ordenador

- **[Un botón](docs/start/connect.md).** La aplicación prueba tus servidores, una opción sin servidor, servidores gratuitos, proxies gratuitos comprobados y Tor.
- **[País](docs/start/connect.md).** El más rápido o cualquiera de la lista.
- **[Si un servidor deja de funcionar](docs/start/connect.md),** la aplicación pasa al siguiente que funcione.
- **[Todo el ordenador o solo el navegador](docs/start/whole-computer.md).** Tú eliges qué programas usan la VPN.
- **[Qué sitios](docs/start/whole-computer.md).** Todos, solo los de tu lista o todos salvo esos, como el banco.
- **[Sitios que deben abrirse](docs/start/connect.md).** Indica hasta ocho y la aplicación se conecta solo a través de un servidor que los abra todos.
- **[Ocultar mi dirección](docs/start/connect.md).** La aplicación evita las opciones que dejan que los sitios vean tu dirección.
- **[Quedarse sin conexión si se corta](docs/start/whole-computer.md).** Los sitios esperan a la VPN en vez de abrirse sin ella. Se desactiva hasta que la actives.
- **[Conectarse de nuevo al reiniciar](docs/start/connect.md),** si estabas conectado antes.
- **[Menú junto al reloj](docs/start/connect.md).** Muestra el estado y permite desconectarte sin abrir la aplicación.
- **[Tu propio servidor o proxy](docs/start/i-have-a-key.es.md).** Enlaces y suscripciones: VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC, AnyTLS, WireGuard y AmneziaWG.
- **[Configurar un servidor nuevo de una vez](docs/start/own-server.es.md).** Alquila uno con Debian o Ubuntu. La aplicación te muestra cada cambio y lo configura.
- **[Abrir un sitio sin servidor](docs/start/site-does-not-open.es.md).** La aplicación envía el nombre del sitio por partes y algunos filtros no lo detectan.
- **[Telegram](docs/start/telegram.es.md).** Recupera los mensajes sin servidor ni cuenta en ningún otro sitio.
- **[Tor](docs/start/connect.md).** Necesitas Tor Browser en el ordenador. Incluye puentes para redes que bloquean Tor.
- **[Cloudflare WARP](docs/start/connect.md).** La aplicación consigue un enlace gratis cuando aceptas las condiciones de Cloudflare.
- **[Psiphon](docs/manual.en.md#open).** Usa el programa Psiphon que ya tienes como otra opción.
- **[DNS cifrado](docs/manual.en.md#open).** La red no puede leer ni falsear las direcciones de los sitios que buscas.
- **[Another address](docs/manual.en.md#open).** Take another server, or get a new address for your own modem, mobile proxy or cloud server.
- **[When nothing else gets through](docs/manual.en.md#open).** A tunnel through DNS or a server for calls (TURN), for experienced people.
- **[Por qué no se abre un sitio](docs/start/site-does-not-open.es.md).** Escribe la dirección y verás el motivo explicado con claridad y un botón que puede ayudarte.

### Android

- **[El mismo botón en el teléfono](docs/start/phone-android.es.md).** Una aplicación nuestra, sin ordenador ni cuenta.
- **[Países](docs/start/phone-android.es.md).** El más rápido o el que elijas.
- **[Qué aplicaciones usan la VPN](docs/start/phone-android.es.md).** Deja fuera el banco y otras aplicaciones.
- **[Tu propio servidor](docs/start/phone-android.es.md).** Pega un enlace, escanea un código o abre un archivo.
- **[¿No se abre un sitio?](docs/start/phone-android.es.md)** El teléfono encuentra el motivo por sí solo.
- **[Compartir con alguien cercano](docs/start/without-internet.es.md).** La aplicación pasa de un teléfono a otro, incluso sin internet.

Es nueva y todavía nadie la ha probado en un teléfono real.

### iPhone, tres formas

- **[Con tu propio enlace o servidor](docs/start/phone-iphone.es.md).** Una aplicación del App Store escanea un código que muestras en el ordenador.
- **[Sin nada propio](docs/start/phone-iphone.es.md).** El ordenador encuentra servidores gratuitos y le da al teléfono una lista que se actualiza sola.
- **[Sin ninguna aplicación](docs/start/phone-iphone.es.md).** El iPhone se conecta a internet a través de tu ordenador, por la misma red Wi-Fi.

Estas opciones se probaron sin un iPhone real.

### Servicios de IA

- **[Una comprobación real](docs/start/ai-services.md).** ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney y Mistral: ¿cada servicio acepta tu dirección y tu país?
- **[Buscar una opción y conectar](docs/start/ai-services.md).** Marca los servicios que necesitas y la aplicación buscará una dirección que acepten todos.

### Redes donde solo se abren sitios autorizados

- **[Averigua](docs/start/allowed-sites-only.es.md)** si tu red es una de ellas.
- **[Guardar una reserva](docs/start/allowed-sites-only.es.md).** Mientras la red siga abierta, la aplicación guarda hasta 200 servidores activos para cuando ya no se pueda descargar nada.
- **[Tu propio servidor de entrada](docs/start/own-entry-server.es.md).** Son siete pasos y la dirección se comprueba antes de que pagues más.

Nadie puede garantizar una forma de salir de una red así. Depende del operador y de la región, y cambia cada día.

### Para otras personas

- **[Pasar la aplicación sin internet](docs/start/without-internet.es.md).** En una memoria USB, por Wi-Fi o con códigos en la pantalla.
- **[Enlaces protegidos con contraseña](docs/start/without-internet.es.md).** Tus servidores van en un solo archivo protegido.
- **[Conectar un teléfono](docs/start/phone-iphone.es.md)** con un código QR.
- **[Compartir tu conexión a internet](docs/start/help-relatives.es.md).** Alguien cercano se conecta a través de tu ordenador, con el límite diario que tú decidas.
- **[Ayudar a otras personas a usar Tor](docs/manual.en.md#open).** Tu ordenador retransmite tráfico cifrado durante las horas que elijas.
- **[Contar qué funciona con tu operador](docs/manual.en.md#open).** Un texto sin datos personales que puedes leer antes de publicarlo.

### Proxies

- **[Listas gratuitas](docs/start/find-free-proxies.es.md).** Hay 106 listas públicas activadas desde el principio y puedes añadir las tuyas.
- **[Tus proxies, escritos de cualquier forma](docs/start/own-proxy.md).** Pega una línea, una tabla, un mensaje del proveedor o un enlace.
- **[Conectar a una VPN mediante proxies gratuitos](docs/start/free-proxies-vpn.md).** La aplicación se conecta solo si tus sitios se abren a través del proxy.
- **[Comprobar tus sitios](docs/start/check-my-list.es.md).** Haz solicitudes reales tantas veces como quieras y comprueba que la respuesta sea la esperada.
- **[País, velocidad y tiempo de respuesta](docs/speed-test.md)** de cada proxy.
- **[Anonimato](docs/manual.en.md#check).** Comprueba si un proxy le revela tu dirección al sitio.
- **[Certificados falsos](docs/start/free-proxies-vpn.md).** Se descarta cualquier proxy que sustituya el certificado de un sitio.
- **[Motivos](docs/manual.en.md#check).** Cada fallo se explica: no responde, la contraseña es incorrecta, el sitio lo rechaza y otros motivos.
- **[Historial](docs/manual.en.md#check).** Se guardan las comprobaciones anteriores para que veas qué proxies duran más.
- **[Programar comprobaciones](docs/schedule-cli.md).** La aplicación vuelve a comprobarlos cuando quieras, también desde un servidor doméstico.
- **[Cuentas de pago](docs/provider-adapters.md).** Importa tu lista del proveedor y compara proveedores con tus propios sitios.
- **[Fácil con el router de casa](docs/start/find-free-proxies.es.md).** Si el router rechaza conexiones nuevas, la búsqueda va más despacio y vuelve a intentarlo.

### Una dirección para tus programas

- **[Una dirección](docs/start/one-address.es.md),** `127.0.0.1:8899`, acepta HTTP y SOCKS5 y usa un proxy que funciona para cada conexión.
- **[Cambiar automáticamente](docs/exit-rotation.md)** si un sitio lo rechaza, falla la conexión o pasan unos minutos.
- **[También tus proxies propios y de pago](docs/exit-rotation.md)**, con un límite diario para los de pago.
- **[Proxies móviles](docs/exit-rotation.md).** La aplicación llama al enlace del proveedor y espera una dirección nueva.
- **[Mantener la misma dirección](docs/manual.en.md#gateway).** El nombre de sesión del inicio de sesión mantiene el mismo proxy durante el tiempo que indiques.
- **[Grupos](docs/group-ports.md).** Un puerto para un país y otro para otra tarea.
- **[Tu red doméstica](docs/manual.en.md#gateway).** Otros dispositivos pueden usar la dirección con una contraseña.

### Exportar

- **[Archivos](docs/manual.en.md#export).** TXT, CSV, JSON, una lista para proxychains, un archivo PAC o un formato propio.
- **[Navegadores antidetección](docs/antidetect.md).** AdsPower, Dolphin Anty, GoLogin, Multilogin, Octo Browser, Undetectable, Incogniton, MoreLogin y Kameleo.
- **[Clash y sing-box](docs/manual.en.md#export).** Perfiles listos para estos clientes.
- **[Tu propio rango IPv6](docs/ipv6-prefix.md).** Un servidor alquilado se convierte en un proxy con una dirección nueva en cada conexión.

### Automatización

- **[API](docs/api.md).** Inicia comprobaciones y consulta los resultados por HTTP local.
- **[MCP](docs/mcp-status.md).** Un servidor local para agentes de IA. Solo lee datos hasta que le des permiso para hacer más.
- **[n8n](docs/n8n.md).** Nodos comunitarios `n8n-nodes-proxy-workbench`.
- **[Docker](docs/docker.md).** Comprobaciones, API y puerta de enlace en un servidor o NAS.
- **[Línea de comandos](docs/guide.md).** Casi todo funciona también en una terminal: `proxy-workbench --help`.

### Comodidad y privacidad

- **12 idiomas,** tema oscuro y claro.
- **Sin cuenta** ni estadísticas de uso.
- **[Todo se queda contigo](docs/privacy.md).** Los enlaces, ajustes y resultados se guardan en una carpeta de tu ordenador.
- **[Pasar a otro ordenador](docs/storage.md#copy-a-workspace-in-desktop).** Llévate una copia de esa carpeta.

## Guías según lo que quieras hacer

¿No sabes por dónde empezar? [Cuatro preguntas te llevan a la página adecuada](docs/start/choose.md).

- **Abrir sitios:** [en este ordenador](docs/start/connect.md) · [en Android](docs/start/phone-android.es.md) · [en un iPhone](docs/start/phone-iphone.es.md) · [servicios de IA](docs/start/ai-services.md) · [Telegram](docs/start/telegram.es.md) · [en todo el ordenador](docs/start/whole-computer.md)
- **Con algo propio:** [un enlace VPN](docs/start/i-have-a-key.es.md) · [un proxy](docs/start/own-proxy.md) · [un servidor](docs/start/own-server.es.md)
- **Proxies:** [encontrar gratis](docs/start/find-free-proxies.es.md) · [conectarte a través de ellos](docs/start/free-proxies-vpn.md) · [comprobar una lista](docs/start/check-my-list.es.md) · [una dirección para un programa](docs/start/one-address.es.md) · [scripts, agentes de IA y n8n](docs/start/api-mcp-n8n.es.md)
- **Ayudar a alguien:** [compartir tu conexión](docs/start/help-relatives.es.md) · [pasar la aplicación sin internet](docs/start/without-internet.es.md)
- **Problemas:** [no funciona](docs/start/it-does-not-work.es.md) · [no se abre un sitio](docs/start/site-does-not-open.es.md) · [solo se abren unos pocos sitios](docs/start/allowed-sites-only.es.md)

[Guía de usuario](docs/manual.en.md) · [Todos los documentos](docs/README.md) · [Sitio web](https://davidvoitenko.github.io/proxy-workbench/)

## Qué conviene saber antes de empezar

- Ninguna opción funciona en todas las redes. La aplicación prueba varias y, a veces, ninguna funciona.
- El proyecto no tiene servidores propios ni vende nada. Los servidores y proxies gratuitos son de otras personas: no escribas contraseñas ni entres en el banco a través de ellos.
- Una VPN oculta tu dirección a los sitios, pero no a quien administra el servidor.
- Que una comprobación dé resultado solo indica cómo funciona ese sitio en ese momento.
- Las leyes sobre VPN y sitios bloqueados varían según el país. Infórmate de las que se aplican donde vives.
- La VPN se probó con un núcleo real, un servidor Ubuntu real y la red Tor real. Todavía nadie la ha probado en una red con bloqueos reales ni en un teléfono real. [Qué se ha probado](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

## Privacidad

Sin cuenta, estadísticas de uso ni informes de fallos automáticos. Tus enlaces y resultados se quedan en tu ordenador.<br>
Los sitios, servidores y proxies a los que te conectas ven tus solicitudes. [Dónde se guarda cada dato](docs/privacy.md)

## Para desarrolladores

Python 3.11 o posterior, una interfaz web local y una aplicación nativa para Android. [Cómo se organiza y prueba el código](CONTRIBUTING.es.md) · [API](docs/api.md) · [MCP](docs/mcp-status.md) · [Planes](docs/next.es.md) · [Cambios](CHANGELOG.md)

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

## Cómo ayudar

Cuéntanos qué funciona en tu país y qué no: [Debates](https://github.com/DavidVoitenko/proxy-workbench/discussions), en cualquier idioma. ¿Quieres programar? Elige una [tarea sencilla para empezar](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue); cada una indica los archivos y cómo comprobar el resultado. Los pasos están en [CONTRIBUTING.md](CONTRIBUTING.es.md).

Gracias a todas las personas que han ayudado:

[![Colaboradores](https://contrib.rocks/image?repo=DavidVoitenko/proxy-workbench)](https://github.com/DavidVoitenko/proxy-workbench/graphs/contributors)

## Licencia

[MIT](LICENSE). La aplicación de Android tiene su propia licencia, [GPL-3.0](native/android-vpn/LICENSE).
