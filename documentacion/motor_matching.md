# Extracción técnica y motor de coincidencias

## Flujo actual

1. Al aprobar un expediente, la API arma una hoja de vida técnica desde los campos profesionales validados.
2. De los PDF de título y certificación aprobados extrae texto localmente con `pypdf`; no procesa identificación ni tarjeta profesional.
3. El texto PDF no se conserva. Se eliminan nombres, correo, teléfonos y secuencias que parecen identificaciones antes de generar un vector disperso de términos.
4. En este MVP las necesidades son presenciales. La ciudad del perfil empresarial se asigna a la necesidad y se usa como filtro obligatorio del experto. También se validan cursos publicados completados, años mínimos, credenciales de certificación revisadas y vigentes cuando se exigen, tarjeta profesional verificada/no vencida cuando se requiere, disponibilidad para cada día solicitado y tarifa estimada dentro del presupuesto si se especifica.
5. Se calcula TF-IDF y similitud coseno sobre los perfiles elegibles. Los resultados sobre el umbral se guardan en `coincidencias` con razones legibles.
6. La empresa puede publicar y consultar sus necesidades. La empresa propietaria ve hasta tres opciones anónimas; administración dispone de una vista separada. Las respuestas omiten nombre, correo, teléfono y documentos.

## API

- `POST /api/v1/empresas/cuenta`: crea la cuenta empresarial con correo, contraseña y consentimiento; crea la sesión para ingresar de inmediato al área empresarial.
- `GET /api/v1/empresas/mi-perfil`: consulta el progreso y los datos del perfil de la empresa autenticada.
- `PUT /api/v1/empresas/mi-perfil`: completa o actualiza razón social, NIT, sector, ciudad, dirección y contacto.
- `PUT /api/v1/empresas/mi-perfil/borrador`: guarda el avance incompleto del perfil empresarial para continuarlo más adelante.
- `POST /api/v1/empresas/necesidades`: publica una nueva necesidad independiente y genera coincidencias; una empresa puede publicar varias.
- `GET /api/v1/empresas/necesidades`: lista todas las necesidades de la empresa autenticada.
- `GET /api/v1/empresas/necesidades/{id}`: obtiene por ID el detalle completo de una necesidad que pertenece a la empresa autenticada, incluso si está desactivada.
- `PUT /api/v1/empresas/necesidades/{id}`: edita una necesidad y recalcula sus coincidencias; requiere cancelar primero cualquier selección existente.
- `PUT /api/v1/empresas/necesidades/{id}/estado`: activa o desactiva sin borrar el historial; la reactivación recalcula coincidencias.
- `POST /api/v1/empresas/necesidades/{id}/seleccion/cancelar`: cancela explícitamente la selección registrada para permitir editar o elegir otra opción.
- La publicación requiere fecha de inicio, duración en horas para una fecha o en días consecutivos con horario diario. En la modalidad de días, el horario puede cruzar la medianoche.
- `GET /api/v1/empresas/necesidades/{id}/coincidencias`: devuelve hasta tres coincidencias elegibles, ordenadas por puntaje y anonimizadas para la empresa propietaria.
- `POST /api/v1/empresas/necesidades/{id}/seleccion`: registra la elección de una de las opciones mostradas; solo permite una selección por necesidad y no revela identidades.
- `GET /api/v1/administracion/necesidades`: lista las necesidades con empresa y conteo de coincidencias, solo para administración.
- `GET /api/v1/administracion/necesidades/{id}/coincidencias`: resultados técnicos anónimos disponibles únicamente para administradores.
- `PUT /api/v1/expertos/mi-perfil/disponibilidad`: actualiza tarifas por hora y/o día y días disponibles de la semana; se requiere al menos una tarifa para marcar disponibilidad, que se repite semanalmente hasta que el experto la cambie.
- `GET /api/v1/expertos/oportunidades`: devuelve al experto autenticado sus necesidades compatibles publicadas, sin datos de identidad o contacto de la empresa; informa si aún debe completar aprobación, cursos o disponibilidad.

La validación local del NIT comprueba formato, no consulta ni certifica su existencia ante la DIAN. La dirección y los datos de contacto empresarial son privados y no se incluyen en las respuestas de coincidencias. El sector empresarial aporta contexto textual al ranking, pero no descarta expertos por sí solo. La base estimada se calcula con la tarifa horaria o diaria según la duración solicitada. El presupuesto empresarial se compara con el total para la empresa: base, cargo de plataforma e IVA estimado sobre el cargo. Esto cambia el filtro de presupuestos existentes, que anteriormente se comparaban con la base. Las horas exactas solicitadas se muestran como parte de la necesidad, pero la disponibilidad del experto se compara por día de la semana, no por franjas horarias. Los requisitos obligatorios en texto libre se usan para la similitud; los filtros verificables se envían en campos estructurados.

Administración configura el IVA y los rangos de comisiones en `/admin/configuracion-comercial`. Cada rango se determina por el valor base total y sus porcentajes se aplican a toda la base. La migración `0023_configuracion_comercial` inicia con 10 % para cada parte e IVA del 19 %, y recalcula las necesidades publicadas al aplicarse en línea. El experto ve su base, comisión, IVA estimado y neto; la empresa ve base, cargo, IVA estimado y total, sin tarifa por hora o día. Los importes se redondean a centavos con redondeo comercial en cada comisión e IVA. La configuración actual se aplica a todas las estimaciones, incluso a selecciones existentes; cambiarla recalcula las coincidencias publicadas, pero conserva las selecciones. Las estimaciones no constituyen acuerdo, factura, pago ni garantía tributaria. La aplicación del IVA y los demás impuestos debe validarse profesionalmente. No hay negociación ni congelación de porcentajes en acuerdos.

Para evitar un neto negativo por el redondeo de importes muy pequeños, el IVA estimado sobre la comisión del experto se limita al saldo disponible después de la comisión. En esos casos excepcionales el IVA mostrado puede diferir en un centavo del porcentaje aplicado a la comisión redondeada.

La empresa ve hasta tres perfiles técnicos anónimos por necesidad y puede elegir uno. Una vez elegida una opción, no se permite cambiarla desde esta etapa y solo se vuelve a mostrar el perfil elegido. La identidad y el contacto permanecen ocultos; la elección no crea por sí sola un acuerdo ni autoriza revelar datos personales. Los certificados listados en el perfil pueden ser declaraciones del experto; para cumplir un requisito obligatorio, la certificación debe tener una credencial revisada y vigente cuyo nombre coincida. Administración puede consultar las necesidades y coincidencias desde `/admin/necesidades`.

Al aprobar el último curso obligatorio de un experto, el sistema recalcula sus coincidencias con las necesidades publicadas. Si la empresa no define presupuesto, la tarifa del experto no es un filtro; si define un rango, sí se exige una tarifa compatible. La disponibilidad semanal, la ubicación presencial y las credenciales expresamente requeridas siguen siendo filtros duros.

Para poblar una base PostgreSQL local con diez perfiles sintéticos (uno por cada sector configurado y cinco especialistas adicionales en alimentos), ejecuta `python scripts/sembrar_expertos_demo.py --confirmar-datos-demo` desde `backend/`. El script solo permite hosts locales, ubica los perfiles en la ciudad de la necesidad publicada más reciente (Bogotá si no hay ninguna), configura tarifas y todos los días como disponibilidad, completa los cursos publicados para esas cuentas y recalcula las coincidencias ya publicadas. Los datos no representan personas, documentos ni certificaciones reales; por eso no cumplen requisitos de credenciales obligatorias; no ejecutar en producción.

## Límites deliberados

- TF-IDF es un vectorizador local y explicable, no un modelo semántico neuronal: no reconoce sinónimos que no compartan vocabulario.
- Los PDF escaneados no pasan por OCR; el perfil estructurado sigue siendo indexable y el documento no se envía a servicios externos.
- El ranking es apoyo a la revisión administrativa, no una decisión automática de contratación. El umbral inicial es 15/100 y debe calibrarse con necesidades y perfiles reales.
- Los cambios de cursos y la elegibilidad se vuelven a comprobar al generar y consultar matches.
