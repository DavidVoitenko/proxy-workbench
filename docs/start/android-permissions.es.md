---
layout: guide
lang: es
title: "¿Qué permisos necesita Workbench VPN en Android?"
description: "Compruebe por qué Android pregunta por el acceso VPN, la cámara, las notificaciones y las actualizaciones."
entrance: open
order: 2.1
---

# ¿Qué permisos necesita Workbench VPN en Android?

[English](android-permissions.md)

Su teléfono avisa de que la aplicación puede supervisar el tráfico y usted tiene que decidir si lo permite.

1. Compruebe que el aviso apareció tras pulsar **Conectar** en [Workbench VPN](phone-android.es.md). Cancele si no inició una conexión.
2. Decida en quién confía para la conexión. El acceso VPN permite a la aplicación dirigir el tráfico. Quien gestiona un servidor puede ver qué sitios visita. [Quién ve qué](is-it-safe.es.md)
3. Compare las demás solicitudes con la lista de abajo. Revise los permisos en los ajustes del teléfono siguiendo las [instrucciones de Android](https://support.google.com/android/answer/9431959).

## Para qué sirven los permisos

| Permiso | Para qué sirve |
| --- | --- |
| Internet y estado de la red | Conectarse a servidores y detectar cambios de red. |
| Servicio en primer plano y su tipo especial para VPN | Mantener la conexión activa cuando sale de la aplicación. |
| Notificaciones | Mostrar el estado de la conexión y los controles de la VPN. |
| Inicio tras reiniciar | Comprobar el estado anterior de la VPN y volver a conectarse o avisarle de que está desactivada. |
| Cámara | Escanear un código QR cuando usted lo pida. También puede pegar un enlace. |
| Biometría | Pedir al sistema que le identifique si activó el bloqueo de la aplicación. |
| Instalar paquetes y actualizar sin volver a preguntar | Entregar a Android una actualización comprobada del propio Workbench VPN. Android puede instalarla automáticamente si está permitido. |

Para que pueda elegir aplicaciones, la VPN pregunta a Android qué aplicaciones están instaladas. Sus nombres se quedan en su teléfono. La lista de permisos de [AndroidManifest.xml](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/AndroidManifest.xml) no incluye micrófono, contactos, mensajes, ubicación ni acceso a todos los archivos. Al abrir un archivo que usted elija se da acceso solo a ese archivo. Consulte [Privacidad](../privacy.md) para ver qué guarda y a dónde se conecta la aplicación.

## Si un aviso le resulta extraño

Cancele y [compruebe de dónde viene la aplicación](phone-android.es.md). No conceda permisos extra porque se lo pida alguien en un chat. Para pedir ayuda, comparta solo el texto del aviso, sin códigos ni datos personales.

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o en [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
