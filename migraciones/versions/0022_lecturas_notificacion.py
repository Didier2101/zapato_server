"""Registra lecturas de notificaciones por usuario."""

from alembic import op
import sqlalchemy as sa

revision = "0022_lecturas_notificacion"
down_revision = "0021_telefono_experto"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "lecturas_notificacion",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("usuario_id", sa.Uuid(), sa.ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tipo", sa.String(60), nullable=False),
        sa.Column("recurso_id", sa.Uuid(), nullable=False),
        sa.Column("leido_en", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("usuario_id", "tipo", "recurso_id", name="uq_lectura_notificacion"),
    )


def downgrade() -> None:
    op.drop_table("lecturas_notificacion")
