"""Agrega datos para indexación técnica y matching local."""

from alembic import op
import sqlalchemy as sa

revision = "0011_motor_matching"
down_revision = "0010_cursos_obligatorios"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "perfiles_experto",
        sa.Column("ciudad", sa.String(length=120), nullable=True),
    )
    op.add_column(
        "perfiles_empresa",
        sa.Column("nit", sa.String(length=20), nullable=True),
    )
    op.create_unique_constraint(
        "uq_perfiles_empresa_nit", "perfiles_empresa", ["nit"]
    )
    op.add_column(
        "necesidades",
        sa.Column(
            "certificaciones_requeridas",
            sa.JSON(),
            nullable=False,
            server_default="[]",
        ),
    )
    op.add_column(
        "necesidades",
        sa.Column("experiencia_minima", sa.Integer(), nullable=True),
    )
    op.add_column(
        "necesidades",
        sa.Column(
            "requiere_tarjeta_profesional",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.create_table(
        "perfiles_tecnicos_indexados",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("experto_id", sa.Uuid(), nullable=False),
        sa.Column("hoja_vida", sa.JSON(), nullable=False),
        sa.Column("terminos", sa.JSON(), nullable=False),
        sa.Column(
            "documentos_tecnicos_indizados",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "version_vectorizador",
            sa.String(length=40),
            nullable=False,
            server_default="tfidf-es-v1",
        ),
        sa.Column(
            "generado_en",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["experto_id"], ["perfiles_experto.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_perfiles_tecnicos_indexados_experto_id",
        "perfiles_tecnicos_indexados",
        ["experto_id"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_perfiles_tecnicos_indexados_experto_id",
        table_name="perfiles_tecnicos_indexados",
    )
    op.drop_table("perfiles_tecnicos_indexados")
    op.drop_column("necesidades", "requiere_tarjeta_profesional")
    op.drop_column("necesidades", "experiencia_minima")
    op.drop_column("necesidades", "certificaciones_requeridas")
    op.drop_constraint("uq_perfiles_empresa_nit", "perfiles_empresa", type_="unique")
    op.drop_column("perfiles_empresa", "nit")
    op.drop_column("perfiles_experto", "ciudad")
