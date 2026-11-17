"""Pruebas de la capa de seguridad: CSRF, autorización y cabeceras HTTP."""

from flask import g

from security import _content_security_policy, is_admin
from tests.conftest import login


def test_cabeceras_de_seguridad_presentes(client):
    resp = client.get("/")
    assert resp.headers["X-Frame-Options"] == "DENY"
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert "frame-ancestors 'none'" in resp.headers["Content-Security-Policy"]
    assert "Strict-Transport-Security" not in resp.headers


def test_hsts_solo_con_cookies_seguras(app, client):
    app.config["SESSION_COOKIE_SECURE"] = True
    resp = client.get("/")
    assert resp.headers["Strict-Transport-Security"].startswith("max-age=31536000")


def test_paginas_con_sesion_no_se_cachean(admin_client):
    resp = admin_client.get("/api/usuarios")
    assert resp.headers["Cache-Control"] == "no-store"


def test_csp_permite_logout_hacia_auth0():
    csp = _content_security_policy("tenant.auth0.test")
    assert "form-action 'self' https://tenant.auth0.test" in csp
    assert "form-action 'self';" in _content_security_policy(None)


def test_csrf_rechaza_peticiones_sin_token(app, admin_client):
    app.config["WTF_CSRF_ENABLED"] = True
    resp = admin_client.post("/api/usuarios", json={"username": "x", "email": "x@x.test"})
    assert resp.status_code == 400
    assert resp.get_json() == {"error": "Token CSRF inválido o ausente."}


def test_csrf_en_formulario_vuelve_a_la_pagina_de_origen(app, admin_client):
    app.config["WTF_CSRF_ENABLED"] = True
    resp = admin_client.post(
        "/usuarios/crear", headers={"Referer": "http://localhost/administraciones/usuarios"}
    )
    assert resp.headers["Location"] == "http://localhost/administraciones/usuarios"


def test_csrf_ignora_referer_externo(app, admin_client):
    app.config["WTF_CSRF_ENABLED"] = True
    resp = admin_client.post("/usuarios/crear", headers={"Referer": "https://malicioso.test/"})
    assert resp.headers["Location"] == "/"


def test_api_sin_sesion_responde_401(client):
    resp = client.get("/api/usuarios")
    assert resp.status_code == 401
    assert resp.get_json()["error"] == "Autenticación requerida."


def test_vista_sin_sesion_redirige_y_recuerda_destino(client):
    resp = client.get("/administraciones/usuarios")
    assert resp.headers["Location"].endswith("/auth/acceso")
    with client.session_transaction() as sess:
        assert sess["next_url"] == "/administraciones/usuarios?"


def test_api_sin_rol_admin_responde_403(client):
    login(client, id_usuario=5, roles=["jugador"])
    resp = client.get("/api/licencias")
    assert resp.status_code == 403


def test_vista_sin_rol_admin_redirige_al_dashboard(client):
    login(client, id_usuario=5)
    resp = client.get("/administraciones/licencias")
    assert resp.headers["Location"].endswith("/dashboard")


def test_admin_por_correo_verificado(app):
    app.config["ADMIN_EMAILS"] = ["jefe@chronos.test"]
    with app.test_request_context():
        g.user = {"email": "Jefe@Chronos.test", "email_verified": True}
        assert is_admin() is True
        g.user = {"email": "jefe@chronos.test", "email_verified": False}
        assert is_admin() is False
        g.user = None
        assert is_admin() is False
