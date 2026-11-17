"""Pruebas del productor de eventos de auditoría hacia Kafka (sin broker real)."""

import importlib
import json
import sys

import kafka
import pytest


class FakeProducer:
    def __init__(self, **config):
        self.config = config
        self.enviados = []

    def send(self, topic, value):
        self.enviados.append((topic, value))
        return "future"


def _importar(monkeypatch, producer_cls):
    """Importa kafka_producer con un KafkaProducer simulado."""
    monkeypatch.setattr(kafka, "KafkaProducer", producer_cls)
    monkeypatch.delitem(sys.modules, "kafka_producer", raising=False)
    return importlib.import_module("kafka_producer")


def test_productor_se_conecta_al_broker_local(monkeypatch):
    modulo = _importar(monkeypatch, FakeProducer)
    assert modulo.producer.config["bootstrap_servers"] == ["localhost:9092"]
    serializar = modulo.producer.config["value_serializer"]
    assert json.loads(serializar({"accion": "crear"})) == {"accion": "crear"}


def test_envia_evento_de_auditoria_al_topico(monkeypatch):
    modulo = _importar(monkeypatch, FakeProducer)
    resultado = modulo.send_audit_log("usuarios", "crear_usuario", {"username": "nuevo"})
    assert resultado == "future"
    assert modulo.producer.enviados == [(
        "app-logs",
        {"process_name": "usuarios", "action": "crear_usuario", "details": {"username": "nuevo"}},
    )]


def test_sin_broker_disponible_no_envia(monkeypatch, capsys):
    def sin_broker(**config):
        raise kafka.errors.NoBrokersAvailable()

    modulo = _importar(monkeypatch, sin_broker)
    assert modulo.producer is None
    assert modulo.send_audit_log("usuarios", "eliminar_usuario", "id=1") is None
    assert "Error al conectar con Kafka" in capsys.readouterr().out
