"""Pruebas de las vistas generales y los manejadores de error de la aplicación."""

from urllib.parse import parse_qs, urlparse

from werkzeug.middleware.proxy_fix import ProxyFix

from app import create_app
from config import Config
from models import db, EstadoLicencia
from tests.conftest import crear_licencia, login


def test_sin_proxy_no_confia_en_cabeceras_reenviadas(app):
    assert not isinstance(app.wsgi_app, ProxyFix)


def test_detras_de_proxy_genera_urls_https(monkeypatch):
    monkeypatch.setattr(Config, "BEHIND_PROXY", True)
    app_proxy = create_app()
    assert isinstance(app_proxy.wsgi_app, ProxyFix)

    app_proxy.config.update(
        TESTING=True,
        WTF_CSRF_ENABLED=False,
        AUTH0_DOMAIN="tenant.auth0.test",
        AUTH0_CLIENT_ID="cliente",
    )

    resp = app_proxy.test_client().post(
        "/auth/logout",
        headers={"X-Forwarded-Proto": "https", "X-Forwarded-Host": "chronos.onrender.com"},
    )
    return_to = parse_qs(urlparse(resp.headers["Location"]).query)["returnTo"][0]
    assert return_to == "https://chronos.onrender.com/"


def test_inicio_publico(client):
    assert client.get("/").status_code == 200


def test_inicio_con_sesion_redirige_al_dashboard(client):
    login(client, id_usuario=1)
    assert client.get("/").headers["Location"].endswith("/dashboard")


def test_dashboard_de_jugador(client, usuario):
    login(client, id_usuario=usuario.id_usuario)
    resp = client.get("/dashboard")
    assert resp.status_code == 200
    assert b"jugador1" in resp.data


def test_dashboard_de_admin_con_estadisticas(client, usuario):
    crear_licencia(usuario.id_usuario)
    crear_licencia(usuario.id_usuario, estado=EstadoLicencia.EXPIRADA, codigo="COD-2")
    login(client, id_usuario=usuario.id_usuario, roles=["admin"])
    assert client.get("/dashboard").status_code == 200


def test_dashboard_de_cuenta_eliminada_cierra_el_acceso(client):
    login(client, id_usuario=999)
    assert client.get("/dashboard").headers["Location"].endswith("/auth/acceso")


def test_404_en_api_responde_json(client):
    resp = client.get("/api/no-existe")
    assert resp.status_code == 404
    assert resp.get_json() == {"error": "Recurso no encontrado."}


def test_404_en_vistas_responde_html(client):
    resp = client.get("/no-existe")
    assert resp.status_code == 404
    assert resp.content_type.startswith("text/html")


def _fallar():
    raise RuntimeError("fallo simulado")


def test_500_en_vistas_hace_rollback_y_responde_html(app, client, monkeypatch):
    app.config["PROPAGATE_EXCEPTIONS"] = False
    monkeypatch.setitem(app.view_functions, "index", _fallar)
    resp = client.get("/")
    assert resp.status_code == 500
    assert resp.content_type.startswith("text/html")


def test_500_en_api_responde_json(app, admin_client, monkeypatch):
    app.config["PROPAGATE_EXCEPTIONS"] = False
    monkeypatch.setitem(app.view_functions, "users.api_list_usuarios", _fallar)
    resp = admin_client.get("/api/usuarios")
    assert resp.status_code == 500
    assert resp.get_json() == {"error": "Error interno del servidor."}
    db.session.rollback()
