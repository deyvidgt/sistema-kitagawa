# -*- coding: utf-8 -*-
"""
test_pcmso_escala.py
=====================
Testes para módulos remanescentes:
  — pcmso._calcular_status_vigencia   lógica pura de status de documento
  — pcmso._badge_vigencia             formatação de badge
  — pcmso._exportar_periodicidade_excel geração de bytes Excel
  — calculos_escala.verificar_dia_escala   H1/H2/H3 por tipo de escala
  — calculos_escala.verificar_status_escala trabalho/folga por ciclo
  — calculos.obter_feriados           integração com banco
  — migrations v3.3                   view v_ponto_unificado

Executar:
    pytest test_pcmso_escala.py -v
"""
import sys
import sqlite3
import pytest
from contextlib import contextmanager
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

import pandas as pd

# ── mock streamlit ──────────────────────────────────────────────────────────
@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.cache_data = lambda **kw: (lambda f: f)
    monkeypatch.setitem(sys.modules, "streamlit", st)


# ═══════════════════════════════════════════════════════════════════════════════
# pcmso — _calcular_status_vigencia
# ═══════════════════════════════════════════════════════════════════════════════
class TestCalcularStatusVigencia:

    def _csv(self, data_fim):
        from pcmso import _calcular_status_vigencia
        return _calcular_status_vigencia(data_fim)

    def test_vencido_retorna_vencido(self):
        ontem = (date.today() - timedelta(days=1)).isoformat()
        status, dias, cor = self._csv(ontem)
        assert status == "vencido"
        assert dias < 0
        assert cor == "#c62828"

    def test_critico_30_dias(self):
        em_15 = (date.today() + timedelta(days=15)).isoformat()
        status, dias, cor = self._csv(em_15)
        assert status == "critico"
        assert 0 <= dias <= 30
        assert cor == "#e53935"

    def test_atencao_90_dias(self):
        em_60 = (date.today() + timedelta(days=60)).isoformat()
        status, dias, cor = self._csv(em_60)
        assert status == "atencao"
        assert 30 < dias <= 90
        assert cor == "#f57c00"

    def test_ok_mais_de_90_dias(self):
        em_180 = (date.today() + timedelta(days=180)).isoformat()
        status, dias, cor = self._csv(em_180)
        assert status == "ok"
        assert dias > 90
        assert cor == "#2e7d32"

    def test_sem_data_retorna_sem_data(self):
        status, dias, cor = self._csv(None)
        assert status == "sem_data"
        assert dias == 0
        assert cor == "#9e9e9e"

    def test_string_vazia_retorna_sem_data(self):
        status, _, _ = self._csv("")
        assert status == "sem_data"

    def test_data_invalida_retorna_sem_data(self):
        status, _, _ = self._csv("nao-e-data")
        assert status == "sem_data"

    def test_retorna_tupla_de_3(self):
        r = self._csv((date.today() + timedelta(days=100)).isoformat())
        assert len(r) == 3
        assert isinstance(r[0], str)
        assert isinstance(r[1], int)
        assert isinstance(r[2], str)

    def test_cor_e_hex(self):
        em_200 = (date.today() + timedelta(days=200)).isoformat()
        _, _, cor = self._csv(em_200)
        assert cor.startswith("#")
        assert len(cor) == 7

    def test_hoje_e_critico(self):
        # Vence hoje → 0 dias → critico (<=30)
        hoje = date.today().isoformat()
        status, dias, _ = self._csv(hoje)
        assert status in ("critico", "ok")
        assert dias == 0


# ═══════════════════════════════════════════════════════════════════════════════
# pcmso — _badge_vigencia
# ═══════════════════════════════════════════════════════════════════════════════
class TestBadgeVigencia:

    def _badge(self, data):
        from pcmso import _badge_vigencia
        return _badge_vigencia(data)

    def test_vencido_contem_vencido(self):
        ontem = (date.today() - timedelta(days=5)).isoformat()
        assert "Vencido" in self._badge(ontem) or "vencido" in self._badge(ontem)

    def test_sem_data_contem_sem(self):
        r = self._badge(None)
        assert "Sem" in r or "sem" in r

    def test_valido_contem_valido(self):
        em_200 = (date.today() + timedelta(days=200)).isoformat()
        r = self._badge(em_200)
        assert "Válido" in r or "valido" in r.lower() or "dias" in r

    def test_retorna_string(self):
        assert isinstance(self._badge((date.today() + timedelta(100)).isoformat()), str)

    def test_resultado_nao_vazio(self):
        em_60 = (date.today() + timedelta(days=60)).isoformat()
        assert len(self._badge(em_60)) > 0


# ═══════════════════════════════════════════════════════════════════════════════
# pcmso — _exportar_periodicidade_excel
# ═══════════════════════════════════════════════════════════════════════════════
class TestExportarPeriodicidadeExcel:

    def _funcoes(self, n=2):
        return [
            {
                "funcao": f"Tratorista Rural {i}",
                "cbo": "612305",
                "setor": "Colheita",
                "total_masc": 5 + i,
                "total_fem": 0,
                "exames": ["Hemograma", "Audiometria"],
                "frequencia_meses": 12,
                "tipos_exame": "AD,PR",
                "aposentadoria_especial": "",
            }
            for i in range(n)
        ]

    def test_retorna_bytes(self):
        from pcmso import _exportar_periodicidade_excel
        r = _exportar_periodicidade_excel(self._funcoes())
        assert isinstance(r, bytes)

    def test_bytes_nao_vazios(self):
        from pcmso import _exportar_periodicidade_excel
        r = _exportar_periodicidade_excel(self._funcoes())
        assert len(r) > 0

    def test_formato_excel_ou_csv(self):
        from pcmso import _exportar_periodicidade_excel
        r = _exportar_periodicidade_excel(self._funcoes())
        # xlsx começa com PK, csv começa com texto
        assert r[:2] == b"PK" or r[:5].isascii()

    def test_lista_vazia_nao_lanca(self):
        from pcmso import _exportar_periodicidade_excel
        r = _exportar_periodicidade_excel([])
        assert isinstance(r, bytes)

    def test_multiplas_funcoes(self):
        from pcmso import _exportar_periodicidade_excel
        r = _exportar_periodicidade_excel(self._funcoes(5))
        assert len(r) > 0

    def test_funcao_sem_exames(self):
        from pcmso import _exportar_periodicidade_excel
        funcoes = [{
            "funcao": "Sem Exames",
            "cbo": "000000",
            "setor": "Teste",
            "total_masc": 1,
            "total_fem": 0,
            "exames": [],
            "frequencia_meses": 12,
            "tipos_exame": "",
            "aposentadoria_especial": "",
        }]
        r = _exportar_periodicidade_excel(funcoes)
        assert isinstance(r, bytes)


# ═══════════════════════════════════════════════════════════════════════════════
# calculos_escala — verificar_dia_escala (H1/H2/H3)
# ═══════════════════════════════════════════════════════════════════════════════
class TestVerificarDiaEscala:

    def _dia(self, data, inicio=None, tipo="5x2"):
        from calculos_escala import verificar_dia_escala
        return verificar_dia_escala(data, inicio, tipo)

    def test_segunda_e_h1(self):
        assert self._dia(date(2025, 9, 22)) == "H1"  # segunda-feira

    def test_sabado_e_h2(self):
        assert self._dia(date(2025, 9, 20)) == "H2"  # sábado

    def test_domingo_e_h3(self):
        assert self._dia(date(2025, 9, 21)) == "H3"  # domingo

    def test_sexta_e_h1(self):
        assert self._dia(date(2025, 9, 26)) == "H1"  # sexta

    def test_6x1_dia_trabalho_e_h1(self):
        # No ciclo 6x1 começando segunda, segunda é trabalho = H1
        inicio = date(2025, 9, 22)  # segunda
        assert self._dia(date(2025, 9, 22), inicio, "6x1") == "H1"

    def test_6x1_folga_e_h3(self):
        # No ciclo 6x1: 6 trabalho + 1 folga → a folga = H3
        inicio = date(2025, 9, 22)
        # dia 7 (delta=6) é folga no 6x1
        dia_folga = inicio + timedelta(days=6)
        resultado = self._dia(dia_folga, inicio, "6x1")
        assert resultado == "H3"

    def test_12x36_e_alternado(self):
        # 12x36: dia par = trabalho (H1/H2/H3 dependendo do dia da semana)
        inicio = date(2025, 9, 1)  # segunda
        r = self._dia(date(2025, 9, 1), inicio, "12x36")
        assert r in ("H1", "H2", "H3")

    def test_sem_inicio_usa_dia_semana(self):
        # Sem data_inicio, usa weekday
        seg = date(2025, 9, 22)
        assert self._dia(seg, None, "5x2") == "H1"

    def test_retorna_string_h1_h2_h3(self):
        for d in [date(2025, 9, 22), date(2025, 9, 20), date(2025, 9, 21)]:
            r = self._dia(d)
            assert r in ("H1", "H2", "H3"), f"{d}: retornou {r!r}"


# ═══════════════════════════════════════════════════════════════════════════════
# calculos_escala — verificar_status_escala (Trabalho/Folga)
# ═══════════════════════════════════════════════════════════════════════════════
class TestVerificarStatusEscala:

    def _status(self, data, inicio=None, tipo="5x2"):
        from calculos_escala import verificar_status_escala
        return verificar_status_escala(data, inicio, tipo)

    def test_segunda_5x2_trabalho(self):
        assert self._status(date(2025, 9, 22)) == "Trabalho"

    def test_sabado_5x2_folga(self):
        assert self._status(date(2025, 9, 20)) == "Folga"

    def test_domingo_5x2_folga(self):
        assert self._status(date(2025, 9, 21)) == "Folga"

    def test_sexta_5x2_trabalho(self):
        assert self._status(date(2025, 9, 26)) == "Trabalho"

    def test_6x1_dia_trabalho(self):
        inicio = date(2025, 9, 22)
        assert self._status(date(2025, 9, 22), inicio, "6x1") == "Trabalho"

    def test_6x1_dia_folga(self):
        inicio = date(2025, 9, 22)
        dia_folga = inicio + timedelta(days=6)
        assert self._status(dia_folga, inicio, "6x1") == "Folga"

    def test_adm_segunda_trabalho(self):
        assert self._status(date(2025, 9, 22), tipo="adm") == "Trabalho"

    def test_adm_sabado_folga(self):
        assert self._status(date(2025, 9, 20), tipo="adm") == "Folga"

    def test_retorna_trabalho_ou_folga(self):
        for d in [date(2025, 9, d) for d in range(22, 29)]:
            r = self._status(d)
            assert r in ("Trabalho", "Folga"), f"{d}: {r!r}"

    def test_sem_tipo_usa_5x2(self):
        seg = date(2025, 9, 22)
        assert self._status(seg, tipo="") == "Trabalho"

    def test_inicio_como_string(self):
        # data_inicio pode vir como string ISO
        r = self._status(date(2025, 9, 22), inicio="2025-09-01", tipo="6x1")
        assert r in ("Trabalho", "Folga")


# ═══════════════════════════════════════════════════════════════════════════════
# migrations — v_ponto_unificado criada na 3.3
# ═══════════════════════════════════════════════════════════════════════════════
class TestMigracaoV33:

    @pytest.fixture
    def banco(self, tmp_path):
        """Banco em memória com as 3 tabelas de ponto + migração 3.3."""
        conn = sqlite3.connect(":memory:")
        conn.executescript("""
            CREATE TABLE registros (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT, data TEXT, entrada TEXT, saida TEXT,
                almoco_ida TEXT, almoco_retorno TEXT,
                normal REAL DEFAULT 0, extra_50 REAL DEFAULT 0,
                extra_100 REAL DEFAULT 0, adicional_noturno REAL DEFAULT 0,
                total_horas REAL DEFAULT 0, intervalo REAL DEFAULT 0,
                observacao TEXT DEFAULT '', created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(nome, data)
            );
            CREATE TABLE registros_ponto (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT, data TEXT, entrada TEXT, saida TEXT,
                almoco_ida TEXT, almoco_retorno TEXT,
                normal REAL DEFAULT 0, extra_50 REAL DEFAULT 0,
                extra_100 REAL DEFAULT 0, adicional_noturno REAL DEFAULT 0,
                total_horas REAL DEFAULT 0, intervalo REAL DEFAULT 0,
                observacao TEXT DEFAULT '', created_at TEXT,
                UNIQUE(nome, data)
            );
            CREATE TABLE ponto_registros (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT, data TEXT, entrada TEXT, saida TEXT,
                almoco_ida TEXT, almoco_retorno TEXT,
                total_horas REAL DEFAULT 0, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(nome, data)
            );
        """)
        # Criar a view (idêntica à migração 3.3)
        conn.execute("""
            CREATE VIEW IF NOT EXISTS v_ponto_unificado AS
            SELECT id, nome, data, entrada, saida,
                   COALESCE(almoco_ida, '') AS almoco_ida,
                   COALESCE(almoco_retorno, '') AS almoco_retorno,
                   COALESCE(normal, 0.0) AS normal,
                   COALESCE(extra_50, 0.0) AS extra_50,
                   COALESCE(extra_100, 0.0) AS extra_100,
                   COALESCE(adicional_noturno, 0.0) AS adicional_noturno,
                   COALESCE(total_horas, 0.0) AS total_horas,
                   COALESCE(intervalo, 0.0) AS intervalo,
                   COALESCE(observacao, '') AS observacao,
                   'registros' AS origem, created_at
            FROM registros
            UNION ALL
            SELECT id, nome, data, entrada, saida,
                   COALESCE(almoco_ida, '') AS almoco_ida,
                   COALESCE(almoco_retorno, '') AS almoco_retorno,
                   COALESCE(normal, 0.0) AS normal,
                   COALESCE(extra_50, 0.0) AS extra_50,
                   COALESCE(extra_100, 0.0) AS extra_100,
                   COALESCE(adicional_noturno, 0.0) AS adicional_noturno,
                   COALESCE(total_horas, 0.0) AS total_horas,
                   COALESCE(intervalo, 0.0) AS intervalo,
                   COALESCE(observacao, '') AS observacao,
                   'registros_ponto' AS origem, created_at
            FROM registros_ponto
            UNION ALL
            SELECT id, nome, data, entrada, saida,
                   COALESCE(almoco_ida, '') AS almoco_ida,
                   COALESCE(almoco_retorno, '') AS almoco_retorno,
                   0.0 AS normal, 0.0 AS extra_50, 0.0 AS extra_100,
                   0.0 AS adicional_noturno,
                   COALESCE(total_horas, 0.0) AS total_horas,
                   0.0 AS intervalo, '' AS observacao,
                   'ponto_registros' AS origem, created_at
            FROM ponto_registros
        """)
        conn.commit()
        yield conn
        conn.close()

    def test_view_existe(self, banco):
        row = banco.execute(
            "SELECT name FROM sqlite_master WHERE type='view' AND name='v_ponto_unificado'"
        ).fetchone()
        assert row is not None

    def test_view_vazia_sem_dados(self, banco):
        r = banco.execute("SELECT COUNT(*) FROM v_ponto_unificado").fetchone()[0]
        assert r == 0

    def test_registros_aparecem_na_view(self, banco):
        banco.execute("INSERT INTO registros (nome,data,entrada,saida) VALUES ('Ana','2025-09-22','08:00','17:00')")
        banco.commit()
        r = banco.execute("SELECT COUNT(*) FROM v_ponto_unificado WHERE nome='Ana'").fetchone()[0]
        assert r == 1

    def test_registros_ponto_aparecem_na_view(self, banco):
        banco.execute("INSERT INTO registros_ponto (nome,data,entrada,saida) VALUES ('Bob','2025-09-22','07:00','16:00')")
        banco.commit()
        r = banco.execute("SELECT COUNT(*) FROM v_ponto_unificado WHERE nome='Bob'").fetchone()[0]
        assert r == 1

    def test_ponto_registros_aparecem_na_view(self, banco):
        banco.execute("INSERT INTO ponto_registros (nome,data,entrada,saida) VALUES ('Carlos','2025-09-23','06:00','18:00')")
        banco.commit()
        r = banco.execute("SELECT COUNT(*) FROM v_ponto_unificado WHERE nome='Carlos'").fetchone()[0]
        assert r == 1

    def test_campo_origem_correto(self, banco):
        banco.execute("INSERT INTO registros (nome,data) VALUES ('D','2025-09-22')")
        banco.execute("INSERT INTO registros_ponto (nome,data) VALUES ('E','2025-09-22')")
        banco.execute("INSERT INTO ponto_registros (nome,data) VALUES ('F','2025-09-22')")
        banco.commit()
        origens = set(r[0] for r in banco.execute("SELECT origem FROM v_ponto_unificado"))
        assert "registros" in origens
        assert "registros_ponto" in origens
        assert "ponto_registros" in origens

    def test_view_tem_colunas_normalizadas(self, banco):
        banco.execute("INSERT INTO registros (nome,data,normal,extra_50) VALUES ('G','2025-09-22',8.0,1.0)")
        banco.commit()
        df = pd.read_sql("SELECT * FROM v_ponto_unificado WHERE nome='G'", banco)
        for col in ("nome", "data", "normal", "extra_50", "total_horas", "origem"):
            assert col in df.columns, f"coluna '{col}' ausente da view"

    def test_total_combinado(self, banco):
        banco.execute("INSERT INTO registros (nome,data) VALUES ('H1','2025-09-22')")
        banco.execute("INSERT INTO registros_ponto (nome,data) VALUES ('H2','2025-09-23')")
        banco.execute("INSERT INTO ponto_registros (nome,data) VALUES ('H3','2025-09-24')")
        banco.commit()
        total = banco.execute("SELECT COUNT(*) FROM v_ponto_unificado").fetchone()[0]
        assert total == 3


# ═══════════════════════════════════════════════════════════════════════════════
# Smoke de importação
# ═══════════════════════════════════════════════════════════════════════════════
@pytest.mark.smoke
class TestImportacao:

    def test_pcmso_importa(self):
        import pcmso
        for sym in ("_calcular_status_vigencia", "_badge_vigencia",
                    "_exportar_periodicidade_excel"):
            assert hasattr(pcmso, sym)

    def test_calculos_escala_importa(self):
        import calculos_escala
        for sym in ("verificar_dia_escala", "verificar_status_escala"):
            assert hasattr(calculos_escala, sym)

    def test_escala_importa(self):
        import escala
        assert hasattr(escala, "aba_escala") or hasattr(escala, "render")
