"""Añade controles para cambios de cuenta y solicitudes de desactivación."""

from alembic import op
import sqlalchemy as sa

revision = "0018_cuenta_experto"
down_revision = "0017_identificacion_experto"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("usuarios", sa.Column("version_sesion", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("usuarios", sa.Column("correo_pendiente", sa.String(320)))
    op.add_column("usuarios", sa.Column("token_correo_hash", sa.String(64)))
    op.add_column("usuarios", sa.Column("token_correo_vence", sa.DateTime(timezone=True)))
    op.create_table(
        "solicitudes_desactivacion",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("usuario_id", sa.Uuid(), sa.ForeignKey("usuarios.id"), nullable=False, unique=True),
        sa.Column("estado", sa.String(20), nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("revisado_en", sa.DateTime(timezone=True)),
        sa.Column("administrador_id", sa.Uuid(), sa.ForeignKey("usuarios.id")),
        sa.CheckConstraint("estado IN ('pendiente', 'aprobada', 'rechazada')", name="ck_solicitud_desactivacion_estado"),
    )


def downgrade() -> None:
    op.drop_table("solicitudes_desactivacion")
    op.drop_column("usuarios", "token_correo_vence")
    op.drop_column("usuarios", "token_correo_hash")
    op.drop_column("usuarios", "correo_pendiente")
    op.drop_column("usuarios", "version_sesion")
