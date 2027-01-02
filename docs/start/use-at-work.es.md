---
layout: guide
lang: es
title: "¿Puedo usar Proxy Workbench en el trabajo?"
description: "El uso comercial e interno está permitido bajo AGPL-3.0 y GPL-3.0. Qué significa la licencia en palabras sencillas y qué preguntar a su equipo de TI."
entrance: open
order: 4.8
---

# ¿Puedo usar Proxy Workbench en el trabajo?

[English](use-at-work.md)

Sí. Las licencias de código abierto de Proxy Workbench permiten usarlo gratis en una empresa, incluido el uso comercial e interno. Antes de instalarlo en un ordenador del trabajo o ejecutarlo en la red de la empresa, pregunte a su administrador de TI. Esta página no es asesoramiento legal.

## AGPL-3.0 y GPL-3.0 en palabras sencillas

- **Programa de ordenador, paquete Python y contenedor:** [AGPL-3.0-only](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE).
- **Aplicación de Android:** [GPL-3.0](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE) (lleva integrado el motor Mihomo).
- **Uso interno y comercial:** permitido de forma gratuita. Ejecutar copias dentro de una misma organización no cuenta como distribución ([preguntas frecuentes de GNU GPL](https://www.gnu.org/licenses/gpl-faq.html#InternalDistribution)).
- **Cambios que se quedan dentro de la empresa:** no tiene que publicarlos si nadie fuera de su organización recibe la copia modificada ni accede a ella por red.
- **Cambios compartidos fuera o por red:** si entrega una copia modificada a otras personas o, bajo AGPL-3.0, deja que usuarios externos usen una versión modificada por red, debe darles el código fuente modificado bajo la misma licencia ([AGPL-3.0](https://www.gnu.org/licenses/agpl-3.0.html)).
- **No hay garantía.** Más información: [Licencias](../program/licences.md).

## Ordenador del trabajo y datos de la empresa

1. **Pregunte primero a su administrador de TI.** Las normas de la empresa suelen restringir la instalación de aplicaciones, el cambio de proxy o DNS y saltarse el cortafuegos corporativo.
2. **Nunca envíe datos del trabajo por servidores de desconocidos.** Los servidores y proxies públicos gratuitos pertenecen a personas desconocidas que ven los nombres de los sitios y el tráfico sin cifrar ([¿Es seguro?](is-it-safe.es.md)). Para tareas del trabajo, use solo proxies aprobados por la empresa o [su propio servidor](own-server.es.md).
3. **Para revisión de seguridad.** Cada dirección de destino y cada archivo local están documentados en la [referencia técnica de privacidad](../privacy-technical.md). Las comprobaciones automáticas de actualizaciones se pueden desactivar con `PROXY_WORKBENCH_UPDATES=off`.
4. **Lea las licencias dentro de la aplicación.** En un ordenador abra **Cómo funciona → Licencias**. En Android abra **Más → Ayuda → Licencias**.

Consulte también las normas locales: [¿Es legal una VPN donde vive?](is-vpn-legal.es.md).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
