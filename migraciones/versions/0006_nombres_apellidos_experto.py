"""Agrega nombres y apellidos al perfil del experto."""

from alembic import op
import sqlalchemy as sa

revision = "0006_nombres_apellidos_experto"
down_revision = "0005_fecha_nacimiento_experto"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "perfiles_experto",
        sa.Column("nombres", sa.String(length=100), nullable=True),
    )
    op.add_column(
        "perfiles_experto",
        sa.Column("apellidos", sa.String(length=100), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("perfiles_experto", "apellidos")
    op.drop_column("perfiles_experto", "nombres")
