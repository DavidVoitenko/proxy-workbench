<!-- Generated. Edit packaging/readme/es.yml and run python packaging/readme/build.py -->

<img src="docs/assets/icon.png" alt="" width="96" height="96">

# Proxy Workbench

**Una aplicación gratis para dos cosas: abrir los sitios que están bloqueados donde vive y encontrar proxies que funcionen de verdad.** Funciona en su ordenador: busca un servidor o un proxy que responda y conecta a través de él su navegador y otros programas. Código abierto, sin cuenta.

[English](README.md) · [Русский](README.ru.md) · [Українська](README.uk.md) · [Polski](README.pl.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · **Español** · [Português](README.pt.md) · [Italiano](README.it.md) · [Türkçe](README.tr.md) · [日本語](README.ja.md) · [简体中文](README.zh-CN.md)

<table>
<tr>

<td width="50%" valign="top">

### Abrir sitios bloqueados

En su red no se abren las noticias, la mensajería u otros servicios.

**1.** En **Internet abierto**, pegue una clave y pulse **Añadir una clave**. Una clave es una línea como `vless://…` que le da un servicio de VPN, un amigo o su propio servidor.

**2.** Pulse **Conectar** (la primera vez, **Descargar y conectar**) y espere a que aparezca **Conectado**.

**3.** ¿No tiene clave? Pulse **No tengo clave** y elija otra forma.

**[Descargar →](#download)**

</td>

<td width="50%" valign="top">

### Encontrar proxies que funcionen

Un proxy lleva sus peticiones a un sitio desde otra dirección. Sirve para pruebas, scripts y servidores domésticos.

**1.** Abra **Escanear → Inicio rápido** y elija un objetivo, o escriba un sitio que tenga permiso para probar.

**2.** Pulse **Buscar y comprobar**. La aplicación prueba direcciones de listas públicas durante tres minutos como máximo.

**3.** Pulse **Copiar** o ponga en su programa una sola dirección, la de **Pasarela rotativa**.

**[Probar la demo →](https://davidvoitenko.github.io/proxy-workbench/demo.html)**

</td>

</tr>
</table>

**[Descargar 4.0.0](#download)** · [Guía del usuario](docs/manual.en.md) · [Todas las guías](docs/README.md) · [Sitio web](https://davidvoitenko.github.io/proxy-workbench/)

## Qué puede hacer

### Abrir sitios bloqueados

- **[Claves y suscripciones](docs/start/i-have-a-key.md).** VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC, WireGuard. La aplicación usa la más rápida y pasa a otra cuando una falla.
- **Los sitios que usted elija.** Usted decide qué pasa por la clave: todo, solo los sitios de su lista o todo menos esos sitios, por ejemplo su banco.
- **[Sin clave](docs/start/no-key.md).** Abra algunos sitios directamente, recupere los mensajes de [Telegram](docs/start/telegram.md) o use Cloudflare WARP, servidores públicos o Tor (con Tor Browser instalado).
- **[Por qué no se abre un sitio](docs/start/site-does-not-open.md).** La causa probable y qué puede ayudar, también donde [solo se abren sitios permitidos](docs/start/allowed-sites-only.md).
- **[Su propio servidor](docs/start/own-server.md).** Alquile uno con Debian o Ubuntu. La aplicación le muestra cada cambio y después lo configura.
- **Teléfono y familia.** [Android](docs/start/phone-android.md), [iPhone](docs/start/phone-iphone.md), [la aplicación en una memoria USB](docs/start/without-internet.md) y [su internet para un familiar](docs/start/help-relatives.md), si su proveedor deja que otros se conecten a su ordenador.
- **[¿No funciona?](docs/start/it-does-not-work.md)** Busque su mensaje y vea qué tiene que pulsar.

### Encontrar proxies que funcionen

- **[Reunir](docs/start/find-free-proxies.md).** Hay 112 listas públicas activadas desde el principio. Añada [su propia lista](docs/start/check-my-list.md) y proxies de pago.
- **Comprobar.** Tiempo de respuesta, país y motivo de cada fallo, con peticiones reales a sitios que tenga permiso para probar. También de forma programada, en un ordenador o en un NAS.
- **[Usar](docs/start/one-address.md).** Una sola dirección, `127.0.0.1:8899`, acepta HTTP y SOCKS5 y cambia los proxies por usted. Exporte a TXT, CSV o JSON.
- **[Automatizar](docs/start/api-mcp-n8n.md).** Scripts, agentes de IA y n8n.

<a href="https://davidvoitenko.github.io/proxy-workbench/demo.html"><img src="docs/assets/screenshots/results-dark.png" alt="Tabla de resultados de Proxy Workbench con el tiempo de respuesta y el resultado de la comprobación de cada proxy" width="900"></a>

*Resultados de una comprobación de proxies. Haga clic en la captura para explorar la interfaz con datos de ejemplo.*

<a id="download"></a>

## Descargar 4.0.0

En Windows y Mac no hay que instalar nada más. La primera vez que se conecte a sitios bloqueados, la aplicación descargará de GitHub un componente de unos 20 MB. ¿Va a actualizar? Antes, [guarde una copia de sus datos](docs/storage.md#copy-a-workspace-in-desktop).

> **Las versiones 4.0.0 para Mac y Windows no llevan la firma del editor.** Windows y macOS se lo advertirán. Primero compruebe que nadie ha cambiado el archivo: su SHA-256, una huella de 64 caracteres, debe coincidir con la línea de ese archivo en [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS). **No abra el archivo** si la suma de comprobación falta o es distinta. Que la suma coincida no confirma quién es el editor. [Qué hacer si su sistema muestra una advertencia](docs/download-warnings.md#if-your-system-warns-about-a-download)

<details>
<summary>Cómo comprobar el SHA-256</summary>

Ponga el nombre del archivo en lugar de `FILE`.

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`<br>
Linux · `sha256sum 'FILE'`

</details>

Elija el primer archivo de su fila. En el menú Apple, **Acerca de este Mac** le dice qué chip o procesador tiene.

| Sistema | Descargar |
| --- | --- |
| Windows (x64, casi cualquier PC) | [Instalador](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe) · [ZIP portátil](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-portable.zip) |
| Mac, chip de Apple (M1 y posteriores) | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.zip) |
| Mac, procesador Intel | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.zip) |
| Android 10+ (ARM64, la mayoría de los teléfonos) | [Workbench VPN (APK)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk) · [SHA-256](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk.sha256) · [ARMv7](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-armv7.apk) · [x86-64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-x86_64.apk) |
| Linux | [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage) · [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-arm64.AppImage) |
| Linux, Python 3.11+ | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy_workbench-4.0.0-py3-none-any.whl) · [Instalación](docs/manual.en.md#install) |

[Todas las descargas](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v4.0.0) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) · [Código fuente](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-v4.0.0.tar.gz)

## Lo que no promete

- No hay ningún método que abra todas las redes. Donde solo se abren sitios permitidos, todo depende de la dirección del servidor, de la región y del operador.
- El proyecto no tiene servidores ni vende claves. Los servidores públicos y los proxies gratis son de desconocidos: nunca escriba contraseñas ni abra su banco a través de ellos.
- Esto no es anonimato. El dueño de un servidor ve qué sitios visita usted, y la empresa de alojamiento suele saber quién alquila el servidor.
- Una comprobación superada vale para ese sitio y en ese momento.
- Las leyes sobre las VPN y los sitios bloqueados son distintas en cada país y cambian. Averigüe primero qué se aplica en su caso.
- No todo se ha probado en redes reales, y la aplicación de Android nunca se ha probado en teléfonos reales. Resultados hasta ahora, en ruso: [proxies](https://davidvoitenko.github.io/proxy-workbench/roadmap.html), [VPN](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel).

## Privacidad

Sin cuenta, sin estadísticas de uso y sin informes automáticos de fallos. Las claves y los resultados se quedan en su ordenador.<br>
Los sitios, servidores y proxies a los que se conecta ven sus peticiones. [Más detalles](docs/privacy.md)

## Para desarrolladores

- **[API](docs/api.md).** Inicie comprobaciones y lea los resultados por HTTP local.
- **[MCP](docs/mcp-status.md).** Un servidor local para agentes de IA, de solo lectura por defecto.
- **[n8n](docs/n8n.md).** Nodos de la comunidad `n8n-nodes-proxy-workbench`.
- **[Docker](docs/docker.md).** El comprobador, la API y la pasarela para un servidor o un NAS.
- **[Línea de comandos](docs/guide.md).** `proxy-workbench --help` con el paquete de Python, `proxy-workbench-cli --help` en Windows si lo añade al PATH durante la instalación.

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

## Cómo colaborar

¿Es su primera vez aquí? Elija una tarea con la etiqueta [good first issue](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue). Cada una indica los archivos que intervienen y cómo comprobar el resultado. Las preguntas y las ideas son bienvenidas en [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions), en inglés o en ruso. Los pasos están en [CONTRIBUTING.md](CONTRIBUTING.es.md).

Gracias a todas las personas que han ayudado:

[![Colaboradores](https://contrib.rocks/image?repo=DavidVoitenko/proxy-workbench)](https://github.com/DavidVoitenko/proxy-workbench/graphs/contributors)

## Licencia

[MIT](LICENSE). La aplicación de Android tiene su propia licencia, [GPL-3.0](native/android-vpn/LICENSE).

[Historial de cambios](CHANGELOG.md) · [Planes](docs/next.es.md)
