# -*- coding: utf-8 -*-
"""
test_health_extra.py
=====================
Testes para utils/health.py — funções puras e checks do sistema.

Cobre:
  - _check()                  — construção de dict de resultado
  - _pior()                   — comparador de severidade
  - check_banco_existe()      — existência do arquivo de banco
  - check_tabelas()           — estrutura do schema
  - check_dependencias()      — imports disponíveis
  - verificar_saude_sistema() — integração dos checks
  - verificar_saude_resumida() — subset rápido

Executar:
    pytest test_health_extra.py -v
"""
import pytest
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch, MagicMock


# ═══════════════════════════════════════════════════════════════════════════════
# _check — função pura
# ═══════════════════════════════════════════════════════════════════════════════

class TestCheck:

    def test_retorna_dict_com_tres_campos(self):
        from utils.health import _check
        r = _check("Banco", "ok", "Tudo certo")
        assert set(r.keys()) == {"nome", "status", "mensagem"}

    def test_valores_preservados(self):
        from utils.health import _check
        r = _check("Teste", "warning", "Atenção")
        assert r["nome"] == "Teste"
        assert r["status"] == "warning"
        assert r["mensagem"] == "Atenção"

    def test_status_ok(self):
        from utils.health import _check
        r = _check("X", "ok", "")
        assert r["status"] == "ok"

    def test_status_error(self):
        from utils.health import _check
        r = _check("X", "error", "Falha crítica")
        assert r["status"] == "error"


# ═══════════════════════════════════════════════════════════════════════════════
# _pior — comparador de severidade
# ═══════════════════════════════════════════════════════════════════════════════

class TestPior:

    def _p(self, a, b):
        from utils.health import _pior
        return _pior(a, b)

    def test_ok_e_ok_retorna_ok(self):
        assert self._p("ok", "ok") == "ok"

    def test_ok_e_warning_retorna_warning(self):
        assert self._p("ok", "warning") == "warning"

    def test_warning_e_ok_retorna_warning(self):
        assert self._p("warning", "ok") == "warning"

    def test_ok_e_error_retorna_error(self):
        assert self._p("ok", "error") == "error"

    def test_warning_e_error_retorna_error(self):
        assert self._p("warning", "error") == "error"

    def test_error_e_warning_mantem_error(self):
        assert self._p("error", "warning") == "error"

    def test_error_e_error_retorna_error(self):
        assert self._p("error", "error") == "error"


# ═══════════════════════════════════════════════════════════════════════════════
# check_banco_existe
# ═══════════════════════════════════════════════════════════════════════════════

class TestCheckBancoExiste:

    def test_banco_existente_retorna_ok(self, tmp_path):
        db = tmp_path / "kitagawa.db"
        db.write_bytes(b"")
        with patch("utils.health.Config") as mock_cfg:
            mock_cfg.db.get_db_path.return_value = db
            from utils.health import check_banco_existe
            r = check_banco_existe()
        assert r["status"] == "ok"

    def test_banco_ausente_retorna_error(self, tmp_path):
        db = tmp_path / "nao_existe.db"
        with patch("utils.health.Config") as mock_cfg:
            mock_cfg.db.get_db_path.return_value = db
            from utils.health import check_banco_existe
            r = check_banco_existe()
        assert r["status"] == "error"

    def test_retorna_dict_com_campos_corretos(self, tmp_path):
        db = tmp_path / "kitagawa.db"
        db.write_bytes(b"")
        with patch("utils.health.Config") as mock_cfg:
            mock_cfg.db.get_db_path.return_value = db
            from utils.health import check_banco_existe
            r = check_banco_existe()
        assert "nome" in r and "status" in r and "mensagem" in r


# ═══════════════════════════════════════════════════════════════════════════════
# check_tabelas
# ═══════════════════════════════════════════════════════════════════════════════

class TestCheckTabelas:

    def _conn_com_tabelas(self, tabelas):
        conn = sqlite3.connect(":memory:")
        for t in tabelas:
            conn.execute(f"CREATE TABLE {t} (id INTEGER PRIMARY KEY)")
        conn.commit()
        return conn

    def test_todas_tabelas_presentes_retorna_ok(self):
        tabelas = ["funcionarios", "registros", "escala", "ferias",
                   "atestados", "banco_horas", "configuracoes",
                   "ocorrencias", "historico_salarial", "feriados",
                   "descontos_holerite", "epis", "entrega_epi"]
        conn = self._conn_com_tabelas(tabelas)

        @contextmanager
        def _ctx():
            yield conn

        # get_connection é importada localmente em health.py — patcha na origem
        with patch("utils.db.get_connection", side_effect=_ctx):
            from utils.health import check_tabelas
            r = check_tabelas()
        conn.close()
        assert r["status"] == "ok"

    def test_tabela_faltando_retorna_warning(self):
        conn = self._conn_com_tabelas(["funcionarios"])  # só uma tabela

        @contextmanager
        def _ctx():
            yield conn

        with patch("utils.db.get_connection", side_effect=_ctx):
            from utils.health import check_tabelas
            r = check_tabelas()
        conn.close()
        assert r["status"] == "warning"
        assert len(r["mensagem"]) > 0


# ═══════════════════════════════════════════════════════════════════════════════
# check_dependencias
# ═══════════════════════════════════════════════════════════════════════════════

class TestCheckDependencias:

    def test_retorna_dict(self):
        from utils.health import check_dependencias
        r = check_dependencias()
        assert isinstance(r, dict)
        assert "status" in r

    def test_status_e_ok_ou_warning(self):
        from utils.health import check_dependencias
        r = check_dependencias()
        assert r["status"] in ("ok", "warning", "error")

    def test_nome_presente(self):
        from utils.health import check_dependencias
        r = check_dependencias()
        assert "nome" in r and len(r["nome"]) > 0


# ═══════════════════════════════════════════════════════════════════════════════
# verificar_saude_sistema / verificar_saude_resumida
# ═══════════════════════════════════════════════════════════════════════════════

class TestVerificarSaudeSistema:

    def _mock_check(self, status="ok"):
        from utils.health import _check
        return lambda: _check("Mock", status, "msg")

    def test_retorna_dict_com_campos_obrigatorios(self):
        from utils.health import verificar_saude_sistema
        with patch("utils.health.check_banco_existe", self._mock_check()), \
             patch("utils.health.check_integridade", self._mock_check()), \
             patch("utils.health.check_tabelas", self._mock_check()), \
             patch("utils.health.check_versao_schema", self._mock_check()), \
             patch("utils.health.check_latencia", self._mock_check()), \
             patch("utils.health.check_db_size", self._mock_check()), \
             patch("utils.health.check_wal_size", self._mock_check()), \
             patch("utils.health.check_backup_recente", self._mock_check()), \
             patch("utils.health.check_disco", self._mock_check()), \
             patch("utils.health.check_dependencias", self._mock_check()), \
             patch("utils.health.check_tabelas_vazias", self._mock_check()), \
             patch("utils.health.check_tabelas_legais", self._mock_check()):
            r = verificar_saude_sistema()
        assert "status" in r and "checks" in r and "timestamp" in r

    def test_status_ok_quando_todos_ok(self):
        from utils.health import verificar_saude_sistema
        with patch("utils.health.check_banco_existe", self._mock_check("ok")), \
             patch("utils.health.check_integridade", self._mock_check("ok")), \
             patch("utils.health.check_tabelas", self._mock_check("ok")), \
             patch("utils.health.check_versao_schema", self._mock_check("ok")), \
             patch("utils.health.check_latencia", self._mock_check("ok")), \
             patch("utils.health.check_db_size", self._mock_check("ok")), \
             patch("utils.health.check_wal_size", self._mock_check("ok")), \
             patch("utils.health.check_backup_recente", self._mock_check("ok")), \
             patch("utils.health.check_disco", self._mock_check("ok")), \
             patch("utils.health.check_dependencias", self._mock_check("ok")), \
             patch("utils.health.check_tabelas_vazias", self._mock_check("ok")), \
             patch("utils.health.check_tabelas_legais", self._mock_check("ok")):
            r = verificar_saude_sistema()
        assert r["status"] == "ok"

    def test_status_error_quando_algum_falha(self):
        from utils.health import verificar_saude_sistema
        with patch("utils.health.check_banco_existe", self._mock_check("error")), \
             patch("utils.health.check_integridade", self._mock_check("ok")), \
             patch("utils.health.check_tabelas", self._mock_check("ok")), \
             patch("utils.health.check_versao_schema", self._mock_check("ok")), \
             patch("utils.health.check_latencia", self._mock_check("ok")), \
             patch("utils.health.check_db_size", self._mock_check("ok")), \
             patch("utils.health.check_wal_size", self._mock_check("ok")), \
             patch("utils.health.check_backup_recente", self._mock_check("ok")), \
             patch("utils.health.check_disco", self._mock_check("ok")), \
             patch("utils.health.check_dependencias", self._mock_check("ok")), \
             patch("utils.health.check_tabelas_vazias", self._mock_check("ok")), \
             patch("utils.health.check_tabelas_legais", self._mock_check("ok")):
            r = verificar_saude_sistema()
        assert r["status"] == "error"

    def test_checks_e_lista(self):
        from utils.health import verificar_saude_sistema
        with patch("utils.health.check_banco_existe", self._mock_check()), \
             patch("utils.health.check_integridade", self._mock_check()), \
             patch("utils.health.check_tabelas", self._mock_check()), \
             patch("utils.health.check_versao_schema", self._mock_check()), \
             patch("utils.health.check_latencia", self._mock_check()), \
             patch("utils.health.check_db_size", self._mock_check()), \
             patch("utils.health.check_wal_size", self._mock_check()), \
             patch("utils.health.check_backup_recente", self._mock_check()), \
             patch("utils.health.check_disco", self._mock_check()), \
             patch("utils.health.check_dependencias", self._mock_check()), \
             patch("utils.health.check_tabelas_vazias", self._mock_check()), \
             patch("utils.health.check_tabelas_legais", self._mock_check()):
            r = verificar_saude_sistema()
        assert isinstance(r["checks"], list)
        assert len(r["checks"]) == 12

    def test_resumida_retorna_subset(self):
        from utils.health import verificar_saude_resumida
        with patch("utils.health.check_banco_existe", self._mock_check()), \
             patch("utils.health.check_disco", self._mock_check()), \
             patch("utils.health.check_backup_recente", self._mock_check()), \
             patch("utils.health.check_wal_size", self._mock_check()):
            r = verificar_saude_resumida()
        assert "status" in r
        assert len(r["checks"]) == 4

    def test_exception_num_check_nao_para_suite(self):
        """Check que lança exceção deve ser capturado — não parar o sistema."""
        from utils.health import verificar_saude_sistema

        def _raises():
            raise RuntimeError("Falha simulada")

        with patch("utils.health.check_banco_existe", _raises), \
             patch("utils.health.check_integridade", self._mock_check()), \
             patch("utils.health.check_tabelas", self._mock_check()), \
             patch("utils.health.check_versao_schema", self._mock_check()), \
             patch("utils.health.check_latencia", self._mock_check()), \
             patch("utils.health.check_db_size", self._mock_check()), \
             patch("utils.health.check_wal_size", self._mock_check()), \
             patch("utils.health.check_backup_recente", self._mock_check()), \
             patch("utils.health.check_disco", self._mock_check()), \
             patch("utils.health.check_dependencias", self._mock_check()), \
             patch("utils.health.check_tabelas_vazias", self._mock_check()), \
             patch("utils.health.check_tabelas_legais", self._mock_check()):
            r = verificar_saude_sistema()  # não deve lançar
        assert r["status"] == "error"
