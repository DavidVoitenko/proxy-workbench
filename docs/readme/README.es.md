<!-- Generated. Edit packaging/readme/es.yml and run python packaging/readme/build.py -->

<div align="center">

<sub><a href="../../README.md">English</a> · <a href="README.ru.md">Русский</a> · <a href="README.uk.md">Українська</a> · <a href="README.pl.md">Polski</a> · <a href="README.de.md">Deutsch</a> · <a href="README.fr.md">Français</a> · <b>Español</b> · <a href="README.pt.md">Português</a> · <a href="README.it.md">Italiano</a> · <a href="README.tr.md">Türkçe</a> · <a href="README.ja.md">日本語</a> · <a href="README.zh-CN.md">简体中文</a></sub>

<img src="../assets/icon.png" alt="" width="88">

# Proxy Workbench

### VPN y proxies gratis en una sola aplicación.<br>Un botón, sin cuenta.

VPN: one button looks for a live server and connects when pages open through it.

Proxies: the app knows 112 public lists and keeps only the proxies that answer now.

Windows, macOS, Linux and Android. An iPhone connects through a computer.

<a href="#download"><img src="https://img.shields.io/github/v/release/DavidVoitenko/proxy-workbench?label=versi%C3%B3n&amp;color=0f9d6b" alt="versión" height="20"></a> <a href="#download"><img src="https://img.shields.io/github/downloads/DavidVoitenko/proxy-workbench/total?label=descargas&amp;color=0f9d6b" alt="descargas" height="20"></a> <a href="#license"><img src="https://img.shields.io/static/v1?label=licencia&amp;message=MIT%20%C2%B7%20GPL-3.0&amp;color=0f9d6b" alt="licencia" height="20"></a>

<a href="https://davidvoitenko.github.io/proxy-workbench/start/connect.es.html"><picture><source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/readme/connected-dark.es.webp"><img src="../assets/screenshots/readme/connected-light.es.webp" alt="La página Internet muestra la conexión, el país y el gran botón redondo" width="410"></picture></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.es.html"><picture><source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/readme/quick-start-found-dark.es.webp"><img src="../assets/screenshots/readme/quick-start-found-light.es.webp" alt="La aplicación ha encontrado proxies que funcionan y muestra el botón Copiar" width="410"></picture></a>

<sub>The app with example data.</sub>

<a href="https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk"><img src="../assets/buttons/android.svg" height="44" alt="Download for Android"></a> <a href="https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe"><img src="../assets/buttons/windows.svg" height="44" alt="Download for Windows"></a> <a href="#download"><img src="../assets/buttons/mac.svg" height="44" alt="Choose the file for a Mac"></a> <a href="https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage"><img src="../assets/buttons/linux.svg" height="44" alt="Download for Linux"></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.es.html"><img src="../assets/buttons/iphone.svg" height="44" alt="Connect an iPhone, step by step"></a>

<sub>The files have no publisher signature yet: [how to check and open them](#check-the-file).</sub>

[Try it in the browser](https://davidvoitenko.github.io/proxy-workbench/demo.html?lang=es) · [Is it safe?](#know) · [Everything it can do](#everything) · [Guides](#guides)

</div>

> Why free? The servers belong to other people, the project has none of its own. Do not type passwords or open your bank through them.

<a id="free-vpn"></a>

## Free VPN

1. Abra la aplicación y elija **Internet**.
2. Pulse **Conectar**. La aplicación le pregunta una vez si puede usar servidores gratuitos de otras personas.
3. Espere a que aparezca **Estás conectado** o **Activado, sin servidor** y entre en el sitio.

[Cómo conectarse paso a paso](https://davidvoitenko.github.io/proxy-workbench/start/connect.es.html)

<p align="center"><a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-android.es.html"><img src="../assets/screenshots/readme/android-on.webp" alt="Workbench VPN en un teléfono: conectada, el país y la velocidad" width="31%"></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-android.es.html"><img src="../assets/screenshots/readme/android-countries.webp" alt="Workbench VPN: la página Países, con barras que indican la rapidez de respuesta de cada país" width="31%"></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-android.es.html"><img src="../assets/screenshots/readme/android-own-proxy.webp" alt="Workbench VPN: la página Mi propio proxy con el botón Comprobar y conectar" width="31%"></a><br><sub>The same button on an Android phone.</sub></p>

<a id="free-proxies"></a>

## Free proxies

1. Elija **Prueba** y escriba un sitio que tenga permiso para comprobar, o deje el campo vacío.
2. Pulse **Buscar**. La aplicación conserva solo los proxies que de verdad abren el sitio.
3. Pulse **Copiar** o configure su programa con una dirección que cambie de proxy automáticamente.

20 working proxies were found in 4 to 5 seconds, version 3.3.3 took 10 to 31 (our measurement on a home connection).

On an Android phone: **More → Free proxies → Find proxies**.

[Cómo encontrar proxies paso a paso](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.es.html)

<a id="know"></a>

## Qué conviene saber antes de empezar

| You use | Quién ve los sitios que visita | Para qué sirve |
| --- | --- | --- |
| **Servidores gratuitos de otras personas**<br><sub>Gratis</sub> | Un desconocido que administra el servidor. Con un proxy gratis o sin servidor, también su proveedor de internet | Sitios, noticias y vídeos. No para contraseñas ni para entrar en el banco<br>**Never:** passwords and the bank |
| **Su propio proxy**<br><sub>El precio que pida el proveedor</sub> | El vendedor y su proveedor de internet | Uso diario, una dirección estable y el país que elija<br>**Never:** passwords without HTTPS |
| **Su propio servidor, para personas con experiencia**<br><sub>Alquiler de un servidor pequeño a una empresa de alojamiento</sub> | La empresa de alojamiento puede ver las direcciones y sabe quién paga | Uso diario, correo y trabajo; también puede compartirlo con su familia<br>**Never:** giving its link to strangers |

Your address is not always hidden. If the screen says **On, without a server**, sites see your real one. [Always hide my address](https://davidvoitenko.github.io/proxy-workbench/start/connect.es.html) rules that out. [Who sees what, in full](https://davidvoitenko.github.io/proxy-workbench/start/is-it-safe.html)<sup>EN</sup>

<details>
<summary><b>What else to know</b></summary>

- Ninguna opción funciona en todas las redes. La aplicación prueba varias y, a veces, ninguna funciona.
- When everything but a few sites is closed for you, nobody gets out, and neither does this app.
- The owner of a free server or proxy can read and change pages without HTTPS.
- Las leyes sobre VPN y sitios bloqueados varían según el país. Infórmese de las que se aplican donde vive.

Sin cuenta, estadísticas de uso ni informes de fallos automáticos. Sus enlaces y resultados se quedan en su ordenador. Los sitios, servidores y proxies a los que se conecta ven sus solicitudes. [Dónde se guarda cada dato](../privacy.md)<sup>EN</sup>

</details>

<details>
<summary><b>How to check us</b></summary>

- GitHub builds the files from this code and signs a record of it: `gh attestation verify FILE --repo DavidVoitenko/proxy-workbench`.
- More than 18 000 automated tests run on Windows, macOS and Linux. [See the runs](https://github.com/DavidVoitenko/proxy-workbench/actions/workflows/ci.yml)
- Found a weakness? Tell us [privately](https://github.com/DavidVoitenko/proxy-workbench/security/advisories/new), not in a public issue.

Inside is [Mihomo v1.19.35](https://github.com/MetaCubeX/mihomo), the open-source program that carries the VPN. An installation with pip, or Docker, downloads it at the first connection, about 20 MB.

</details>

<a id="download"></a>

## Descargar 4.0.0

<a id="check-the-file"></a>

<details>
<summary>¿Windows o macOS le avisa sobre el archivo? Cómo comprobarlo y abrirlo</summary>

Las versiones 4.0.0 para Mac y Windows no tienen firma del editor, por eso el sistema muestra un aviso. Primero compruebe que nadie haya sustituido el archivo: su SHA-256, una huella de 64 caracteres, debe coincidir con la línea correspondiente de [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS). **No abra el archivo** si falta la suma de comprobación o no coincide. Que la suma coincida no confirma quién publicó el archivo.

Sustituya `FILE` por el nombre del archivo:

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`<br>
Linux · `sha256sum 'FILE'`

[Qué hacer paso a paso si el sistema le muestra un aviso](../program/download-warnings.md#if-your-system-warns-about-a-download)<sup>EN</sup>. ¿Qué Mac tiene? En el menú de Apple, **Acerca de este Mac** indica el chip o el procesador. ¿Va a actualizar? [Guarde primero una copia de sus datos](../program/storage.md#move-to-another-computer)<sup>EN</sup>: cierre la aplicación y copie usted mismo toda la carpeta de datos. La copia integrada no incluye sus enlaces VPN, servidores propios ni proxies guardados.

</details>

| Sistema | Descarga |
| --- | --- |
| **Android** 10 o posterior (ARM64, la mayoría de los teléfonos) | [Download Workbench VPN (APK)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk) · [How to install, step by step](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.es.html) · [TV, old phone, Chromebook](../phone/personal-vpn-android.md#which-file-to-take)<sup>EN</sup> |
| **iPhone** | [Tres formas de conectarse sin usar una aplicación nuestra](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.es.html) |
| **Windows** (x64, casi cualquier PC) | [Instalador](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe) · [ZIP portátil](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-portable.zip) |
| **Mac**, chip de Apple (M1 y posteriores) | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.zip) |
| **Mac**, procesador Intel | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.zip) |
| **Linux** | [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage) · [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-arm64.AppImage) |
| Cualquier sistema con Python 3.11 o posterior | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy_workbench-4.0.0-py3-none-any.whl) · [Instalación](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#install) |

[Todas las descargas](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v4.0.0) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) · [Código fuente](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-v4.0.0.tar.gz)

Did it help? A star on the [project page](https://github.com/DavidVoitenko/proxy-workbench) makes the app easier to find. Everybody can see who gave one.

<a href="https://github.com/DavidVoitenko/proxy-workbench"><img src="../assets/buttons/star.svg" height="44" alt="Star"></a>

¿GitHub no se abre? [Pase la aplicación sin internet](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.es.html).

---

<a id="everything"></a>

# Todo lo que puede hacer

## Simple

| Function | <sub>En el ordenador</sub> | <sub>En un teléfono Android</sub> |
| --- | :---: | :---: |
| Abrir sitios bloqueados con un botón | ✓ | ✓ |
| Elegir el país | ✓ | ✓ |
| Comprobar la velocidad, si la dirección está limpia y si algo se salta la VPN | ✓ | ✓ |
| Conectarse mediante su propio proxy | ✓ | ✓ |
| Encontrar una opción que acepten los servicios de IA | ✓ | ✓ |
| Encontrar proxies gratis y probarlos con sus sitios | ✓ | ✓ |
| Averiguar por qué no se abre un sitio | ✓ | ✓ |
| Dejar el banco fuera de la VPN | ✓ | ✓ |
| Conectarse solo mediante un servidor que abra los sitios que necesita | ✓ | ✓ |
| Dos servidores seguidos: ningún propietario ve a la vez quién es usted y qué sitios visita | ✓ | ✓ |
| Bloquear los servidores desconocidos que falsifican sitios y evitar que reciban páginas sin cifrar | ✓ | ✓ |
| Bloquear anuncios y rastreadores mientras está conectado | ✓ | ✓ |
| Comprobar si funcionan los juegos y las llamadas | ✓ | ✓ |
| Guardar una reserva de servidores para redes donde solo se abren sitios autorizados | ✓ | ✓ |
| Pasar la aplicación sin internet | ✓ | ✓ |
| Volver a conectarse después de reiniciar | ✓ | ✓ |
| Nuestra aplicación en un televisor con Android TV o Google TV | – | ✓ |
| Recuperar Telegram sin servidor | ✓ | – |
| Excluir los países donde no quiera aparecer | ✓ | – |
| Conectar una consola, un televisor o un router | ✓ | – |
| Check proxies on your own site | ✓ | – |
| Restablecer todos los ajustes antes de desinstalar la aplicación | ✓ | – |

The same and more, each function with its guide:

<details>
<summary><b>VPN en su ordenador</b> · <b>19</b></summary>

- [Un botón](https://davidvoitenko.github.io/proxy-workbench/start/connect.es.html). La aplicación busca por sí sola una opción: sin servidor, mediante servidores gratuitos o proxies gratis comprobados.
- [Country](https://davidvoitenko.github.io/proxy-workbench/start/choose-country.html)<sup>EN</sup>. The fastest one, or any country of the free lists: the app looks for a server there and checks that sites really see that country.
- [Leave out countries](../vpn/internet-connection.md)<sup>EN</sup> where you do not want to be, for example your own.
- [Speed and a clean address](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup>. One button shows the speed, how sites see the address and whether anything goes past the VPN.
- [Su propio proxy](https://davidvoitenko.github.io/proxy-workbench/start/own-proxy.es.html). Pegue la línea del vendedor y pulse **Comprobar y conectar**.
- [Si un servidor deja de funcionar](https://davidvoitenko.github.io/proxy-workbench/start/connect.es.html), la aplicación pasa al siguiente que funcione. Si ha permitido usar servidores gratis, puede ser uno de ellos.
- [Todo el ordenador o el navegador](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.es.html). Con un interruptor, todos los programas usan la VPN. Si no lo activa, la VPN protege el navegador y la mayoría de los programas.
- [A console, a TV or a router](https://davidvoitenko.github.io/proxy-workbench/start/tv-console-router.html)<sup>EN</sup>. The computer gives a PlayStation, a Switch or a TV an address, and a router a file.
- [Qué sitios](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.es.html). Todos, solo los de su lista o todos salvo esos, como el banco.
- [Programs without the VPN](https://davidvoitenko.github.io/proxy-workbench/start/one-program.html)<sup>EN</sup>. Choose the file of the program itself: Snap, Flatpak and AppImage do not work this way. On a Mac with macOS 27 list the sites instead.
- [Block ads and trackers](../vpn/internet-connection.md)<sup>EN</sup>. Off at first. Ads inside videos may stay.
- [Ocultar siempre mi dirección](https://davidvoitenko.github.io/proxy-workbench/start/connect.es.html). La aplicación descarta las opciones sin servidor. Si no activa **Todo el ordenador**, las llamadas del navegador y de algunos programas aún pueden saltarse la VPN.
- [Protection from strangers’ servers](../vpn/strangers-servers.md)<sup>EN</sup>. A free server that swaps a certificate or changes a page is dropped, and unencrypted pages do not go through it.
- [Double protection](../vpn/double-protection.md)<sup>EN</sup>. Two servers in a row in two countries: nobody on the way knows both you and your sites. It is slower.
- [Quedarse sin conexión si se corta](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.es.html). Al principio está desactivado. Así, los sitios del navegador esperan a la VPN en vez de abrirse sin ella. Para todos los programas, active también **Todo el ordenador**.
- [A message when the connection is lost](../vpn/internet-connection.md)<sup>EN</sup>, also while the page is closed.
- [Conectarse de nuevo al reiniciar](https://davidvoitenko.github.io/proxy-workbench/start/connect.es.html) si marca **Conectar al encender el ordenador**. Si está activado **Todo el ordenador**, pulse usted **Conectar**: el sistema pide permiso cada vez.
- [Telegram](https://davidvoitenko.github.io/proxy-workbench/start/telegram.es.html). Recupere los mensajes sin servidor ni cuenta en ningún otro sitio.
- [Por qué no se abre un sitio](https://davidvoitenko.github.io/proxy-workbench/start/site-does-not-open.es.html). Escriba la dirección y verá el motivo explicado con claridad y un botón que puede ayudarle.

</details>

<details>
<summary><b>Proxies</b> · <b>8</b></summary>

- [Free lists](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.es.html). **Find** reads 13 lists chosen for a quick start. Tick **All enabled sources** under **More settings**, and it reads all 112. You can add your own.
- [Sus proxies, escritos de cualquier forma](https://davidvoitenko.github.io/proxy-workbench/start/own-proxy.es.html). Pegue una línea, una tabla, un mensaje del proveedor o un enlace.
- [Conectar a una VPN mediante proxies gratuitos](https://davidvoitenko.github.io/proxy-workbench/start/free-proxies-vpn.es.html). La aplicación se conecta solo si sus sitios se abren a través del proxy.
- [Comprobar sus sitios](https://davidvoitenko.github.io/proxy-workbench/start/check-my-list.es.html). Haga solicitudes reales tantas veces como quiera y compruebe que la respuesta sea la esperada.
- [Response time](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup> of every proxy that works, with each search.
- [Country](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup> after one free download of the country database on the page **Sources**.
- [Speed and black lists](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup> with the button **Check speed and cleanliness**. Or tick **Only fast** or **Only clean** before the search.
- [Motivos](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup>. Cada fallo se explica: no responde, la contraseña es incorrecta, el sitio lo rechaza y otros motivos.

</details>

<details>
<summary><b>Android</b> · <b>16</b></summary>

- [El mismo botón en el teléfono](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.es.html). Una aplicación nuestra, sin ordenador ni cuenta.
- [Countries](https://davidvoitenko.github.io/proxy-workbench/start/choose-country.html)<sup>EN</sup>. The fastest one or any country of the free lists.
- [Check the connection](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup>. Speed, a clean address and leaks.
- [AI services](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.es.html). The app looks for a server that ChatGPT, Claude, Gemini and others accept.
- [Free proxies](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.es.html). Up to 30 that work now, by country. Copy them or connect through one.
- [Qué aplicaciones usan la VPN](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.es.html). Deje fuera el banco y otras aplicaciones.
- [Su propio proxy](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.es.html). Pegue la línea del vendedor o escanee un código.
- [Double protection](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.es.html). Two servers in two countries: the first knows you and not the sites, the second the other way round.
- [Protection from strangers’ servers](../vpn/strangers-servers.md)<sup>EN</sup>. While you are connected the app goes on checking the certificates of well-known sites and drops a server that forges them.
- [¿No se abre un sitio?](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.es.html) El teléfono encuentra el motivo por sí solo.
- [Sites that must open](../phone/phone-extras.md)<sup>EN</sup>. Name up to four, and the app takes only a server that opens them all.
- [Block ads and trackers](../phone/phone-extras.md)<sup>EN</sup>. The list comes with the app. Ads inside videos may stay.
- [Calls and games](../phone/phone-extras.md)<sup>EN</sup>. After connecting, the app says whether they get through this server.
- [A button in the quick settings](../phone/phone-extras.md)<sup>EN</sup>. One tap turns the VPN on and off.
- [Android TV and Google TV](../phone/other-devices.md#android-tv)<sup>EN</sup>. The same app, with the remote.
- [Compartir con alguien cercano](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.es.html). La aplicación pasa de un teléfono a otro, incluso sin internet.

</details>

<details>
<summary><b>iPhone, tres formas</b> · <b>3</b></summary>

- [Sin nada propio](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.es.html). El ordenador encuentra servidores gratuitos y le da al teléfono una lista que se actualiza sola.
- [Sin ninguna aplicación](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.es.html). El iPhone se conecta a internet a través de su ordenador, por la misma red Wi-Fi.
- [Con su propio proxy](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.es.html). Tras escanear un código del ordenador, el teléfono funciona sin él.

</details>

<details>
<summary><b>Servicios de IA</b> · <b>2</b></summary>

- [Una comprobación real](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.es.html). ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney y Mistral: ¿cada servicio acepta su dirección y su país?
- [Buscar una opción y conectar](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.es.html). Marque los servicios que necesita y la aplicación buscará una dirección que acepten todos.

</details>

<details>
<summary><b>Redes donde solo se abren sitios autorizados</b> · <b>2</b></summary>

- [Una comprobación](https://davidvoitenko.github.io/proxy-workbench/start/allowed-sites-only.es.html). Averigüe si su red es una de ellas. Por ahora, la aplicación solo conoce los sitios autorizados de un país. La guía explica cómo comprobarlo a mano.
- [Guardar una reserva](https://davidvoitenko.github.io/proxy-workbench/start/allowed-sites-only.es.html). Mientras la red siga abierta, la aplicación guarda hasta 200 servidores activos para cuando ya no se pueda descargar nada.

Nadie puede garantizar una forma de salir de una red así. Depende del operador y de la región, y cambia cada día.

</details>

<details>
<summary><b>Para otras personas</b> · <b>3</b></summary>

- [Pasar la aplicación sin internet](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.es.html). En una memoria USB, por Wi-Fi o con códigos en la pantalla.
- [Con contraseña](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.es.html). Puede llevarse los servidores que funcionan en un solo archivo protegido.
- [Conectar un teléfono](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.es.html) con un código QR.

</details>

<details>
<summary><b>Comodidad y privacidad</b> · <b>7</b></summary>

- 12 idiomas, tema oscuro y claro.
- [All tools on one page](../program/all-tools.md)<sup>EN</sup>, with a search for what you want to do.
- [La aplicación se actualiza sola](../program/auto-update.md)<sup>EN</sup> desde GitHub y comprueba el archivo primero. En Mac, el último paso lo hace usted; Android puede pedirle confirmación. Puede desactivar esta opción.
- Sin cuenta ni estadísticas de uso.
- [Sus enlaces y resultados se quedan en su ordenador](../privacy.md)<sup>EN</sup>, en una carpeta junto con los ajustes.
- [Pasar a otro ordenador](https://davidvoitenko.github.io/proxy-workbench/start/new-computer.es.html). Cierre la aplicación y copie usted mismo toda la carpeta de datos. La copia integrada no incluye sus enlaces VPN, servidores propios ni proxies guardados.
- [Remove everything](https://davidvoitenko.github.io/proxy-workbench/start/remove-the-app.es.html). One button gives the computer its own settings back and checks that.

</details>

<a id="experts"></a>

## Para usuarios con experiencia

You do not need this to begin.

<details>
<summary><b>Your own server, Tor and other ways</b> · <b>11</b></summary>

- [Conectar su propio servidor](https://davidvoitenko.github.io/proxy-workbench/start/i-have-a-key.es.html). Enlaces y suscripciones: VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC, AnyTLS, WireGuard y AmneziaWG.
- [A safe VPN of your own](https://davidvoitenko.github.io/proxy-workbench/start/buy-own-vpn.html)<sup>EN</sup>. Which server to rent, where, what it costs and what to press after that.
- [Configurar un servidor nuevo de una vez](https://davidvoitenko.github.io/proxy-workbench/start/own-server.es.html). Alquile uno con Debian o Ubuntu. La aplicación le muestra cada cambio y lo configura.
- [Compartir su conexión a internet](https://davidvoitenko.github.io/proxy-workbench/start/help-relatives.es.html). Alguien cercano se conecta a través de su ordenador, con el límite diario que usted decida.
- [Su propio servidor de entrada](https://davidvoitenko.github.io/proxy-workbench/start/own-entry-server.es.html). Son siete pasos y la dirección se comprueba antes de que pague más.
- [Tor](../vpn/tor-and-warp.md)<sup>EN</sup>. On a computer it needs Tor Browser, on Android it is inside the app. With bridges for networks that block Tor.
- [Cloudflare WARP](../vpn/tor-and-warp.md)<sup>EN</sup>, on a computer and on Android, after you accept the terms of Cloudflare.
- [Psiphon](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. Funciona con el cliente de consola de Psiphon y su archivo de configuración, que debe aportar usted.
- [Cuando nada más funciona](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. Un túnel por DNS o un servidor para llamadas (TURN).
- [Ayudar a otras personas a usar Tor](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. Su ordenador retransmite tráfico cifrado durante las horas que elija.
- [Contar qué funciona con su operador](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. Un texto sin datos personales que puede leer antes de publicarlo.

</details>

<details>
<summary><b>The VPN in detail</b> · <b>5</b></summary>

- [Sitios que deben abrirse](https://davidvoitenko.github.io/proxy-workbench/start/connect.es.html). Indique hasta ocho y la aplicación se conecta solo mediante una opción que los abra todos.
- [Menú junto al reloj](https://davidvoitenko.github.io/proxy-workbench/start/connect.es.html) en Mac. En Windows, active primero **Modo avanzado**; después, **Cómo funciona → La capa en segundo plano → Mostrar el icono de la bandeja del sistema**, y pulse **Aplicar**.
- [Abrir un sitio sin servidor](https://davidvoitenko.github.io/proxy-workbench/start/site-does-not-open.es.html). La aplicación envía el nombre del sitio por partes y algunos filtros no lo detectan.
- [DNS cifrado](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. La aplicación busca las direcciones de los sitios por un canal protegido. Si nadie responde, se lo pregunta a su red como antes.
- [Otra dirección](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. Use otro servidor o solicite una dirección nueva para su módem, proxy móvil o servidor en la nube.

</details>

<details>
<summary><b>Checks of proxies in detail</b> · <b>7</b></summary>

- [Many proxies of your own](../proxies/own-proxies.md)<sup>EN</sup>. Paste the whole list from the seller. The address can change every few minutes, and each browser profile can have one of its own.
- [Anonimato](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup>. Compruebe si un proxy le revela su dirección al sitio.
- [Certificados falsos](https://davidvoitenko.github.io/proxy-workbench/start/free-proxies-vpn.es.html). Se descarta un proxy si se detecta que sustituye el certificado de un sitio comprobado.
- [Historial](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup>. Se guardan las comprobaciones anteriores para que vea qué proxies duran más.
- [Programar comprobaciones](../automation/schedule-cli.md)<sup>EN</sup>. La aplicación vuelve a comprobarlos cuando quiera, también desde un servidor doméstico.
- [Cuentas de pago](../proxies/provider-adapters.md)<sup>EN</sup>. Importe su lista del proveedor y compare proveedores con sus propios sitios.
- [Fácil con el router de casa](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.es.html). Si el router rechaza conexiones nuevas, la búsqueda va más despacio y vuelve a intentarlo.

</details>

<details>
<summary><b>Una dirección para sus programas</b> · <b>7</b></summary>

- [Una dirección](https://davidvoitenko.github.io/proxy-workbench/start/one-address.es.html), `127.0.0.1:8899` con nombre de usuario y contraseña, acepta HTTP y SOCKS5 y usa un proxy que funciona para cada conexión.
- [Cambiar automáticamente](../gateway/exit-rotation.md)<sup>EN</sup> cuando falla la conexión o cada pocos minutos, si activa la opción. Si un sitio https:// lo rechaza, pulse **Cambiar ahora** o pida a su script que lo haga.
- [También sus proxies propios y de pago](../gateway/exit-rotation.md)<sup>EN</sup>, con un límite diario para los de pago.
- [Proxies móviles](../gateway/exit-rotation.md)<sup>EN</sup>. La aplicación llama al enlace del proveedor y espera una dirección nueva.
- [Mantener la misma dirección](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#gateway)<sup>EN</sup>. El nombre de sesión del inicio de sesión mantiene el mismo proxy durante el tiempo que indique.
- [Grupos](../gateway/group-ports.md)<sup>EN</sup>. Un puerto para un país y otro para otra tarea.
- [Su red doméstica](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#gateway)<sup>EN</sup>. Otros dispositivos pueden usar la dirección con una contraseña.

</details>

<details>
<summary><b>Exportar</b> · <b>4</b></summary>

- [Archivos](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#export)<sup>EN</sup>. TXT, CSV, JSON, una lista para proxychains, un archivo PAC o un formato propio.
- [Navegadores antidetección](../gateway/antidetect.md)<sup>EN</sup>. AdsPower, Dolphin Anty, GoLogin, Multilogin, Octo Browser, Undetectable, Incogniton, MoreLogin y Kameleo.
- [Clash y sing-box](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#export)<sup>EN</sup>. Perfiles listos para estos clientes.
- [Su propio rango IPv6](../gateway/ipv6-prefix.md)<sup>EN</sup>. Un servidor alquilado se convierte en un proxy con una dirección nueva en cada conexión.

</details>

<details>
<summary><b>Automatización</b> · <b>7</b></summary>

- [API](../automation/api.md)<sup>EN</sup>. Inicia comprobaciones y consulta los resultados por HTTP local.
- [MCP](../automation/mcp-status.md)<sup>EN</sup>. Un servidor local para agentes de IA. Solo lee datos hasta que le dé permiso para hacer más.
- [n8n](../automation/n8n.md)<sup>EN</sup>. Nodos comunitarios `n8n-nodes-proxy-workbench`.
- [Docker](../automation/docker.md)<sup>EN</sup>. Comprobaciones, API y puerta de enlace en un servidor o NAS.
- [A Linux server without a screen](../vpn/linux-server.md)<sup>EN</sup>. A VPN for the whole server over SSH, and a start together with the system.
- [Extensión para el navegador](../automation/browser-extension.md)<sup>EN</sup> para Chrome y Firefox. También hay archivos listos para [Home Assistant](../automation/home-assistant.md)<sup>EN</sup>, [Grafana](../gateway/group-metrics.md)<sup>EN</sup> y [Crawlee](../automation/crawlee.md)<sup>EN</sup>.
- [Línea de comandos](../program/guide.md)<sup>EN</sup>. Casi todo funciona también en una terminal: `proxy-workbench --help` con el paquete de Python, `proxy-workbench-cli --help` con el instalador de Windows.

</details>

<details>
<summary><b>Why not just take a list from GitHub?</b></summary>

<p align="center"><a href="https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.es.html"><picture><source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/readme/proxies-dark.es.webp"><img src="../assets/screenshots/readme/proxies-light.es.webp" alt="The page Proxies: twenty addresses, each with its country, its kind and how fast it answers" width="100%"></picture></a><br><sub>Example data.</sub></p>

The addresses are the same, the app reads such lists too. The check is different.

|  | A ready-made list | The app |
| --- | --- | --- |
| **When** | When the file was made: minutes, hours or days ago | Now, after you press **Find** |
| **From where** | The computer of its author | Your computer and your network |
| **On what** | A site of the author’s choice, if any | The site that you type |
| **One dies** | Your script gets an error | The gateway takes the next one |

Many free proxies die within minutes. Search right before you need them.

**What you learn about every proxy**

- **With every search:** whether it opens your site, how fast it answers, and the reason when it fails.
- **With one more button,** **Check speed and cleanliness:** the speed in Mbit/s and whether black lists name the address.
- **After one free download:** the country of every proxy. The **Country database** is on the page **Sources**.
- **In Advanced mode:** whether the proxy passes your own address on, and whether public spam lists (DNSBL) name it.

</details>

<details>
<summary><b>For your script</b></summary>

```sh
# one checked proxy from the running app
curl 'http://127.0.0.1:8765/random?protocol=socks5&format=txt'

# five proxies that open your site, then stop (Python package)
proxy-workbench run --url https://example.com/ --check-as-collected --want 5 --cancel-on-goal
```

Or enter one address, `127.0.0.1:8899`, and the app changes the proxies behind it. [How to do it](https://davidvoitenko.github.io/proxy-workbench/start/one-address.es.html) · [API, MCP, n8n](https://davidvoitenko.github.io/proxy-workbench/start/api-mcp-n8n.es.html)

</details>

[Every single function, one line each](../program/functions.md)<sup>EN</sup>

<a id="guides"></a>

## Guías según lo que quiera hacer

¿No sabe por dónde empezar? [Cuatro preguntas le llevan a la página adecuada](https://davidvoitenko.github.io/proxy-workbench/start/choose.es.html).

Pages marked EN are in English.

- **Open sites:** [on this computer](https://davidvoitenko.github.io/proxy-workbench/start/connect.es.html) · [on Android](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.es.html) · [on an iPhone](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.es.html) · [choose a country](https://davidvoitenko.github.io/proxy-workbench/start/choose-country.html)<sup>EN</sup> · [through my own proxy](https://davidvoitenko.github.io/proxy-workbench/start/own-proxy.es.html) · [AI services](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.es.html) · [Telegram](https://davidvoitenko.github.io/proxy-workbench/start/telegram.es.html) · [for the whole computer](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.es.html) · [one program](https://davidvoitenko.github.io/proxy-workbench/start/one-program.html)<sup>EN</sup> · [a TV, a console or a router](https://davidvoitenko.github.io/proxy-workbench/start/tv-console-router.html)<sup>EN</sup>
- **Proxies:** [encontrar gratis](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.es.html) · [conectarse a través de ellos](https://davidvoitenko.github.io/proxy-workbench/start/free-proxies-vpn.es.html) · [comprobar una lista](https://davidvoitenko.github.io/proxy-workbench/start/check-my-list.es.html) · [una dirección para un programa](https://davidvoitenko.github.io/proxy-workbench/start/one-address.es.html) · [scripts, agentes de IA y n8n](https://davidvoitenko.github.io/proxy-workbench/start/api-mcp-n8n.es.html)
- **Dar la aplicación a alguien:** [sin internet](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.es.html)
- **Trouble:** [it does not work](https://davidvoitenko.github.io/proxy-workbench/start/it-does-not-work.es.html) · [a site does not open](https://davidvoitenko.github.io/proxy-workbench/start/site-does-not-open.es.html) · [is this server any good?](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup> · [only a few sites open](https://davidvoitenko.github.io/proxy-workbench/start/allowed-sites-only.es.html) · [move to a new computer](https://davidvoitenko.github.io/proxy-workbench/start/new-computer.es.html) · [remove the app](https://davidvoitenko.github.io/proxy-workbench/start/remove-the-app.es.html)
- **For experienced people:** [a VPN of your own: what to buy](https://davidvoitenko.github.io/proxy-workbench/start/buy-own-vpn.html)<sup>EN</sup> · [your own server](https://davidvoitenko.github.io/proxy-workbench/start/i-have-a-key.es.html) · [a new server](https://davidvoitenko.github.io/proxy-workbench/start/own-server.es.html) · [your own entry server](https://davidvoitenko.github.io/proxy-workbench/start/own-entry-server.es.html) · [share your internet](https://davidvoitenko.github.io/proxy-workbench/start/help-relatives.es.html)

[Guía de usuario](https://davidvoitenko.github.io/proxy-workbench/manual.en.html)<sup>EN</sup> · [Todos los documentos](https://davidvoitenko.github.io/proxy-workbench/guides.es.html) · [Sitio web](https://davidvoitenko.github.io/proxy-workbench/index.es.html)

<a id="where-it-works"></a>

## Where it works

No table yet: it needs five answers about the same kind of network in one country.

[Tell us about yours](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml): four questions, two minutes. What you write on GitHub is public. If that can harm you, do not write.

<a id="help"></a>

## Help in 5 minutes

- **1 minute.** [Vote for what comes next](https://github.com/DavidVoitenko/proxy-workbench/discussions/categories/ideas?discussions_q=category%3AIdeas+sort%3Atop): press the arrow beside an idea.
- **2 minutes.** [Tell whether it works in your network](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml): the country, the kind of network and what helped.
- **5 minutes.** [Correct a clumsy phrase](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=translation.yml) in your language.
- **5 minutes.** [Send a list](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=list.yml) of free proxies or servers that you have found or keep yourself.

Cuéntenos qué funciona en su país y qué no: [Debates](https://github.com/DavidVoitenko/proxy-workbench/discussions), en cualquier idioma. ¿Quiere programar? Elija una [tarea sencilla para empezar](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue); cada una indica los archivos y cómo comprobar el resultado. Los pasos están en [CONTRIBUTING.md](../contributing/CONTRIBUTING.es.md).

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

## Para desarrolladores

A service in Python on your own computer with a web page, data in SQLite, Mihomo for the VPN. The Android app is separate: Java and an engine in Go.

```mermaid
flowchart LR
  P["Web page<br>frontend/"] --> S["Local service<br>proxy_workbench/"]
  S --> D[("SQLite")]
  S --> L["Public lists"] --> C["Check on your sites"]
  S --> G["One address<br>127.0.0.1:8899"]
  S --> M["Mihomo"] --> I(("Internet"))
  A["Android app<br>native/android-vpn/"] --> I
```

Python 3.11 o posterior, una interfaz web local y una aplicación nativa para Android. [Cómo se organiza y prueba el código](../contributing/CONTRIBUTING.es.md) · [API](../automation/api.md)<sup>EN</sup> · [MCP](../automation/mcp-status.md)<sup>EN</sup> · [Planes](../development/next.es.md) · [Cambios](../../CHANGELOG.md)

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

## What is where

- [`proxy_workbench`](../../proxy_workbench): The app for the computer, in Python
- [`frontend`](../../frontend): Its pages, before they are built
- [`native`](../../native): The Android app and the Mac app
- [`docs`](..): Guides, this website and the translations
- [`packaging`](../../packaging): How the files for download, the demo and this page are made
- [`integrations`](../../integrations): n8n, Home Assistant, Grafana, browsers and others
- [`examples`](../../examples): Files to copy and change
- [`tests`](../../tests): What runs before every version

<a id="license"></a>

## Licencia

Code of the program: [MIT](../../LICENSE). The Android app as a whole: [GPL-3.0](../../native/android-vpn/LICENSE), with the engine Mihomo inside. [All parts and their licences](../../THIRD_PARTY_NOTICES.md)
