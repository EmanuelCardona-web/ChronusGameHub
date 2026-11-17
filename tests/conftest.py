"""
conftest.py
-----------
Fixtures compartidas por las pruebas unitarias.

La configuración se fija con variables de entorno ANTES de importar la
aplicación, porque `config.Config` las lee al importarse. Las pruebas usan
SQLite en memoria y no dependen de Supabase ni de Auth0.
"""

import os

os.environ["SECRET_KEY"] = "clave-solo-para-pruebas"
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
for _var in (
    "AUTH0_DOMAIN", "AUTH0_CLIENT_ID", "AUTH0_CLIENT_SECRET",
    "AUTH0_AUDIENCE", "AUTH0_MGMT_CLIENT_ID", "AUTH0_MGMT_CLIENT_SECRET",
    "ADMIN_EMAILS",
):
    os.environ[_var] = ""

import pytest  # noqa: E402

from app import app as flask_app  # noqa: E402
from models import db, Usuario, LicenciaJuego, EstadoLicencia, TipoLicencia  # noqa: E402

ADMIN = {"id_usuario": 1, "name": "admin", "email": "admin@chronos.test", "roles": ["admin"]}


@pytest.fixture
def app():
    flask_app.config.update(
        TESTING=True,
        WTF_CSRF_ENABLED=False,
        SESSION_COOKIE_SECURE=False,
        AUTH0_DOMAIN=None,
        ADMIN_EMAILS=[],
    )
    with flask_app.app_context():
        db.drop_all()
        db.create_all()
        yield flask_app
        db.session.remove()


@pytest.fixture
def client(app):
    return app.test_client()


def login(client, **user):
    """Abre una sesión simulada, igual a la que deja el callback de Auth0."""
    with client.session_transaction() as sess:
        sess["user"] = {"roles": [], **user}


@pytest.fixture
def admin_client(client):
    login(client, **ADMIN)
    return client


@pytest.fixture
def usuario(app):
    u = Usuario(username="jugador1", email="jugador1@chronos.test")
    db.session.add(u)
    db.session.commit()
    return u


def crear_licencia(id_usuario, estado=EstadoLicencia.ACTIVA, codigo="COD-1"):
    licencia = LicenciaJuego(
        id_usuario=id_usuario,
        tipo_licencia=TipoLicencia.ESTANDAR,
        codigo_activacion=codigo,
        estado=estado,
    )
    db.session.add(licencia)
    db.session.commit()
    return licencia
