"""Agrega la fecha de nacimiento al perfil experto."""

from alembic import op
import sqlalchemy as sa

revision = "0005_fecha_nacimiento_experto"
down_revision = "0004_detalles_auditoria"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "perfiles_experto",
        sa.Column("fecha_nacimiento", sa.Date(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("perfiles_experto", "fecha_nacimiento")
