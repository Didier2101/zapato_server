"""Permite guardar perfiles empresariales incompletos."""

from alembic import op
import sqlalchemy as sa

revision = "0014_borradores_perfil_empresa"
down_revision = "0013_datos_contacto_empresa"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "perfiles_empresa",
        "razon_social",
        existing_type=sa.String(length=200),
        nullable=True,
    )


def downgrade() -> None:
    conexion = op.get_bind()
    borrador_sin_razon_social = conexion.execute(
        sa.text(
            "SELECT 1 FROM perfiles_empresa "
            "WHERE razon_social IS NULL LIMIT 1"
        )
    ).first()
    if borrador_sin_razon_social:
        raise RuntimeError(
            "No se puede revertir la migración mientras existan perfiles de empresa "
            "sin razón social. Completa o elimina esos borradores primero."
        )

    op.alter_column(
        "perfiles_empresa",
        "razon_social",
        existing_type=sa.String(length=200),
        nullable=False,
    )
