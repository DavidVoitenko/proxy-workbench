# Cómo contribuir a Proxy Workbench

[English](../../CONTRIBUTING.md) · [Русский](CONTRIBUTING.ru.md) · [Українська](CONTRIBUTING.uk.md) · [Deutsch](CONTRIBUTING.de.md) · **Español** · [Français](CONTRIBUTING.fr.md) · [Italiano](CONTRIBUTING.it.md) · [Polski](CONTRIBUTING.pl.md) · [Português](CONTRIBUTING.pt.md) · [Türkçe](CONTRIBUTING.tr.md) · [日本語](CONTRIBUTING.ja.md) · [简体中文](CONTRIBUTING.zh-CN.md)

Gracias por ayudar. Agradecemos los informes de errores, nuevas fuentes públicas de proxies, traducciones, documentación y código.

¿Solo necesita ayuda para configurarlo? El [bot de Telegram](https://t.me/ProxyWorkbenchBot) le guía paso a paso. Las novedades y las nuevas versiones están en el [canal de Telegram](https://t.me/ProxyWorkbench).

## Formas rápidas de ayudar

**En cinco minutos, sin código.** Lo que publique en GitHub es público y muestra su nombre de usuario de GitHub. Si eso puede perjudicarle, no publique nada.

- **[Cuéntenos si funciona en su red](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml).** Cuatro opciones. Las respuestas forman la tabla [Dónde funciona](../readme/README.es.md#where-it-works).
- **[Vote por una idea](https://github.com/DavidVoitenko/proxy-workbench/discussions/categories/ideas?discussions_q=category%3AIdeas+sort%3Atop)** con la flecha que aparece al lado o añada la suya.
- **[Envíe una lista](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=list.yml)** de proxies o servidores gratuitos que se actualice sola.
- **[Señale una frase que suene mal](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=translation.yml)** en su idioma.

**Con más tiempo**

- **Informar de un error:** use el [formulario](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=bug_report.yml) e indique su sistema operativo, la versión y qué esperaba que ocurriera. Los diagnósticos de **Cómo funciona** ayudan mucho.
- **Mejorar una traducción.** Siga la [guía de traducción de una página](../development/translating.md). Ejecute `python packaging/locale_coverage.py --summary` para ver a cuáles de los 12 diccionarios de la interfaz les vendría bien su ayuda.
- **Elegir una tarea** con la etiqueta [`good first issue`](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) o [`help wanted`](https://github.com/DavidVoitenko/proxy-workbench/labels/help%20wanted), o un punto de la [hoja de ruta](https://github.com/DavidVoitenko/proxy-workbench/issues/17).

Todas las personas cuyo cambio se incorpore aparecen por su nombre en el texto de la próxima versión y en la página principal. Si no lo desea, indíquelo en la solicitud de cambios. Lea también [cómo nos tratamos](../../.github/CODE_OF_CONDUCT.md).

## Su primera solicitud de cambios

1. Elija un issue con la etiqueta [`good first issue`](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) y deje un comentario para que nadie más empiece la misma tarea. Cada issue indica los archivos afectados y cómo comprobar el resultado.
2. Haga un fork del repositorio y siga las instrucciones de [Preparar el entorno de desarrollo](#preparar-el-entorno-de-desarrollo).
3. Haga el cambio y ejecute las pruebas indicadas en el issue, por ejemplo `python -m unittest tests.project.test_feature_map`. Antes de abrir la solicitud de cambios, ejecute todas las pruebas con `python packaging/run_tests.py` si puede.
4. Abra una solicitud de cambios. Explique qué ve el usuario antes y después e indique el número del issue (`Fixes #123`).

Puede hacer preguntas en el propio issue o en [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions). Puede escribir en ruso o en inglés.

## Mantener actualizado el enlace a los patrocinadores

[GitHub Sponsors](../../.github/FUNDING.yml) es la única plataforma de financiación configurada en esta copia del repositorio. El nombre de usuario coincide con el del propietario del repositorio original. Antes de publicar, confirme que el propietario tiene un perfil público activo en Sponsors y que el repositorio acepta patrocinios. Si el enlace lleva a un perfil de usuario normal, eso no demuestra que se puedan hacer donaciones. Siga [las instrucciones de GitHub para añadir el botón de patrocinio](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/displaying-a-sponsor-button-in-your-repository).
Si mantiene un fork, revise quién recibirá los fondos antes de activar los patrocinios. Workbench no procesa pagos, no muestra ofertas de afiliados ni cambia las comprobaciones disponibles para quienes contribuyen.

## Para responsables del mantenimiento: la página en GitHub

Los archivos están en `packaging/community`. `python packaging/community/setup_github.py` compara las etiquetas, los mensajes iniciales de Discussions y las primeras tareas con la página y no cambia nada. Indique una parte y añada `--apply` para guardarla. Cada lunes, el flujo de trabajo **Where it works** cuenta los informes de red y actualiza la tabla y las imágenes del README. Los informes con la etiqueta `invalid` no se cuentan. El texto de cada versión incluye automáticamente a las personas detrás de sus commits.

## Mantener la guía al día

Todo cambio visible para los usuarios debe incluir la documentación correspondiente en la misma solicitud de cambios. Si cambia una acción del usuario, actualice a la vez [el manual en inglés](../program/manual.en.md) y [el manual en ruso](../program/manual.ru.md).
Mantenga los mismos identificadores de sección en ambos idiomas para que, al cambiar de idioma, el lector conserve el mismo punto. Si añade una función, enlace la guía concreta desde el [índice de documentación](../README.md). Indique qué funciones requieren una copia de desarrollo del repositorio. Mantenga las instrucciones de instalación de ambos README acordes con las versiones publicadas.

## Mantener los módulos bien delimitados

Desde la copia del repositorio, ejecute `python -I -B -S packaging/module_sizes.py` para ver los diez archivos más largos de código escrito a mano. Para revisar el límite propuesto de 2.000 líneas, ejecute el mismo comando con `--limit 2000`. Cuenta las líneas físicas de los archivos bajo control de Git y excluye pruebas, catálogos, datos y los seis [archivos ensamblados del navegador](../../frontend/README.md). Añada al área de preparación (staging) los archivos nuevos antes de contar.
El límite opcional informa de cada archivo que lo supera y termina con el código 1 si hay alguno. No bloquea una publicación ni una fusión.

Divida los módulos grandes según su responsabilidad. Asegúrese de que las importaciones públicas sigan funcionando y ejecute las mismas pruebas de comportamiento antes y después de mover el código. Envíe los cambios de comportamiento por separado para que quienes revisan puedan comparar ambas versiones.

## Colocar cada archivo en su carpeta

[Dónde está cada cosa](../architecture.md) indica qué va en cada carpeta. Si su rama o solicitud de cambios es anterior a esta estructura de carpetas, no se pierde nada: fusione `main` en su rama y ejecute `python packaging/layout/move.py`. Mueve sus archivos nuevos a las carpetas que les corresponden y corrige las importaciones, rutas y enlaces. Si la fusión le resulta difícil, deje la solicitud de cambios tal como está y nosotros la trasladaremos con `packaging/layout/patch.py`.

## Preparar el entorno de desarrollo

Use Python 3.11 o posterior y Git. La [guía de la API](../automation/api.md) explica cómo enviar tareas, consultar su progreso y resultados, y reintentarlas.

```sh
git clone https://github.com/DavidVoitenko/proxy-workbench.git
cd proxy-workbench
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m proxy_workbench --version
```

En Windows, active el entorno en PowerShell con `.venv\Scripts\Activate.ps1`. Ejecute `python -m proxy_workbench` para abrir la interfaz de escritorio.

## Código del navegador

Edite en [frontend](../../frontend/README.md) los archivos fuente de `index.html`, `style.css`, `app.js`, `personal.js`, `providers.js` y `vpn-preview.js`. Ejecute `python -I -B -S frontend/build.py --write` y haga commit de los archivos fuente actualizados junto con los generados.
Los archivos que se sirven en el navegador también se usan en las pruebas del navegador, que no han cambiado. Edite directamente los demás scripts y los diez paquetes de idiomas adicionales en `proxy_workbench/ui`.

## Comprobaciones

Desde la raíz del repositorio, ejecute las mismas pruebas locales que en CI. Las pruebas usan entradas ficticias, datos locales y bases de datos temporales.

```sh
python packaging/run_tests.py
node --check proxy_workbench/ui/app.js
```

Durante la búsqueda y la ejecución de las pruebas, el ejecutor limita las conexiones de Python y las consultas DNS a la interfaz local. Cualquier intento externo hace que la ejecución falle, aunque la aplicación capture la excepción. Los procesos secundarios de Python que hereden el entorno del ejecutor y carguen `sitecustomize` usan la misma protección. Otros ejecutables, incluido Node, necesitan sus propios datos locales. Para comprobar todo el árbol de procesos sin conexión, use el aislamiento de red del sistema operativo.

Las pruebas normales de la pasarela usan una interfaz simulada y comprueban la dirección de enlace solicitada mientras el servidor escucha en la interfaz local. Para comprobar una interfaz privada real en una red de confianza, ejecute por separado `python -m unittest tests.support.live_lan.LiveLanRecipeTests`. Abre brevemente un servidor autenticado en la interfaz elegida e indica que se omite la prueba si no encuentra una interfaz privada.

Si cambia la API de control, actualice a la vez las rutas correspondientes y el [documento OpenAPI incluido en el paquete](../../proxy_workbench/openapi.json). Compruebe la API con `python -m unittest tests.web.api.test_apiv1_service tests.proxies.checks.test_api_combined_run`. La prueba de carga opcional de la API funciona en macOS y Linux: `python -m tests.support.soak_api --seconds 900`.

## Licencia de su contribución

Las nuevas contribuciones se rigen por la licencia de la carpeta que modifique: GPL-3.0-only en `native/android-vpn`, MIT en `integrations/n8n`, `integrations/home-assistant`, `examples/` y las recetas de integración en `integrations/`, y AGPL-3.0-only en todas las demás carpetas.

Al enviar una contribución, permite que el autor del proyecto (Davyd Voitenko) la publique también bajo otras condiciones. Conserva los derechos de autor y el derecho a usar su propio código donde quiera. No tiene que firmar nada.

- Envíe solo lo que haya escrito usted o pueda redistribuir. Para código de terceros, indique el autor, la dirección y la licencia.
- No copie código de `native/android-vpn` a otras carpetas: arrastraría la licencia GPL. En sentido contrario no hay problema.
- Una biblioteca nueva puede detener la compilación con el mensaje «no known license». [Qué hacer en ese caso](../program/licences.md#for-contributors).

## Solicitudes de cambios

- Limite cada solicitud de cambios a una sola modificación y añada o actualice las pruebas correspondientes.
- Explique qué verá el usuario antes y después.
- Añada una línea bajo **Unreleased** en [CHANGELOG.md](../../CHANGELOG.md).
- CI debe pasar en Linux, macOS y Windows.

## Seguridad

Informe de las vulnerabilidades de forma privada mediante los [avisos de seguridad de GitHub](https://github.com/DavidVoitenko/proxy-workbench/security/advisories/new), no en un issue público.

## Uso responsable

Las contribuciones deben ajustarse al propósito del proyecto: experimentos de ingeniería, mediciones de disponibilidad y comprobaciones de calidad. Consulte [Privacy and responsible use](../privacy.md#before-your-first-check) (en inglés).
