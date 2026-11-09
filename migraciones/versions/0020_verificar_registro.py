"""Añade verificación de correo para nuevos expertos."""

from alembic import op
import sqlalchemy as sa

revision = "0020_verificar_registro"
down_revision = "0019_motivo_desactivacion"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("usuarios", sa.Column("correo_verificado", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column("usuarios", sa.Column("token_registro_hash", sa.String(64)))
    op.add_column("usuarios", sa.Column("token_registro_vence", sa.DateTime(timezone=True)))
    op.create_unique_constraint("uq_usuarios_token_registro_hash", "usuarios", ["token_registro_hash"])


def downgrade() -> None:
    op.drop_constraint("uq_usuarios_token_registro_hash", "usuarios", type_="unique")
    op.drop_column("usuarios", "token_registro_vence")
    op.drop_column("usuarios", "token_registro_hash")
    op.drop_column("usuarios", "correo_verificado")
