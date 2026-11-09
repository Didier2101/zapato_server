"""Agrega cursos comunes y el avance de los expertos."""

from alembic import op
import sqlalchemy as sa

revision = "0010_cursos_obligatorios"
down_revision = "0009_datos_educativos_experto"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "cursos",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("titulo", sa.String(length=160), nullable=False),
        sa.Column("descripcion", sa.Text(), nullable=False),
        sa.Column("lecciones", sa.JSON(), nullable=False),
        sa.Column("preguntas", sa.JSON(), nullable=False),
        sa.Column("estado", sa.String(length=16), nullable=False),
        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "actualizado_en",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "estado IN ('borrador', 'publicado')",
            name="ck_cursos_estado_valido",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "progresos_curso",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("perfil_experto_id", sa.Uuid(), nullable=False),
        sa.Column("curso_id", sa.Uuid(), nullable=False),
        sa.Column("intentos", sa.Integer(), nullable=False),
        sa.Column("puntaje", sa.Integer(), nullable=True),
        sa.Column("completado", sa.Boolean(), nullable=False),
        sa.Column("completado_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "actualizado_en",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "intentos >= 0",
            name="ck_progresos_curso_intentos_no_negativos",
        ),
        sa.CheckConstraint(
            "puntaje IS NULL OR (puntaje >= 0 AND puntaje <= 100)",
            name="ck_progresos_curso_puntaje_valido",
        ),
        sa.ForeignKeyConstraint(
            ["curso_id"], ["cursos.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["perfil_experto_id"],
            ["perfiles_experto.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "perfil_experto_id",
            "curso_id",
            name="uq_progresos_curso_experto_curso",
        ),
    )
    op.create_index(
        "ix_progresos_curso_perfil_experto_id",
        "progresos_curso",
        ["perfil_experto_id"],
    )
    op.create_index(
        "ix_progresos_curso_curso_id",
        "progresos_curso",
        ["curso_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_progresos_curso_curso_id", table_name="progresos_curso")
    op.drop_index(
        "ix_progresos_curso_perfil_experto_id",
        table_name="progresos_curso",
    )
    op.drop_table("progresos_curso")
    op.drop_table("cursos")
