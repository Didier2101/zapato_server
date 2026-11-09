# Credenciales locales de desarrollo

Las contraseñas no deben almacenarse en documentación versionada. La copia local con los usuarios y contraseñas se encuentra en `credenciales.local.md`; ese archivo está excluido de Git y se genera desde `backend/.env` con permisos privados.

Si cambias la contraseña de PostgreSQL, actualiza `DATABASE_URL` en `backend/.env` y vuelve a generar la copia local. Si cambias la contraseña de root en la base de datos, actualiza también la sección de administrador de esa copia. No reutilices estas credenciales en producción: usa un gestor de contraseñas y secretos independientes.

Para regenerar el archivo local en WSL desde la carpeta `backend/`:

```bash
.venv/bin/python - <<'PY'
from pathlib import Path
from urllib.parse import unquote, urlsplit

env = {}
for linea in Path(".env").read_text().splitlines():
    if "=" in linea and not linea.lstrip().startswith("#"):
        clave, valor = linea.split("=", 1)
        env[clave] = valor

base_datos = urlsplit(env["DATABASE_URL"])
contrasena = unquote(base_datos.password or "")
contenido = f"""# SOLO DESARROLLO LOCAL — no compartir

## PostgreSQL
- Usuario: {unquote(base_datos.username or "")}
- Contraseña: {contrasena}
- Base de datos: {base_datos.path.lstrip("/")}
- Servidor: {base_datos.hostname}
- Puerto: {base_datos.port or 5432}

## Administrador inicial
- Correo: root@zapatero.local
- Contraseña inicial: {contrasena}

Si se cambia la contraseña de root desde la aplicación, actualiza esta copia local.
"""
destino = Path("documentacion/credenciales.local.md")
destino.write_text(contenido)
destino.chmod(0o600)
PY
```

El archivo resultante contiene secretos en texto claro. Mantén acceso privado al equipo y bórralo si ya no lo necesitas. En despliegues reales, no generes ni distribuyas esta copia.
