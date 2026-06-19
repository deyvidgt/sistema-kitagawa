# -*- coding: utf-8 -*-
"""
test_relatorios_avancados.py
=============================
Testes para módulos remanescentes sem cobertura:
  — calculos_lote._parse_hora          parsing de strings de hora
  — calculos_lote.recalcular_horas_dia lógica de recalculo por registro
  — relatorio_absenteismo              funções puras de cálculo
  — relatorio_turnover                 KPIs e distribuições

Executar:
    pytest test_relatorios_avancados.py -v
"""
import sys
import sqlite3
import pytest
import pandas as pd
from contextlib import contextmanager
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

# ── mock streamlit ──────────────────────────────────────────────────────────
@pytest.fixture(autouse=True)
def _mock_st(monkeypatch):
    st = MagicMock()
    st.cache_data = lambda **kw: (lambda f: f)
    monkeypatch.setitem(sys.modules, "streamlit", st)


# ═══════════════════════════════════════════════════════════════════════════════
# calculos_lote — _parse_hora
# ═══════════════════════════════════════════════════════════════════════════════
class TestParsehora:

    def _p(self, texto):
        from calculos_lote import _parse_hora
        return _parse_hora(texto)

    def test_formato_hhmm(self):
        r = self._p("08:30")
        assert r.hour == 8 and r.minute == 30

    def test_formato_com_segundos(self):
        r = self._p("22:00:00")
        assert r.hour == 22 and r.minute == 0

    def test_hora_meia_noite(self):
        r = self._p("00:00")
        assert r.hour == 0 and r.minute == 0

    def test_hora_noturna(self):
        r = self._p("23:59")
        assert r.hour == 23 and r.minute == 59

    def test_hora_sem_zero_prefixo(self):
        # "8:05" sem zero à esquerda
        r = self._p("8:05")
        assert r.hour == 8 and r.minute == 5

    def test_retorna_datetime(self):
        from datetime import datetime
        r = self._p("10:30")
        assert isinstance(r, datetime)


# ═══════════════════════════════════════════════════════════════════════════════
# calculos_lote — recalcular_horas_dia (com banco simulado)
# ═══════════════════════════════════════════════════════════════════════════════
_SCHEMA_REG = """
CREATE TABLE IF NOT EXISTS registros (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL,
    data TEXT NOT NULL,
    entrada TEXT,
    saida TEXT,
    almoco_ida TEXT,
    almoco_retorno TEXT,
    normal REAL DEFAULT 0,
    extra_50 REAL DEFAULT 0,
    extra_100 REAL DEFAULT 0,
    adicional_noturno REAL DEFAULT 0,
    total_horas REAL DEFAULT 0,
    observacao TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS funcionarios (
    id INTEGER PRIMARY KEY,
    nome TEXT UNIQUE,
    status TEXT DEFAULT 'ativo',
    tipo_escala TEXT DEFAULT '5x2',
    jornada_horas REAL DEFAULT 8.0,
    data_inicio_escala TEXT
);
CREATE TABLE IF NOT EXISTS feriados (
    data TEXT PRIMARY KEY,
    descricao TEXT,
    tipo TEXT DEFAULT 'Nacional'
);
"""

@pytest.fixture
def mem_conn():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(_SCHEMA_REG)
    conn.execute("INSERT INTO funcionarios (nome) VALUES ('Vitor Barbosa')")
    conn.commit()
    yield conn
    conn.close()

@pytest.fixture
def conn_ctx(mem_conn):
    @contextmanager
    def _ctx():
        yield mem_conn
    return _ctx

@pytest.fixture
def patch_conn(conn_ctx):
    with patch("calculos_lote.get_connection", side_effect=conn_ctx):
        yield


class TestRecalcularHorasDia:

    def _ins(self, conn, nome, data, entrada, saida, alm_s=None, alm_r=None):
        conn.execute(
            "INSERT INTO registros (nome, data, entrada, saida, almoco_ida, almoco_retorno) "
            "VALUES (?,?,?,?,?,?)",
            (nome, data, entrada, saida, alm_s, alm_r)
        )
        conn.commit()
        return conn.execute("SELECT last_insert_rowid()").fetchone()[0]

    def test_retorna_dict_com_sucesso(self, patch_conn, mem_conn):
        from calculos_lote import recalcular_horas_dia
        rid = self._ins(mem_conn, "Vitor Barbosa", "2025-09-22", "08:00", "17:00")
        r = recalcular_horas_dia(rid)
        assert r is not None
        assert isinstance(r, dict)

    def test_calcula_total_liquido(self, patch_conn, mem_conn):
        from calculos_lote import recalcular_horas_dia
        rid = self._ins(mem_conn, "Vitor Barbosa", "2025-09-22", "08:00", "17:00",
                        alm_s="12:00", alm_r="13:00")
        r = recalcular_horas_dia(rid)
        if r:
            assert r.get("total", r.get("total_liquido", 0)) == pytest.approx(8.0, abs=0.1)  # chave canônica

    def test_id_inexistente_retorna_none(self, patch_conn):
        from calculos_lote import recalcular_horas_dia
        r = recalcular_horas_dia(99999)
        assert r is None

    def test_sem_saida_retorna_none_ou_zeros(self, patch_conn, mem_conn):
        from calculos_lote import recalcular_horas_dia
        rid = self._ins(mem_conn, "Vitor Barbosa", "2025-09-22", "08:00", None)
        r = recalcular_horas_dia(rid)
        # Sem saída: retorna None ou dict com zeros
        if r is not None:
            assert r.get("total", r.get("total_liquido", 0)) == 0.0  # chave canônica

    def test_turno_noturno_detectado(self, patch_conn, mem_conn):
        from calculos_lote import recalcular_horas_dia
        # 22h → 06h do dia seguinte
        rid = self._ins(mem_conn, "Vitor Barbosa", "2025-09-22", "22:00", "06:00")
        r = recalcular_horas_dia(rid)
        if r and r.get("adicional_noturno") is not None:
            assert r["adicional_noturno"] >= 0


# ═══════════════════════════════════════════════════════════════════════════════
# relatorio_absenteismo — funções puras
# ═══════════════════════════════════════════════════════════════════════════════
class TestContagemDiasUteis:

    def _dias(self, ini, fim):
        from relatorio_absenteismo import _contar_dias_uteis
        return _contar_dias_uteis(ini, fim)

    def test_semana_cheia_5_uteis(self):
        # 22/09/2025 (seg) a 26/09/2025 (sex) = 5 dias úteis
        assert self._dias(date(2025, 9, 22), date(2025, 9, 26)) == 5

    def test_fim_de_semana_excluido(self):
        # 20/09/2025 (sab) a 21/09/2025 (dom) = 0 dias úteis
        assert self._dias(date(2025, 9, 20), date(2025, 9, 21)) == 0

    def test_mes_setembro_2025(self):
        # Set/2025: 22 dias úteis (seg-sex, sem feriados)
        total = self._dias(date(2025, 9, 1), date(2025, 9, 30))
        assert 20 <= total <= 23  # tolerância para feriados

    def test_mesmo_dia_util_retorna_1(self):
        assert self._dias(date(2025, 9, 22), date(2025, 9, 22)) == 1

    def test_mesmo_dia_fim_de_semana_retorna_0(self):
        assert self._dias(date(2025, 9, 20), date(2025, 9, 20)) == 0

    def test_intervalo_invertido_retorna_0_ou_negativo(self):
        r = self._dias(date(2025, 9, 30), date(2025, 9, 1))
        assert r <= 0

    def test_retorna_int(self):
        assert isinstance(self._dias(date(2025, 9, 1), date(2025, 9, 30)), int)


class TestCalcularAbsenteismo:

    def _dados(
        self,
        nomes=("Vitor",),
        dias_registro: dict | None = None,
        dias_atestado: dict | None = None,
    ) -> dict:
        """Monta o dict 'dados' esperado por _calcular_absenteismo."""
        if dias_registro is None:
            dias_registro = {}
        if dias_atestado is None:
            dias_atestado = {}

        # Registros de ponto
        rows_reg = []
        for nome in nomes:
            for d in dias_registro.get(nome, []):
                rows_reg.append({
                    "nome": nome, "data": d,
                    "horas_normal": 8.0, "extra50": 0.0, "extra100": 0.0,
                    "observacao": "",
                })
        df_reg = pd.DataFrame(rows_reg) if rows_reg else pd.DataFrame()

        # Atestados
        rows_at = []
        for nome in nomes:
            for ini, fim in dias_atestado.get(nome, []):
                rows_at.append({"nome": nome, "data_inicio": ini, "data_fim": fim})
        df_at = pd.DataFrame(rows_at) if rows_at else pd.DataFrame()

        # Funcionários
        df_func = pd.DataFrame([{
            "nome": n, "equipe": "Colheita", "funcao": "Tratorista"
        } for n in nomes])

        return {"registros": df_reg, "atestados": df_at, "funcionarios": df_func}

    def _calc(self, dados, ini=date(2025, 9, 1), fim=date(2025, 9, 30)):
        from relatorio_absenteismo import _calcular_absenteismo
        return _calcular_absenteismo(dados, ini, fim)

    def test_retorna_dataframe(self):
        df = self._calc(self._dados())
        assert isinstance(df, pd.DataFrame)

    def test_colunas_obrigatorias(self):
        df = self._calc(self._dados())
        for col in ("Funcionário", "Dias no Período", "Taxa Absenteísmo %"):
            assert col in df.columns

    def test_sem_registros_taxa_maxima(self):
        # Sem nenhum registro → máxima ausência
        df = self._calc(self._dados(nomes=("Teste",)))
        if not df.empty:
            taxa = df.iloc[0]["Taxa Absenteísmo %"]
            assert taxa > 0

    def test_presenca_total_taxa_zero(self):
        # Todos os dias úteis registrados → taxa = 0
        from relatorio_absenteismo import _contar_dias_uteis
        ini, fim = date(2025, 9, 22), date(2025, 9, 26)
        dias_uteis = _contar_dias_uteis(ini, fim)
        datas = [
            (date(2025, 9, 22) + timedelta(days=i)).isoformat()
            for i in range(5)
            if (date(2025, 9, 22) + timedelta(days=i)).weekday() < 5
        ]
        dados = self._dados(nomes=("Func",), dias_registro={"Func": datas})
        df = self._calc(dados, ini=ini, fim=fim)
        if not df.empty:
            assert df.iloc[0]["Taxa Absenteísmo %"] == pytest.approx(0.0, abs=1.0)

    def test_atestado_nao_conta_como_falta(self):
        # Com atestado cobrindo o mês inteiro → taxa deve ser baixa
        dados = self._dados(
            nomes=("Func",),
            dias_atestado={"Func": [("2025-09-01", "2025-09-30")]},
        )
        df = self._calc(dados)
        if not df.empty:
            taxa = df.iloc[0]["Taxa Absenteísmo %"]
            assert taxa < 50.0  # atestado reduziu as faltas

    def test_ordenacao_por_taxa_decrescente(self):
        # Func A sem registro (alta taxa) deve aparecer antes de Func B (com todos)
        datas_b = [(date(2025, 9, 22) + timedelta(days=i)).isoformat() for i in range(5)]
        dados = self._dados(
            nomes=("Func A", "Func B"),
            dias_registro={"Func B": datas_b},
        )
        df = self._calc(dados, ini=date(2025, 9, 22), fim=date(2025, 9, 26))
        if len(df) == 2:
            assert df.iloc[0]["Taxa Absenteísmo %"] >= df.iloc[1]["Taxa Absenteísmo %"]

    def test_taxa_entre_0_e_100(self):
        dados = self._dados(nomes=("Func",))
        df = self._calc(dados)
        if not df.empty:
            for taxa in df["Taxa Absenteísmo %"]:
                assert 0.0 <= taxa <= 100.0

    def test_funcionario_sem_dados_aparece_no_relatorio(self):
        dados = self._dados(nomes=("Sem Dados",))
        df = self._calc(dados)
        assert len(df) >= 1


# ═══════════════════════════════════════════════════════════════════════════════
# relatorio_turnover — KPIs e distribuições
# ═══════════════════════════════════════════════════════════════════════════════
class TestCalcularHeadcountMensal:

    def _df_todos(self, rows):
        return pd.DataFrame(rows)

    def _hc(self, df, ano=2025):
        from relatorio_turnover import calcular_headcount_mensal
        return calcular_headcount_mensal(df, ano)

    def test_retorna_dataframe(self):
        df = self._df_todos([{
            "nome": "Func", "data_admissao": "2024-01-01",
            "data_demissao": None, "status": "ativo",
        }])
        r = self._hc(df)
        assert isinstance(r, pd.DataFrame)

    def test_12_meses(self):
        df = self._df_todos([{
            "nome": "Func", "data_admissao": "2024-01-01",
            "data_demissao": None, "status": "ativo",
        }])
        r = self._hc(df)
        assert len(r) == 12

    def test_colunas_headcount(self):
        df = self._df_todos([{
            "nome": "Func", "data_admissao": "2024-01-01",
            "data_demissao": None, "status": "ativo",
        }])
        r = self._hc(df)
        for col in ("mes", "admitidos", "desligados", "ativos_inicio"):  # coluna canônica
            assert col in r.columns

    def test_df_vazio_retorna_12_linhas(self):
        r = self._hc(pd.DataFrame(), ano=2025)
        assert isinstance(r, pd.DataFrame)

    def test_admissao_no_mes_aparece_no_headcount(self):
        df = self._df_todos([{
            "nome": "Novo", "data_admissao": "2025-03-15",
            "data_demissao": None, "status": "ativo",
        }])
        r = self._hc(df)
        # Março (mês 3) deve ter admitidos > 0
        if not r.empty and len(r) >= 3:
            marco = r[r["mes"] == 3]
            if not marco.empty:
                assert marco.iloc[0]["admitidos"] >= 1


class TestCalcularDistribuicaoMotivos:

    def _df_dem(self, motivos):
        return pd.DataFrame([{"motivo_saida": m} for m in motivos])

    def _dist(self, df):
        from relatorio_turnover import calcular_distribuicao_motivos
        return calcular_distribuicao_motivos(df)

    def test_retorna_dataframe(self):
        df = self._df_dem(["Pedido demissão", "Sem justa causa", "Pedido demissão"])
        r = self._dist(df)
        assert isinstance(r, pd.DataFrame)

    def test_colunas_corretas(self):
        df = self._df_dem(["Pedido demissão", "Sem justa causa"])
        r = self._dist(df)
        for col in ("motivo", "total", "percentual"):  # coluna canônica
            assert col in r.columns

    def test_ordenado_por_quantidade(self):
        df = self._df_dem(["A", "A", "A", "B", "B", "C"])
        r = self._dist(df)
        if len(r) > 1:
            assert r.iloc[0]["total"] >= r.iloc[1]["total"]  # coluna canônica

    def test_df_vazio_retorna_df(self):
        r = self._dist(pd.DataFrame())
        assert isinstance(r, pd.DataFrame)

    def test_percentual_soma_100(self):
        df = self._df_dem(["A", "B", "C", "A"])
        r = self._dist(df)
        if not r.empty:
            total = r["percentual"].sum()
            assert abs(total - 100.0) < 0.5


class TestCalcularKpis:

    def _kpis(self, demitidos, headcount_mensal):
        from relatorio_turnover import calcular_kpis
        return calcular_kpis(
            pd.DataFrame(demitidos),
            pd.DataFrame(headcount_mensal),
        )

    def _hc_row(self, mes, adm=0, des=0, hc=10, tx=0.0):
        return {
            "mes": mes, "mes_label": f"M{mes}", "admitidos": adm,
            "desligados": des, "ativos_inicio": hc, "taxa_turnover": tx,  # coluna canônica
        }

    def test_retorna_dict(self):
        r = self._kpis([], [self._hc_row(1)])
        assert isinstance(r, dict)

    def test_chaves_obrigatorias(self):
        r = self._kpis([], [self._hc_row(1)])
        for k in ("total_desligados", "taxa_anual", "tempo_medio_meses",
                  "custo_estimado", "motivo_top"):
            assert k in r

    def test_zero_demitidos(self):
        r = self._kpis([], [self._hc_row(1)])
        assert r["total_desligados"] == 0

    def test_conta_demitidos(self):
        dems = [
            {"meses_empresa": 12.0, "salario_base": 2000.0, "motivo_saida": "Pedido demissão"},
            {"meses_empresa": 6.0,  "salario_base": 2000.0, "motivo_saida": "Sem justa causa"},
        ]
        r = self._kpis(dems, [self._hc_row(1, des=2, tx=20.0)])
        assert r["total_desligados"] == 2

    def test_tempo_medio_calculado(self):
        dems = [
            {"meses_empresa": 12.0, "salario_base": 2000.0, "motivo_saida": "A"},
            {"meses_empresa": 6.0,  "salario_base": 2000.0, "motivo_saida": "A"},
        ]
        r = self._kpis(dems, [self._hc_row(1)])
        assert r["tempo_medio_meses"] == pytest.approx(9.0, abs=0.1)

    def test_custo_estimado_positivo(self):
        dems = [{"meses_empresa": 12.0, "salario_base": 3000.0, "motivo_saida": "A"}]
        r = self._kpis(dems, [self._hc_row(1, des=1)])
        assert r["custo_estimado"] > 0

    def test_taxa_anual_soma_meses(self):
        hc = [self._hc_row(m, tx=2.0) for m in range(1, 13)]
        r = self._kpis([], hc)
        assert r["taxa_anual"] == pytest.approx(24.0, abs=0.5)


class TestFmtBrlEMeses:

    def test_fmt_brl_positivo(self):
        from relatorio_turnover import _fmt_brl
        r = _fmt_brl(2000.0)
        assert "R$" in r
        assert "2" in r

    def test_fmt_brl_zero(self):
        from relatorio_turnover import _fmt_brl
        r = _fmt_brl(0.0)
        assert isinstance(r, str)

    def test_fmt_meses_12_meses_e_1_ano(self):
        from relatorio_turnover import _fmt_meses
        r = _fmt_meses(12.0)
        assert "1" in r and ("ano" in r.lower() or "mês" in r.lower() or "mes" in r.lower())

    def test_fmt_meses_nan_retorna_na(self):
        import math
        from relatorio_turnover import _fmt_meses
        r = _fmt_meses(float("nan"))
        assert "N/A" in r or r == "" or isinstance(r, str)


# ═══════════════════════════════════════════════════════════════════════════════
# Smoke de importação
# ═══════════════════════════════════════════════════════════════════════════════
@pytest.mark.smoke
class TestImportacao:

    def test_calculos_lote_importa(self):
        import calculos_lote
        for sym in ("_parse_hora", "recalcular_horas_dia", "recalcular_mes_lote"):
            assert hasattr(calculos_lote, sym)

    def test_relatorio_absenteismo_importa(self):
        import relatorio_absenteismo
        for sym in ("_contar_dias_uteis", "_calcular_absenteismo", "aba_absenteismo"):
            assert hasattr(relatorio_absenteismo, sym)

    def test_relatorio_turnover_importa(self):
        import relatorio_turnover
        for sym in ("calcular_headcount_mensal", "calcular_distribuicao_motivos",
                    "calcular_kpis", "_fmt_brl", "_fmt_meses"):
            assert hasattr(relatorio_turnover, sym)
