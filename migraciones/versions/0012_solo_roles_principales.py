"""Limita las cuentas a expertos, empresas y administradores."""

from alembic import context, op
import sqlalchemy as sa

revision = "0012_solo_roles_principales"
down_revision = "0011_motor_matching"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if not context.is_offline_mode():
        conexion = op.get_bind()
        cuentas_legacy = conexion.execute(
            sa.text("SELECT COUNT(*) FROM usuarios WHERE rol = 'socio'")
        ).scalar_one()
        if cuentas_legacy:
            raise RuntimeError(
                "Hay cuentas con el rol retirado 'socio'. Clasifícalas manualmente "
                "antes de aplicar esta migración; no se reasignarán automáticamente."
            )

    with op.batch_alter_table("usuarios") as tabla:
        tabla.drop_constraint("ck_usuarios_rol_valido", type_="check")
        tabla.create_check_constraint(
            "ck_usuarios_rol_valido",
            "rol IN ('experto', 'empresa', 'administrador')",
        )


def downgrade() -> None:
    with op.batch_alter_table("usuarios") as tabla:
        tabla.drop_constraint("ck_usuarios_rol_valido", type_="check")
        tabla.create_check_constraint(
            "ck_usuarios_rol_valido",
            "rol IN ('experto', 'empresa', 'socio', 'administrador')",
        )
