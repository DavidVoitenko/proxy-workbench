---
layout: guide
lang: es
title: "Proxy Workbench en la pantalla de inicio del iPhone"
description: "Añada el icono en Safari, importe el perfil de un país y conéctese con un atajo. Compruebe qué país ven los sitios y guarde el último resultado sin conexión."
entrance: open
order: 14.06
---

# Proxy Workbench en la pantalla de inicio del iPhone

[English](iphone-home-screen.md)

En el iPhone o iPad, abra [Proxy Workbench](https://proxyworkbench.com/my.es.html) en Safari. Pulse **Compartir → Añadir a pantalla de inicio**. Si aparece **Abrir como app web**, deje la opción activada. Pulse **Añadir**. Abra la página desde el nuevo icono mientras tenga conexión.

Buscamos, comprobamos y actualizamos los servidores. La [app sing-box de SagerNet y sus colaboradores](https://github.com/SagerNet/sing-box-for-apple) activa la VPN. Se distribuye con [licencia GPL 3 o posterior](https://github.com/SagerNet/sing-box-for-apple/blob/main/LICENSE). Quienes gestionan los servidores gratuitos son personas que no conoce y pueden ver qué sitios visita. Evite introducir contraseñas y acceder a su banco.

## Primera conexión

1. Pulse **Configurar** y luego [**Instalar sing-box desde el App Store**](https://apps.apple.com/app/id6785326793). Si ya tiene la app, omita la instalación.
2. Mantenga la opción **Todos los países** o pulse **Elegir país**. Pulse **Añadir a sing-box**, luego **Abrir** y confirme la importación. En sing-box, pulse **Import** y luego **Create**.
3. La primera vez, pulse **Install Network Extension** en sing-box, luego **Permitir**, e introduzca el código del iPhone. Seleccione el perfil nuevo y pulse ▶︎. En la página de configuración, pulse **Comprobar VPN**.

¿Quiere elegir un país para determinados sitios o bloquear anuncios? En el paso 2, mantenga la opción **Todos los países** y marque **Perfil con opciones**. La casilla está desmarcada de forma predeterminada. La página comprueba la lista en GitHub. Si falta el perfil, se mantiene seleccionado el perfil normal. Desmarque la casilla para volver al perfil normal. En sing-box, abra [Groups](iphone-auto-switch.es.md). Si ya añadió los dos perfiles, vuelva a seleccionar el normal en sing-box.

## Cómo conectarse con el botón grande

1. En **Atajos**, pulse **+** y busque **sing-box**. Añada **Start sing-box** y elija el perfil de Proxy Workbench que acaba de usar.
2. Llame al atajo **Proxy Workbench**. Ejecútelo en Atajos y compruebe la conexión en sing-box.
3. En nuestra app web, abra **Conexión con un toque** y active **Usar mi atajo de Proxy Workbench**. Ahora el botón **Conectar** [ejecuta ese atajo](https://support.apple.com/en-us/guide/shortcuts/apd624386f42/ios). Es posible que iOS le pida confirmación. Desactive la opción para que vuelva a aparecer el botón **Configurar**. Para desconectarse, use sing-box.

[Start sing-box](https://github.com/SagerNet/sing-box-for-apple/blob/main/IntentsExtension/ServiceIntents.swift) está pensado para iOS 16 y versiones posteriores. Las acciones disponibles dependen de la versión de la app y de iOS. Si falta esta acción, en iOS 16.4 o posterior pruebe la acción de Apple [Configurar VPN](https://support.apple.com/en-us/101583). Elija **Conectar** y la configuración de VPN **sing-box**. Si no aparece en la lista, conéctese desde sing-box. El enlace de importación solo añade un perfil.

Para cambiar de país, añada el perfil nuevo y selecciónelo en sing-box. Si el atajo especifica un perfil, elija el nuevo también allí.

## Cómo interpretar la comprobación

Al pulsar **Comprobar VPN**, la página pregunta a Cloudflare qué país identifica a partir de su dirección IP. Compárelo con su país. Si repite la comprobación sin cerrar la página, también se comparan las dos direcciones. El resultado es orientativo. La VPN puede usar un servidor de su país y un proxy también puede cambiar su dirección. Solo iOS y sing-box pueden confirmar si la VPN está activada. Para más detalles, [compruebe la conexión](https://proxyworkbench.com/vpn-check.es.html).

Abra la página desde el icono y, en **Añadir a pantalla de inicio**, active **Guardar una copia sin conexión**. Espere a que aparezca **Disponible sin conexión**. El dispositivo guarda la página, el nombre del perfil elegido, el último país detectado, la hora de la comprobación y los datos públicos sobre el número de servidores. No guarda su dirección IP. Desactive la opción para eliminar la copia. Safari y la app web pueden tener ajustes distintos. Sin conexión solo se ven los resultados de la última comprobación.

## ¿No funciona?

- **¿El mismo país?** El servidor puede estar en su país. Compruebe el perfil y el interruptor de la VPN en sing-box. Elija otro país y vuelva a pulsar **Comprobar VPN**.
- **¿Sin conexión?** Conéctese a una red wifi o active los datos móviles y pulse **Comprobar VPN**.
- **¿La lista tiene más de un día?** Pulse **Actualizar lista** y actualice el perfil en sing-box.

1. Si falla la importación, abra el apartado **¿No funciona?** y copie la dirección en un perfil remoto nuevo en sing-box. Llámelo **Proxy Workbench**.
2. Si falla el atajo, compruebe su nombre y su perfil. Pruebe a activar la VPN desde sing-box.
3. Actualice la lista de países y pruebe otro perfil. Consulte [VPN en el iPhone sin ordenador](iphone-without-computer.es.md).

¿Algo no funciona? Pregunte a una IA o escriba al proyecto en [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
