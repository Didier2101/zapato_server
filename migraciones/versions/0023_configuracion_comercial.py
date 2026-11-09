"""Añade configuración de estimaciones comerciales."""

from alembic import context, op
import sqlalchemy as sa

revision = "0023_configuracion_comercial"
down_revision = "0022_lecturas_notificacion"
branch_labels = None
depends_on = None


def upgrade() -> None:
    tabla = op.create_table(
        "configuracion_comercial",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("iva", sa.Numeric(5, 2), nullable=False),
        sa.Column("rangos", sa.JSON(), nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("actualizado_en", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("id = 1", name="ck_configuracion_comercial_unica"),
    )
    op.bulk_insert(tabla, [{
        "id": 1,
        "iva": 19,
        "rangos": [{"desde": "0", "porcentaje_empresa": "10", "porcentaje_experto": "10"}],
    }])
    if not context.is_offline_mode():
        from sqlalchemy.orm import Session
        from app.modelos.necesidad import Necesidad
        from app.servicios.matching import calcular_coincidencias

        with Session(bind=op.get_bind(), autoflush=False) as sesion:
            for necesidad in sesion.scalars(sa.select(Necesidad).where(Necesidad.estado == "publicada")):
                calcular_coincidencias(sesion, necesidad)
            sesion.commit()


def downgrade() -> None:
    op.drop_table("configuracion_comercial")
