"""Contratos de `/usuarios`: administración de cuentas (§5.4, RF-19)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.db.models.enums import RolUsuario


class UsuarioAdminOut(BaseModel):
    """Vista de administración: incluye estado y rol, nunca el hash."""

    model_config = ConfigDict(from_attributes=True)

    id_usuario: UUID
    dni: str
    email: str
    nombre: str
    apellido: str
    rol: RolUsuario
    habilitado: bool
    debe_cambiar_password: bool
    fecha_creacion: datetime
    ultimo_login: datetime | None


class UsuarioUpdate(BaseModel):
    """Único campo mutable desde la administración: habilitar o deshabilitar.

    No se permite borrar cuentas: los turnos y la auditoría las referencian
    (`ondelete` por defecto) y la baja lógica preserva la trazabilidad.
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    habilitado: bool
