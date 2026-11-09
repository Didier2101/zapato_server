"""Añade datos de identificación privados al perfil experto."""

from alembic import op
import sqlalchemy as sa

revision = "0017_identificacion_experto"
down_revision = "0016_foto_experto"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("perfiles_experto", sa.Column("tipo_documento", sa.String(32)))
    op.add_column("perfiles_experto", sa.Column("numero_documento", sa.String(32)))


def downgrade() -> None:
    op.drop_column("perfiles_experto", "numero_documento")
    op.drop_column("perfiles_experto", "tipo_documento")
