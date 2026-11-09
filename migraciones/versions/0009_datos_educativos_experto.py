"""Agrega datos educativos al perfil del experto."""

from alembic import op
import sqlalchemy as sa

revision = "0009_datos_educativos_experto"
down_revision = "0008_documentos_experto"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "perfiles_experto",
        sa.Column("nivel_academico", sa.String(length=80), nullable=True),
    )
    op.add_column(
        "perfiles_experto",
        sa.Column("institucion_educativa", sa.String(length=180), nullable=True),
    )
    op.add_column(
        "perfiles_experto",
        sa.Column("programa_academico", sa.String(length=180), nullable=True),
    )
    op.add_column(
        "perfiles_experto",
        sa.Column("anio_graduacion", sa.Integer(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("perfiles_experto", "anio_graduacion")
    op.drop_column("perfiles_experto", "programa_academico")
    op.drop_column("perfiles_experto", "institucion_educativa")
    op.drop_column("perfiles_experto", "nivel_academico")
