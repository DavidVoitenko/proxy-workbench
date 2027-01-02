---
layout: guide
lang: es
title: "Una nota para periodistas"
description: "Qué protege una VPN, qué no oculta y cuándo debería usar Tor Browser en su lugar."
entrance: open
order: 4.3
---

# Una nota para periodistas

[English](for-journalists.md)

Trabaja con fuentes sensibles o sitios bloqueados y necesita saber qué protege una VPN, qué deja expuesto y cuándo necesita Tor.

1. Conozca los límites de cualquier VPN. Una VPN traslada la confianza de su proveedor de internet al propietario del servidor. Nunca use servidores gratuitos de desconocidos para fuentes, borradores, cuentas ni contraseñas ([¿Es seguro?](is-it-safe.es.md)). Su proveedor puede seguir detectando una VPN y cualquier sitio donde inicie sesión sigue conociendo su cuenta.
2. Para el trabajo diario, considere [su propio servidor](own-server.es.md). Cuando ningún servidor por separado deba ver tanto su dirección como sus sitios, elija protección **Doble** o **Sellada** (**Internet → Todas las opciones y ajustes → Protección: normal, estricta o doble** en el ordenador; **Más → Protección** en Android; vea [Protección doble](../vpn/double-protection.md)). En el ordenador, active **Todo el ordenador** con bloqueo de emergencia ([Elegir qué pasa por la VPN](whole-computer.es.md)).
3. Si necesita proteger su identidad, infórmese de qué puede y qué no puede ocultar Tor Browser. Los sitios pueden reconocer un navegador normal por sus cookies y ajustes incluso con una VPN o con Tor. Descargue [Tor Browser](https://www.torproject.org/download/) y lea el [manual de Tor Browser](https://tb-manual.torproject.org/). Proxy Workbench también puede usar **A través de Tor** con puentes cuando fallan las opciones más rápidas ([Tor y WARP](../vpn/tor-and-warp.md)), aunque una red puede seguir detectando Tor.
4. Reduzca la visibilidad en el teléfono si un icono de VPN supone un riesgo. En Android, abra **Más → Una aplicación discreta** para elegir un icono y nombre neutros (Calculadora, Notas, Tiempo o Reloj), bloqueo de la aplicación o **Borrar todo**. Android sigue mostrando el nombre real en los ajustes del sistema y el icono de VPN en la barra de estado mientras esté conectada.
5. Comparta la aplicación sin internet cuando las descargas estén bloqueadas. Siga los pasos para Wi-Fi local o un archivo cifrado `.pwopen` en una memoria USB ([Pasar la aplicación sin internet](without-internet.es.md)).

## Si algo salió mal

Deje de enviar datos sensibles. Evite publicar detalles sensibles de forma pública en GitHub, porque los mensajes y las estrellas son visibles junto al nombre de su cuenta. Si introdujo sus datos de acceso en un servidor de un desconocido o vio un [aviso de certificado](certificate-error.es.md), siga los pasos de recuperación de [¿Es seguro?](is-it-safe.es.md).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
