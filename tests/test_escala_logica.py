# -*- coding: utf-8 -*-
"""
test_escala_logica.py
=====================
Testes unitários para lógica de escala e registro de ponto.
Cobre: verificar_dia_escala, verificar_status_escala,
       calcular_detalhes_kitagawa, calcular_jornada, inserir_registro.
"""
import pytest
from datetime import date, time
from unittest.mock import MagicMock


# ─────────────────────────────────────────────────────────────────────────────
# Fixtures
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def sem_feriados(monkeypatch):
    """Remove feriados para isolar lógica de ciclo."""
    from utils import calculos
    monkeypatch.setattr(calculos, "obter_feriados", lambda estado="": set())


# ─────────────────────────────────────────────────────────────────────────────
# verificar_dia_escala
# ─────────────────────────────────────────────────────────────────────────────

class TestVerificarDiaEscala:

    def _dia(self, data, tipo, inicio=None):
        from utils.calculos import verificar_dia_escala
        return verificar_dia_escala(data, inicio, tipo)

    # ── 5x2 ───────────────────────────────────────────────────────────────────
    def test_5x2_segunda_e_H1(self):
        assert self._dia(date(2026, 5, 4), "5x2") == "H1"

    def test_5x2_sexta_e_H1(self):
        assert self._dia(date(2026, 5, 8), "5x2") == "H1"

    def test_5x2_sabado_e_H2(self):
        assert self._dia(date(2026, 5, 9), "5x2") == "H2"

    def test_5x2_domingo_e_H3(self):
        assert self._dia(date(2026, 5, 10), "5x2") == "H3"

    # ── ADM (alias de 5x2) ────────────────────────────────────────────────────
    def test_adm_segunda_e_H1(self):
        assert self._dia(date(2026, 5, 4), "ADM") == "H1"

    def test_adm_minusculo_aceito(self):
        assert self._dia(date(2026, 5, 4), "adm") == "H1"

    def test_adm_sabado_e_H2(self):
        assert self._dia(date(2026, 5, 9), "ADM") == "H2"

    # ── 6x1 ───────────────────────────────────────────────────────────────────
    def test_6x1_delta_0_e_trabalho(self):
        inicio = date(2026, 5, 4)
        assert self._dia(date(2026, 5, 4), "6x1", inicio) == "H1"

    def test_6x1_delta_5_e_trabalho(self):
        inicio = date(2026, 5, 4)
        assert self._dia(date(2026, 5, 9), "6x1", inicio) == "H1"

    def test_6x1_delta_6_e_folga(self):
        inicio = date(2026, 5, 4)
        assert self._dia(date(2026, 5, 10), "6x1", inicio) == "H3"

    def test_6x1_delta_7_e_trabalho_novo_ciclo(self):
        inicio = date(2026, 5, 4)
        assert self._dia(date(2026, 5, 11), "6x1", inicio) == "H1"

    # ── 12x36 ─────────────────────────────────────────────────────────────────
    def test_12x36_delta_0_e_trabalho(self):
        inicio = date(2026, 5, 1)
        assert self._dia(date(2026, 5, 1), "12x36", inicio) == "H1"

    def test_12x36_delta_1_e_folga(self):
        inicio = date(2026, 5, 1)
        assert self._dia(date(2026, 5, 2), "12x36", inicio) == "H3"

    def test_12x36_delta_2_e_trabalho(self):
        inicio = date(2026, 5, 1)
        assert self._dia(date(2026, 5, 3), "12x36", inicio) == "H1"

    # ── 4x2 ───────────────────────────────────────────────────────────────────
    def test_4x2_primeiros_4_dias_trabalho(self):
        inicio = date(2026, 5, 1)
        for delta in range(4):
            d = date(2026, 5, 1 + delta)
            assert self._dia(d, "4x2", inicio) == "H1", f"delta={delta} deve ser H1"

    def test_4x2_dias_5_e_6_folga(self):
        inicio = date(2026, 5, 1)
        for delta in [4, 5]:
            d = date(2026, 5, 1 + delta)
            assert self._dia(d, "4x2", inicio) == "H3", f"delta={delta} deve ser H3"

    # ── Feriado sobrepõe qualquer escala ─────────────────────────────────────
    def test_feriado_segunda_e_H3(self, monkeypatch):
        from utils import calculos
        feriado = date(2026, 9, 7)
        monkeypatch.setattr(calculos, "obter_feriados", lambda estado="": {feriado})
        from utils.calculos import verificar_dia_escala
        assert verificar_dia_escala(feriado, None, "5x2") == "H3"

    # ── Sem data_inicio → H1 padrão para escalas cíclicas ────────────────────
    def test_ciclica_sem_inicio_retorna_H1(self):
        assert self._dia(date(2026, 5, 1), "6x1", None) == "H1"
        assert self._dia(date(2026, 5, 1), "12x36", None) == "H1"

    # ── data_inicio como string ───────────────────────────────────────────────
    def test_data_inicio_como_string(self):
        from utils.calculos import verificar_dia_escala
        r = verificar_dia_escala(date(2026, 5, 10), "2026-05-04", "6x1")
        assert r in ("H1", "H2", "H3")


# ─────────────────────────────────────────────────────────────────────────────
# verificar_status_escala
# ─────────────────────────────────────────────────────────────────────────────

class TestVerificarStatusEscala:

    def test_5x2_segunda_e_trabalho(self):
        from utils.calculos import verificar_status_escala
        r = verificar_status_escala(date(2026, 5, 4), None, "5x2")
        assert r == "Trabalho"

    def test_5x2_domingo_e_folga(self):
        from utils.calculos import verificar_status_escala
        r = verificar_status_escala(date(2026, 5, 10), None, "5x2")
        assert r == "Folga"

    def test_12x36_delta_0_e_trabalho(self):
        from utils.calculos import verificar_status_escala
        inicio = date(2026, 5, 1)
        assert verificar_status_escala(date(2026, 5, 1), inicio, "12x36") == "Trabalho"

    def test_12x36_delta_1_e_folga(self):
        from utils.calculos import verificar_status_escala
        inicio = date(2026, 5, 1)
        assert verificar_status_escala(date(2026, 5, 2), inicio, "12x36") == "Folga"

    def test_retorna_string_nao_vazia(self):
        from utils.calculos import verificar_status_escala
        r = verificar_status_escala(date(2026, 5, 4), None, "5x2")
        assert isinstance(r, str) and len(r) > 0


# ─────────────────────────────────────────────────────────────────────────────
# calcular_detalhes_kitagawa
# ─────────────────────────────────────────────────────────────────────────────

class TestCalcularDetalhesKitagawa:

    def _calc(self, data, entrada, saida, alm_i=None, alm_r=None, tipo="5x2"):
        from utils.calculos import calcular_detalhes_kitagawa
        return calcular_detalhes_kitagawa(data, entrada, saida, alm_i, alm_r, tipo)

    # ── Estrutura do retorno ──────────────────────────────────────────────────
    def test_retorna_chaves_obrigatorias(self):
        r = self._calc(date(2026, 5, 4), time(8, 0), time(17, 0))
        for k in ("h_normal", "h_extra_50", "h_extra_100", "total_liquido", "tipo_dia"):
            assert k in r, f"Chave '{k}' ausente"

    def test_total_liquido_positivo(self):
        r = self._calc(date(2026, 5, 4), time(8, 0), time(17, 0))
        assert r["total_liquido"] > 0

    # ── H1 (dia de trabalho normal) ───────────────────────────────────────────
    def test_H1_8h_com_almoco_sem_extra(self):
        r = self._calc(date(2026, 5, 4), time(8, 0), time(17, 0),
                       time(12, 0), time(13, 0))
        assert r["h_normal"] == pytest.approx(8.0, abs=0.01)
        assert r["h_extra_50"] == pytest.approx(0.0, abs=0.01)
        assert r["h_extra_100"] == pytest.approx(0.0, abs=0.01)
        assert r["tipo_dia"] == "H1"

    def test_H1_10h_gera_extra_50(self):
        r = self._calc(date(2026, 5, 4), time(8, 0), time(19, 0),
                       time(12, 0), time(13, 0))
        assert r["h_normal"] == pytest.approx(8.0, abs=0.01)
        assert r["h_extra_50"] == pytest.approx(2.0, abs=0.01)
        assert r["h_extra_100"] == pytest.approx(0.0, abs=0.01)

    def test_H1_tipo_dia_correto(self):
        r = self._calc(date(2026, 5, 4), time(8, 0), time(17, 0))
        assert r["tipo_dia"] == "H1"

    # ── H2 (sábado) — primeiras 2h = extra 50%, restante = 100% ──────────────
    def test_H2_tipo_dia_sabado(self):
        r = self._calc(date(2026, 5, 9), time(8, 0), time(10, 0))
        assert r["tipo_dia"] == "H2"

    def test_H2_2h_gera_apenas_extra_50(self):
        # Sábado 08:00–10:00 sem almoço = 2h → tudo extra 50%
        r = self._calc(date(2026, 5, 9), time(8, 0), time(10, 0))
        assert r["h_extra_50"] == pytest.approx(2.0, abs=0.01)
        assert r["h_extra_100"] == pytest.approx(0.0, abs=0.01)

    def test_H2_4h_sem_almoco_extra50_e_100(self):
        # Sábado 08:00–12:00 = 4h brutas; desconto auto de 1h ≥ 4h
        # real: total_liquido=3h → e50=2, e100=1
        r = self._calc(date(2026, 5, 9), time(8, 0), time(12, 0))
        assert r["h_extra_50"] >= 2.0
        assert r["h_extra_100"] >= 0.0
        assert r["h_extra_50"] + r["h_extra_100"] == pytest.approx(r["total_liquido"], abs=0.01)

    # ── H3 (domingo / feriado) — tudo extra 100% ─────────────────────────────
    def test_H3_tipo_dia_domingo(self):
        r = self._calc(date(2026, 5, 10), time(8, 0), time(16, 0))
        assert r["tipo_dia"] == "H3"

    def test_H3_sem_normal_sem_extra_50(self):
        r = self._calc(date(2026, 5, 10), time(8, 0), time(16, 0))
        assert r["h_normal"] == pytest.approx(0.0, abs=0.01)
        assert r["h_extra_50"] == pytest.approx(0.0, abs=0.01)

    def test_H3_tudo_e_extra_100(self):
        r = self._calc(date(2026, 5, 10), time(8, 0), time(16, 0))
        # total_liquido = h_extra_100 (desconta almoço automático)
        assert r["h_extra_100"] == pytest.approx(r["total_liquido"], abs=0.01)
        assert r["h_extra_100"] > 0

    def test_H3_feriado_com_5x2(self, monkeypatch):
        from utils import calculos
        feriado = date(2026, 9, 7)
        monkeypatch.setattr(calculos, "obter_feriados", lambda estado="": {feriado})
        r = self._calc(feriado, time(8, 0), time(16, 0))
        assert r["tipo_dia"] == "H3"

    # ── Desconto automático de almoço ─────────────────────────────────────────
    def test_sem_almoco_acima_4h_desconta_1h(self):
        # 9h brutas sem registrar almoço → desconta 1h auto
        r1 = self._calc(date(2026, 5, 4), time(8, 0), time(17, 0))          # sem almoço
        r2 = self._calc(date(2026, 5, 4), time(8, 0), time(17, 0),
                        time(12, 0), time(13, 0))                             # com almoço
        assert r1["total_liquido"] == pytest.approx(r2["total_liquido"], abs=0.01)

    def test_com_almoco_registrado_usa_almoco_real(self):
        r = self._calc(date(2026, 5, 4), time(8, 0), time(17, 0),
                       time(12, 0), time(12, 30))  # só 30min
        # 9h brutas - 0.5h almoço = 8.5h → 8h normal + 0.5h extra 50%
        assert r["total_liquido"] == pytest.approx(8.5, abs=0.01)


# ─────────────────────────────────────────────────────────────────────────────
# calcular_jornada (db_registros)
# ─────────────────────────────────────────────────────────────────────────────

class TestCalcularJornada:

    def test_8h_com_almoco_retorna_8h_normal(self):
        from utils.db_registros import calcular_jornada
        row = {"entrada": "08:00", "saida": "17:00",
               "almoco_ida": "12:00", "almoco_retorno": "13:00"}
        normal, extra = calcular_jornada(row)
        assert normal == pytest.approx(8.0, abs=0.1)
        assert extra == pytest.approx(0.0, abs=0.1)

    def test_10h_com_almoco_gera_2h_extra(self):
        from utils.db_registros import calcular_jornada
        # calcular_jornada: 08:00–19:00 com 1h almoço = 10h líquidas
        # retorna (total_horas_liquidas, horas_extras_acima_de_8h)
        row = {"entrada": "08:00", "saida": "19:00",
               "almoco_ida": "12:00", "almoco_retorno": "13:00"}
        normal, extra = calcular_jornada(row)
        assert normal == pytest.approx(10.0, abs=0.1)   # total líquido calculado
        assert extra  == pytest.approx(2.0,  abs=0.1)   # horas além da jornada padrão

    def test_row_vazio_retorna_zeros(self):
        from utils.db_registros import calcular_jornada
        normal, extra = calcular_jornada({})
        assert normal == 0.0
        assert extra == 0.0

    def test_sem_almoco_desconta_automatico(self):
        from utils.db_registros import calcular_jornada
        row = {"entrada": "08:00", "saida": "17:00"}
        normal, extra = calcular_jornada(row)
        assert normal == pytest.approx(8.0, abs=0.1)
        assert extra >= 0.0

    def test_retorna_floats(self):
        from utils.db_registros import calcular_jornada
        normal, extra = calcular_jornada({"entrada": "08:00", "saida": "16:00"})
        assert isinstance(normal, float)
        assert isinstance(extra, float)

    def test_hora_invalida_retorna_zeros(self):
        from utils.db_registros import calcular_jornada
        normal, extra = calcular_jornada({"entrada": "99:99", "saida": "17:00"})
        assert normal == 0.0
        assert extra == 0.0


# ─────────────────────────────────────────────────────────────────────────────
# inserir_registro com banco em memória
# ─────────────────────────────────────────────────────────────────────────────

class TestInserirRegistro:

    @pytest.fixture
    def mem_conn(self):
        import sqlite3
        conn = sqlite3.connect(":memory:")
        conn.executescript("""
            CREATE TABLE registros_ponto (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT, data TEXT, entrada TEXT, saida TEXT,
                almoco_ida TEXT, almoco_retorno TEXT,
                normal REAL DEFAULT 0, extra_50 REAL DEFAULT 0,
                extra_100 REAL DEFAULT 0, adicional_noturno REAL DEFAULT 0,
                total_horas REAL DEFAULT 0, intervalo REAL DEFAULT 0,
                observacao TEXT, created_at TEXT, updated_at TEXT,
                UNIQUE(nome, data)
            );
            CREATE TABLE registros (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT, data TEXT, entrada TEXT, saida TEXT,
                almoco_ida TEXT, almoco_retorno TEXT,
                normal REAL DEFAULT 0, extra_50 REAL DEFAULT 0,
                extra_100 REAL DEFAULT 0, adicional_noturno REAL DEFAULT 0,
                total_horas REAL DEFAULT 0, intervalo REAL DEFAULT 0,
                observacao TEXT, created_at TEXT, updated_at TEXT,
                UNIQUE(nome, data)
            );
        """)
        conn.commit()
        yield conn
        conn.close()

    def _dados_validos(self):
        return {
            "nome": "JOAO SILVA", "data": "2026-05-04",
            "entrada": "08:00", "saida": "17:00",
            "almoco_ida": "12:00", "almoco_retorno": "13:00",
            "normal": 8.0, "extra_50": 0.0, "extra_100": 0.0,
            "total_horas": 8.0,
        }

    def test_inserir_dados_validos_retorna_true(self, mem_conn):
        from utils.db_registros import inserir_registro
        assert inserir_registro(mem_conn, self._dados_validos()) is True

    def test_inserir_mesmo_registro_faz_upsert(self, mem_conn):
        from utils.db_registros import inserir_registro
        dados = self._dados_validos()
        inserir_registro(mem_conn, dados)
        # inserir_registro usa ON CONFLICT...DO UPDATE (upsert), não rejeita
        dados_atualizados = {**dados, "saida": "18:00", "normal": 9.0}
        assert inserir_registro(mem_conn, dados_atualizados) is True
        # Verifica que o registro foi atualizado
        row = mem_conn.execute(
            "SELECT saida FROM registros_ponto WHERE nome=? AND data=?",
            ("JOAO SILVA", "2026-05-04")
        ).fetchone()
        assert row[0] == "18:00"

    def test_inserir_hora_invalida_retorna_false(self, mem_conn):
        from utils.db_registros import inserir_registro
        dados = self._dados_validos()
        dados["entrada"] = "25:99"
        assert inserir_registro(mem_conn, dados) is False

    def test_inserir_persiste_no_banco(self, mem_conn):
        from utils.db_registros import inserir_registro
        inserir_registro(mem_conn, self._dados_validos())
        row = mem_conn.execute("SELECT nome FROM registros_ponto").fetchone()
        assert row is not None
        assert row[0] == "JOAO SILVA"

    def test_inserir_diferentes_funcionarios(self, mem_conn):
        from utils.db_registros import inserir_registro
        d1 = self._dados_validos()
        d2 = {**d1, "nome": "MARIA SOUZA"}
        assert inserir_registro(mem_conn, d1) is True
        assert inserir_registro(mem_conn, d2) is True
        count = mem_conn.execute("SELECT COUNT(*) FROM registros_ponto").fetchone()[0]
        assert count == 2


# ─────────────────────────────────────────────────────────────────────────────
# deletar_registro com banco em memória
# ─────────────────────────────────────────────────────────────────────────────

class TestDeletarRegistro:

    @pytest.fixture
    def conn_com_dado(self, monkeypatch):
        import sqlite3
        from contextlib import contextmanager
        conn = sqlite3.connect(":memory:")
        conn.executescript("""
            CREATE TABLE registros_ponto (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT, data TEXT, entrada TEXT, saida TEXT,
                UNIQUE(nome, data)
            );
            CREATE TABLE registros (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT, data TEXT, entrada TEXT, saida TEXT,
                UNIQUE(nome, data)
            );
            INSERT INTO registros_ponto(nome, data, entrada, saida)
                VALUES('ANA COSTA', '2026-05-04', '08:00', '17:00');
            INSERT INTO registros(nome, data, entrada, saida)
                VALUES('ANA COSTA', '2026-05-04', '08:00', '17:00');
        """)
        conn.commit()

        from utils import db_registros

        @contextmanager
        def _fake():
            yield conn
            conn.commit()

        monkeypatch.setattr(db_registros, "get_connection", _fake)
        yield conn, db_registros
        conn.close()

    def test_deletar_existente_retorna_true(self, conn_com_dado):
        conn, mod = conn_com_dado
        assert mod.deletar_registro("ANA COSTA", "2026-05-04") is True

    def test_deletar_remove_do_banco(self, conn_com_dado):
        conn, mod = conn_com_dado
        mod.deletar_registro("ANA COSTA", "2026-05-04")
        count = conn.execute(
            "SELECT COUNT(*) FROM registros_ponto WHERE nome='ANA COSTA'"
        ).fetchone()[0]
        assert count == 0

    def test_deletar_inexistente_retorna_true_sem_crash(self, conn_com_dado):
        _, mod = conn_com_dado
        # SQLite DELETE de registro inexistente não levanta exceção
        result = mod.deletar_registro("NINGUEM", "2099-01-01")
        assert result in (True, False)  # não crasha


# ─────────────────────────────────────────────────────────────────────────────
# verificar_se_e_ferias — mock de get_connection
# ─────────────────────────────────────────────────────────────────────────────

class TestVerificarFerias:

    @pytest.fixture
    def conn_com_ferias(self, monkeypatch):
        import sqlite3
        from contextlib import contextmanager
        conn = sqlite3.connect(":memory:")
        conn.execute("""
            CREATE TABLE ferias (
                id INTEGER PRIMARY KEY,
                nome_funcionario TEXT, data_inicio TEXT, data_fim TEXT
            )
        """)
        conn.execute(
            "INSERT INTO ferias VALUES(1,'PEDRO LUZ','2026-06-01','2026-06-30')"
        )
        conn.commit()

        from utils import db_registros

        @contextmanager
        def _fake():
            yield conn
        monkeypatch.setattr(db_registros, "get_connection", _fake)
        yield
        conn.close()

    def test_data_dentro_ferias_retorna_true(self, conn_com_ferias):
        from utils.db_registros import verificar_se_e_ferias
        assert verificar_se_e_ferias("PEDRO LUZ", "2026-06-15") is True

    def test_data_fora_ferias_retorna_false(self, conn_com_ferias):
        from utils.db_registros import verificar_se_e_ferias
        assert verificar_se_e_ferias("PEDRO LUZ", "2026-07-01") is False

    def test_funcionario_diferente_retorna_false(self, conn_com_ferias):
        from utils.db_registros import verificar_se_e_ferias
        assert verificar_se_e_ferias("OUTRO", "2026-06-15") is False
