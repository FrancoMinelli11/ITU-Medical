"""Simplificar autenticación: sin verificación de correo y recuperación en USUARIO.

Elimina las tablas `verificacion_email` y `recuperacion_password`. El token de
recuperación pasa a tres columnas de `usuario`, manteniendo un único token
vigente por cuenta. También elimina `email_verificado`, porque la reserva ya no
depende de verificar el correo.

Revision ID: 20261128_0002
Revises: 20261113_0001
Create Date: 2026-11-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261128_0002"
down_revision: str | None = "20261113_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Agregar el almacenamiento de recuperación y conservar el último token
    #    vigente de cada usuario antes de borrar la tabla.
    op.add_column(
        "usuario", sa.Column("reset_token_hash", sa.String(length=128), nullable=True)
    )
    op.add_column(
        "usuario",
        sa.Column("reset_token_expiracion", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "usuario",
        sa.Column(
            "reset_token_usado",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.execute(
        """
        UPDATE usuario AS u
        SET reset_token_hash = r.token_hash,
            reset_token_expiracion = r.fecha_expiracion,
            reset_token_usado = r.usado
        FROM (
            SELECT DISTINCT ON (id_usuario)
                id_usuario, token_hash, fecha_expiracion, usado
            FROM recuperacion_password
            ORDER BY id_usuario, fecha_creacion DESC
        ) AS r
        WHERE u.id_usuario = r.id_usuario
        """
    )
    op.create_unique_constraint(
        "uq_usuario_reset_token_hash", "usuario", ["reset_token_hash"]
    )

    # 2. Eliminar la verificación de correo y las tablas auxiliares.
    op.drop_table("verificacion_email")
    op.drop_table("recuperacion_password")
    op.drop_column("usuario", "email_verificado")


def downgrade() -> None:
    # Restaurar la columna de verificación. No se pueden recuperar los valores
    # históricos: se recrea con el valor por defecto.
    op.add_column(
        "usuario",
        sa.Column(
            "email_verificado",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )

    op.create_table(
        "verificacion_email",
        sa.Column(
            "id_verificacion",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("id_usuario", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("token_hash", sa.String(length=128), nullable=False),
        sa.Column(
            "fecha_creacion",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("fecha_expiracion", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "usado", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["id_usuario"], ["usuario.id_usuario"], name="fk_verificacion_usuario"
        ),
        sa.PrimaryKeyConstraint("id_verificacion", name="pk_verificacion_email"),
        sa.UniqueConstraint("token_hash", name="uq_verificacion_email_token_hash"),
    )
    op.create_index("ix_verificacion_usuario", "verificacion_email", ["id_usuario"])

    op.create_table(
        "recuperacion_password",
        sa.Column(
            "id_recuperacion",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("id_usuario", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("token_hash", sa.String(length=128), nullable=False),
        sa.Column(
            "fecha_creacion",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("fecha_expiracion", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "usado", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["id_usuario"], ["usuario.id_usuario"], name="fk_recuperacion_usuario"
        ),
        sa.PrimaryKeyConstraint("id_recuperacion", name="pk_recuperacion_password"),
        sa.UniqueConstraint("token_hash", name="uq_recuperacion_password_token_hash"),
    )
    op.create_index("ix_recuperacion_usuario", "recuperacion_password", ["id_usuario"])

    # Volver a la tabla los tokens que sigan existiendo en USUARIO.
    op.execute(
        """
        INSERT INTO recuperacion_password
            (id_usuario, token_hash, fecha_expiracion, usado)
        SELECT id_usuario, reset_token_hash, reset_token_expiracion, reset_token_usado
        FROM usuario
        WHERE reset_token_hash IS NOT NULL
          AND reset_token_expiracion IS NOT NULL
        """
    )

    op.drop_constraint("uq_usuario_reset_token_hash", "usuario", type_="unique")
    op.drop_column("usuario", "reset_token_usado")
    op.drop_column("usuario", "reset_token_expiracion")
    op.drop_column("usuario", "reset_token_hash")
