"""Reglas de autenticación (RF-03, RN-26..RN-30, S-12).

El login no distingue "DNI inexistente" de "contraseña incorrecta" ni de
"cuenta deshabilitada": los tres casos devuelven 401 `CREDENCIALES_INVALIDAS`,
con argon2id ejecutado exactamente una vez en todos los caminos (C1). La causa
real queda en `AUDITORIA`, nunca en la respuesta.
"""

from __future__ import annotations

from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request

from app.core.config import get_settings
from app.core.exceptions import ApiError
from app.core.http import ip_de_request
from app.core.rate_limit import RateLimiter, verificar_limites
from app.core.security import sha256_hex, verify_password_or_dummy
from app.core.timezone import now_utc
from app.db.models.enums import RolUsuario
from app.db.models.paciente import Paciente
from app.db.models.usuario import Usuario
from app.schemas.auth import UsuarioOut
from app.services import auditoria_service
from app.services.auditoria_service import Accion

settings = get_settings()

CREDENCIALES_INVALIDAS = (
    401,
    "CREDENCIALES_INVALIDAS",
    "Credenciales inválidas",
    "DNI/correo o contraseña incorrectos.",
)


def _error_credenciales() -> ApiError:
    return ApiError(*CREDENCIALES_INVALIDAS)


async def autenticar(
    *,
    session: AsyncSession,
    redis: Redis,
    identificador: str,
    password: str,
    request: Request,
) -> Usuario:
    ip = ip_de_request(request) or "desconocida"
    es_email = "@" in identificador

    consulta = select(Usuario).where(
        Usuario.email == identificador if es_email else Usuario.dni == identificador
    )
    usuario = await session.scalar(consulta)

    # El límite es por cuenta, no por identificador: así no se puede duplicar
    # el cupo alternando DNI y correo. Para identificadores inexistentes se usa
    # un hash estable.
    clave_cuenta = (
        str(usuario.id_usuario)
        if usuario is not None
        else f"ident:{sha256_hex(identificador)}"
    )
    limite_cuenta = RateLimiter(
        redis, prefijo="login:cuenta", limite=settings.rate_limit_login_cuenta
    )
    limite_ip = RateLimiter(
        redis, prefijo="login:ip", limite=settings.rate_limit_login_ip
    )

    # P-36: el bloqueo se evalúa antes de tocar argon2id.
    await verificar_limites((limite_cuenta, clave_cuenta), (limite_ip, ip))

    correcta = verify_password_or_dummy(
        password, usuario.password_hash if usuario else None
    )

    async def registrar_fallo(motivo: str) -> None:
        await limite_cuenta.registrar(clave_cuenta)
        await limite_ip.registrar(ip)
        await auditoria_service.registrar(
            session,
            accion=Accion.LOGIN_FALLIDO,
            id_usuario=usuario.id_usuario if usuario is not None else None,
            datos_despues={
                "motivo": motivo,
                "tipo_identificador": "EMAIL" if es_email else "DNI",
                "identificador": identificador,
            },
            request=request,
        )

    if usuario is None:
        await registrar_fallo("USUARIO_INEXISTENTE")
        raise _error_credenciales()

    if not correcta:
        await registrar_fallo("PASSWORD_INCORRECTA")
        raise _error_credenciales()

    if not usuario.habilitado:
        # La contraseña era correcta, pero la cuenta está dada de baja: mismo
        # 401 hacia afuera para no confirmar que el identificador existe.
        await registrar_fallo("CUENTA_DESHABILITADA")
        raise _error_credenciales()

    await limite_cuenta.reiniciar(clave_cuenta)
    usuario.ultimo_login = now_utc()
    await session.commit()
    await auditoria_service.registrar(
        session,
        accion=Accion.LOGIN_EXITOSO,
        id_usuario=usuario.id_usuario,
        datos_despues={"rol": usuario.rol.value, "dni": usuario.dni},
        request=request,
    )
    return usuario


async def perfil(session: AsyncSession, usuario: Usuario) -> UsuarioOut:
    telefono: str | None = None
    fecha_nacimiento = None
    if usuario.rol is RolUsuario.PACIENTE:
        paciente = await session.scalar(
            select(Paciente).where(Paciente.id_usuario == usuario.id_usuario)
        )
        if paciente is not None:
            telefono = paciente.telefono
            fecha_nacimiento = paciente.fecha_nacimiento

    return UsuarioOut(
        id_usuario=usuario.id_usuario,
        dni=usuario.dni,
        email=usuario.email,
        nombre=usuario.nombre,
        apellido=usuario.apellido,
        rol=usuario.rol,
        debe_cambiar_password=usuario.debe_cambiar_password,
        ultimo_login=usuario.ultimo_login,
        telefono=telefono,
        fecha_nacimiento=fecha_nacimiento,
    )
