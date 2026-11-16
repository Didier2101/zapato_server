# Modelo de datos inicial

## Entidades

| Tabla | Propósito | Identificador |
|---|---|---|
| `usuarios` | Acceso y rol (`experto`, `empresa`, `administrador`) | UUID |
| `perfiles_experto` | Especialidades, trayectoria, tarifas y disponibilidad semanal | UUID |
| `credenciales` | Soportes privados, certificaciones y formación adicional con estado de revisión y metadatos | UUID |
| `consentimientos` | Evidencia versionada del consentimiento de tratamiento | UUID |
| `perfiles_empresa` | Razón social, NIT, sector, ubicación y contacto empresarial | UUID |
| `necesidades` | Problema, fecha, duración y búsqueda de expertos iniciada por la empresa | UUID |
| `coincidencias` | Ranking, selección, finalización y estado de desacuerdo | UUID |
| `valoraciones_experto` | Calificaciones de trabajos completados y estado de moderación del comentario | UUID |
| `acuerdos` | Alcance económico asociado a una coincidencia | UUID |
| `eventos_auditoria` | Registro mínimo de acciones relevantes | UUID |

Cada perfil de experto o empresa pertenece a un usuario. El consentimiento también se asocia al usuario que lo aceptó. Una necesidad pertenece a una empresa; una coincidencia une una necesidad con un perfil experto; y un acuerdo se asocia a una sola coincidencia. Las claves foráneas aplican reglas de borrado según la dependencia y conservación requerida.

## Reglas iniciales en base de datos

- El correo del usuario es único.
- El perfil empresarial se completa después de crear la cuenta. Su NIT es único y los campos de dirección/contacto son privados.
- La ciudad de la empresa determina la ciudad de prestación de cada necesidad; el matching presencial exige expertos de esa misma ciudad.
- El experto configura tarifas por hora y día, más los días de la semana en que puede atender; la empresa especifica fecha, duración y horario para cada necesidad.
- El rol se limita a `experto`, `empresa` o `administrador`.
- El rango presupuestario no admite valores negativos ni mínimo mayor al máximo.
- El porcentaje de coincidencia debe estar entre 0 y 100.
- Una coincidencia seleccionada conserva la fecha de finalización y, si existe, el estado y motivo del desacuerdo reportado por el experto.
- Publicar una necesidad no inicia el matching. `busqueda_expertos_en` registra cuándo la empresa solicitó buscar expertos; los cambios posteriores solo recalculan las necesidades cuya búsqueda fue iniciada.
- Cada coincidencia admite una sola valoración con puntuaciones de 1 a 5 para calidad, cumplimiento, comunicación y profesionalismo, además de la respuesta sobre volver a contratar. El comentario opcional conserva su estado de moderación.
- Las tablas y referencias usan UUID; no se exponen identificadores secuenciales.
- Fechas de creación y actualización se almacenan con zona horaria.
- Las credenciales de actualizaciones adicionales registran institución, nivel, año y observación administrativa; `0024_actualiza_perfil` agrega esas columnas de forma nullable para conservar las filas existentes.

Los estados se almacenan como cadenas para evolucionar el flujo sin cambios de tipo de base de datos. Los servicios deberán validar las transiciones permitidas.
