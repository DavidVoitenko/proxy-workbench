---
layout: guide
lang: es
title: "Error de certificado: ¿suplantación o red normal?"
description: "Qué comprobar cuando el navegador avisa sobre un certificado, para distinguir una suplantación de un problema de reloj, Wi-Fi o red de trabajo."
entrance: both
order: 2.5
---

# Error de certificado: ¿suplantación o red normal?

[English](certificate-error.md)

Su navegador avisa sobre el certificado de un sitio o dice que la conexión no es privada, y necesita saber si es seguro continuar.

1. Deténgase y no omita el aviso. Nunca introduzca contraseñas, datos de tarjeta ni códigos en una página con un aviso de certificado.
2. Compruebe la fecha y la hora de su dispositivo. Un reloj o una zona horaria incorrectos hacen que los certificados válidos parezcan caducados o aún no válidos ([ayuda de Chrome](https://support.google.com/chrome/answer/6098869), [ayuda de Firefox](https://support.mozilla.org/kb/troubleshoot-security-error-codes-secure-websites)). Active la hora automática y recargue la página.
3. Revise el Wi-Fi público y los servidores de desconocidos. Si un hotel o una cafetería pide iniciar sesión, abra la página desde los ajustes de Wi-Fi. Si usa un servidor gratuito o un proxy, pruebe con otro servidor. Lea sobre las [comprobaciones de certificados](../vpn/certificate-errors.md) y sobre cómo trata la aplicación los servidores públicos ([Protección frente a servidores de desconocidos](../vpn/strangers-servers.md)).
4. Compruebe si hay una red de trabajo o un antivirus que analiza HTTPS. Abra los detalles del aviso para ver el emisor del certificado y pregunte a su administrador de TI. Para probar su propio servicio HTTPS interno en Proxy Workbench, apruebe solo el certificado raíz que el administrador haya verificado con SHA-256, y únicamente para ese sitio ([CA corporativa para un servicio](../gateway/personal-ca.md), [CA corporativa](../gateway/corporate-ca.md)).
5. Compruebe quién comparte la aplicación por Wi-Fi. Al usar [Pasar la aplicación sin internet](without-internet.es.md), el navegador puede avisar sobre el certificado local. Use solo un código QR mostrado por alguien de confianza. Compruebe la dirección en la pantalla de esa persona antes de escribir el número.
6. Compruebe si solo falla un sitio en distintas redes. Si otros sitios HTTPS se abren con normalidad, el propietario del sitio puede tener un certificado caducado o mal configurado.

## Si no ha funcionado o ya ha continuado

Cierre la página. Cambie a una conexión de confianza o a [su propio servidor](own-server.es.md). Si introdujo una contraseña o un número de tarjeta tras un aviso, siga los pasos de recuperación de [¿Es seguro?](is-it-safe.es.md).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
