# -*- coding: utf-8 -*-
"""
Testes para abas/compliance.py (lógica pura) e abas/rescisao.py (lógica pura).
Nenhum test exercita a UI Streamlit — apenas helpers de cálculo e DB.
"""
import sys
import sqlite3
import pytest
from contextlib import contextmanager
from datetime import date, timedelta
from unittest.mock import MagicMock


# ── mock streamlit ─────────────────────────────────────────────────────────────
@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.cache_data = lambda **kw: (lambda f: f)
    monkeypatch.setitem(sys.modules, "streamlit", st)


# ══════════════════════════════════════════════════════════════════════════════
# COMPLIANCE — _fmt, _semaforo, _classificar
# ══════════════════════════════════════════════════════════════════════════════

class TestComplianceFmt:
    def _fmt(self, d):
        from compliance import _fmt
        return _fmt(d)

    def test_iso_para_br(self):
        assert self._fmt("2025-12-31") == "31/12/2025"

    def test_vazio_retorna_traco(self):
        assert self._fmt("") == "—"

    def test_none_retorna_traco(self):
        assert self._fmt(None) == "—"

    def test_invalido_retorna_original(self):
        assert self._fmt("xxx") == "xxx"


class TestSemaforo:
    def _sem(self, validade, dias_delta=0):
        from compliance import _semaforo
        hoje = date.today() + timedelta(days=dias_delta)
        return _semaforo(validade, hoje)

    def test_vencido_retorna_vermelho(self):
        passado = str(date.today() - timedelta(days=5))
        r = self._sem(passado)
        assert "🔴" in r

    def test_vence_amanha_retorna_amarelo(self):
        amanha = str(date.today() + timedelta(days=1))
        r = self._sem(amanha)
        assert "🟡" in r

    def test_vence_em_60_dias_retorna_amarelo(self):
        futuro = str(date.today() + timedelta(days=60))
        r = self._sem(futuro)
        assert "🟡" in r

    def test_vence_em_1_ano_retorna_verde(self):
        futuro = str(date.today() + timedelta(days=365))
        r = self._sem(futuro)
        assert "🟢" in r

    def test_vazio_retorna_traco(self):
        from compliance import _semaforo
        assert _semaforo("", date.today()) == "—"


class TestClassificar:
    def _clf(self, validade, dias_delta=0):
        from compliance import _classificar
        hoje = date.today() + timedelta(days=dias_delta)
        return _classificar(validade, hoje)

    def test_vencido(self):
        passado = str(date.today() - timedelta(days=10))
        assert self._clf(passado) == "vencido"

    def test_critico_dentro_de_30_dias(self):
        proximo = str(date.today() + timedelta(days=15))
        assert self._clf(proximo) == "critico"

    def test_alerta_entre_31_e_90_dias(self):
        proximo = str(date.today() + timedelta(days=60))
        assert self._clf(proximo) == "alerta"

    def test_ok_alem_de_90_dias(self):
        futuro = str(date.today() + timedelta(days=120))
        assert self._clf(futuro) == "ok"

    def test_sem_data_retorna_sem_data(self):
        assert self._clf("") == "sem_data"
        assert self._clf(None) == "sem_data"


class TestComplianceSmokeAba:
    def test_importa(self):
        import compliance
        assert compliance is not None

    def test_aba_callable(self):
        from compliance import aba_compliance
        assert callable(aba_compliance)


# ══════════════════════════════════════════════════════════════════════════════
# RESCISÃO — _buscar_dados_funcionario, _saldo_banco_horas, lógica pura
# ══════════════════════════════════════════════════════════════════════════════

@pytest.fixture
def mem_conn_resc():
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        CREATE TABLE funcionarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT, status TEXT,
            salario_base REAL DEFAULT 0,
            data_admissao TEXT DEFAULT ''
        );
        CREATE TABLE banco_horas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_funcionario TEXT,
            tipo TEXT,
            horas REAL DEFAULT 0
        );
        INSERT INTO funcionarios VALUES (1,'ANA LIMA','Ativo',3500.00,'2023-01-15');
        INSERT INTO funcionarios VALUES (2,'JOAO SA','DEMITIDO',0,NULL);
        INSERT INTO banco_horas VALUES (1,'ANA LIMA','CREDITO',10);
        INSERT INTO banco_horas VALUES (2,'ANA LIMA','DEBITO',3);
    """)
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture
def _patch_resc(monkeypatch, mem_conn_resc):
    @contextmanager
    def _fake():
        yield mem_conn_resc
    import rescisao as _m
    monkeypatch.setattr(_m, "get_connection", _fake)


class TestBuscarDadosFuncionario:
    def test_funcionario_ativo(self, _patch_resc):
        from rescisao import _buscar_dados_funcionario
        dados = _buscar_dados_funcionario("ANA LIMA")
        assert dados["salario_base"] == 3500.0
        assert dados["admissao"] is not None

    def test_funcionario_inexistente_retorna_zeros(self, _patch_resc):
        from rescisao import _buscar_dados_funcionario
        dados = _buscar_dados_funcionario("ZZZZ INEXISTENTE")
        assert dados["salario_base"] == 0.0
        assert dados["admissao"] is None

    def test_demitido_nao_retorna(self, _patch_resc):
        from rescisao import _buscar_dados_funcionario
        dados = _buscar_dados_funcionario("JOAO SA")
        assert dados["salario_base"] == 0.0


class TestSaldoBancoHorasRescisao:
    def test_saldo_credito_menos_debito(self, _patch_resc, monkeypatch):
        # _saldo_banco_horas tenta banco_horas.obter_saldo primeiro;
        # forçamos ImportError para acionar o fallback via get_connection.
        monkeypatch.setitem(sys.modules, "utils.banco_horas", None)
        monkeypatch.setitem(sys.modules, "banco_horas", None)
        from rescisao import _saldo_banco_horas
        saldo = _saldo_banco_horas("ANA LIMA")
        assert saldo == pytest.approx(7.0)

    def test_sem_historico_retorna_zero(self, _patch_resc, monkeypatch):
        monkeypatch.setitem(sys.modules, "utils.banco_horas", None)
        monkeypatch.setitem(sys.modules, "banco_horas", None)
        from rescisao import _saldo_banco_horas
        saldo = _saldo_banco_horas("NINGUEM")
        assert saldo == 0.0


class TestRescisaoSmokeAba:
    def test_importa(self):
        import rescisao
        assert rescisao is not None

    def test_aba_callable(self):
        from rescisao import aba_rescisao
        assert callable(aba_rescisao)

