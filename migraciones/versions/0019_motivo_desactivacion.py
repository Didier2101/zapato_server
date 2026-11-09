"""Añade el motivo a las solicitudes de desactivación."""

from alembic import op
import sqlalchemy as sa

revision = "0019_motivo_desactivacion"
down_revision = "0018_cuenta_experto"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("solicitudes_desactivacion", sa.Column("motivo", sa.String(40)))
    op.add_column("solicitudes_desactivacion", sa.Column("detalle_motivo", sa.String(1000)))


def downgrade() -> None:
    op.drop_column("solicitudes_desactivacion", "detalle_motivo")
    op.drop_column("solicitudes_desactivacion", "motivo")
