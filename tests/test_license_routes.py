"""Pruebas del CRUD de licencias, incluida la regla de una licencia activa por usuario."""

import pytest

from models import db, EstadoLicencia, LicenciaJuego, TipoLicencia, Usuario
from tests.conftest import crear_licencia


@pytest.fixture
def otro_usuario(app):
    u = Usuario(username="jugador2", email="jugador2@chronos.test")
    db.session.add(u)
    db.session.commit()
    return u


# ---------------------------------------------------------------------
# API JSON
# ---------------------------------------------------------------------
def test_crear_licencia_con_valores_por_defecto(admin_client, usuario):
    resp = admin_client.post("/api/licencias", json={"id_usuario": usuario.id_usuario})
    assert resp.status_code == 201
    datos = resp.get_json()
    assert datos["tipo_licencia"] == TipoLicencia.ESTANDAR
    assert datos["estado"] == EstadoLicencia.ACTIVA
    assert len(datos["codigo_activacion"]) == 36


@pytest.mark.parametrize("datos, codigo", [
    ({"tipo_licencia": "GRATIS"}, 400),
    ({"id_usuario": 999}, 400),
    ({"estado": "PERDIDA"}, 400),
])
def test_crear_licencia_valida_datos(admin_client, usuario, datos, codigo):
    payload = {"id_usuario": usuario.id_usuario, **datos}
    assert admin_client.post("/api/licencias", json=payload).status_code == codigo


def test_solo_una_licencia_activa_por_usuario(admin_client, usuario):
    crear_licencia(usuario.id_usuario)
    resp = admin_client.post("/api/licencias", json={"id_usuario": usuario.id_usuario})
    assert resp.status_code == 409


def test_codigo_de_activacion_unico(admin_client, usuario, otro_usuario):
    crear_licencia(usuario.id_usuario, codigo="REPETIDO")
    resp = admin_client.post(
        "/api/licencias",
        json={"id_usuario": otro_usuario.id_usuario, "codigo_activacion": "REPETIDO"},
    )
    assert resp.status_code == 409


def test_listar_y_consultar_licencias(admin_client, usuario):
    licencia = crear_licencia(usuario.id_usuario)
    assert len(admin_client.get("/api/licencias").get_json()) == 1
    resp = admin_client.get(f"/api/licencias/{licencia.id_licencia}")
    assert resp.get_json()["codigo_activacion"] == "COD-1"


def test_actualizar_licencia(admin_client, usuario, otro_usuario):
    licencia = crear_licencia(usuario.id_usuario)
    resp = admin_client.patch(f"/api/licencias/{licencia.id_licencia}", json={
        "id_usuario": otro_usuario.id_usuario,
        "tipo_licencia": TipoLicencia.PREMIUM,
        "codigo_activacion": "NUEVO",
    })
    assert resp.status_code == 200
    assert resp.get_json()["id_usuario"] == otro_usuario.id_usuario
    assert resp.get_json()["codigo_activacion"] == "NUEVO"


@pytest.mark.parametrize("datos", [
    {"estado": "PERDIDA"},
    {"tipo_licencia": "GRATIS"},
    {"id_usuario": 999},
])
def test_actualizar_licencia_valida_datos(admin_client, usuario, datos):
    licencia = crear_licencia(usuario.id_usuario)
    assert admin_client.put(f"/api/licencias/{licencia.id_licencia}", json=datos).status_code == 400


def test_actualizar_licencia_respeta_reglas_de_negocio(admin_client, usuario, otro_usuario):
    crear_licencia(usuario.id_usuario, codigo="ACTIVA-1")
    licencia = crear_licencia(
        otro_usuario.id_usuario, estado=EstadoLicencia.EXPIRADA, codigo="EXP-2"
    )
    url = f"/api/licencias/{licencia.id_licencia}"
    reactivar_en_otro = {"id_usuario": usuario.id_usuario, "estado": EstadoLicencia.ACTIVA}
    assert admin_client.put(url, json=reactivar_en_otro).status_code == 409
    assert admin_client.put(url, json={"codigo_activacion": "ACTIVA-1"}).status_code == 409


def test_eliminar_licencia(admin_client, usuario):
    licencia = crear_licencia(usuario.id_usuario)
    admin_client.delete(f"/api/licencias/{licencia.id_licencia}")
    assert LicenciaJuego.query.count() == 0


# ---------------------------------------------------------------------
# Formularios del panel de administración
# ---------------------------------------------------------------------
def test_panel_de_licencias(admin_client, usuario, otro_usuario):
    crear_licencia(usuario.id_usuario)
    resp = admin_client.get("/administraciones/licencias")
    assert resp.status_code == 200
    assert b"COD-1" in resp.data


def test_formulario_crear_licencia(admin_client, usuario):
    admin_client.post("/licencias/crear", data={
        "id_usuario": usuario.id_usuario, "tipo_licencia": TipoLicencia.PREMIUM,
    })
    assert LicenciaJuego.query.one().tipo_licencia == TipoLicencia.PREMIUM


@pytest.mark.parametrize("datos", [
    {"id_usuario": "999", "tipo_licencia": TipoLicencia.ESTANDAR},
    {"tipo_licencia": "GRATIS"},
])
def test_formulario_crear_licencia_rechaza_invalidos(admin_client, usuario, datos):
    admin_client.post("/licencias/crear", data={"id_usuario": usuario.id_usuario, **datos})
    assert LicenciaJuego.query.count() == 0


def test_formulario_crear_licencia_reglas_de_negocio(admin_client, usuario, otro_usuario):
    crear_licencia(usuario.id_usuario, codigo="REPETIDO")
    admin_client.post("/licencias/crear", data={
        "id_usuario": usuario.id_usuario, "tipo_licencia": TipoLicencia.ESTANDAR,
    })
    admin_client.post("/licencias/crear", data={
        "id_usuario": otro_usuario.id_usuario, "tipo_licencia": TipoLicencia.ESTANDAR,
        "codigo_activacion": "REPETIDO",
    })
    assert LicenciaJuego.query.count() == 1


def test_formulario_editar_licencia(admin_client, usuario):
    licencia = crear_licencia(usuario.id_usuario)
    admin_client.post(f"/licencias/{licencia.id_licencia}/editar", data={
        "id_usuario": usuario.id_usuario, "tipo_licencia": TipoLicencia.PASE_TEMPORADA,
        "estado": EstadoLicencia.SUSPENDIDA, "codigo_activacion": "EDITADO",
    })
    editada = db.session.get(LicenciaJuego, licencia.id_licencia)
    assert (editada.tipo_licencia, editada.estado) == (TipoLicencia.PASE_TEMPORADA, EstadoLicencia.SUSPENDIDA)


def test_formulario_editar_licencia_rechaza_invalidos(admin_client, usuario, otro_usuario):
    crear_licencia(usuario.id_usuario, codigo="ACTIVA-1")
    licencia = crear_licencia(
        otro_usuario.id_usuario, estado=EstadoLicencia.EXPIRADA, codigo="EXP-2"
    )
    url = f"/licencias/{licencia.id_licencia}/editar"
    base = {"tipo_licencia": TipoLicencia.ESTANDAR}
    admin_client.post(url, data={**base, "id_usuario": otro_usuario.id_usuario, "estado": "PERDIDA"})
    admin_client.post(url, data={**base, "id_usuario": usuario.id_usuario, "estado": EstadoLicencia.ACTIVA})
    admin_client.post(url, data={
        **base, "id_usuario": otro_usuario.id_usuario,
        "estado": EstadoLicencia.EXPIRADA, "codigo_activacion": "ACTIVA-1",
    })
    sin_cambios = db.session.get(LicenciaJuego, licencia.id_licencia)
    assert (sin_cambios.estado, sin_cambios.codigo_activacion) == (EstadoLicencia.EXPIRADA, "EXP-2")


def test_formulario_cambiar_estado(admin_client, usuario, otro_usuario):
    licencia = crear_licencia(usuario.id_usuario)
    url = f"/licencias/{licencia.id_licencia}/estado"
    admin_client.post(url, data={"estado": "PERDIDA"})
    admin_client.post(url, data={"estado": EstadoLicencia.SUSPENDIDA})
    assert db.session.get(LicenciaJuego, licencia.id_licencia).estado == EstadoLicencia.SUSPENDIDA


def test_formulario_reactivar_respeta_licencia_activa(admin_client, usuario):
    crear_licencia(usuario.id_usuario, codigo="ACTIVA")
    licencia = crear_licencia(usuario.id_usuario, estado=EstadoLicencia.EXPIRADA, codigo="VIEJA")
    admin_client.post(f"/licencias/{licencia.id_licencia}/estado", data={"estado": EstadoLicencia.ACTIVA})
    assert db.session.get(LicenciaJuego, licencia.id_licencia).estado == EstadoLicencia.EXPIRADA


def test_formulario_eliminar_licencia(admin_client, usuario):
    licencia = crear_licencia(usuario.id_usuario)
    admin_client.post(f"/licencias/{licencia.id_licencia}/eliminar")
    assert LicenciaJuego.query.count() == 0
