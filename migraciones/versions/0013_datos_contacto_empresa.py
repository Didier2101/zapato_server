"""Agrega datos de ubicación y contacto de las empresas."""

from alembic import op
import sqlalchemy as sa

revision = "0013_datos_contacto_empresa"
down_revision = "0012_solo_roles_principales"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "perfiles_empresa",
        sa.Column("direccion", sa.String(length=300), nullable=True),
    )
    op.add_column(
        "perfiles_empresa",
        sa.Column("nombre_contacto", sa.String(length=160), nullable=True),
    )
    op.add_column(
        "perfiles_empresa",
        sa.Column("telefono_contacto", sa.String(length=20), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("perfiles_empresa", "telefono_contacto")
    op.drop_column("perfiles_empresa", "nombre_contacto")
    op.drop_column("perfiles_empresa", "direccion")
