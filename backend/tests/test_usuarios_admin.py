"""Administración de cuentas: listado y baja lógica (§5.4, RF-18, RF-19)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from sqlalchemy import select

from app.core.timezone import now_utc
from app.db.models.auditoria import Auditoria
from app.db.models.enums import EstadoTurno, RolUsuario
from app.db.models.medico import Medico
from app.db.models.paciente import Paciente
from app.db.models.turno import Turno
from app.db.models.usuario import Usuario
from app.db.session import SessionLocal
from tests.conftest import SesionAuth

PASSWORD = "Password123!"


async def _admin(fabrica, sesion):
    usuario = await fabrica.crear(
        rol=RolUsuario.ADMINISTRADOR,
        password=PASSWORD,
        nombre="Admin",
        apellido="General",
    )
    await sesion.login(usuario.dni, PASSWORD)
    return usuario


async def _crear_medico(client, sesion) -> dict[str, Any]:
    res_esp = await client.post(
        "/api/v1/especialidades", json={"nombre": "Clínica"}, headers=sesion.mutacion()
    )
    assert res_esp.status_code == 201, res_esp.text
    res_medico = await client.post(
        "/api/v1/medicos",
        json={
            "dni": "35111222",
            "email": "medico@example.com",
            "nombre": "Esteban",
            "apellido": "Gómez",
            "id_especialidad": res_esp.json()["id_especialidad"],
        },
        headers=sesion.mutacion(),
    )
    assert res_medico.status_code == 201, res_medico.text
    return res_medico.json()


async def test_listar_y_filtrar_usuarios_solo_admin(client, sesion, fabrica) -> None:
    await _admin(fabrica, sesion)
    paciente = await fabrica.crear(rol=RolUsuario.PACIENTE, nombre="Paciente", apellido="Uno")
    await fabrica.crear(
        rol=RolUsuario.RECEPCIONISTA,
        nombre="Recepción",
        apellido="Dos",
        habilitado=False,
    )

    res = await client.get("/api/v1/usuarios", headers=sesion.bearer)
    assert res.status_code == 200, res.text
    datos = res.json()
    assert datos["total"] == 3
    assert {u["rol"] for u in datos["items"]} == {
        "ADMINISTRADOR",
        "PACIENTE",
        "RECEPCIONISTA",
    }
    # El hash nunca se expone.
    assert "password_hash" not in datos["items"][0]

    res_rol = await client.get(
        "/api/v1/usuarios", params={"rol": "PACIENTE"}, headers=sesion.bearer
    )
    assert res_rol.status_code == 200
    assert [u["id_usuario"] for u in res_rol.json()["items"]] == [str(paciente.id_usuario)]

    res_estado = await client.get(
        "/api/v1/usuarios", params={"habilitado": False}, headers=sesion.bearer
    )
    assert res_estado.status_code == 200
    assert res_estado.json()["total"] == 1
    assert res_estado.json()["items"][0]["rol"] == "RECEPCIONISTA"

    res_busqueda = await client.get("/api/v1/usuarios", params={"q": "Uno"}, headers=sesion.bearer)
    assert res_busqueda.status_code == 200
    assert res_busqueda.json()["total"] == 1


async def test_no_admin_no_puede_listar(client, sesion, fabrica) -> None:
    await _admin(fabrica, sesion)
    recepcionista = await fabrica.crear(rol=RolUsuario.RECEPCIONISTA, password=PASSWORD)
    await sesion.login(recepcionista.dni, PASSWORD)

    res = await client.get("/api/v1/usuarios", headers=sesion.bearer)
    assert res.status_code == 403
    assert res.json()["code"] == "SIN_PERMISO"

    res_patch = await client.patch(
        f"/api/v1/usuarios/{recepcionista.id_usuario}",
        json={"habilitado": False},
        headers=sesion.mutacion(),
    )
    assert res_patch.status_code == 403


async def test_deshabilitar_paciente_corta_el_acceso(client, sesion, fabrica, nuevo_client) -> None:
    await _admin(fabrica, sesion)
    paciente = await fabrica.crear(
        rol=RolUsuario.PACIENTE, password=PASSWORD, nombre="Ana", apellido="Pérez"
    )

    paciente_client = nuevo_client()
    paciente_sesion = SesionAuth(paciente_client)
    assert (await paciente_sesion.login(paciente.dni, PASSWORD))["access_token"]

    res = await client.patch(
        f"/api/v1/usuarios/{paciente.id_usuario}",
        json={"habilitado": False},
        headers=sesion.mutacion(),
    )
    assert res.status_code == 200, res.text
    assert res.json()["habilitado"] is False

    # Un access token ya emitido deja de servir en el siguiente request.
    me = await paciente_client.get("/api/v1/auth/me", headers=paciente_sesion.bearer)
    assert me.status_code == 403
    assert me.json()["code"] == "CUENTA_DESHABILITADA"

    # El login responde 401 genérico para no confirmar que la cuenta existe.
    login = await paciente_client.post(
        "/api/v1/auth/login",
        json={"identificador": paciente.dni, "password": PASSWORD},
    )
    assert login.status_code == 401
    assert login.json()["code"] == "CREDENCIALES_INVALIDAS"


async def test_deshabilitar_propia_cuenta_falla(client, sesion, fabrica) -> None:
    admin = await _admin(fabrica, sesion)

    res = await client.patch(
        f"/api/v1/usuarios/{admin.id_usuario}",
        json={"habilitado": False},
        headers=sesion.mutacion(),
    )
    assert res.status_code == 409
    assert res.json()["code"] == "CUENTA_PROPIA"

    me = await client.get("/api/v1/auth/me", headers=sesion.bearer)
    assert me.status_code == 200


async def test_deshabilitar_medico_sincroniza_activo(client, sesion, fabrica) -> None:
    await _admin(fabrica, sesion)
    medico = await _crear_medico(client, sesion)

    res = await client.patch(
        f"/api/v1/usuarios/{medico['id_usuario']}",
        json={"habilitado": False},
        headers=sesion.mutacion(),
    )
    assert res.status_code == 200, res.text

    async with SessionLocal() as db:
        fila_medico = await db.scalar(select(Medico).where(Medico.id_medico == medico["id_medico"]))
        usuario = await db.get(Usuario, medico["id_usuario"])
        assert fila_medico is not None and usuario is not None
        assert fila_medico.activo is False
        assert usuario.habilitado is False

    # Rehabilitar vuelve a dejar ambos flags en true.
    res_alta = await client.patch(
        f"/api/v1/usuarios/{medico['id_usuario']}",
        json={"habilitado": True},
        headers=sesion.mutacion(),
    )
    assert res_alta.status_code == 200, res_alta.text

    async with SessionLocal() as db:
        fila_medico = await db.scalar(select(Medico).where(Medico.id_medico == medico["id_medico"]))
        usuario = await db.get(Usuario, medico["id_usuario"])
        assert fila_medico is not None and usuario is not None
        assert fila_medico.activo is True
        assert usuario.habilitado is True


async def test_deshabilitar_medico_con_turnos_futuros_falla(client, sesion, fabrica) -> None:
    admin = await _admin(fabrica, sesion)
    medico = await _crear_medico(client, sesion)

    paciente_user = await fabrica.crear(rol=RolUsuario.PACIENTE)
    async with SessionLocal() as db:
        id_paciente = await db.scalar(
            select(Paciente.id_paciente).where(Paciente.id_usuario == paciente_user.id_usuario)
        )
        assert id_paciente is not None
        db.add(
            Turno(
                id_paciente=id_paciente,
                id_medico=medico["id_medico"],
                fecha_hora=now_utc() + timedelta(days=2),
                duracion_minutos=30,
                estado=EstadoTurno.RESERVADO,
                id_usuario_creador=admin.id_usuario,
            )
        )
        await db.commit()

    res = await client.patch(
        f"/api/v1/usuarios/{medico['id_usuario']}",
        json={"habilitado": False},
        headers=sesion.mutacion(),
    )
    assert res.status_code == 409
    assert res.json()["code"] == "MEDICO_CON_TURNOS_FUTUROS"
    assert len(res.json()["errors"]) == 1


async def test_audita_habilitacion_y_deshabilitacion(client, sesion, fabrica) -> None:
    admin = await _admin(fabrica, sesion)
    paciente = await fabrica.crear(rol=RolUsuario.PACIENTE)

    await client.patch(
        f"/api/v1/usuarios/{paciente.id_usuario}",
        json={"habilitado": False},
        headers=sesion.mutacion(),
    )

    async with SessionLocal() as db:
        fila = (
            await db.scalars(
                select(Auditoria).where(
                    Auditoria.entidad == "usuario",
                    Auditoria.entidad_id == paciente.id_usuario,
                )
            )
        ).one()
        assert fila.accion == "DESHABILITACION_USUARIO"
        assert fila.id_usuario == admin.id_usuario
        assert fila.datos_antes == {"habilitado": True}
        assert fila.datos_despues == {"habilitado": False}


async def test_usuario_inexistente(client, sesion, fabrica) -> None:
    await _admin(fabrica, sesion)

    res = await client.patch(
        "/api/v1/usuarios/00000000-0000-0000-0000-000000000000",
        json={"habilitado": False},
        headers=sesion.mutacion(),
    )
    assert res.status_code == 404
    assert res.json()["code"] == "USUARIO_NO_ENCONTRADO"
