# Documentación del backend

Backend REST para la plataforma de conexión entre empresas y expertos técnicos. Está construido con FastAPI, SQLAlchemy 2, PostgreSQL y Alembic.

## Inicio local

Para ver los comandos de creación del entorno virtual en Windows y Linux/WSL, configuración de PostgreSQL y arranque, consulta la [guía de arranque local](./arranque-local.md).

1. Crea y activa un entorno virtual de Python.
2. Instala dependencias con `pip install -r requirements.txt`.
3. Copia `.env.example` a `.env` y ajusta `DATABASE_URL`.
4. Crea la base de datos PostgreSQL indicada en la URL.
5. Ejecuta las migraciones desde `backend/`:

   ```bash
   alembic upgrade head
   ```

6. Inicia la API desde `backend/`:

   ```bash
   uvicorn app.main:aplicacion --reload
   ```

La documentación OpenAPI queda disponible en `/docs`. `GET /api/v1/salud` comprueba que la API responde y `GET /api/v1/salud/listo` comprueba también la conexión a la base de datos.

El registro del experto está disponible en `POST /api/v1/expertos/registro`. La autenticación ofrece `POST /api/v1/autenticacion/iniciar-sesion`, `GET /api/v1/autenticacion/sesion` y `POST /api/v1/autenticacion/cerrar-sesion`. Configura `FRONTEND_ORIGIN` y un `SESSION_SECRET` aleatorio de al menos 32 caracteres. En producción, usa HTTPS y `COOKIE_SECURE=true`.

Para crear el primer administrador de forma idempotente, configura temporalmente `ADMIN_EMAIL` y `ADMIN_INITIAL_PASSWORD` en el entorno del proceso y ejecuta `python scripts/crear_administrador.py`. El script solo guarda un hash scrypt. No guardes esas variables en el repositorio. La ruta `GET /api/v1/administracion/sesion` está protegida y confirma el rol administrador.

Consulta el [flujo de autenticación y creación inicial del administrador](./autenticacion.md).

### Notificaciones administrativas

Los contadores se actualizan por Server-Sent Events, no por un webhook externo.
La conexión autenticada `GET /api/v1/notificaciones/administracion/eventos`
comprueba cada cinco segundos los datos persistidos, por lo que funciona con
varios procesos y se recupera tras una reconexión. No se envían datos personales
en los eventos. Las revisiones de expertos y solicitudes de cuenta cuentan
pendientes hasta su resolución. Las necesidades cuentan las publicadas que el
administrador todavía no ha abierto; la lectura es individual y se registra
con `POST /api/v1/notificaciones/administracion/necesidades/{id}/lectura`.
Las necesidades publicadas existentes también aparecen como no vistas. Para
incorporar nuevos tipos, agrega su contador al servicio y al contrato del cliente.
Aplica la migración `0022_lecturas_notificacion` antes de usar la función y
configura los proxies para no almacenar en búfer el flujo SSE.

Al aprobar un expediente, el experto recibe un aviso en su espacio mediante
`GET /api/v1/notificaciones/experto/eventos`. Se usa el evento de auditoría de
aprobación y la lectura persistida: el aviso permanece hasta que el experto
selecciona «Entendido», incluso si no estaba conectado cuando se aprobó.
También se muestran aprobaciones anteriores que tengan evento de auditoría y
estén sin leer. `POST /api/v1/notificaciones/experto/aprobaciones/{id}/lectura`
solo permite registrar lecturas del propio experto.

Los accesos locales se guardan en `documentacion/credenciales.local.md`, un archivo excluido de Git y con permisos privados. No lo compartas ni lo copies al repositorio; consulta [cómo regenerarlo](./credenciales.md).

Detalles del contrato y validaciones: [registro de experto](./registro_experto.md).

## Estructura

- `app/api`: rutas y dependencias HTTP.
- `app/nucleo`: configuración compartida de la aplicación.
- `app/base_datos`: motor, sesiones y clase declarativa.
- `app/modelos`: tablas SQLAlchemy y relaciones mediante claves foráneas.
- `migraciones`: historial versionado del esquema de base de datos.

Los controladores de ruta deben limitarse a validar/recibir la solicitud y delegar la lógica a servicios. Las reglas de negocio y consultas se incorporarán en sus servicios y repositorios cuando se implementen los casos de uso; no deben trasladarse a `main.py`.

## Identificadores y esquema inicial

Todos los modelos usan UUID como clave primaria, generada en Python con `uuid4`. Las claves foráneas usan el mismo tipo. PostgreSQL almacena UUID nativos y SQLAlchemy conserva compatibilidad de tipos con otros motores para pruebas futuras.

La migración `0001_esquema_inicial` crea usuarios, perfiles, credenciales, necesidades, coincidencias, acuerdos y eventos de auditoría. La migración `0002_registro_experto_consentimiento` agrega consentimientos. La migración `0003_admin_role` incorpora el rol `administrador`. La migración `0004_detalles_auditoria` agrega el motivo de las decisiones administrativas. Los documentos se referencian mediante una clave de almacenamiento privada; no se guarda una URL pública.

Para cambiar el esquema:

```bash
alembic revision --autogenerate -m "descripcion del cambio"
alembic upgrade head
```

Revisa y versiona cada migración generada. No uses `metadata.create_all()` como sustituto de migraciones en entornos compartidos o productivos.

## Privacidad y estado de implementación

El registro guarda la contraseña con scrypt y no la devuelve en la respuesta. El consentimiento registra usuario, tipo, versión y fecha. El inicio de sesión usa cookie HttpOnly firmada y las rutas administrativas requieren el rol correspondiente; las consultas y decisiones de revisión quedan auditadas. Siguen pendientes la verificación de correo, limitación de intentos, cifrado de datos personales, carga/validación de archivos y revelación controlada de identidad. La política legal debe completarse con los datos del responsable y canales reales antes de aceptar usuarios en producción.

No guardes secretos en el repositorio. Usa variables de entorno y configura permisos privados para el almacenamiento de credenciales.
