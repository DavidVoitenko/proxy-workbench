---
layout: guide
lang: es
title: "Una nota para docentes y bibliotecarios"
description: "Configure Proxy Workbench en un ordenador compartido sin permisos de administrador y explique su uso seguro a los visitantes."
entrance: open
order: 4.9
---

# Una nota para docentes y bibliotecarios

[English](teachers-and-libraries.md)

Se encarga de ordenadores compartidos en una escuela o biblioteca y quiere instalar la aplicación de forma limpia sin permisos de administrador y explicar su uso seguro.

1. Revise primero las normas locales. Compruebe la política de su escuela o biblioteca ([¿Puedo usar Proxy Workbench en el trabajo?](use-at-work.es.md), [VPN sin registro ni anuncios](no-account-no-ads.es.md)), pero pregunte al administrador de TI antes de cambiar los ajustes de red en equipos gestionados.
2. Use una copia portátil sin permisos de administrador. Descomprima el paquete ZIP portátil de Windows en una carpeta de usuario con permiso de escritura o ejecute el AppImage de Linux; ninguno instala un servicio del sistema ([Modo portátil](../program/portable.md)). Verifique primero la suma SHA-256 ([Advertencias de descarga](../program/download-warnings.md)).
3. Ofrezca a cada visitante una sesión de invitado independiente. No guarde nunca contraseñas ni enlaces a servidores personales en un equipo compartido. Al terminar, pulse **Desconectar**, cierre la aplicación y termine la sesión de invitado. El [comando de limpieza](../privacy.md) conserva los ajustes, las entradas personales, las copias de seguridad y los datos del navegador.
4. Comparta tres reglas sencillas. Los servidores gratuitos pertenecen a desconocidos, así que úselos solo para lectura pública y nunca para contraseñas, correo o banca ([¿Es seguro?](is-it-safe.es.md)). Cierre cualquier página que muestre un [error de certificado](certificate-error.es.md). Pulse **Desconectar** al terminar ([Cómo desactivar o eliminar cualquier VPN](turn-off-vpn.es.md)).
5. Ayude a los visitantes a empezar de forma segura en sus propios dispositivos. Muestre la demostración integrada del navegador sin peticiones de red, o pase archivos verificados sin conexión ([Pase la aplicación sin internet](without-internet.es.md)).

## Si no ha funcionado

Compruebe los permisos de escritura de la carpeta y la cuarentena del antivirus si desaparece un archivo ([Advertencias de descarga](../program/download-warnings.md)). Si la red solo deja pasar unos pocos sitios, consulte [Solo se abren los sitios permitidos](allowed-sites-only.es.md).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
