---
layout: manual
lang: es
title: "Primeros pasos con Proxy Workbench"
description: "Instala la aplicación, comprueba tu primera lista, conecta la pasarela local y exporta los proxies que funcionan. Guía breve en español."
back_to_top: "Volver arriba"
all_guides: "Todas las guías"
---

# Primeros pasos con Proxy Workbench

*Español · Esta es una versión breve del [manual completo en inglés](manual.en.md). Si los textos difieren, prevalece la versión en inglés.*

[Instalar](#install) · [Primera comprobación](#check) · [Pasarela](#gateway) · [Exportar](#export) · [Solución de problemas](#help)

<a id="install"></a>

## Instalar Proxy Workbench

> **Estos instaladores no están firmados.** Compara el SHA-256 con un valor de confianza para el mismo archivo. Si es distinto o no está disponible, no abras el archivo. [Advertencias de descarga](download-warnings.es.md). Una suma de comprobación no demuestra quién es el editor.

- **Mac con chip de la serie M (Apple Silicon)** · [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.zip)
- **Mac · Intel** · [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.zip)
- **Windows x64** · [Instalador](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-setup.exe) · [ZIP portable](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-portable.zip)
- [Wheel de Python](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy_workbench-3.3.3-py3-none-any.whl) · [Archivo completo del código fuente](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-v3.3.3.tar.gz) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/SHA256SUMS)

Haz una copia de seguridad de tu espacio de trabajo antes de instalar. En Windows 11 ARM64, el icono de la bandeja puede no aparecer al iniciar sesión. Pulsa **Alt+Tab** para seleccionar la ventana de Proxy Workbench o vuelve a abrir la aplicación.

**Instala el wheel.** Después de verificar el SHA-256, activa un entorno virtual de Python 3.11 o posterior. Ejecuta estos comandos en la carpeta de descargas.

```sh
python -m pip install ./proxy_workbench-3.3.3-py3-none-any.whl
proxy-workbench
```

En Linux, o en otro equipo con Python 3.11 o posterior, Git y pipx, instala el código fuente de la versión etiquetada e inicia la aplicación de escritorio.

```sh
pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@v3.3.3
proxy-workbench
```

Si no se encuentra el ejecutable después de la instalación, ejecuta `pipx ensurepath` y abre una terminal nueva. En una copia del repositorio que ya tengas, usa `Start.bat`, `Start.command` o `./run.sh`.

<a id="check"></a>

## Primera comprobación

1. Usa una lista que controles. En **Fuentes**, añade una dirección sin contraseña. Para cuentas con credenciales, usa **Mis proxies** en una [copia del repositorio](personal.md).
2. En **Escanear**, elige una página HTTPS que tengas permiso para comprobar. Selecciona el código de estado esperado. Si la página puede devolver un error con HTTP 200, exige también un fragmento breve de texto que solo aparezca en una respuesta correcta.
3. Inicia la comprobación. Abre **Resultados → Fresca** y despliega una respuesta. Confirma que el servicio respondió como esperabas. No basta con que la conexión se establezca.
4. Copia un proxy válido o expórtalo. Si la lista es corta, revisa los fallos y el filtro de país antes de comprobar más direcciones.

![Tabla de resultados con estados y latencia](assets/screenshots/results-dark.png)

Para usar en la CLI una lista local sin credenciales, sustituye el nombre del archivo y la URL por los tuyos. El comando crea una carpeta de datos aparte.

```sh
proxy-workbench run --no-sources --input ./my-proxies.txt --url https://example.org/health --data ./my-run
```

<a id="gateway"></a>

## Conectar una aplicación

Abre **Pasarela**, inicia el servicio de escucha local y copia la dirección que se muestra. Introdúcela en los ajustes de proxy de tu aplicación. Los valores habituales son `http://127.0.0.1:8899` y `socks5h://127.0.0.1:8899`. Usa el puerto real que aparece en la aplicación. Mantén desactivado el acceso desde la LAN, salvo que quieras compartirlo expresamente.

Prueba tu propia página desde esa aplicación. Si un navegador no puede conectarse, comprueba que la pasarela tenga al menos un proxy válido vigente y que siga en ejecución. Restaura la configuración de proxy anterior del navegador cuando detengas el servicio de escucha. Envía el tráfico sensible solo a través de endpoints de confianza.

<a id="export"></a>

## Exportar resultados

En **Resultados**, aplica primero los filtros y revisa la cantidad. Elige TXT para obtener una dirección por línea, CSV para una tabla o JSON para otro programa. Los archivos exportados son instantáneas de un momento concreto. Vuelve a comprobar su vigencia antes de usar un archivo antiguo. No incluyas credenciales, listas privadas ni informes de diagnóstico en issues públicos.

Para volver a exportar mediciones existentes sin una comprobación nueva, usa el mismo directorio que antes.

```sh
proxy-workbench export --data ./my-run --top 20 --sort quality
```

<a id="help"></a>

## Solución de problemas

### El progreso se detiene al medir la velocidad

Deja vacía la URL de velocidad en la primera pasada. Mide solo una selección pequeña con un archivo que sea tuyo. En una copia del repositorio, limita tanto los bytes como el tiempo total de descarga, por ejemplo `--speedtest-bytes 5000000 --speedtest-timeout 12`. El temporizador abarca toda la descarga, incluidas las transferencias lentas y continuas. [Límites de velocidad](speed-test.md) · [Issue 33](https://github.com/DavidVoitenko/proxy-workbench/issues/33)

### No aparecen resultados recientes

Revisa el destino original, la respuesta esperada, la hora de la última comprobación y el perfil seleccionado. Si el destino devuelve 429 o 503, respeta la espera que sugiere. Si solo falla un inicio de sesión, comprueba la cuenta y su fecha de caducidad en su almacén privado. [Mensajes de error](error-messages.md) · [Guía detallada](guide.md)

Solo en inglés: [API local](manual.en.md#api) · [preguntas frecuentes](manual.en.md#faq) · [opciones avanzadas de cada sección](manual.en.md)
