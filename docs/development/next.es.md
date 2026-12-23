# Hoja de ruta

[English](next.md#en) · [Русский](next.md#ru) · [Українська](next.uk.md) · [Deutsch](next.de.md) · [Español](next.es.md) · [Français](next.fr.md) · [Italiano](next.it.md) · [Polski](next.pl.md) · [Português](next.pt.md) · [Türkçe](next.tr.md) · [日本語](next.ja.md) · [简体中文](next.zh-CN.md)

## Hacia dónde vamos

El objetivo: **un botón para abrir internet en todos los dispositivos de casa.** Ya tenemos ordenadores y teléfonos Android. Lo siguiente:

| Qué | Para qué | Primer paso |
| --- | --- | --- |
| **El teléfono alcanza al ordenador** | Basta con un teléfono, sin ordenador | Buscar proxies gratis, sitios que deben abrirse, Telegram sin servidor y teléfonos con procesador de 32 bits. |
| **Televisor** | Ver vídeos y usar aplicaciones que no están disponibles en su país | Workbench VPN para Android TV y Google TV, con control desde el mando. En otros televisores: mediante un router o un ordenador. |
| **PlayStation, Xbox, Nintendo Switch** | No se puede instalar una VPN en una consola | Un ordenador o teléfono comparte una red ya protegida con la consola. También probaremos los juegos: latencia, chat de voz y tipo de NAT. |
| **Router** | Configurarlo una vez para que funcione en toda la casa | Un paquete para OpenWrt con el mismo botón y, después, para otros routers. |
| **Nuestra propia aplicación para iPhone y Apple TV** | No tener que buscar aplicaciones de otras empresas | Hace falta una cuenta de desarrollador de Apple de pago. |
| **Extensión para el navegador** | Para ordenadores donde no se puede instalar un programa | Chrome, Firefox y Edge, con un botón y una lista de sitios. |
| **Modo de juego** | Menos latencia y voz que funcione | Elegir servidor según la latencia y las pérdidas, usar UDP y comprobar la conexión antes de iniciar el juego. |
| **Lista comprobada cada hora** | Encontrar un proxy que funcione en segundos | Un servidor del proyecto comprueba las listas abiertas y entrega a la aplicación un resultado firmado. El tráfico de nadie pasa por ese servidor. |
| **Mapa de lo que funciona en cada lugar** | Saber de antemano qué método funciona con su operador | Informes voluntarios sin direcciones ni nombres, con un resumen por país. |
| **Servidor familiar** | Un servidor para sus seres queridos, sin que tengan que configurarlo | Una invitación mediante enlace, límites y una dirección nueva si bloquean la anterior. |
| **Tiendas de aplicaciones** | Instalar en un paso | F-Droid, Google Play, Microsoft Store y Homebrew. |
| **Revisión de seguridad independiente** | Poder confiar con pruebas | Una auditoría externa de la VPN y la aplicación para Android, con un informe público. |

Son planes, no promesas: no hay fechas y el orden puede cambiar. [Proponga una idea o elija una tarea](https://github.com/DavidVoitenko/proxy-workbench/issues).

## Lo que estamos terminando

[Mapa interactivo en ruso](https://davidvoitenko.github.io/proxy-workbench/roadmap.html) · [Pendiente de revisión](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=review) · [En curso](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=partial) · [VPN](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

[Русский](next.md#ru) · [Funciones actuales](../program/manual.en.md) · [Descargar](https://github.com/DavidVoitenko/proxy-workbench#download)

| Área | Próximos pasos |
| --- | --- |
| Internet abierto | Probar cómo saltar los bloqueos y el asistente para redes con listas de sitios permitidos, donde los bloqueos sean reales, y recopilar informes de los operadores. |
| Teléfonos y módems | Probar la aplicación para Android, el envío de claves a un iPhone y los cambios de dirección del módem en dispositivos reales. |
| Windows, Mac y Linux | Probar el proxy del sistema, el DNS cifrado y el túnel del sistema en distintos ordenadores, también después de suspenderlos y al cambiar de red. |
| Instalación y actualizaciones | Firmar las aplicaciones para Windows y Mac y publicar los paquetes en WinGet y PyPI. |
| Proxies privados y servicios en la nube | Comprobar los cambios de dirección y los cálculos de coste con cuentas reales de proveedores. |
| Código | Organizar los módulos en carpetas sin cambiar su funcionamiento. |

Algunas funciones ya se pueden probar en ciertos sistemas. Aún no hay fechas de lanzamiento. En la [hoja de seguimiento detallada en ruso](implementation.ru.md) también se indican por separado las solicitudes aplazadas y los límites del producto.
