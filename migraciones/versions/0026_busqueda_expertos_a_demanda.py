"""Permite que las empresas inicien la búsqueda de expertos manualmente."""

from alembic import op
import sqlalchemy as sa

revision = "0026_busqueda_expertos_a_demanda"
down_revision = "0025_valoraciones_expertos"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "necesidades",
        sa.Column("busqueda_expertos_en", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute(
        sa.text(
            "UPDATE necesidades SET busqueda_expertos_en = creado_en "
            "WHERE EXISTS ("
            "SELECT 1 FROM coincidencias "
            "WHERE coincidencias.necesidad_id = necesidades.id"
            ")"
        )
    )


def downgrade() -> None:
    op.drop_column("necesidades", "busqueda_expertos_en")
