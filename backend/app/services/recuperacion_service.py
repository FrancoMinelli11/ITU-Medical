"""Recuperación de contraseña (RF-21, RN-31, RN-32, RN-37, CU-12).

El token es opaco, se guarda como SHA-256, es de un solo uso y expira en 1 hora.
Se almacena en tres columnas de `USUARIO`: `reset_token_hash`,
`reset_token_expiracion` y `reset_token_usado`. Cada solicitud pisa el token
anterior, así que solo hay uno vigente por cuenta. La respuesta al pedido es
**siempre** la misma para no enumerar cuentas.
"""

from __future__ import annotations

from datetime import timedelta

import structlog
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request

from app.core.config import get_settings
from app.core.exceptions import ApiError
from app.core.rate_limit import RateLimiter, verificar_limites
from app.core.security import (
    generate_opaque_token,
    hash_password,
    sha256_hex,
    verify_password,
)
from app.core.timezone import now_utc
from app.db.models.enums import TipoNotificacion
from app.db.models.usuario import Usuario
from app.services import auditoria_service, notificacion_service, refresh_service
from app.services.auditoria_service import Accion

logger = structlog.get_logger(__name__)
settings = get_settings()

EXPIRACION = timedelta(hours=1)


def _token_invalido(codigo: str, detalle: str) -> ApiError:
    return ApiError(400, codigo, "Token inválido", detalle)


def _generar(usuario: Usuario) -> str:
    """Pisa el token vigente anterior y devuelve el token plano."""
    token = generate_opaque_token()
    usuario.reset_token_hash = sha256_hex(token)
    usuario.reset_token_expiracion = now_utc() + EXPIRACION
    usuario.reset_token_usado = False
    return token


async def solicitar(
    session: AsyncSession, *, redis: Redis, email: str, dni: str, request: Request
) -> None:
    """RF-21: genera el token y encola el correo si el par correo + DNI existe.

    Nunca informa si el par existió: el endpoint responde lo mismo en todos los
    casos. RN-37: máximo 3 solicitudes por correo en 1 hora.
    """
    limiter = RateLimiter(
        redis,
        prefijo="recuperacion:email",
        limite=settings.rate_limit_password_reset,
    )
    clave = sha256_hex(email)
    await verificar_limites((limiter, clave))
    await limiter.registrar(clave)

    usuario = await session.scalar(
        select(Usuario).where(
            Usuario.email == email,
            Usuario.dni == dni,
            Usuario.habilitado.is_(True),
        )
    )
    if usuario is None:
        logger.info("recuperacion_sin_efecto")
        return

    token = _generar(usuario)
    notificacion = notificacion_service.crear(
        session, usuario=usuario, tipo=TipoNotificacion.RECUPERACION_PASSWORD
    )
    await auditoria_service.registrar(
        session,
        accion=Accion.RECUPERACION_SOLICITADA,
        id_usuario=usuario.id_usuario,
        entidad="usuario",
        entidad_id=usuario.id_usuario,
        request=request,
        commit=False,
    )
    asunto, cuerpo = notificacion_service.cuerpo_recuperacion(usuario, token)
    await session.commit()
    await notificacion_service.despachar(
        notificacion, destinatario=usuario.email, asunto=asunto, cuerpo=cuerpo
    )


async def restablecer(
    session: AsyncSession, *, redis: Redis, token: str, password: str, request: Request
) -> Usuario:
    """Consume el token, cambia la contraseña y revoca todas las sesiones (C2)."""
    usuario = await session.scalar(
        select(Usuario).where(Usuario.reset_token_hash == sha256_hex(token))
    )
    if usuario is None:
        raise _token_invalido(
            "TOKEN_INVALIDO",
            "El enlace no es válido. Pedí uno nuevo desde el inicio de sesión.",
        )
    if usuario.reset_token_usado:
        raise _token_invalido(
            "TOKEN_USADO",
            "Este enlace ya se usó. Pedí uno nuevo si no cambiaste la contraseña.",
        )
    if (
        usuario.reset_token_expiracion is None
        or usuario.reset_token_expiracion <= now_utc()
    ):
        raise _token_invalido(
            "TOKEN_EXPIRADO",
            "El enlace venció. Pedí uno nuevo desde el inicio de sesión.",
        )
    if not usuario.habilitado:
        raise _token_invalido(
            "TOKEN_INVALIDO", "El enlace no corresponde a una cuenta activa."
        )
    if verify_password(password, usuario.password_hash):
        raise ApiError(
            400,
            "PASSWORD_SIN_CAMBIOS",
            "Contraseña sin cambios",
            "La nueva contraseña debe ser distinta de la anterior.",
        )

    usuario.reset_token_usado = True
    usuario.password_hash = hash_password(password)
    usuario.debe_cambiar_password = False
    await auditoria_service.registrar(
        session,
        accion=Accion.RECUPERACION_CONSUMIDA,
        id_usuario=usuario.id_usuario,
        entidad="usuario",
        entidad_id=usuario.id_usuario,
        request=request,
        commit=False,
    )
    await refresh_service.revocar_sesiones_usuario(redis, usuario.id_usuario)
    await session.commit()
    logger.info("password_restablecida", id_usuario=str(usuario.id_usuario))
    return usuario
