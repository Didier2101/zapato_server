"""Añade finalización de servicios y valoraciones de expertos."""

from alembic import op
import sqlalchemy as sa

revision = "0025_valoraciones_expertos"
down_revision = "0024_actualiza_perfil"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "coincidencias",
        sa.Column("completado_en", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "coincidencias",
        sa.Column("disputa_completado_en", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "coincidencias",
        sa.Column("motivo_disputa", sa.String(length=1000), nullable=True),
    )
    op.add_column(
        "coincidencias",
        sa.Column("estado_disputa", sa.String(length=16), nullable=True),
    )
    op.create_check_constraint(
        "ck_coincidencias_estado_disputa",
        "coincidencias",
        "estado_disputa IS NULL OR estado_disputa IN "
        "('pendiente', 'aceptada', 'rechazada')",
    )
    op.create_table(
        "valoraciones_experto",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "coincidencia_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("coincidencias.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("calidad_trabajo", sa.Integer(), nullable=False),
        sa.Column("cumplimiento", sa.Integer(), nullable=False),
        sa.Column("comunicacion", sa.Integer(), nullable=False),
        sa.Column("profesionalismo", sa.Integer(), nullable=False),
        sa.Column("volveria_a_contratar", sa.Boolean(), nullable=False),
        sa.Column("comentario", sa.Text(), nullable=True),
        sa.Column(
            "estado_comentario",
            sa.String(length=16),
            nullable=False,
            server_default="pendiente",
        ),
        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "actualizado_en",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "calidad_trabajo BETWEEN 1 AND 5",
            name="ck_valoraciones_experto_calidad_trabajo",
        ),
        sa.CheckConstraint(
            "cumplimiento BETWEEN 1 AND 5",
            name="ck_valoraciones_experto_cumplimiento",
        ),
        sa.CheckConstraint(
            "comunicacion BETWEEN 1 AND 5",
            name="ck_valoraciones_experto_comunicacion",
        ),
        sa.CheckConstraint(
            "profesionalismo BETWEEN 1 AND 5",
            name="ck_valoraciones_experto_profesionalismo",
        ),
        sa.CheckConstraint(
            "estado_comentario IN ('pendiente', 'aprobado', 'rechazado')",
            name="ck_valoraciones_experto_estado_comentario",
        ),
        sa.UniqueConstraint(
            "coincidencia_id",
            name="uq_valoraciones_experto_coincidencia",
        ),
    )
    op.create_index(
        "ix_valoraciones_experto_coincidencia_id",
        "valoraciones_experto",
        ["coincidencia_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_valoraciones_experto_coincidencia_id",
        table_name="valoraciones_experto",
    )
    op.drop_table("valoraciones_experto")
    op.drop_constraint(
        "ck_coincidencias_estado_disputa",
        "coincidencias",
        type_="check",
    )
    op.drop_column("coincidencias", "estado_disputa")
    op.drop_column("coincidencias", "motivo_disputa")
    op.drop_column("coincidencias", "disputa_completado_en")
    op.drop_column("coincidencias", "completado_en")
