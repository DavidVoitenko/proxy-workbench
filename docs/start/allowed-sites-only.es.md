---
layout: guide
lang: es
title: "Solo se abren los sitios permitidos"
description: "Averigüe si su red solo permite algunos sitios y qué puede probar todavía."
entrance: open
order: 10
---

# Solo se abren los sitios permitidos

[English](allowed-sites-only.md)

Algunas redes solo permiten sitios de una lista aprobada, como bancos, páginas oficiales y unas pocas empresas grandes de su país. Los demás sitios no responden, y los servidores normales tampoco. Esto ocurre sobre todo con las redes móviles.

**Nadie puede garantizar que vaya a poder salir de una red así. Esta aplicación tampoco.** Depende del operador y de la región, y puede cambiar en un solo día.

**El botón que necesita: Comprobar si aquí solo se abren sitios permitidos**

## Qué hacer

1. En el teléfono, apague el Wi-Fi y cualquier VPN. Después active el punto de acceso (en un iPhone, **Punto de acceso personal**). Conecte el ordenador a ese punto: ahora usa internet móvil.
2. Abra Proxy Workbench y elija **Internet** a la izquierda. ¿Aún no tiene la aplicación? [Descárguela](https://davidvoitenko.github.io/proxy-workbench/download.es.html) y [ábrala de forma segura](../download-warnings.md#if-your-system-warns-about-a-download).
3. Pulse **¿No se abre un sitio?**
4. Pulse **Comprobar si aquí solo se abren sitios permitidos** y lea el resultado.
   - **«Esta red no tiene una lista de sitios permitidos».** Basta con [un botón](connect.es.md).
   - **«Ahora, en esta red, solo se abren sitios de una lista permitida».** Continúe con el paso 5.
   - **No hay una respuesta clara.** Por ahora, la aplicación solo conoce los sitios permitidos de un país. En otros lugares, compruébelo a mano: si abre la página de su banco, pero no `wikipedia.org` ni `github.com`, continúe con el paso 5.
5. Conéctese a otra red, por ejemplo al Wi-Fi de casa, y pulse **Conectar**. Muchas conexiones domésticas no tienen esa lista.
6. ¿No tiene otra red? Pulse **Conectar** aquí mismo. La aplicación probará los servidores que guardó de antemano.

<img src="../assets/screenshots/open/allowed-check.webp" alt="Resultado de la comprobación de una lista de sitios permitidos" width="440">

¿No tiene un ordenador a mano? Si el banco se abre en el teléfono, pero no `wikipedia.org` ni `github.com`, podría haber una lista de sitios permitidos.

## Prepárese mientras aún tiene internet

En una red así ya no se puede descargar nada, por eso la aplicación guarda servidores con antelación.

1. Pulse **Conectar** una vez y permita usar servidores gratuitos con **Entendido, conectar**.
2. Abra la aplicación de vez en cuando. Una vez al día, renueva una reserva de hasta 200 servidores activos y la guarda en su ordenador.
3. Prepare también una reserva para alguien cercano: [pásele la aplicación sin internet](without-internet.es.md).

Mientras la red funciona, nadie puede saber cuáles de estos servidores pasarán cuando se cierre. Puede que pasen algunos o que no pase ninguno.

## Último recurso: su propio servidor de entrada

Alquilará dos servidores: uno en el extranjero y otro dentro del país. Cuesta dinero, y cada dirección que no funciona también cuesta. La empresa de alojamiento del país sabe quién alquila el servidor y quizá tenga que informar a las autoridades. Las normas cambian de un país a otro; averigüe cuáles se aplican donde vive. [Cómo funciona](own-entry-server.es.md)

## Si no ha funcionado

- **La comprobación no da una respuesta clara.** Por ahora, esto es lo habitual en la mayoría de los países: compruébelo a mano como en el paso 4. Si no, espere unos minutos y vuelva a intentarlo; las restricciones aparecen y desaparecen.
- **Ayer funcionaba.** La lista cambia. Pruebe otra vez con la otra red.
- **Solo necesita llamar o escribir.** Las llamadas normales y los SMS no necesitan internet.
