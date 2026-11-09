"""Guarda el motivo de las decisiones administrativas."""

from alembic import op
import sqlalchemy as sa

revision = "0004_detalles_auditoria"
down_revision = "0003_admin_role"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "eventos_auditoria",
        sa.Column("detalles", sa.String(length=1000), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("eventos_auditoria", "detalles")
