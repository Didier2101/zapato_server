"""Registra el consentimiento de tratamiento de datos del experto.

Revision ID: 0002_consentimiento
Revises: 0001_esquema_inicial
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_consentimiento"
down_revision = "0001_esquema_inicial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "consentimientos",
        sa.Column("usuario_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tipo", sa.String(length=60), nullable=False),
        sa.Column("version_politica", sa.String(length=40), nullable=False),
        sa.Column(
            "aceptado_en",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["usuario_id"], ["usuarios.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_consentimientos_usuario_id", "consentimientos", ["usuario_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_consentimientos_usuario_id", table_name="consentimientos")
    op.drop_table("consentimientos")
