"""Mueve nombres y apellidos al registro general de usuario."""

from alembic import op
import sqlalchemy as sa

revision = "0007_nombre_en_usuario"
down_revision = "0006_nombres_apellidos_experto"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "usuarios",
        sa.Column("nombres", sa.String(length=100), nullable=True),
    )
    op.add_column(
        "usuarios",
        sa.Column("apellidos", sa.String(length=100), nullable=True),
    )
    op.execute(
        """
        UPDATE usuarios
        SET nombres = perfiles_experto.nombres,
            apellidos = perfiles_experto.apellidos
        FROM perfiles_experto
        WHERE perfiles_experto.usuario_id = usuarios.id
        """
    )
    op.drop_column("perfiles_experto", "apellidos")
    op.drop_column("perfiles_experto", "nombres")


def downgrade() -> None:
    op.add_column(
        "perfiles_experto",
        sa.Column("nombres", sa.String(length=100), nullable=True),
    )
    op.add_column(
        "perfiles_experto",
        sa.Column("apellidos", sa.String(length=100), nullable=True),
    )
    op.execute(
        """
        UPDATE perfiles_experto
        SET nombres = usuarios.nombres,
            apellidos = usuarios.apellidos
        FROM usuarios
        WHERE perfiles_experto.usuario_id = usuarios.id
        """
    )
    op.drop_column("usuarios", "apellidos")
    op.drop_column("usuarios", "nombres")
