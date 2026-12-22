# Selección manual de salidas personales

*Español · [Original en inglés](vpn-personal.md). Si los textos difieren, prevalece la versión en inglés.*

`vpn_personal.PersonalPool` conecta un [escritorio personal](personal.md) abierto con el [modelo de salidas privadas](vpn-foundation.md). Solo funciona con comprobaciones personales guardadas. No importa resultados públicos, no sondea ningún endpoint, no inicia procesos ni cambia ajustes del sistema.

## De la importación a una configuración privada

1. Abre **Fuentes → Añadir mis proxies**. Pega líneas de cuatro campos `ip:port:user:pass`, URL de proxies, un mensaje del proveedor con campos etiquetados o un documento JSON compatible. Consulta el [importador personal](personal-import.md) para ver los encabezados de tabla y los formatos de Proxy-Cheap y Proxy-Seller. Una línea de cuatro campos usa HTTP de forma predeterminada. En una URL, codifica como `%40` una `@` literal de la contraseña. En un campo JSON o en un mensaje etiquetado, `%40` sigue siendo tres caracteres.
2. Revisa los recuentos y las líneas rechazadas. Elige el almacenamiento y confirma la importación. Dos usuarios en el mismo host y puerto son cuentas distintas. Elígelas por ID de acceso y revisión. La lista **Mis proxies** muestra las direcciones. El selector de VPN y el informe de formatos omiten los hosts, los nombres de usuario y las contraseñas.
3. En **Mis proxies**, comprueba las cuentas seleccionadas con un destino que tengas permiso para usar. Este paso realiza peticiones de red. La importación por sí sola no da acceso al pool de VPN.
4. En la [vista previa de VPN](vpn-preview.ru.md), selecciona cuentas aptas y confirma que son tuyas. Comprueba la configuración con la versión fijada del núcleo o revisa la [compatibilidad de la exportación a dispositivos](vpn-devices.md). La configuración y el proveedor privado incluyen credenciales. Las exportaciones para dispositivos omiten las credenciales de forma predeterminada y requieren una confirmación aparte para incluirlas. Protege los archivos que contengan contraseñas. Exportar un perfil no activa el túnel del equipo.

En JSON simple, proporciona un array de registros o coloca el array bajo la única clave de nivel superior `proxies`. Cada registro requiere `protocol`, `host` y `port`. Indica tanto `username` como `password` para la autenticación, u omite ambos. Los protocolos admitidos son `http`, `https`, `socks5` y `socks5h`. Los campos adicionales, las credenciales incompletas y las contraseñas contradictorias para un mismo acceso hacen que se rechace el documento entero. Estos ejemplos ficticios ilustran la forma de la entrada.

```json
{
  "proxies": [
    {"protocol":"http","host":"edge.invalid","port":8080,"username":"demo-one","password":"example-1"},
    {"protocol":"socks5h","host":"relay.invalid","port":1080,"username":"demo-two","password":"example-2"}
  ]
}
```

## Revisar las salidas originales de una suscripción

**Versión 3.2.0.** Abre **Fuentes → Configurar VPN** y elige **Actualizar**. Debajo de cada suscripción activa, consulta cuándo vence su comprobación apta más antigua o el número de salidas no disponibles. El dispositivo puede solicitar una lista más corta, pero todas las entradas originales deben seguir siendo aptas cuando el servidor comprueba la autorización. El [temporizador de actualización del cliente de Android](vpn-subscription.md#refresh-a-remote-profile-in-sing-box-for-android) no ejecuta comprobaciones en Desktop. Ampliar la duración de la suscripción no prolonga la validez de una medición.

1. Elige **Revisar salidas originales** junto al ID del dispositivo. Workbench vuelve a leer la autorización actual, comprueba los ID, el almacenamiento y las revisiones en **Mis proxies** y preselecciona solo esas entradas. No realiza ninguna petición a un proxy ni a un servicio externo.
2. Revisa el destino y selecciona **Comprobar seleccionados**. La comprobación manual normal usa el destino y el límite de tráfico que hayas elegido. Iníciala solo con un servicio que controles. Si una revisión ha cambiado, la petición se cancela.
3. Actualiza **Configurar VPN** después de la comprobación y consulta el nuevo vencimiento. Si una entrada se eliminó, se bloqueó, se sustituyó o está en uso, corrige ese problema antes de volver a revisar. La aplicación no la sustituye por otra entrada. Una autorización revocada debe emitirse de nuevo.

La respuesta autenticada `status` de `POST /api/personal/vpn-preview` incluye `exit_checks` para las autorizaciones que se están sirviendo. `unavailable` cuenta las revisiones de acceso originales que faltan en la lista de aptas. Cuando es cero, `earliest_expiry` es el vencimiento más próximo de una comprobación, en segundos Unix. En caso contrario, el vencimiento es null. El límite de antigüedad actual es de 15 minutos. Se trata de una instantánea. Las comprobaciones de vencimiento, cuota, credenciales, política y conexión se siguen aplicando a cada entrega. Volver a comprobar una entrada nunca renueva una autorización ni demuestra que un dispositivo haya importado el archivo actualizado.

## Seguir los vencimientos de las comprobaciones

Abre **Fuentes → Configurar VPN → Seguir los vencimientos de las comprobaciones** junto a un dispositivo activo. Desktop vuelve a leer el estado local mientras esa sección esté abierta y visible. Si la cierras, cambias de pestaña o cierras Desktop, esta vista termina. Abrirla o cerrarla no envía comprobaciones de proxies ni cambia ningún temporizador, aprobación o duración del dispositivo. Vuelve a abrirla para obtener una vista actualizada después de un cambio.

La lista sigue el orden original de la autorización. Cada línea identifica una salida por el sufijo de su ID y su revisión, muestra el vencimiento actual de su comprobación y, a continuación, enumera los temporizadores personales correspondientes con su ID, intervalo y próximo intento. Un temporizador ya aprobado puede cubrir solo una parte de este dispositivo o incluir otras entradas. Cada salida cuenta una vez cuando al menos un temporizador puede intentar comprobarla **antes** de que venza esa comprobación y también antes de que termine la autorización del dispositivo. No cuentan un temporizador en pausa u ocupado, una red sin aprobar, un perfil modificado, un miembro omitido en un reintento parcial ni un intento ya en curso. Se tienen en cuenta los retrasos del servicio, el tiempo de espera del perfil y la espera actual del programador. Una comprobación ausente o no apta no tiene margen restante.

**Los temporizadores normales empiezan en 15 minutos. Una comprobación correcta debe tener menos de 15 minutos de antigüedad.** Un temporizador normal nuevo no puede evitar la primera interrupción. Por ejemplo, una comprobación de las 10:00 vence a las 10:15. A un temporizador creado a las 10:01 le toca ejecutarse por primera vez a las 10:16 o más tarde. Una comprobación manual correcta a las 10:06 puede aplazar el vencimiento de esa salida hasta las 10:21. La hora prevista solo es una estimación del inicio. Otras tareas, el ahorro de energía, los límites de tráfico o una comprobación fallida pueden interrumpir igualmente las actualizaciones. Revisa todas las salidas originales antes de una descarga planificada.

### Configurar o restaurar una programación correspondiente

1. Mientras todas las comprobaciones originales sigan siendo aptas, selecciona **Revisar las programaciones en Mis proxies**. La aplicación abre **Programaciones** para ese dispositivo. Si hay comprobaciones no disponibles, usa primero **Revisar salidas originales**. Las entradas del almacén del sistema siempre requieren comprobaciones manuales.
2. Revisa los temporizadores existentes. Para añadir uno, usa un perfil guardado en el mismo almacén o elige **Guardar perfil de comprobación** para introducir un destino que controles y guardar sus reglas. Define un intervalo igual o superior al tiempo de espera del perfil y elige **Crear la programación**. Comprueba el destino, el dispositivo, el intervalo y las revisiones originales antes de confirmar. Esta acción siempre usa el grupo original completo de ese almacén. Cambiar las casillas de la tabla no lo modifica. Si hay entradas tanto de sesión como de archivo, revisa cada almacén por separado.
3. Después de reiniciar Desktop, desbloquea el mismo archivo cifrado, comprueba las entradas y emite un nuevo enlace de dispositivo. El enlace antiguo no se puede recuperar. Desde la revisión del nuevo dispositivo, elige **Reanudar** en un plan guardado que coincida. Aquí solo se puede reanudar un plan verificado con exactamente los mismos miembros del archivo. Revisa la espera, las entradas pendientes y cualquier nueva aprobación de red necesaria. Si cancelas, el temporizador queda desactivado. Los temporizadores de sesión desaparecen al salir.
4. Usa **Eliminar** para detener un temporizador exacto. Gestiona los planes más amplios y las selecciones obsoletas en la sección normal **Mis proxies → Programaciones**. Son [programaciones personales](personal-schedule.md) independientes. Aunque un enlace de dispositivo se revoque o venza, los temporizadores normales siguen en marcha. Detener un temporizador nunca amplía el acceso del dispositivo ni elimina una espera del servicio.

Puedes mantener abierta la sección **Seguir los vencimientos de las comprobaciones** mientras cambias programaciones. Si coincide con una lectura local, Desktop espera brevemente antes de comprobar tu petición. Envía un cambio confirmado una sola vez. Si Desktop sigue ocupado, vuelve a abrir **Programaciones** para ver qué cambios se aplicaron antes de confirmar otra acción. Si una entrada original cambió, vuelve a revisar las entradas.

El endpoint de propietario de Desktop usa `exit-schedules` para la observación local, `exit-schedule-review` para los planes correspondientes y `exit-schedule-start` para una única creación o reanudación confirmada. Antes de aceptar un temporizador, vuelve a comprobar la autorización activa, la revisión de entrega, las identidades de acceso originales, el almacenamiento y las reglas del perfil. Nunca usa una URL de dispositivo para autorizar una comprobación.

Solo en inglés: [volver a comprobar durante la vigencia de un enlace](vpn-personal.md#recheck-only-during-this-links-lifetime) · [integración con Python](vpn-personal.md#integration) · [aptitud e invalidación](vpn-personal.md#eligibility-and-invalidation) · [qué demuestran las comprobaciones](vpn-personal.md#what-the-checks-establish)
