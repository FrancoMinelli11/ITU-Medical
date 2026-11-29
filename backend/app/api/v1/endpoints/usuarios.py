"""Administración de cuentas: listado y habilitación/deshabilitación (§5.4).

Solo el administrador puede ver todas las cuentas y cambiar su estado. La baja
es lógica: no existe `DELETE /usuarios` porque turnos, notas y auditoría
referencian al usuario (RN-10, RF-19).
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from app.api.deps import SessionDep, require_roles
from app.db.models.enums import RolUsuario
from app.db.models.usuario import Usuario
from app.schemas.common import Pagina
from app.schemas.usuario import UsuarioAdminOut, UsuarioUpdate
from app.services import usuario_service

router = APIRouter()

AdminDep = Annotated[Usuario, Depends(require_roles(RolUsuario.ADMINISTRADOR))]


@router.get(
    "",
    response_model=Pagina[UsuarioAdminOut],
    summary="Listar cuentas (Administrador)",
)
async def listar(
    admin: AdminDep,
    session: SessionDep,
    q: Annotated[
        str | None,
        Query(max_length=80, description="DNI, nombre, apellido o correo"),
    ] = None,
    rol: Annotated[RolUsuario | None, Query(description="Filtrar por rol")] = None,
    habilitado: Annotated[
        bool | None,
        Query(description="Filtrar por cuentas habilitadas o deshabilitadas"),
    ] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> Pagina[UsuarioAdminOut]:
    return await usuario_service.listar(
        session,
        q=q,
        rol=rol,
        habilitado=habilitado,
        page=page,
        page_size=page_size,
    )


@router.patch(
    "/{id_usuario}",
    response_model=UsuarioAdminOut,
    summary="Habilitar o deshabilitar una cuenta (Administrador)",
)
async def actualizar(
    id_usuario: UUID,
    payload: UsuarioUpdate,
    request: Request,
    admin: AdminDep,
    session: SessionDep,
) -> UsuarioAdminOut:
    """Deshabilitar corta el acceso en el siguiente request y revoca el refresh."""
    return await usuario_service.actualizar_habilitado(
        session,
        id_usuario=id_usuario,
        payload=payload,
        admin=admin,
        request=request,
    )
