"""Añade la referencia privada a la foto del experto."""

from alembic import op
import sqlalchemy as sa

revision = "0016_foto_experto"
down_revision = "0015_disponibilidad_y_horarios"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("perfiles_experto", sa.Column("foto_clave", sa.String(500), nullable=True))


def downgrade() -> None:
    op.drop_column("perfiles_experto", "foto_clave")
