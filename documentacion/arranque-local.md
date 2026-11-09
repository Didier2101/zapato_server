# Arranque local del backend

## Correo y cuenta del experto

El cambio de correo necesita un servidor SMTP configurado en `backend/.env`.
Para Mailpit local usa `SMTP_HOST=127.0.0.1`, `SMTP_PORT=1025`,
`SMTP_FROM=notificaciones@example.com` y `SMTP_STARTTLS=false`. Mailpit solo
captura mensajes localmente, no los envía a destinatarios reales. Para un
servidor externo configura `SMTP_STARTTLS=true`, `SMTP_HOST`, `SMTP_PORT`,
`SMTP_FROM` y, si requiere autenticación, `SMTP_USER` y `SMTP_PASSWORD`.
También configura `FRONTEND_ORIGIN` con la URL pública correcta. Las
credenciales no deben añadirse al repositorio.

Aplica las migraciones de Alembic antes de habilitar estas funciones; la
migración `0018_cuenta_experto` agrega el estado de sesión, confirmación de
correo y solicitudes administrativas; `0019_motivo_desactivacion` agrega los
motivos de estas solicitudes y `0020_verificar_registro` habilita la confirmación
de correo para nuevos expertos. La desactivación conserva los datos y
bloquea el acceso, no elimina físicamente la cuenta. Reinicia el backend tras
cambiar `backend/.env`, porque la configuración se carga al arrancar.

Esta guía permite ejecutar el proyecto desde Windows o WSL. Para Windows, abre PowerShell desde `C:\proyectos\zapatero_a_tu_zapato`.

## Windows

Requisitos: Python 3.12 o posterior, Node.js 20.9 o posterior y Docker para MinIO. PostgreSQL 17 se ejecuta nativamente como proceso del usuario.

El servidor PostgreSQL local y sus datos están en `%LOCALAPPDATA%\Zapatero\PostgreSQL`; escucha únicamente en `127.0.0.1:5433`, sin instalar ni iniciar un servicio de Windows. La base `zapatero` y el usuario `zapatero_app` ya están creados y la conexión está configurada en `backend/.env`.

Desde PowerShell, inicia PostgreSQL antes de arrancar la API:

```powershell
$pgBin = Join-Path $env:LOCALAPPDATA "Zapatero\PostgreSQL\17\bin"
$pgData = Join-Path $env:LOCALAPPDATA "Zapatero\PostgreSQL\data"
& (Join-Path $pgBin "pg_ctl.exe") start -D $pgData -l (Join-Path (Split-Path $pgData) "postgres.log") -o "-h 127.0.0.1 -p 5433" -w
```

Los datos persisten al cerrar el servidor. No vuelvas a ejecutar `initdb` ni borres ese directorio para iniciar PostgreSQL.

## Almacenamiento privado local

En `backend/.env`, configura `STORAGE_ACCESS_KEY` y `STORAGE_SECRET_KEY` con valores aleatorios distintos y seguros; no los incluyas en Git. `STORAGE_URL` puede quedar en `http://127.0.0.1:9000` y `STORAGE_BUCKET` en `zapatero-privado`. Conserva las credenciales junto con las copias de seguridad del volumen.

Desde la raíz del proyecto:

```powershell
docker compose --env-file backend\.env -f compose.storage.yml up -d
cd backend
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe scripts\migrar_documentos_minio.py
```

El script crea el bucket privado y copia los PDF locales verificando su SHA-256 antes de actualizar la base; es repetible y conserva los originales en `private_storage/credentials`. Ante cualquier error se detiene, y puede volver a ejecutarse. No borres los originales ni el volumen sin una copia de seguridad comprobada. El puerto está limitado a loopback y las fotos y PDF se sirven por la API con autorización, sin URL pública.

La imagen `bitnamilegacy/minio` es una versión heredada **solo para desarrollo local**, sin garantía de actualizaciones de seguridad; no usar esta configuración en producción. Para producción se requiere almacenamiento S3 mantenido, TLS, credenciales de privilegio mínimo, copias de seguridad y una revisión de seguridad. El backend usa credenciales de administración para facilitar el entorno local.

Para asignar la misma imagen ilustrativa de Unsplash a perfiles sintéticos existentes, sin reemplazar fotos ya cargadas:

```powershell
.\.venv\Scripts\python.exe scripts\asignar_fotos_demo.py --confirmar-datos-demo
```

El script se limita a la base local y a los correos y resúmenes sintéticos del sembrador; descarga una imagen pública sin enviar datos de usuarios. No se asignan fotos a cuentas reales. La imagen no representa a los expertos ficticios.

Prepara el backend en una terminal PowerShell:

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

`run.py` aplica las migraciones pendientes y luego inicia Uvicorn en `http://127.0.0.1:8001`. Para volver a iniciar el backend en días posteriores, basta con ejecutar `.\.venv\Scripts\python.exe run.py` desde `backend`; no reinstala dependencias. Asegúrate de que PostgreSQL esté iniciado y que `backend/.env` esté configurado.

En otra terminal, prepara e inicia el frontend:

```powershell
cd frontend
Set-Content .env.local "NEXT_PUBLIC_API_URL=/api/v1`nBACKEND_API_URL=http://127.0.0.1:8001/api/v1"
npm ci
npm run dev
```

La API queda disponible internamente en `http://127.0.0.1:8001` y la aplicación en `http://localhost:3000`. El frontend envía las peticiones a través de `/api/v1`, y Next.js las reenvía a la API; así, la cookie de sesión se mantiene en el mismo origen incluso si abres la aplicación con `localhost` o `127.0.0.1`. Se usa el puerto `8001` para evitar conflictos con una API activa en WSL. El administrador de desarrollo ya está creado; sus credenciales locales están en [credenciales.local.md](./credenciales.local.md). Las migraciones pueden volver a ejecutarse para aplicar cambios pendientes.

Para detener PostgreSQL de forma limpia, después de detener la API:

```powershell
$pgBin = Join-Path $env:LOCALAPPDATA "Zapatero\PostgreSQL\17\bin"
$pgData = Join-Path $env:LOCALAPPDATA "Zapatero\PostgreSQL\data"
& (Join-Path $pgBin "pg_ctl.exe") stop -D $pgData -m fast -w
```

## WSL (alternativa)

## Requisitos

- Python 3 y `venv`.
- PostgreSQL en ejecución y una base de datos creada para la aplicación.

Comprueba que Python está disponible e instala `venv` si tu distribución no lo incluye:

```bash
python3 --version
```

## Crear y activar el entorno virtual

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
```

Si Linux indica que no está disponible el módulo `venv`, instala el paquete `python3-venv` de tu distribución y repite la creación del entorno.

Con el entorno activado, instala las dependencias:

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

El prefijo de la terminal suele mostrar `(.venv)` cuando el entorno está activo.

## Configurar variables de entorno

Desde `backend`, crea el archivo local `.env` a partir de la plantilla:

```bash
cp .env.example .env
```

Edita `.env` y configura al menos:

- `DATABASE_URL`: conexión a la base PostgreSQL, por ejemplo `postgresql+psycopg://USUARIO:CONTRASENA@localhost:5432/NOMBRE_BASE`.
- `FRONTEND_ORIGIN`: origen del frontend local; por defecto `http://localhost:3000`.
- `SESSION_SECRET`: secreto aleatorio de al menos 32 caracteres. Puedes generar uno con `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
- `COOKIE_SECURE=false` para desarrollo local sin HTTPS.

Si la contraseña de PostgreSQL contiene caracteres especiales, codifícala para usarla en la URL de conexión. El archivo `.env` está excluido de Git: no publiques sus secretos.

Antes de continuar, asegúrate de que PostgreSQL está iniciado, la base indicada en `DATABASE_URL` existe y el usuario tiene permisos sobre ella.

## Crear o actualizar el esquema

Con el entorno virtual activo, ejecuta las migraciones desde `backend`:

```bash
alembic upgrade head
```

## Iniciar la API

```bash
uvicorn app.main:aplicacion --reload
```

La API queda disponible en `http://127.0.0.1:8000`. Puedes comprobarla en:

- Documentación interactiva: `http://127.0.0.1:8000/docs`
- Estado de la API: `http://127.0.0.1:8000/api/v1/salud`
- Estado de la API y conexión a la base: `http://127.0.0.1:8000/api/v1/salud/listo`

Detén el servidor con `Ctrl+C`. Para salir del entorno virtual, ejecuta `deactivate`.

## Problemas comunes

- **No encuentra `uvicorn`, `alembic` o un módulo:** activa `.venv` y vuelve a instalar `python -m pip install -r requirements.txt`.
- **Error de conexión o base inexistente:** comprueba que PostgreSQL esté activo, que la base exista y que `DATABASE_URL` tenga usuario, contraseña, host, puerto y nombre correctos.
- **Error de CORS desde el frontend:** verifica que `FRONTEND_ORIGIN` coincida exactamente con el origen donde corre el frontend; reinicia la API después de cambiar `.env`.
- **La sesión no funciona en local:** comprueba que `SESSION_SECRET` tenga al menos 32 caracteres y que `COOKIE_SECURE=false` mientras no uses HTTPS.

Para más información sobre el backend, consulta el [índice de documentación](./README.md) y la guía de [autenticación y creación inicial del administrador](./autenticacion.md).
