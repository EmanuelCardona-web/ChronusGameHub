"""Pruebas del flujo de inicio de sesión, registro y creación de cuentas (Auth0)."""

import pytest
import requests
from authlib.integrations.base_client.errors import OAuthError

from models import db, Usuario
from routes import auth_routes
from tests.conftest import login


class FakeAuth0Client:
    """Sustituye al cliente OAuth de Authlib para no contactar a Auth0."""

    def __init__(self, userinfo=None, error=None):
        self.userinfo = userinfo
        self.error = error
        self.redirect_params = None

    def authorize_redirect(self, redirect_uri, **params):
        if self.error:
            raise self.error
        self.redirect_params = {"redirect_uri": redirect_uri, **params}
        return auth_routes.redirect("https://auth0.test/authorize")

    def authorize_access_token(self):
        if self.error:
            raise self.error
        return {"userinfo": self.userinfo}


class FakeOAuth:
    def __init__(self, client):
        self.auth0 = client

    def create_client(self, name):
        return self.auth0


@pytest.fixture
def auth0(monkeypatch):
    """Permite configurar en cada prueba la respuesta simulada de Auth0."""

    def _configure(userinfo=None, error=None):
        client = FakeAuth0Client(userinfo=userinfo, error=error)
        monkeypatch.setattr(auth_routes, "oauth", FakeOAuth(client))
        return client

    return _configure


PERFIL = {
    "sub": "auth0|abc123",
    "email": "Nuevo@Chronos.test",
    "email_verified": True,
    "nickname": "nuevo jugador",
    "name": "Nuevo Jugador",
}


# ---------------------------------------------------------------------
# Página de acceso, login y registro
# ---------------------------------------------------------------------
def test_pagina_de_acceso_visible_sin_sesion(client):
    resp = client.get("/auth/acceso")
    assert resp.status_code == 200


def test_pagina_de_acceso_redirige_si_ya_hay_sesion(client):
    login(client, id_usuario=1)
    resp = client.get("/auth/acceso")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/dashboard")


def test_login_sin_auth0_configurado_vuelve_a_acceso(client):
    resp = client.get("/auth/login")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/auth/acceso")


def test_login_redirige_al_universal_login(client, auth0):
    fake = auth0()
    resp = client.get("/auth/login")
    assert resp.status_code == 302
    assert resp.headers["Location"] == "https://auth0.test/authorize"
    assert "screen_hint" not in fake.redirect_params


def test_registro_abre_la_pantalla_de_signup(client, auth0):
    fake = auth0()
    client.get("/auth/registro")
    assert fake.redirect_params["screen_hint"] == "signup"


def test_login_maneja_auth0_inaccesible(client, auth0):
    auth0(error=requests.ConnectionError("sin red"))
    resp = client.get("/auth/login")
    assert resp.headers["Location"].endswith("/auth/acceso")


# ---------------------------------------------------------------------
# Callback: creación y vinculación de cuentas
# ---------------------------------------------------------------------
def test_callback_crea_la_cuenta_local_y_pide_completar_perfil(client, auth0):
    auth0(userinfo=PERFIL)
    resp = client.get("/auth/callback?code=x&state=y")

    assert resp.headers["Location"].endswith("/auth/complete-profile")
    usuario = Usuario.query.filter_by(auth0_sub=PERFIL["sub"]).one()
    assert usuario.email == "nuevo@chronos.test"
    assert usuario.username == "nuevo_jugador"
    with client.session_transaction() as sess:
        assert sess["user"]["id_usuario"] == usuario.id_usuario
        assert sess["user"]["email_verified"] is True


def test_callback_de_usuario_con_perfil_completo_va_al_dashboard(client, auth0):
    db.session.add(Usuario(
        username="veterano", email="veterano@chronos.test", auth0_sub="auth0|vet",
        tipo_documento="C.C", numero_documento="123456",
    ))
    db.session.commit()
    auth0(userinfo={"sub": "auth0|vet", "email": "veterano@chronos.test"})
    with client.session_transaction() as sess:
        sess["next_url"] = "/administraciones/usuarios"

    resp = client.get("/auth/callback")
    assert resp.headers["Location"].endswith("/administraciones/usuarios")


def test_callback_con_error_de_auth0(client, auth0):
    auth0()
    resp = client.get("/auth/callback?error=access_denied&error_description=denegado")
    assert resp.headers["Location"].endswith("/auth/acceso")


def test_callback_con_state_invalido(client, auth0):
    auth0(error=OAuthError(error="mismatching_state"))
    resp = client.get("/auth/callback")
    assert resp.headers["Location"].endswith("/auth/acceso")
    assert Usuario.query.count() == 0


def test_callback_sin_perfil_valido(client, auth0):
    auth0(userinfo={})
    resp = client.get("/auth/callback")
    assert resp.headers["Location"].endswith("/auth/acceso")


def test_callback_rechaza_correo_de_otra_cuenta_sin_verificar(client, auth0):
    db.session.add(Usuario(username="original", email="nuevo@chronos.test"))
    db.session.commit()
    auth0(userinfo={**PERFIL, "email_verified": False})

    resp = client.get("/auth/callback")
    assert resp.headers["Location"].endswith("/auth/acceso")
    assert Usuario.query.filter_by(auth0_sub=PERFIL["sub"]).first() is None


def test_sync_vincula_cuenta_existente_con_correo_verificado(app):
    existente = Usuario(username="original", email="nuevo@chronos.test")
    db.session.add(existente)
    db.session.commit()

    usuario = auth_routes._sync_local_user(PERFIL)
    assert usuario.id_usuario == existente.id_usuario
    assert usuario.auth0_sub == PERFIL["sub"]


def test_sync_crea_correo_tecnico_si_auth0_no_lo_entrega(app):
    usuario = auth_routes._sync_local_user({"sub": "github|42"})
    assert usuario.email == "github42@sin-email.chronos"
    assert usuario.username == "jugador"


def test_username_unico_agrega_sufijo(app):
    db.session.add(Usuario(username="jugador", email="a@chronos.test"))
    db.session.add(Usuario(username="jugador_2", email="b@chronos.test"))
    db.session.commit()
    assert auth_routes._unique_username("jugador") == "jugador_3"


@pytest.mark.parametrize("url, esperado", [
    ("/dashboard", "/dashboard"),
    ("//malicioso.com", None),
    ("https://malicioso.com", None),
    ("/\\malicioso.com", None),
    (None, None),
])
def test_safe_next_url_evita_redirecciones_abiertas(url, esperado):
    assert auth_routes._safe_next_url(url) == esperado


# ---------------------------------------------------------------------
# Completar perfil (post-registro)
# ---------------------------------------------------------------------
@pytest.fixture
def cliente_registrado(client, usuario):
    usuario.auth0_sub = "auth0|registrado"
    db.session.commit()
    login(client, id_usuario=usuario.id_usuario)
    return client


def test_completar_perfil_muestra_formulario(cliente_registrado):
    assert cliente_registrado.get("/auth/complete-profile").status_code == 200


def test_completar_perfil_requiere_sesion(client):
    resp = client.get("/auth/complete-profile")
    assert resp.headers["Location"].endswith("/auth/acceso")


@pytest.mark.parametrize("datos", [
    {"tipo_documento": "PAS", "numero_documento": "123456"},
    {"tipo_documento": "C.C", "numero_documento": "12ab"},
])
def test_completar_perfil_valida_los_datos(cliente_registrado, usuario, datos):
    resp = cliente_registrado.post("/auth/complete-profile", data=datos)
    assert resp.headers["Location"].endswith("/auth/complete-profile")
    assert db.session.get(Usuario, usuario.id_usuario).numero_documento is None


def test_completar_perfil_guarda_y_sincroniza_con_auth0(cliente_registrado, usuario, monkeypatch):
    llamadas = []
    monkeypatch.setattr(
        auth_routes, "_sync_user_metadata_auth0", lambda *args: llamadas.append(args)
    )
    resp = cliente_registrado.post(
        "/auth/complete-profile", data={"tipo_documento": "T.I", "numero_documento": "1234567"}
    )
    assert resp.headers["Location"].endswith("/dashboard")
    assert llamadas == [("auth0|registrado", "T.I", "1234567")]
    assert db.session.get(Usuario, usuario.id_usuario).tipo_documento == "T.I"


def test_completar_perfil_guarda_aunque_falle_auth0(cliente_registrado, usuario):
    # Sin credenciales de la Management API la sincronización falla de forma controlada.
    resp = cliente_registrado.post(
        "/auth/complete-profile", data={"tipo_documento": "C.C", "numero_documento": "99887766"}
    )
    assert resp.headers["Location"].endswith("/dashboard")
    assert db.session.get(Usuario, usuario.id_usuario).numero_documento == "99887766"


# ---------------------------------------------------------------------
# Management API de Auth0
# ---------------------------------------------------------------------
class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self.payload


def test_management_token_se_cachea(app, monkeypatch):
    app.config.update(AUTH0_DOMAIN="tenant.auth0.test", AUTH0_MGMT_CLIENT_ID="id")
    monkeypatch.setitem(auth_routes._mgmt_token_cache, "token", None)
    monkeypatch.setitem(auth_routes._mgmt_token_cache, "expires_at", 0)
    peticiones = []

    def fake_post(url, **kwargs):
        peticiones.append(url)
        return FakeResponse({"access_token": "tok-1", "expires_in": 3600})

    monkeypatch.setattr(auth_routes.requests, "post", fake_post)
    assert auth_routes._get_management_token() == "tok-1"
    assert auth_routes._get_management_token() == "tok-1"
    assert peticiones == ["https://tenant.auth0.test/oauth/token"]


def test_sync_user_metadata_envia_patch(app, monkeypatch):
    app.config.update(AUTH0_DOMAIN="tenant.auth0.test", AUTH0_MGMT_CLIENT_ID="id")
    monkeypatch.setattr(auth_routes, "_get_management_token", lambda: "tok")
    enviado = {}

    def fake_patch(url, headers, json, timeout):
        enviado.update(url=url, headers=headers, json=json)
        return FakeResponse({"ok": True})

    monkeypatch.setattr(auth_routes.requests, "patch", fake_patch)
    auth_routes._sync_user_metadata_auth0("auth0|a b", "C.C", "123456")

    assert enviado["url"] == "https://tenant.auth0.test/api/v2/users/auth0%7Ca%20b"
    assert enviado["headers"]["Authorization"] == "Bearer tok"
    assert enviado["json"]["user_metadata"]["numero_documento"] == "123456"


# ---------------------------------------------------------------------
# Logout
# ---------------------------------------------------------------------
def test_logout_sin_auth0_limpia_sesion(client):
    login(client, id_usuario=1)
    resp = client.post("/auth/logout")
    assert resp.headers["Location"].endswith("/")
    with client.session_transaction() as sess:
        assert "user" not in sess


def test_logout_con_auth0_redirige_al_logout_federado(app, client):
    app.config.update(AUTH0_DOMAIN="tenant.auth0.test", AUTH0_CLIENT_ID="cliente")
    resp = client.post("/auth/logout")
    assert resp.headers["Location"].startswith("https://tenant.auth0.test/v2/logout?")
    assert "client_id=cliente" in resp.headers["Location"]
