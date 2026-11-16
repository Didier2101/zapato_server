# Registro de experto

## Endpoint

`POST /api/v1/expertos/cuenta` crea la cuenta del experto, su perfil vacío en borrador y el registro de consentimiento. Solo solicita correo, contraseña y aceptación del tratamiento de datos.

Solicitud:

```json
{
  "correo": "experto@example.com",
  "contrasena": "<contraseña de al menos 12 caracteres>",
  "acepta_tratamiento_datos": true
}
```

La API devuelve `201 Created` y envía un enlace de confirmación, sin iniciar sesión ni devolver la contraseña. El enlace, válido durante una hora y de un solo uso, se confirma en `/verificar-registro`. El experto no puede iniciar sesión hasta confirmar el correo. Si el enlace vence puede pedir otro con su correo y contraseña en `/reenviar-confirmacion`. Las cuentas anteriores a la migración conservan su acceso. Un correo repetido produce `409 Conflict`; los datos no válidos producen `422 Unprocessable Entity`. Si falla el envío SMTP, el registro no se confirma en la base de datos.

## Etapas del perfil

1. **Cuenta:** correo y contraseña.
2. **Datos personales:** nombres, apellidos, teléfono de contacto, fecha de nacimiento y tipo y número de documento de identidad.
3. **Datos profesionales:** título, resumen técnico, sectores, especialidades y experiencia.
4. **Datos educativos:** nivel, institución, programa y año de graduación.
5. **Foto y documentos PDF:** foto de perfil, identificación, título y los soportes aplicables.
6. **Revisión administrativa:** solo se puede enviar el expediente completo; el administrador lo aprueba o lo rechaza.
7. **Cursos obligatorios:** aparecen como bloqueados hasta la aprobación y pendientes después.

La sección de cursos presenta el catálogo y permite abrir cada curso por separado.
Las lecciones pueden incluir un enlace HTTPS de YouTube configurado por
administración; se muestra como video incrustado sin comprobar si fue visto.
La evaluación sigue siendo obligatoria y exige al menos 80 %. El administrador
puede cambiar el video en un borrador; modificar contenido con avances guardados
reinicia esos avances. El video de Odoo incluido inicialmente es temporal y no
describe el funcionamiento de la plataforma.

El panel `GET /api/v1/administracion/expertos/seguimiento` permite al administrador consultar todos los expertos y el avance calculado de cada etapa. La cola `GET /api/v1/administracion/expertos/pendientes` conserva únicamente los expedientes listos para revisión.

La administración gestiona el catálogo común desde `GET/POST /api/v1/administracion/cursos`; puede actualizar borradores, publicarlos y despublicarlos. Para publicar se exige al menos una lección y tres preguntas de opción múltiple. Despublicar reinicia los avances asociados, porque el contenido puede cambiar antes de volver a publicarse.

Después de la aprobación, el experto consulta los cursos publicados en `GET /api/v1/expertos/cursos` y entrega sus respuestas en `POST /api/v1/expertos/cursos/{curso_id}/evaluar`. La evaluación exige 80% para aprobar y permite intentos ilimitados. Las respuestas correctas no se envían al navegador. El estado por experto y curso queda registrado; el perfil solo cumple el requisito de formación cuando aprobó todos los cursos publicados.

La regla `experto_habilitado_para_empresas` centraliza la elegibilidad tras aprobación y cursos. Todavía no existe una búsqueda/listado empresarial de expertos en el backend; al implementar esa superficie deberá usar esta regla para filtrar candidatos.

## Validaciones y privacidad

- El correo se normaliza a minúsculas antes de guardarlo.
- La contraseña exige de 12 a 128 caracteres y se almacena como hash scrypt con sal aleatoria; nunca se persiste ni retorna en claro.
- La fecha de nacimiento debe demostrar una edad declarada de al menos 18 años. Se guarda como dato personal restringido del perfil y no se devuelve en la lista de revisión ni se comparte con empresas. La validación no sustituye la verificación de identidad con documentos.
- El tipo y número de documento son obligatorios para enviar expedientes nuevos a revisión y solo son visibles para el experto y la administración. Una vez guardados no se pueden editar desde el perfil; solicita las correcciones a administración. Los perfiles existentes conservan su estado y deben completar estos datos cuando se habilite su actualización.
- El teléfono de contacto es privado y se exige para enviar nuevos expedientes a revisión. Debe contener entre 7 y 20 caracteres permitidos y al menos 7 dígitos. En un perfil aprobado puede actualizarse por separado sin cambiar su estado de verificación.
- Campos y listas tienen límites de longitud; la API vuelve a validar independientemente del navegador.
- El consentimiento debe ser explícitamente `true`. Se almacena tipo de tratamiento, versión `2026-11`, usuario y hora del servidor.
- Un perfil nuevo queda con estado `borrador`; un administrador puede consultar su avance y, cuando se envía, revisar los datos técnicos y documentos. Las decisiones y las consultas administrativas se registran en auditoría.
- Los PDF y las fotos se guardan en almacenamiento privado; el experto accede únicamente a sus archivos y el administrador puede revisarlos. Las empresas no reciben la foto. No hay URL pública ni credenciales de almacenamiento en las respuestas.
- La foto es obligatoria antes de enviar un expediente a revisión. Se aceptan JPEG, PNG y WebP hasta 5 MB; se decodifican, redimensionan y guardan como JPEG sin metadatos. Los perfiles ya aprobados no se bloquean por carecer de foto y pueden subirla posteriormente.
- Los PDF se validan por tipo, tamaño e integridad antes de enviar el perfil a revisión. Su aprobación administrativa verifica el expediente, no equivale a una validación externa de cada emisor. Los originales anteriores a la migración se conservan localmente.
- El registro confirma la propiedad del correo mediante un token aleatorio de un solo uso; solo se guarda su hash.

## Actualizaciones de perfiles aprobados

- `POST /api/v1/expertos/mi-perfil/contacto` actualiza el teléfono del experto aprobado de inmediato; no modifica su estado ni los datos usados para la verificación.
- `POST /api/v1/expertos/mi-perfil/actualizaciones` recibe un PDF y los datos de una certificación o formación adicional. Cada envío crea una credencial independiente en estado `pendiente`; no reemplaza documentos ni datos ya aprobados.
- Mientras una actualización está pendiente o es rechazada, el perfil conserva `verificado` y continúa usando únicamente sus datos aprobados. El experto puede consultar el estado y, si se rechaza, el motivo desde sus datos y documentos.
- Administración decide cada actualización con `POST /api/v1/administracion/expertos/{perfil_id}/actualizaciones/{credencial_id}/aprobar` o `/rechazar`. Rechazar requiere un motivo de 10 a 1000 caracteres. Al aprobar una certificación, se agrega a las certificaciones verificadas y se recalculan el índice técnico y las coincidencias publicadas.
- Una formación adicional aprobada se conserva como un registro separado junto con su institución, nivel, año y documento de respaldo; no sustituye la formación principal registrada.
- La migración `0024_actualiza_perfil` agrega los metadatos y el motivo de revisión de estas credenciales.

La versión es un marcador técnico y no reemplaza una política legal publicada. Antes de producción deben definirse el responsable del tratamiento, finalidades completas, derechos de titulares y canales para ejercerlos; también hacen falta límites de intentos y monitoreo antiabuso.
