"""Agrega metadatos de documentos y estado de borrador."""

from alembic import op
import sqlalchemy as sa

revision = "0008_documentos_experto"
down_revision = "0007_nombre_en_usuario"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "perfiles_experto",
        sa.Column(
            "requiere_tarjeta_profesional",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.add_column(
        "credenciales",
        sa.Column("nombre_documento", sa.String(length=160), nullable=True),
    )
    op.add_column(
        "credenciales",
        sa.Column("sha256", sa.String(length=64), nullable=True),
    )
    op.execute(
        """
        UPDATE perfiles_experto
        SET estado_verificacion = 'borrador'
        WHERE estado_verificacion IN ('pendiente', 'verificado')
        """
    )


def downgrade() -> None:
    op.drop_column("credenciales", "sha256")
    op.drop_column("credenciales", "nombre_documento")
    op.drop_column("perfiles_experto", "requiere_tarjeta_profesional")
