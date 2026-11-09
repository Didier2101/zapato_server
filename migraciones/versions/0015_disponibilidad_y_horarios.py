"""Agrega tarifas, disponibilidad semanal y programación de necesidades."""

from alembic import op
import sqlalchemy as sa

revision = "0015_disponibilidad_y_horarios"
down_revision = "0014_borradores_perfil_empresa"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "perfiles_experto",
        sa.Column("tarifa_por_hora", sa.Numeric(12, 2), nullable=True),
    )
    op.add_column(
        "perfiles_experto",
        sa.Column("tarifa_por_dia", sa.Numeric(12, 2), nullable=True),
    )
    op.add_column(
        "perfiles_experto",
        sa.Column(
            "dias_disponibles",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
    )
    op.add_column(
        "necesidades",
        sa.Column("fecha_inicio", sa.Date(), nullable=True),
    )
    op.add_column(
        "necesidades",
        sa.Column("tipo_duracion", sa.String(length=12), nullable=True),
    )
    op.add_column(
        "necesidades",
        sa.Column("cantidad_duracion", sa.Integer(), nullable=True),
    )
    op.add_column(
        "necesidades",
        sa.Column("hora_inicio", sa.Time(), nullable=True),
    )
    op.add_column(
        "necesidades",
        sa.Column("hora_fin", sa.Time(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("necesidades", "hora_fin")
    op.drop_column("necesidades", "hora_inicio")
    op.drop_column("necesidades", "cantidad_duracion")
    op.drop_column("necesidades", "tipo_duracion")
    op.drop_column("necesidades", "fecha_inicio")
    op.drop_column("perfiles_experto", "dias_disponibles")
    op.drop_column("perfiles_experto", "tarifa_por_dia")
    op.drop_column("perfiles_experto", "tarifa_por_hora")
