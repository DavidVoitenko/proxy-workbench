# Si tu sistema muestra una advertencia sobre una descarga

*Español · [Original en inglés](download-warnings.md#if-your-system-warns-about-a-download). Si los textos difieren, prevalece la versión en inglés.*

**Detente y no abras el archivo.** Mantén activadas las protecciones de seguridad. Si el sistema puso el archivo en cuarentena o lo eliminó, no reviertas esa decisión. Anota el nombre de la alerta, el nombre del archivo, la versión y el enlace de la release. Una advertencia por sí sola no demuestra que se trate de un falso positivo.

Los instaladores de 3.3.3, 3.3.2, 3.3.1, 3.3.0, 3.2.0 y 3.1.0 no llevan firma del editor. Para 3.2.0 usa la [lista independiente que cubre los 12 archivos](checksums-v3.2.0.txt), incluido `SHA256SUMS`. El [comando de verificación](signing.md#release-320) funciona sin conexión. Para una comprobación manual, obtén el SHA-256 de una fuente de confianza para la misma versión y arquitectura. En las releases que incluyen sumas de comprobación, busca el nombre del archivo de Windows correspondiente con `.sha256` añadido al final o el nombre exacto de la imagen de disco en `SHA256SUMS-macos-arm64` o `SHA256SUMS-macos-x86_64`. Si no hay una entrada que coincida, no abras el archivo.

En la carpeta de descargas, sustituye `FILE` por el nombre exacto del archivo y ejecuta el comando correspondiente a tu sistema. Compara los 64 caracteres, sin distinguir mayúsculas de minúsculas.

- PowerShell en Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`
- Terminal en macOS · `shasum -a 256 'FILE'`

Comprueba la [página de releases del proyecto](https://github.com/DavidVoitenko/proxy-workbench/releases), la versión, la plataforma y la arquitectura. En los archivos firmados, comprueba el editor en los detalles de la firma digital. Si la release ofrece una atestación de compilación, [verifica el origen de la compilación](signing.md#verify-the-build-origin) con el repositorio y el commit esperados.

Si el hash no coincide, el origen es dudoso o la advertencia persiste, detén la instalación. Comparte el texto de la advertencia y los datos de la release con tu equipo de seguridad. No compartas el archivo, tus datos personales ni tus claves.

## Comprobar una release a través de GitHub

Las releases 3.1.0 y 3.2.0 no tienen un conjunto completo de atestaciones. En las releases con atestaciones y un `SHA256SUMS` común, descarga ese archivo junto con el que quieras comprobar. Usa una instalación de Proxy Workbench con `verify-release` cuya confianza hayas establecido por separado y GitHub CLI (`gh`) con la sesión iniciada. Sustituye `vVERSION` por la etiqueta exacta y `FILE` por la ruta de tu descarga. Para una comprobación completa, usa un directorio dedicado `DIR` con todos los archivos adjuntos, incluidos los manifiestos y las listas de sumas de comprobación. Excluye los dos enlaces automáticos “Source code” de GitHub.

```sh
proxy-workbench verify-release vVERSION FILE
proxy-workbench verify-release vVERSION --all DIR
```

El comando usa `gh` para consultar los metadatos de la etiqueta y de los archivos, y las atestaciones a partir del hash. El contenido de los archivos no sale de tu equipo. Añade `--commit` seguido de los 40 caracteres de un commit revisado de forma independiente para fijarlo. Un resultado correcto confirma que los bytes comprobados proceden del workflow de publicación del proyecto. [Comprueba la firma del editor por separado](signing.md). Detente ante cualquier fallo, incluida una posible resubida manual. La release 3.1.0 no cuenta con esa prueba.

## Comprobación de SHA-256 sin conexión

Para 3.1.0 usa la [lista completa](checksums-v3.1.0.txt) y sigue las [instrucciones para un solo archivo o para la carpeta completa](signing.md#release-310). La lista se elaboró después de la release. No aporta una firma del editor ni una atestación de compilación.

Para una comparación automatizada, usa una copia local del repositorio del proyecto cuya confianza hayas establecido por separado y Python 3.11 o posterior. Ejecuta los comandos desde la raíz del proyecto y sustituye los nombres de archivo de ejemplo que contienen `VERSION` por los reales.

Para una sola descarga, coloca a su lado el archivo `.sha256` correspondiente. También puedes indicar como segundo argumento el `SHA256SUMS` común o la lista de sumas de comprobación de la arquitectura de macOS correspondiente.

```sh
python packaging/check_download.py proxy-workbench-VERSION-windows-x64-setup.exe
python packaging/check_download.py proxy-workbench-VERSION-macos-arm64.dmg SHA256SUMS-macos-arm64 --json
```

La herramienta lee archivos locales sin ejecutar la descarga ni enviar datos. Exige una única coincidencia exacta del nombre del archivo, con distinción entre mayúsculas y minúsculas. El código de salida 0 significa que la suma de comprobación coincide, 1 indica una discrepancia o una comprobación incompleta y 2 indica una sintaxis de comando no válida.

**Que el SHA-256 coincida no demuestra seguridad ni autoría.** Un atacante que haya sustituido tanto el archivo como la suma de comprobación podría lograr una coincidencia. El resultado nunca autoriza a ejecutar el archivo.

Solo en inglés: [JSON y formato de las sumas de comprobación](download-warnings.md#json-and-checksum-format) · [informes previos a una release, para mantenedores](download-warnings.md#review-existing-reports-before-a-release)
