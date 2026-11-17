"""Añade solicitudes de aceptación y cola de correos."""

from alembic import op
import sqlalchemy as sa

revision = "0027_solicitudes_experto_y_correos"
down_revision = "0026_busqueda_expertos_a_demanda"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "coincidencias",
        sa.Column("solicitud_enviada_en", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "correos_pendientes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("destinatario", sa.String(length=320), nullable=False),
        sa.Column("asunto", sa.String(length=998), nullable=False),
        sa.Column("contenido", sa.Text(), nullable=False),
        sa.Column("intentos", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "proximo_intento_en",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("enviado_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ultimo_error", sa.String(length=1000), nullable=True),
    )
    op.create_index(
        "ix_correos_pendientes_reintento",
        "correos_pendientes",
        ["enviado_en", "proximo_intento_en"],
    )


def downgrade() -> None:
    op.drop_index("ix_correos_pendientes_reintento", table_name="correos_pendientes")
    op.drop_table("correos_pendientes")
    op.drop_column("coincidencias", "solicitud_enviada_en")
