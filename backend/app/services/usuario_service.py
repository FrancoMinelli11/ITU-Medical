"""Administración de cuentas: listado y habilitación/deshabilitación (§5.4).

Las cuentas no se eliminan. `Usuario.habilitado` se evalúa en cada request
(`app/api/deps.py::get_current_user`), así que deshabilitar corta el acceso sin
necesidad de un cron y sin borrar turnos, notas ni auditoría.
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request

from app.core.exceptions import ApiError
from app.core.timezone import now_utc
from app.db.models.enums import EstadoTurno, RolUsuario
from app.db.models.medico import Medico
from app.db.models.turno import Turno
from app.db.models.usuario import Usuario
from app.schemas.common import Pagina
from app.schemas.medico import TurnoAfectadoOut
from app.schemas.usuario import UsuarioAdminOut, UsuarioUpdate
from app.services import auditoria_service
from app.services.auditoria_service import Accion

USUARIO_NO_ENCONTRADO = (
    404,
    "USUARIO_NO_ENCONTRADO",
    "No encontrado",
    "El usuario no existe.",
)
CUENTA_PROPIA = (
    409,
    "CUENTA_PROPIA",
    "Operación no permitida",
    "No podés deshabilitar tu propia cuenta.",
)


def _salida(usuario: Usuario) -> UsuarioAdminOut:
    return UsuarioAdminOut.model_validate(usuario)


def _escapar_like(texto: str) -> str:
    """Escapa comodines % y _ para búsquedas ILIKE seguras."""
    return texto.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


async def listar(
    session: AsyncSession,
    *,
    q: str | None,
    rol: RolUsuario | None,
    habilitado: bool | None,
    page: int,
    page_size: int,
) -> Pagina[UsuarioAdminOut]:
    consulta = select(Usuario)
    if q and q.strip():
        patron = f"%{_escapar_like(q.strip())}%"
        consulta = consulta.where(
            or_(
                Usuario.dni.ilike(patron),
                Usuario.nombre.ilike(patron),
                Usuario.apellido.ilike(patron),
                Usuario.email.ilike(patron),
            )
        )
    if rol is not None:
        consulta = consulta.where(Usuario.rol == rol)
    if habilitado is not None:
        consulta = consulta.where(Usuario.habilitado.is_(habilitado))

    total = await session.scalar(select(func.count()).select_from(consulta.subquery())) or 0
    usuarios = (
        await session.scalars(
            consulta.order_by(Usuario.apellido, Usuario.nombre, Usuario.dni)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()

    return Pagina.de(
        [_salida(usuario) for usuario in usuarios],
        page=page,
        page_size=page_size,
        total=total,
    )


async def _turnos_futuros(session: AsyncSession, id_medico: UUID) -> list[Turno]:
    """Turnos que impiden deshabilitar a un médico (RF-18)."""
    return list(
        (
            await session.scalars(
                select(Turno)
                .where(
                    Turno.id_medico == id_medico,
                    Turno.estado.in_([EstadoTurno.RESERVADO, EstadoTurno.EN_ESPERA]),
                    Turno.fecha_hora >= now_utc(),
                )
                .order_by(Turno.fecha_hora)
            )
        ).all()
    )


async def actualizar_habilitado(
    session: AsyncSession,
    *,
    id_usuario: UUID,
    payload: UsuarioUpdate,
    admin: Usuario,
    request: Request,
) -> UsuarioAdminOut:
    usuario = await session.get(Usuario, id_usuario)
    if usuario is None:
        raise ApiError(*USUARIO_NO_ENCONTRADO)

    if not payload.habilitado and usuario.id_usuario == admin.id_usuario:
        raise ApiError(*CUENTA_PROPIA)

    if usuario.habilitado == payload.habilitado:
        return _salida(usuario)

    medico: Medico | None = None
    if usuario.rol is RolUsuario.MEDICO:
        medico = await session.scalar(select(Medico).where(Medico.id_usuario == usuario.id_usuario))

        # RF-18: no se puede deshabilitar un profesional con turnos pendientes.
        if medico is not None and not payload.habilitado:
            turnos = await _turnos_futuros(session, medico.id_medico)
            if turnos:
                raise ApiError(
                    409,
                    "MEDICO_CON_TURNOS_FUTUROS",
                    "Médico con turnos futuros",
                    "No se puede deshabilitar al profesional porque tiene turnos pendientes.",
                    errors=[
                        TurnoAfectadoOut(
                            id_turno=t.id_turno,
                            fecha_hora=t.fecha_hora,
                            duracion_minutos=t.duracion_minutos,
                            id_paciente=t.id_paciente,
                        ).model_dump(mode="json")
                        for t in turnos
                    ],
                )

    usuario.habilitado = payload.habilitado
    # Mantiene la coherencia con `medico.activo`: la ficha pública y el listado
    # de profesionales combinan ambos flags.
    if medico is not None:
        medico.activo = payload.habilitado

    await auditoria_service.registrar(
        session,
        accion=(
            Accion.HABILITACION_USUARIO if payload.habilitado else Accion.DESHABILITACION_USUARIO
        ),
        id_usuario=admin.id_usuario,
        entidad="usuario",
        entidad_id=usuario.id_usuario,
        datos_antes={"habilitado": not payload.habilitado},
        datos_despues={"habilitado": payload.habilitado},
        request=request,
        commit=False,
    )
    await session.commit()
    return _salida(usuario)
