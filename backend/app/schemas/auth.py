"""Contratos de entrada y salida de `/auth`."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Annotated
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)

from app.core.config import get_settings
from app.db.models.enums import RolUsuario

settings = get_settings()

DNI_PATTERN = r"^\d{7,8}$"
# No se exige un dominio público: el seed y los entornos internos usan
# dominios como `turnos.local`. El formato alcanza para validar el dato de
# contacto y el identificador de login.
EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


def normalizar_email(valor: str) -> str:
    valor = valor.strip().lower()
    if not re.fullmatch(EMAIL_PATTERN, valor):
        raise ValueError("Ingresá un correo electrónico válido.")
    return valor


EmailNormalizado = Annotated[str, AfterValidator(normalizar_email)]


def validar_password_fuerte(valor: str) -> str:
    """RN-28: mínimo de caracteres, al menos una letra y un dígito.

    Vive en el schema para que el 400 salga con `errors[].field` como cualquier
    otra validación. El login **no** la aplica: la contraseña temporal de las
    cuentas creadas por recepción es el DNI (excepción a RN-28, decisión Q1 = A).
    """
    if len(valor) < settings.password_min_length:
        raise ValueError(
            f"La contraseña debe tener al menos {settings.password_min_length} caracteres."
        )
    if len(valor) > 128:
        raise ValueError("La contraseña no puede superar los 128 caracteres.")
    if not any(caracter.isalpha() for caracter in valor) or not any(
        caracter.isdigit() for caracter in valor
    ):
        raise ValueError("La contraseña debe combinar letras y números.")
    return valor


PasswordFuerte = Annotated[str, AfterValidator(validar_password_fuerte)]


class LoginRequest(BaseModel):
    """Identificador único: DNI (texto) o correo electrónico.

    El DNI viaja como texto (RN-30) para no perder ceros. El correo se normaliza
    a minúsculas y se valida con un formato básico que admite dominios internos.
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    identificador: str = Field(min_length=1, max_length=255)
    # En login no se valida la política de contraseñas: las cuentas creadas por
    # recepción usan el DNI como contraseña temporal (decisión Q1 = A).
    password: str = Field(min_length=1, max_length=128)

    @field_validator("identificador")
    @classmethod
    def _normalizar_identificador(cls, valor: str) -> str:
        if "@" in valor:
            return normalizar_email(valor)
        if not re.fullmatch(DNI_PATTERN, valor):
            raise ValueError("Ingresá un DNI de 7 u 8 dígitos.")
        return valor


class RegistroRequest(BaseModel):
    """RF-01: alta web de paciente. El correo es obligatorio y único."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    dni: str = Field(min_length=7, max_length=8, pattern=DNI_PATTERN)
    email: EmailNormalizado
    password: PasswordFuerte
    nombre: str = Field(min_length=1, max_length=80)
    apellido: str = Field(min_length=1, max_length=80)
    telefono: str | None = Field(default=None, max_length=30)
    fecha_nacimiento: date | None = None

    @field_validator("nombre", "apellido")
    @classmethod
    def _sin_vacios(cls, valor: str) -> str:
        if not valor.strip():
            raise ValueError("Este campo no puede quedar vacío.")
        return valor


class RecuperarPasswordRequest(BaseModel):
    """RF-21: el par correo + DNI se pide junto (respuesta genérica siempre)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    email: EmailNormalizado
    dni: str = Field(min_length=7, max_length=8, pattern=DNI_PATTERN)


class RestablecerPasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    token: str = Field(min_length=16, max_length=200)
    password: PasswordFuerte


class CambiarPasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    password_actual: str = Field(min_length=1, max_length=128)
    password_nueva: PasswordFuerte


class PrimerIngresoRequest(BaseModel):
    """CU-13: la sesión ya está autenticada con la contraseña temporal."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    password_nueva: PasswordFuerte


class MensajeResponse(BaseModel):
    mensaje: str


class UsuarioOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id_usuario: UUID
    dni: str
    # `str` y no `EmailStr`: el dato ya está validado al registrarse, y
    # `email-validator` rechaza dominios internos como `turnos.local` (seed).
    email: str
    nombre: str
    apellido: str
    rol: RolUsuario
    debe_cambiar_password: bool
    ultimo_login: datetime | None = None
    telefono: str | None = None
    fecha_nacimiento: date | None = None


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    usuario: UsuarioOut
    debe_cambiar_password: bool


class RefreshResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    usuario: UsuarioOut
