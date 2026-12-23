---
layout: guide
lang: es
title: "Solo se abren algunos sitios permitidos"
description: "Averigüe si su red tiene una lista de sitios permitidos y qué puede hacer."
entrance: open
order: 9
---

# Solo se abren algunos sitios permitidos

[English](allowed-sites-only.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Necesita una versión posterior a la 3.3.3.** El número aparece al final de la página de la aplicación. Si en la [lista de versiones](https://github.com/DavidVoitenko/proxy-workbench/releases) no hay ninguna más nueva, estos botones todavía no están en la aplicación.
<!-- {% endcomment %} -->

Algunas redes móviles solo abren los sitios de una lista aprobada: páginas del Estado, bancos y unas pocas empresas grandes. Lo demás no responde, y las claves normales tampoco.

**Nadie puede garantizar una salida de una red así, y esta aplicación tampoco.** Todo depende de una cosa: si la red deja pasar la dirección del **servidor de entrada**, el primer servidor al que llega su conexión. La respuesta depende del operador y de la región, y puede cambiar en un día.

**El botón que necesita: Comprobar si aquí solo se abren sitios permitidos**

## Compruebe esto primero

1. En el teléfono, apague el Wi-Fi y cualquier VPN. Después active en los ajustes la opción de compartir internet (en un iPhone, **Punto de acceso personal**). En el ordenador, elija su teléfono en la lista de redes Wi-Fi. Ahora el ordenador usa el internet del móvil.
2. En Proxy Workbench, elija **Internet abierto** y pulse **¿Por qué no se abre este sitio?**
3. Pulse **Comprobar si aquí solo se abren sitios permitidos** y lea la respuesta.

<!-- screenshot: ../assets/screenshots/open/allowed-check.png | alt: La respuesta a la comprobación de la lista de sitios permitidos -->

- **«Esta red no tiene una lista de permitidos».** Le basta con una [clave normal](i-have-a-key.es.md).
- **«En esta red ahora solo se abren sitios permitidos».** Pruebe primero otra red. El internet de casa muchas veces no tiene una lista así. ¿No hay otra red? Pida a la persona que le dio la clave una preparada para listas de sitios permitidos.

¿No tiene ordenador? Si en el teléfono se abre su banco, pero no se abren `wikipedia.org` ni `github.com`, parece que hay una lista de sitios permitidos.

## Antes de pagar un servidor de entrada propio

- **Cuánto cuesta.** Tiene que pagar dos servidores: uno en el extranjero y otro dentro del país. Cada dirección que no pasa también cuesta dinero. Alquile por horas y póngase un límite de gasto.
- **Quién sabrá que es usted.** La empresa que le alquila el servidor dentro del país sabe quién lo contrata y puede decírselo a las autoridades. La aplicación no puede ocultarlo. En Rusia, estas empresas [están obligadas a identificar a sus clientes](https://legalacts.ru/doc/postanovlenie-pravitelstva-rf-ot-29112023-n-2011-ob-utverzhdenii/) desde diciembre de 2023.
- **Puede que haya menos posibilidades que antes.** En enero de 2026, [la prensa contó](https://kod.ru/vpn-fail-bely-spisok) que muchos de estos servidores habían dejado de funcionar. El motivo no se confirmó oficialmente.

¿Quiere intentarlo de todos modos? Vaya a [Su propio servidor de entrada](own-entry-server.es.md).

## Si no ha funcionado

- **La comprobación no da una respuesta clara.** Espere unos minutos y vuelva a intentarlo. Las restricciones van y vienen.
- **Ayer funcionaba.** La lista cambia. Repita la comprobación y pruebe otra vez con la otra red.
- **Solo necesita llamar o escribir.** Las llamadas normales y los SMS no necesitan internet.

¿No ha funcionado? Pregunte a una IA o escriba a la [ayuda del proyecto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
