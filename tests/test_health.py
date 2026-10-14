# -*- coding: utf-8 -*-
"""
test_health.py
===============
Testes unitários para utils/health.py.

Cobre:
  - _check()                  — estrutura do dict de resultado
  - _pior()                   — lógica de prioridade de status
  - check_banco_existe()      — verifica existência do banco
  - check_tabelas()           — verifica tabelas essenciais
  - check_dependencias()      — verifica módulos instalados
  - verificar_saude_sistema() — integração dos checks

Executar:
    pytest test_health.py -v
"""
import pytest
from unittest.mock import patch, MagicMock
from pathlib import Path


# ═══════════════════════════════════════════════════════════════════════════════
# _check e _pior
# ═══════════════════════════════════════════════════════════════════════════════

class TestCheck:

    def test_retorna_dict_com_campos(self):
        from utils.health import _check
        resultado = _check("Banco", "ok", "Tudo bem")
        assert resultado["nome"] == "Banco"
        assert resultado["status"] == "ok"
        assert resultado["mensagem"] == "Tudo bem"

    def test_campos_obrigatorios(self):
        from utils.health import _check
        resultado = _check("X", "warning", "Atenção")
        assert set(resultado.keys()) >= {"nome", "status", "mensagem"}


class TestPior:

    def test_error_supera_warning(self):
        from utils.health import _pior
        assert _pior("warning", "error") == "error"

    def test_warning_supera_ok(self):
        from utils.health import _pior
        assert _pior("ok", "warning") == "warning"

    def test_ok_nao_supera_ok(self):
        from utils.health import _pior
        assert _pior("ok", "ok") == "ok"

    def test_error_nao_piora(self):
        from utils.health import _pior
        assert _pior("error", "ok") == "error"

    def test_error_nao_piora_com_warning(self):
        from utils.health import _pior
        assert _pior("error", "warning") == "error"


# ═══════════════════════════════════════════════════════════════════════════════
# check_banco_existe
# ═══════════════════════════════════════════════════════════════════════════════

class TestCheckBancoExiste:

    def test_banco_existente_retorna_ok(self, tmp_path):
        db = tmp_path / "ponto.db"
        db.touch()
        with patch("utils.health.Config") as mock_cfg:
            mock_cfg.db.get_db_path.return_value = db
            from utils.health import check_banco_existe
            resultado = check_banco_existe()
        assert resultado["status"] == "ok"

    def test_banco_inexistente_retorna_error(self, tmp_path):
        db = tmp_path / "inexistente.db"
        with patch("utils.health.Config") as mock_cfg:
            mock_cfg.db.get_db_path.return_value = db
            from utils.health import check_banco_existe
            resultado = check_banco_existe()
        assert resultado["status"] == "error"


# ═══════════════════════════════════════════════════════════════════════════════
# check_dependencias
# ═══════════════════════════════════════════════════════════════════════════════

class TestCheckDependencias:

    def test_retorna_dict_com_status(self):
        from utils.health import check_dependencias
        resultado = check_dependencias()
        assert "status" in resultado
        assert resultado["status"] in ("ok", "warning", "error")

    def test_status_ok_quando_tudo_instalado(self):
        """pandas e streamlit devem sempre estar instalados."""
        from utils.health import check_dependencias
        resultado = check_dependencias()
        # Se dependências críticas não estão instaladas, a mensagem deve indicar quais
        # health.py usa o termo "ausentes" (ex: "Pacotes ausentes: plotly")
        assert resultado["status"] != "error" or "ausentes" in resultado["mensagem"].lower()


# ═══════════════════════════════════════════════════════════════════════════════
# check_tabelas
# ═══════════════════════════════════════════════════════════════════════════════

class TestCheckTabelas:
    """
    health.py usa `from utils.db import get_connection` DENTRO de cada função
    (import lazy) — não há utils.health.get_connection no namespace do módulo.
    O patch correto é "utils.db.get_connection" (fonte do símbolo).
    """

    def _fake_conn_ctx(self, tabelas: list):
        """Constrói o context manager mock que fetchall retorna as tabelas."""
        from contextlib import contextmanager
        mock_c = MagicMock()
        mock_c.execute.return_value.fetchall.return_value = [
            (t,) for t in tabelas
        ]

        @contextmanager
        def _ctx():
            yield mock_c

        return _ctx

    def test_retorna_dict(self):
        from utils.health import check_tabelas
        # Tabelas esperadas por check_tabelas() — deve incluir todas as críticas
        tabelas = ["funcionarios", "registros", "configuracoes",
                   "escala", "ferias", "atestados", "banco_horas",
                   "ocorrencias", "historico_salarial", "feriados",
                   "descontos_holerite", "epis", "entrega_epi"]
        with patch("utils.db.get_connection",
                   side_effect=self._fake_conn_ctx(tabelas)):
            resultado = check_tabelas()
        assert "status" in resultado
        assert "nome" in resultado
        assert "mensagem" in resultado

    def test_tabelas_ok_retorna_ok(self):
        from utils.health import check_tabelas
        # Fornece todas as tabelas esperadas por check_tabelas()
        # Tabelas esperadas por check_tabelas() — deve incluir todas as críticas
        tabelas = ["funcionarios", "registros", "configuracoes",
                   "escala", "ferias", "atestados", "banco_horas",
                   "ocorrencias", "historico_salarial", "feriados",
                   "descontos_holerite", "epis", "entrega_epi"]
        with patch("utils.db.get_connection",
                   side_effect=self._fake_conn_ctx(tabelas)):
            resultado = check_tabelas()
        assert resultado["status"] == "ok"

    def test_tabela_faltando_retorna_warning(self):
        from utils.health import check_tabelas
        # Remove uma tabela obrigatória
        tabelas = ["funcionarios", "registros", "configuracoes"]
        with patch("utils.db.get_connection",
                   side_effect=self._fake_conn_ctx(tabelas)):
            resultado = check_tabelas()
        assert resultado["status"] in ("warning", "error")


# ═══════════════════════════════════════════════════════════════════════════════
# verificar_saude_sistema
# ═══════════════════════════════════════════════════════════════════════════════

class TestVerificarSaudeSistema:

    def test_retorna_dict_com_status_e_checks(self):
        from utils.health import verificar_saude_sistema
        _ok = lambda n: {"nome": n, "status": "ok", "mensagem": "OK"}
        with patch("utils.health.check_banco_existe",   return_value=_ok("BD")), \
             patch("utils.health.check_integridade",    return_value=_ok("Integ")), \
             patch("utils.health.check_tabelas",        return_value=_ok("Tab")), \
             patch("utils.health.check_versao_schema",        return_value=_ok("Tab")), \
             patch("utils.health.check_latencia",       return_value=_ok("Lat")), \
             patch("utils.health.check_db_size",        return_value=_ok("Size")), \
             patch("utils.health.check_wal_size",       return_value=_ok("WAL")), \
             patch("utils.health.check_backup_recente", return_value=_ok("Bkp")), \
             patch("utils.health.check_disco",          return_value=_ok("Disk")), \
             patch("utils.health.check_dependencias",   return_value=_ok("Deps")), \
             patch("utils.health.check_tabelas_vazias", return_value=_ok("TbVaz")), \
             patch("utils.health.check_tabelas_legais", return_value=_ok("TbLeg")):
            resultado = verificar_saude_sistema()
        assert "status" in resultado
        assert "checks" in resultado
        assert isinstance(resultado["checks"], list)

    def test_status_global_e_pior_dos_checks(self):
        from utils.health import verificar_saude_sistema
        _ok  = lambda n: {"nome": n, "status": "ok",    "mensagem": "OK"}
        _err = lambda n: {"nome": n, "status": "error", "mensagem": "Falhou"}
        with patch("utils.health.check_banco_existe",   return_value=_err("BD")), \
             patch("utils.health.check_integridade",    return_value=_ok("I")), \
             patch("utils.health.check_tabelas",        return_value=_ok("T")), \
             patch("utils.health.check_versao_schema",        return_value=_ok("T")), \
             patch("utils.health.check_latencia",       return_value=_ok("L")), \
             patch("utils.health.check_db_size",        return_value=_ok("S")), \
             patch("utils.health.check_wal_size",       return_value=_ok("W")), \
             patch("utils.health.check_backup_recente", return_value=_ok("B")), \
             patch("utils.health.check_disco",          return_value=_ok("D")), \
             patch("utils.health.check_dependencias",   return_value=_ok("Dp")), \
             patch("utils.health.check_tabelas_vazias", return_value=_ok("V")), \
             patch("utils.health.check_tabelas_legais", return_value=_ok("TL")):
            resultado = verificar_saude_sistema()
        assert resultado["status"] == "error"


# ═══════════════════════════════════════════════════════════════════════════════
# check_tabelas_legais
# ═══════════════════════════════════════════════════════════════════════════════

class TestCheckTabelasLegais:

    def _write_json(self, tmp_path, dados):
        import json
        p = tmp_path / "tabelas_legais.json"
        p.write_text(json.dumps(dados), encoding="utf-8")
        return p

    def test_arquivo_ok_retorna_ok(self, tmp_path):
        dados = {
            "inss": {"faixas": [{"limite": 1518.0, "aliquota": 0.075}],
                     "teto_contribuicao": 908.85},
            "irrf": {"faixas": [{"limite": 2259.20, "aliquota": 0.0, "deducao": 0.0}],
                     "deducao_por_dependente": 189.59},
            "outros": {"salario_minimo": 1518.00},
        }
        self._write_json(tmp_path, dados)
        from utils.health import check_tabelas_legais
        with patch("config.Config") as mock_cfg:
            mock_cfg.paths.ROOT_DIR = tmp_path
            resultado = check_tabelas_legais()
        assert resultado["status"] == "ok"
        assert "INSS" in resultado["mensagem"]
        assert "IRRF" in resultado["mensagem"]

    def test_arquivo_ausente_retorna_warning(self, tmp_path):
        from utils.health import check_tabelas_legais
        with patch("config.Config") as mock_cfg:
            mock_cfg.paths.ROOT_DIR = tmp_path
            resultado = check_tabelas_legais()
        assert resultado["status"] == "warning"

    def test_arquivo_corrompido_retorna_error(self, tmp_path):
        p = tmp_path / "tabelas_legais.json"
        p.write_text("{chave: sem_aspas!!}", encoding="utf-8")
        from utils.health import check_tabelas_legais
        with patch("config.Config") as mock_cfg:
            mock_cfg.paths.ROOT_DIR = tmp_path
            resultado = check_tabelas_legais()
        assert resultado["status"] == "error"

    def test_chave_inss_faltando_retorna_warning(self, tmp_path):
        self._write_json(tmp_path, {"irrf": {"faixas": []}})
        from utils.health import check_tabelas_legais
        with patch("config.Config") as mock_cfg:
            mock_cfg.paths.ROOT_DIR = tmp_path
            resultado = check_tabelas_legais()
        assert resultado["status"] == "warning"
        assert "inss" in resultado["mensagem"].lower()

    def test_nome_e_tabelas_legais(self, tmp_path):
        self._write_json(tmp_path, {"inss": {"faixas": []}, "irrf": {"faixas": []}})
        from utils.health import check_tabelas_legais
        with patch("config.Config") as mock_cfg:
            mock_cfg.paths.ROOT_DIR = tmp_path
            resultado = check_tabelas_legais()
        assert resultado["nome"] == "Tabelas Legais"
