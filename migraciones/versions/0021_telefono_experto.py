"""Añade teléfono privado al perfil de experto."""

from alembic import op
import sqlalchemy as sa

revision = "0021_telefono_experto"
down_revision = "0020_verificar_registro"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("perfiles_experto", sa.Column("telefono", sa.String(20)))


def downgrade() -> None:
    op.drop_column("perfiles_experto", "telefono")
