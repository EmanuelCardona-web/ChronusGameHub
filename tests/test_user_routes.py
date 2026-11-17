"""Pruebas del CRUD de usuarios (API JSON y formularios del panel)."""

import pytest

from models import db, Usuario


# ---------------------------------------------------------------------
# API JSON
# ---------------------------------------------------------------------
def test_listar_y_consultar_usuarios(admin_client, usuario):
    lista = admin_client.get("/api/usuarios").get_json()
    assert [u["username"] for u in lista] == ["jugador1"]

    detalle = admin_client.get(f"/api/usuarios/{usuario.id_usuario}")
    assert detalle.get_json()["email"] == "jugador1@chronos.test"
    assert admin_client.get("/api/usuarios/999").status_code == 404


def test_crear_usuario(admin_client):
    resp = admin_client.post("/api/usuarios", json={
        "username": "nuevo", "email": "nuevo@chronos.test",
        "tipo_documento": "C.C", "numero_documento": "123456",
    })
    assert resp.status_code == 201
    assert resp.get_json()["tipo_documento"] == "C.C"


@pytest.mark.parametrize("datos", [
    {"email": "sin-username@chronos.test"},
    {"username": "x", "email": "x@chronos.test", "tipo_documento": "PAS"},
])
def test_crear_usuario_valida_datos(admin_client, datos):
    assert admin_client.post("/api/usuarios", json=datos).status_code == 400


def test_crear_usuario_duplicado(admin_client, usuario):
    resp = admin_client.post(
        "/api/usuarios", json={"username": "jugador1", "email": "otro@chronos.test"}
    )
    assert resp.status_code == 409


def test_actualizar_usuario(admin_client, usuario):
    resp = admin_client.patch(
        f"/api/usuarios/{usuario.id_usuario}",
        json={"puntos_totales": 50, "tipo_documento": ""},
    )
    assert resp.status_code == 200
    assert resp.get_json()["puntos_totales"] == 50
    assert resp.get_json()["tipo_documento"] is None


def test_actualizar_usuario_valida_y_detecta_duplicados(admin_client, usuario):
    db.session.add(Usuario(username="otro", email="otro@chronos.test"))
    db.session.commit()
    url = f"/api/usuarios/{usuario.id_usuario}"
    assert admin_client.put(url, json={"tipo_documento": "PAS"}).status_code == 400
    assert admin_client.put(url, json={"email": "otro@chronos.test"}).status_code == 409


def test_eliminar_usuario(admin_client, usuario):
    resp = admin_client.delete(f"/api/usuarios/{usuario.id_usuario}")
    assert resp.get_json()["id_usuario"] == usuario.id_usuario
    assert Usuario.query.count() == 0


# ---------------------------------------------------------------------
# Formularios del panel de administración
# ---------------------------------------------------------------------
def test_panel_de_usuarios(admin_client, usuario):
    resp = admin_client.get("/administraciones/usuarios")
    assert resp.status_code == 200
    assert b"jugador1" in resp.data


def test_formulario_crear_usuario(admin_client):
    admin_client.post("/usuarios/crear", data={
        "username": "web", "email": "web@chronos.test", "puntos_totales": "10",
    })
    assert Usuario.query.filter_by(username="web").one().puntos_totales == 10


def test_formulario_crear_usuario_rechaza_invalidos(admin_client, usuario):
    admin_client.post("/usuarios/crear", data={
        "username": "x", "email": "x@chronos.test", "tipo_documento": "PAS",
    })
    admin_client.post("/usuarios/crear", data={"username": "jugador1", "email": "z@chronos.test"})
    assert Usuario.query.count() == 1


def test_formulario_editar_usuario(admin_client, usuario):
    url = f"/usuarios/{usuario.id_usuario}/editar"
    admin_client.post(url, data={"username": "renombrado", "tipo_documento": "T.I"})
    assert db.session.get(Usuario, usuario.id_usuario).username == "renombrado"

    resp = admin_client.post(url, data={"tipo_documento": "PAS"})
    assert resp.headers["Location"].endswith("/administraciones/usuarios")


def test_formulario_editar_usuario_duplicado(admin_client, usuario):
    db.session.add(Usuario(username="otro", email="otro@chronos.test"))
    db.session.commit()
    admin_client.post(f"/usuarios/{usuario.id_usuario}/editar", data={"username": "otro"})
    assert db.session.get(Usuario, usuario.id_usuario).username == "jugador1"


def test_formulario_eliminar_usuario(admin_client, usuario):
    admin_client.post(f"/usuarios/{usuario.id_usuario}/eliminar")
    assert Usuario.query.count() == 0
