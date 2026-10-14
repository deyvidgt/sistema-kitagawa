# -*- coding: utf-8 -*-
"""Saúde do sistema: modo nuvem, versão do schema, tabelas legais do banco,
módulos de estoque e alertas na Página Inicial."""
from unittest.mock import patch

import pytest


def test_na_nuvem_arquivo_local_nao_conta(tmp_path):
    from utils import health
    with patch.object(health, "_nuvem", return_value=True), \
         patch("utils.health.Config") as cfg:
        cfg.db.get_db_path.return_value = tmp_path / "nao_existe.db"
        assert health.check_banco_existe()["status"] == "ok"
        assert "Turso" in health.check_banco_existe()["mensagem"]
        assert health.check_db_size()["status"] == "ok"
        assert health.check_wal_size()["status"] == "ok"


def test_versao_schema_atrasada_e_em_dia():
    from utils import health

    class _Conn:
        def __init__(self, versoes):
            self.versoes = versoes

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def execute(self, sql):
            class _C:
                def fetchall(_s):
                    return [(v,) for v in self.versoes]
            return _C()

    with patch("utils.db.get_connection", return_value=_Conn(["4.9", "4.10"])), \
         patch.object(health.Config.db, "MIGRATION_VERSION", "4.16"):
        r = health.check_versao_schema()
    assert r["status"] == "warning" and "4.10" in r["mensagem"]

    with patch("utils.db.get_connection", return_value=_Conn(["4.9", "4.16"])), \
         patch.object(health.Config.db, "MIGRATION_VERSION", "4.16"):
        assert health.check_versao_schema()["status"] == "ok"


def test_tabelas_legais_salvas_no_banco_tem_prioridade(tmp_path):
    from utils.health import check_tabelas_legais
    salvas = {"inss": {"faixas": [1, 2, 3, 4]}, "irrf": {"faixas": [1, 2, 3, 4, 5]}}
    with patch("utils.db_config.get_json_config", return_value=salvas), \
         patch("config.Config") as cfg:
        cfg.paths.ROOT_DIR = tmp_path  # sem arquivo: vale o que está no banco
        r = check_tabelas_legais()
    assert r["status"] == "ok" and "banco" in r["mensagem"] and "4 faixas" in r["mensagem"]


def test_modulos_estoque_um_por_modulo_e_falha_nao_derruba():
    from utils import health

    def _sobre(nome, banco):
        return lambda: {"modulo": nome, "versao": "1", "data": "", "banco": banco}

    class _Mec:
        sobre = staticmethod(_sobre("🔧 Peças", "Turso (nuvem, banco próprio)"))
        resumo_alertas = staticmethod(lambda: {"em_falta": 0, "repor": 0})

    class _Ins:
        sobre = staticmethod(_sobre("🌱 Insumos", "PostgreSQL / Supabase (x)"))

        @staticmethod
        def resumo_alertas():
            raise ConnectionError("fora do ar")

    class _Abs:
        sobre = staticmethod(_sobre("⛽ Abastecimento", "não configurado"))
        log_importacoes = staticmethod(lambda: None)

    mods = {"modulos.mecanica.integracao": _Mec, "modulos.insumos.integracao": _Ins,
            "modulos.abastecimento.integracao": _Abs}
    with patch("importlib.import_module", side_effect=mods.__getitem__), \
         patch.object(health, "_nuvem", return_value=True):
        checks = health.verificar_modulos_estoque()
    status = {c["nome"]: c["status"] for c in checks}
    assert status == {"🔧 Peças": "ok", "🌱 Insumos": "error", "⛽ Abastecimento": "warning"}


def test_modulo_em_arquivo_local_na_nuvem_avisa():
    from utils import health

    class _Mec:
        sobre = staticmethod(lambda: {"modulo": "🔧 Peças", "versao": "1", "data": "",
                                      "banco": "SQLite local (arquivo)"})
        resumo_alertas = staticmethod(lambda: {})

    with patch("importlib.import_module", return_value=_Mec), \
         patch.object(health, "_nuvem", return_value=True):
        assert health._check_modulo("modulos.mecanica.integracao", "resumo_alertas")["status"] == "warning"
    with patch("importlib.import_module", return_value=_Mec), \
         patch.object(health, "_nuvem", return_value=False):
        assert health._check_modulo("modulos.mecanica.integracao", "resumo_alertas")["status"] == "ok"


@pytest.fixture
def sem_cache_de_alertas(monkeypatch):
    from utils import health
    monkeypatch.setitem(health._cache_alertas, "quando", 0.0)
    monkeypatch.setitem(health._cache_alertas, "alertas", [])


def test_health_para_alertas_usa_o_nome_do_check(sem_cache_de_alertas):
    from utils import health
    saude = {"status": "error", "checks": [
        {"nome": "Espaço em disco", "status": "error", "mensagem": "0.1 GB livres"},
        {"nome": "Dependências", "status": "error", "mensagem": "x"},  # não vira alerta
        {"nome": "Arquivo WAL", "status": "ok", "mensagem": "ok"},
    ]}
    with patch.object(health, "verificar_saude_sistema", return_value=saude),          patch.object(health, "verificar_modulos_estoque", return_value=[]),          patch.object(health, "_nuvem", return_value=False):
        alertas = health.health_para_alertas()
    assert len(alertas) == 1
    assert alertas[0].severidade == "CRÍTICA" and "disco" in alertas[0].mensagem.lower()
    assert alertas[0].tipo == "SISTEMA" and alertas[0].funcionario == "Espaço em disco"


def test_alertas_de_modulos_e_backup_so_na_nuvem(sem_cache_de_alertas):
    from utils import health
    saude = {"checks": [{"nome": "Backup recente", "status": "warning", "mensagem": "há 30h"}]}
    modulos = [{"nome": "🔧 Estoque de Peças", "status": "error", "mensagem": "Turso — sem conexão: timeout"},
               {"nome": "⛽ Abastecimento", "status": "warning", "mensagem": "Banco não configurado nos Secrets"},
               {"nome": "🌱 Insumos Agrícolas", "status": "ok", "mensagem": "conectado"}]
    with patch.object(health, "verificar_saude_sistema", return_value=saude),          patch.object(health, "verificar_modulos_estoque", return_value=modulos),          patch.object(health, "_nuvem", return_value=False):
        local = health.health_para_alertas()
    assert [a.funcionario for a in local] == ["Estoque de Peças"]  # backup local: verificar_backup cuida

    health._cache_alertas["quando"] = 0.0
    with patch.object(health, "verificar_saude_sistema", return_value=saude),          patch.object(health, "verificar_modulos_estoque", return_value=modulos),          patch.object(health, "_nuvem", return_value=True):
        nuvem = health.health_para_alertas()
    assert sorted(a.funcionario for a in nuvem) == ["Backup recente", "Estoque de Peças"]


def test_alertas_de_saude_ficam_em_cache(sem_cache_de_alertas):
    from utils import health
    chamadas = []
    with patch.object(health, "verificar_saude_sistema",
                      side_effect=lambda: chamadas.append(1) or {"checks": []}),          patch.object(health, "verificar_modulos_estoque", return_value=[]):
        health.health_para_alertas()
        health.health_para_alertas()
    assert len(chamadas) == 1


def test_central_de_alertas_inclui_a_saude_e_leva_a_tela(monkeypatch):
    from utils import dashboard_alertas as da
    from utils import health
    alerta = da.AlertaRH("SISTEMA", "CRÍTICA", "Espaço em disco", "Disco cheio")
    monkeypatch.setattr(health, "health_para_alertas", lambda: [alerta])
    for nome in [n for n in dir(da.GeradorAlertasRH) if n.startswith("verificar_")]:
        monkeypatch.setattr(da.GeradorAlertasRH, nome, lambda self, *a, **k: 0)
    assert alerta in da.GeradorAlertasRH().gerar_todos_alertas()
    assert da.destino_alerta(alerta) == "Saúde do Sistema"


def test_backup_local_nao_avisa_na_nuvem(monkeypatch):
    from utils import dashboard_alertas as da
    from utils import health
    monkeypatch.setattr(health, "_nuvem", lambda: True)
    g = da.GeradorAlertasRH()
    g.alertas = []
    assert g.verificar_backup() == 0 and g.alertas == []
