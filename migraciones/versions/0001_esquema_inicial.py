"""Crea el esquema inicial de la plataforma.

Revision ID: 0001_esquema_inicial
Revises:
"""
from alembic import op
import sqlalchemy as sa

revision = "0001_esquema_inicial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "usuarios",
        sa.Column("correo", sa.String(length=320), nullable=False),
        sa.Column("hash_contrasena", sa.String(length=255), nullable=False),
        sa.Column("rol", sa.String(length=20), nullable=False),
        sa.Column("activo", sa.Boolean(), nullable=False),
        sa.Column(
            "creado_en", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "actualizado_en", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.CheckConstraint(
            "rol IN ('experto', 'empresa', 'socio')",
            name="ck_usuarios_rol_valido",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("correo"),
    )
    op.create_table(
        "perfiles_empresa",
        sa.Column("usuario_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("razon_social", sa.String(length=200), nullable=False),
        sa.Column("sector", sa.String(length=120), nullable=True),
        sa.Column("ciudad", sa.String(length=120), nullable=True),
        sa.Column(
            "creado_en", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "actualizado_en", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["usuario_id"], ["usuarios.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("usuario_id"),
    )
    op.create_table(
        "perfiles_experto",
        sa.Column("usuario_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("titulo_profesional", sa.String(length=160), nullable=True),
        sa.Column("resumen_tecnico", sa.String(length=4000), nullable=True),
        sa.Column("sectores", sa.JSON(), nullable=False),
        sa.Column("especialidades", sa.JSON(), nullable=False),
        sa.Column("certificaciones", sa.JSON(), nullable=False),
        sa.Column("anos_experiencia", sa.Integer(), nullable=True),
        sa.Column("estado_verificacion", sa.String(length=24), nullable=False),
        sa.Column(
            "creado_en", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "actualizado_en", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["usuario_id"], ["usuarios.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("usuario_id"),
    )
    op.create_table(
        "necesidades",
        sa.Column("empresa_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("titulo", sa.String(length=180), nullable=False),
        sa.Column("descripcion", sa.Text(), nullable=False),
        sa.Column("requisitos_obligatorios", sa.JSON(), nullable=False),
        sa.Column("modalidad", sa.String(length=24), nullable=False),
        sa.Column("ciudad", sa.String(length=120), nullable=True),
        sa.Column("presupuesto_minimo", sa.Numeric(12, 2), nullable=True),
        sa.Column("presupuesto_maximo", sa.Numeric(12, 2), nullable=True),
        sa.Column("estado", sa.String(length=24), nullable=False),
        sa.Column(
            "creado_en", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "actualizado_en", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.CheckConstraint(
            "presupuesto_minimo IS NULL OR presupuesto_minimo >= 0",
            name="ck_necesidades_presupuesto_minimo_no_negativo",
        ),
        sa.CheckConstraint(
            "presupuesto_maximo IS NULL OR presupuesto_maximo >= 0",
            name="ck_necesidades_presupuesto_maximo_no_negativo",
        ),
        sa.CheckConstraint(
            "presupuesto_minimo IS NULL OR presupuesto_maximo IS NULL "
            "OR presupuesto_minimo <= presupuesto_maximo",
            name="ck_necesidades_rango_presupuesto",
        ),
        sa.ForeignKeyConstraint(["empresa_id"], ["perfiles_empresa.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_necesidades_empresa_id", "necesidades", ["empresa_id"])
    op.create_table(
        "credenciales",
        sa.Column("experto_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tipo", sa.String(length=80), nullable=False),
        sa.Column("clave_almacenamiento", sa.String(length=500), nullable=False),
        sa.Column("estado", sa.String(length=24), nullable=False),
        sa.Column("emitida_el", sa.Date(), nullable=True),
        sa.Column("vence_el", sa.Date(), nullable=True),
        sa.Column(
            "creado_en", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "actualizado_en", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["experto_id"], ["perfiles_experto.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_credenciales_experto_id", "credenciales", ["experto_id"])
    op.create_table(
        "coincidencias",
        sa.Column("necesidad_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("experto_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("porcentaje", sa.Numeric(5, 2), nullable=False),
        sa.Column("justificacion", sa.JSON(), nullable=False),
        sa.Column("estado", sa.String(length=24), nullable=False),
        sa.Column(
            "creado_en", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "actualizado_en", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.CheckConstraint(
            "porcentaje >= 0 AND porcentaje <= 100",
            name="ck_coincidencias_porcentaje",
        ),
        sa.ForeignKeyConstraint(["experto_id"], ["perfiles_experto.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["necesidad_id"], ["necesidades.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "necesidad_id",
            "experto_id",
            name="uq_coincidencias_necesidad_experto",
        ),
    )
    op.create_index("ix_coincidencias_experto_id", "coincidencias", ["experto_id"])
    op.create_index("ix_coincidencias_necesidad_id", "coincidencias", ["necesidad_id"])
    op.create_table(
        "acuerdos",
        sa.Column("coincidencia_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("alcance", sa.Text(), nullable=False),
        sa.Column("monto", sa.Numeric(12, 2), nullable=False),
        sa.Column("porcentaje_comision", sa.Numeric(5, 2), nullable=False),
        sa.Column("estado", sa.String(length=24), nullable=False),
        sa.Column(
            "creado_en", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "actualizado_en", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["coincidencia_id"], ["coincidencias.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("coincidencia_id"),
    )
    op.create_table(
        "eventos_auditoria",
        sa.Column("actor_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("tipo_evento", sa.String(length=100), nullable=False),
        sa.Column("tipo_recurso", sa.String(length=80), nullable=False),
        sa.Column("recurso_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column(
            "creado_en", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["actor_id"], ["usuarios.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("eventos_auditoria")
    op.drop_table("acuerdos")
    op.drop_index("ix_coincidencias_necesidad_id", table_name="coincidencias")
    op.drop_index("ix_coincidencias_experto_id", table_name="coincidencias")
    op.drop_table("coincidencias")
    op.drop_index("ix_credenciales_experto_id", table_name="credenciales")
    op.drop_table("credenciales")
    op.drop_index("ix_necesidades_empresa_id", table_name="necesidades")
    op.drop_table("necesidades")
    op.drop_table("perfiles_experto")
    op.drop_table("perfiles_empresa")
    op.drop_table("usuarios")
