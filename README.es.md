# Proxy Workbench

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

[English](README.md) · [Русский](README.ru.md) · [Українська](README.uk.md) · [Polski](README.pl.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · **Español** · [Português](README.pt.md) · [Italiano](README.it.md) · [Türkçe](README.tr.md) · [日本語](README.ja.md) <!-- 简体中文: README.zh-CN.md -->

[Descargar](#descargar-333) · [Guía de uso](docs/manual.en.md) · [Mapa de funciones · RU](https://davidvoitenko.github.io/proxy-workbench/roadmap.html) · [VPN](docs/vpn-personal.md) · [Hoja de ruta](docs/next.md#en)

*El enlace al manual abre la guía en inglés.*

**Encuentra proxies gratuitos que funcionen con los servicios que necesitas.**

No necesitas una lista: Proxy Workbench reúne direcciones de fuentes públicas, envía solicitudes reales a los servicios que elijas y conserva los proxies que devuelven la respuesta esperada. Verás los tiempos de respuesta y el motivo de cada fallo. Exporta las direcciones válidas o úsalas a través de una única pasarela local. También puedes importar tus propios proxies.

**[Probar la demo](https://davidvoitenko.github.io/proxy-workbench/demo.html)　·　[Descargar 3.3.3](#descargar-333)　·　[Configurar la VPN en Android](docs/personal-vpn-android.md)**

<a href="https://davidvoitenko.github.io/proxy-workbench/demo.html"><img src="docs/assets/screenshots/results-dark.png" alt="Tabla de resultados de Proxy Workbench con el tiempo de respuesta y el resultado de la comprobación de cada proxy" width="900"></a>

*Haz clic en la captura para probar la interfaz con datos de ejemplo.*

## Descargar 3.3.3

Las descargas para Windows y Mac ya incluyen Python. Haz una copia de seguridad de tu espacio de trabajo antes de actualizar.

> **Las versiones 3.3.3 para Mac y Windows no tienen firma del editor.** Antes de abrir un archivo descargado, compara su SHA-256 con el valor de una fuente de confianza para la misma versión y el mismo nombre de archivo, los 64 caracteres. **No abras el archivo** si la suma de comprobación falta o no coincide, o si persiste alguna advertencia. Que la suma coincida no confirma la identidad del editor. [Qué hacer si el sistema muestra una advertencia](docs/download-warnings.md#if-your-system-warns-about-a-download)

<details>
<summary>Cómo comprobar el SHA-256</summary>

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`

</details>

| Sistema | Descargar |
| --- | --- |
| Windows x64 | [Instalador](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-setup.exe) · [ZIP portátil](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-portable.zip) |
| Mac · Apple Silicon | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.zip) |
| Mac · Intel | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.zip) |
| Android 10+ · ARM64 · Workbench VPN | [APK](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/workbench-vpn-3.3.3-android-arm64.apk) · [SHA-256](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/workbench-vpn-3.3.3-android-arm64.apk.sha256) |
| Linux · Python 3.11+ | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy_workbench-3.3.3-py3-none-any.whl) · [Instalación](docs/manual.en.md#install) |

[Todos los archivos](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.3.3) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/SHA256SUMS) · [Código fuente](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-v3.3.3.tar.gz)

## Inicio rápido

1. Empieza con las fuentes públicas ya seleccionadas en **Fuentes** o añade tus propias direcciones HTTP, HTTPS, SOCKS4 o SOCKS5. Guarda las entradas con contraseña en **Mis proxies**.
2. Indica el sitio y la respuesta esperada, y empieza una comprobación. Abre una fila en **Resultados → Fresca** para ver cada intento.
3. Exporta las direcciones válidas o inicia la [pasarela local](docs/manual.en.md#gateway) y escribe su dirección en tu aplicación.

## Qué puedes hacer

- **Descubrir y comparar fuentes.** Las instalaciones nuevas activan 106 fuentes públicas compatibles. Añade tus propias listas, mira qué fuentes aportan direcciones únicas que funcionan y comprueba cuánto tiempo siguen sirviendo los resultados.
- **Probar para tu caso real.** Comprueba uno o varios servicios que tengas permiso para probar. Define el éxito por el estado o el contenido esperado, compara los tiempos de respuesta y los detalles de los fallos, y repite la comprobación para mantener los resultados al día. Un resultado correcto vale solo para ese servicio y esa comprobación.
- **Usar las direcciones comprobadas.** Filtra y exporta los resultados, usa una pasarela HTTP/SOCKS5 local o ejecuta las comprobaciones en un NAS con Docker. La API local, MCP y n8n sirven para las integraciones. Workbench VPN para Android es una aplicación aparte para tus propios servidores; no proporciona servidores VPN.

## Agentes de IA, n8n y scripts

- **Servidor MCP para agentes de IA.** 18 herramientas: estado del grupo de proxies y de la pasarela, progreso de las tareas y, con tu permiso explícito, una comprobación privada o una ejecución aprobada. De solo lectura por defecto, con un límite de solicitudes por agente. Solo se comunica con un Proxy Workbench que se ejecute en `127.0.0.1`.
  Configuración del cliente, herramientas y límites: [guía de MCP](docs/mcp-status.md)
- **Nodos de la comunidad para n8n.** Instala `n8n-nodes-proxy-workbench` en tu n8n autoalojado (Settings → Community nodes): monitor de la pasarela, disparador, comprobaciones y estado de las ejecuciones. [Guía de n8n](docs/n8n.md)
- **Cualquier aplicación o script.** Configúralo para usar la pasarela rotativa `127.0.0.1:8899` (HTTP y SOCKS5 en un solo puerto) o usa la [API local](docs/api.md) y la [imagen de Docker](docs/docker.md).

## Novedades de la versión 3.3.3

- **VPN para Android.** Selecciona tus propios servidores Trojan/TLS en la aplicación de escritorio y pásalos al teléfono en un solo archivo. La lista se cifra por defecto. [Configurar Workbench VPN](docs/personal-vpn-android.md)
- **El puerto de la pasarela no cambia.** Cambia de red en Windows sin tocar la configuración de proxy de cada aplicación.
- **Controles de Windows con Alt+Tab.** Si en Windows 11 ARM64 falta el icono de la bandeja, cambia a la ventana de Proxy Workbench. Desde ella puedes abrir la interfaz, iniciar o pausar la pasarela, o salir.

## Mapa de funciones

De 196 solicitudes, **129 están verificadas** y **24 están implementadas y pendientes de verificar**. Haz clic en un número para ver las funciones concretas, los entornos probados y el trabajo pendiente. El mapa interactivo está en ruso.

| Área | [Verificado](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=verified) | [Por verificar](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=review) | [Empezado](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=partial) | [Sin empezar](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=open) | [Aplazado](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=deferred) | [Fuera de alcance](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=limited) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Funciones principales](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core) | [54](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=verified) | [7](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=review) | [2](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=partial) | 0 | 0 | [1](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=limited) |
| [Extensiones](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra) | [22](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=verified) | [4](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=review) | [4](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=partial) | [1](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=open) | 0 | [3](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=limited) |
| [VPN y herramientas relacionadas](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn) | [53](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=verified) | [13](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=review) | [8](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=partial) | 0 | [5](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=deferred) | [19](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=limited) |
| **[Las 196 solicitudes](https://davidvoitenko.github.io/proxy-workbench/roadmap.html)** | **[129](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=verified)** | **[24](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=review)** | **[14](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=partial)** | **[1](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=open)** | **[5](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=deferred)** | **[23](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=limited)** |

**VPN y dispositivos.** Workbench VPN para Android 10+ ARM64 necesita tus propios servidores. No incluye ninguno. En el ordenador, un túnel para todo el sistema requiere servicios aparte. [Conexiones personales](docs/vpn-personal.md) · [Perfiles de dispositivos](docs/vpn-devices.md) · [31 solicitudes sobre VPN · RU](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

## Cómo colaborar

¿Es tu primera vez aquí? Elige una [tarea para empezar](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue). Cada una indica los archivos implicados y cómo comprobar el resultado. Las preguntas e ideas son bienvenidas en [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions), en inglés o ruso. Los pasos están en [CONTRIBUTING.md](CONTRIBUTING.md).

Gracias a todas las personas que han ayudado:

[![Colaboradores](https://contrib.rocks/image?repo=DavidVoitenko/proxy-workbench)](https://github.com/DavidVoitenko/proxy-workbench/graphs/contributors)

[Todas las guías](docs/README.md) · [API](docs/api.md) · [Docker](docs/docker.md) · [Privacidad](docs/privacy.md) · [Historial de cambios](CHANGELOG.md) · [Cómo colaborar](CONTRIBUTING.md) · [MIT](LICENSE)
