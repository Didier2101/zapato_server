# Inicio de sesión y cuenta administradora

## Sesión

`POST /api/v1/autenticacion/iniciar-sesion` recibe correo y contraseña. La API verifica el hash scrypt, genera una sesión firmada con `SESSION_SECRET` y la entrega en la cookie `zapatero_sesion` (HttpOnly, SameSite=Lax, duración configurable). El navegador no lee ni guarda el token.

El inicio de sesión valida el formato del identificador sin comprobar que el dominio tenga correo público; esto permite cuentas locales como `root@zapatero.local`.

- `GET /api/v1/autenticacion/sesion`: consulta la identidad de la sesión.
- `POST /api/v1/autenticacion/cerrar-sesion`: elimina la cookie.
- `GET /api/v1/administracion/sesion`: valida además que el rol actual sea `administrador`.

El frontend envía cookies con `credentials: "include"` y el backend autoriza el origen configurado en `FRONTEND_ORIGIN`. En producción se debe servir por HTTPS y establecer `COOKIE_SECURE=true`; genera un secreto independiente con `python -c "import secrets; print(secrets.token_urlsafe(48))"` y guárdalo solo en el entorno de despliegue.

El token se firma con HMAC-SHA256 y expira; cada solicitud obtiene el usuario actual desde la base, por lo que cuentas inactivas o eliminadas dejan de autorizarse. El rol administrativo se verifica en la API, no solo en el enrutamiento del navegador.

## Alta inicial de administrador

La migración `0003_admin_role` amplía el conjunto de roles. Para crear la cuenta root sin exponer la contraseña en el historial del shell, desde `backend/` solicita la contraseña de forma oculta y ejecuta el script:

```bash
read -r -p "Correo administrador: " ADMIN_EMAIL
read -r -s -p "Contraseña inicial: " ADMIN_INITIAL_PASSWORD
echo
export ADMIN_EMAIL ADMIN_INITIAL_PASSWORD
.venv/bin/python scripts/crear_administrador.py
unset ADMIN_EMAIL ADMIN_INITIAL_PASSWORD
```

El comando es idempotente para el correo indicado: crea el administrador o establece el rol y contraseña del registro existente. Úsalo solamente para la cuenta inicial controlada por el equipo.

En el entorno de desarrollo de este proyecto, la cuenta inicial es `root@zapatero.local`.

La contraseña inicial proporcionada para desarrollo tiene baja resistencia a ataques de diccionario. Sustitúyela por una contraseña larga y única antes de desplegar; no reutilices credenciales entre PostgreSQL y el panel.

## Revisión de expertos

`GET /api/v1/administracion/expertos/pendientes` devuelve perfiles pendientes y registra la consulta en `eventos_auditoria`. `POST /api/v1/administracion/expertos/{perfil_id}/aprobar` cambia el perfil a `verificado` y activa la cuenta. `POST /api/v1/administracion/expertos/{perfil_id}/rechazar` requiere un motivo de 10 a 1000 caracteres y cambia el estado a `rechazado`. Las decisiones y los motivos de rechazo quedan auditados. Ambos POST requieren una sesión con rol administrador.

Para revisar nuevos certificados y estudios de perfiles aprobados, administración puede usar `POST /api/v1/administracion/expertos/{perfil_id}/actualizaciones/{credencial_id}/aprobar` o `/rechazar`. El rechazo requiere un motivo de 10 a 1000 caracteres; la aprobación conserva activo el perfil anterior y publica el nuevo dato verificado. Estas acciones también quedan auditadas y requieren una sesión con rol administrador.
