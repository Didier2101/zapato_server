"""Añade metadatos y observaciones para nuevos soportes de expertos."""

from alembic import op
import sqlalchemy as sa

revision = "0024_actualiza_perfil"
down_revision = "0023_configuracion_comercial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("credenciales", sa.Column("institucion", sa.String(180), nullable=True))
    op.add_column("credenciales", sa.Column("nivel_academico", sa.String(80), nullable=True))
    op.add_column("credenciales", sa.Column("anio_graduacion", sa.Integer(), nullable=True))
    op.add_column("credenciales", sa.Column("observacion_revision", sa.String(1000), nullable=True))


def downgrade() -> None:
    op.drop_column("credenciales", "observacion_revision")
    op.drop_column("credenciales", "anio_graduacion")
    op.drop_column("credenciales", "nivel_academico")
    op.drop_column("credenciales", "institucion")
