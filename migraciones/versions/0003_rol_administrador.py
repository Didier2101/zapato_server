"""Permite el rol administrador.

Revision ID: 0003_admin_role
Revises: 0002_consentimiento
"""
from alembic import op

revision = "0003_admin_role"
down_revision = "0002_consentimiento"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("usuarios") as tabla:
        tabla.drop_constraint("ck_usuarios_rol_valido", type_="check")
        tabla.create_check_constraint(
            "ck_usuarios_rol_valido",
            "rol IN ('experto', 'empresa', 'socio', 'administrador')",
        )


def downgrade() -> None:
    with op.batch_alter_table("usuarios") as tabla:
        tabla.drop_constraint("ck_usuarios_rol_valido", type_="check")
        tabla.create_check_constraint(
            "ck_usuarios_rol_valido",
            "rol IN ('experto', 'empresa', 'socio')",
        )
