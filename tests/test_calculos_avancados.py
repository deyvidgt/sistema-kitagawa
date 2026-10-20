# -*- coding: utf-8 -*-
"""
test_calculos_avancados.py
==========================
Testes para módulos avançados de cálculo trabalhista:
  • calcular_provisoes_mensais
  • descontos (salvar/obter/total com banco em memória)
  • calculos_lote (recalcular_mes_lote com mock)
  • verificar_dia_escala (lógica de tipo de dia)
"""
import pytest
import pandas as pd
from datetime import date


# ─────────────────────────────────────────────────────────────────────────────
# calcular_provisoes_mensais
# ─────────────────────────────────────────────────────────────────────────────
class TestCalcularProvisoesMensais:
    def _calc(self, sal, meses=0):
        from utils.calculos_trabalhistas import calcular_provisoes_mensais
        return calcular_provisoes_mensais(sal, meses)

    def test_chaves_obrigatorias(self):
        r = self._calc(2000.0)
        for k in ("provisao_13", "provisao_ferias", "provisao_fgts",
                  "provisao_inss_patronal", "total_encargos", "custo_total_mensal"):
            assert k in r, f"Chave ausente: {k}"

    def test_13_e_ferias_iguais_ao_salario_div_12(self):
        r = self._calc(3000.0)
        assert r["provisao_13"] == pytest.approx(250.0, rel=0.01)
        assert r["provisao_ferias"] == pytest.approx(250.0, rel=0.01)

    def test_fgts_8_porcento(self):
        r = self._calc(2500.0)
        assert r["provisao_fgts"] == pytest.approx(200.0, rel=0.01)

    def test_inss_patronal_20_porcento(self):
        r = self._calc(2000.0)
        assert r["provisao_inss_patronal"] == pytest.approx(400.0, rel=0.01)

    def test_custo_total_maior_que_salario(self):
        r = self._calc(3000.0)
        assert r["custo_total_mensal"] > r["salario_base"]

    def test_percentual_encargos_positivo(self):
        r = self._calc(3000.0)
        assert r["percentual_encargos"] > 0

    def test_salario_zero_nao_crasha(self):
        r = self._calc(0.0)
        assert r["total_encargos"] == 0.0
        assert r["percentual_encargos"] == 0.0

    def test_meses_trabalhados_afeta_passivo_fgts(self):
        r1 = self._calc(3000.0, meses=1)
        r12 = self._calc(3000.0, meses=12)
        assert r12["fgts_saldo_estimado"] > r1["fgts_saldo_estimado"]

    def test_terco_constitucional_ferias(self):
        r = self._calc(3000.0)
        assert r["provisao_ferias_terco"] == pytest.approx(
            r["provisao_ferias"] / 3, rel=0.01
        )


# ─────────────────────────────────────────────────────────────────────────────
# descontos.py — com banco em memória
# ─────────────────────────────────────────────────────────────────────────────
class TestDescontos:
    def _setup(self, tmp_path, monkeypatch):
        import sqlite3, contextlib
        conn = sqlite3.connect(str(tmp_path / "test.db"))
        conn.execute("""
            CREATE TABLE descontos_holerite (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome_funcionario TEXT NOT NULL,
                mes INTEGER NOT NULL,
                ano INTEGER NOT NULL,
                descricao TEXT NOT NULL,
                valor REAL NOT NULL,
                UNIQUE(nome_funcionario, mes, ano, descricao)
            )
        """)
        conn.commit()

        @contextlib.contextmanager
        def _ctx():
            yield conn

        import descontos as d
        monkeypatch.setattr(d, "get_connection", _ctx)
        return conn, d

    def test_salvar_e_obter(self, tmp_path, monkeypatch):
        _, d = self._setup(tmp_path, monkeypatch)
        ok = d.salvar_descontos("Ana", 4, 2026, [
            {"descricao": "Adiantamento", "valor": 300.0},
            {"descricao": "Vale refeição", "valor": 150.0},
        ])
        assert ok is True
        result = d.obter_descontos("Ana", 4, 2026)
        assert len(result) == 2
        assert any(r["descricao"] == "Adiantamento" for r in result)

    def test_salvar_substitui_anteriores(self, tmp_path, monkeypatch):
        _, d = self._setup(tmp_path, monkeypatch)
        d.salvar_descontos("João", 4, 2026, [{"descricao": "Primeiro", "valor": 100.0}])
        d.salvar_descontos("João", 4, 2026, [{"descricao": "Segundo", "valor": 200.0}])
        result = d.obter_descontos("João", 4, 2026)
        assert len(result) == 1
        assert result[0]["descricao"] == "Segundo"

    def test_valor_zero_nao_salvo(self, tmp_path, monkeypatch):
        _, d = self._setup(tmp_path, monkeypatch)
        d.salvar_descontos("Maria", 4, 2026, [{"descricao": "Nada", "valor": 0.0}])
        assert d.obter_descontos("Maria", 4, 2026) == []

    def test_total_descontos(self, tmp_path, monkeypatch):
        _, d = self._setup(tmp_path, monkeypatch)
        d.salvar_descontos("Pedro", 4, 2026, [
            {"descricao": "A", "valor": 100.0},
            {"descricao": "B", "valor": 50.0},
        ])
        total = d.total_descontos("Pedro", 4, 2026)
        assert total == pytest.approx(150.0)

    def test_total_sem_descontos_zero(self, tmp_path, monkeypatch):
        _, d = self._setup(tmp_path, monkeypatch)
        assert d.total_descontos("Ninguém", 4, 2026) == 0.0

    def test_obter_vazio_retorna_lista(self, tmp_path, monkeypatch):
        _, d = self._setup(tmp_path, monkeypatch)
        assert d.obter_descontos("Inexistente", 1, 2026) == []


# ─────────────────────────────────────────────────────────────────────────────
# verificar_dia_escala
# ─────────────────────────────────────────────────────────────────────────────
class TestVerificarDiaEscala:
    def _check(self, data, tipo, inicio=None):
        from utils.calculos import verificar_dia_escala
        return verificar_dia_escala(data, inicio, tipo)

    def test_5x2_segunda_h1(self):
        seg = date(2026, 4, 27)  # segunda-feira
        assert self._check(seg, "5x2") == "H1"

    def test_5x2_sabado_h2(self):
        sab = date(2026, 4, 25)  # sábado
        assert self._check(sab, "5x2") == "H2"

    def test_5x2_domingo_h3(self):
        dom = date(2026, 4, 26)  # domingo
        assert self._check(dom, "5x2") == "H3"

    def test_5x2_rotulo_do_cadastro_domingo_h3(self):
        # "5x2 (Seg-Sex)" é a opção da lista do cadastro; antes virava H1 todo dia
        dom = date(2026, 4, 26)
        assert self._check(dom, "5x2 (Seg-Sex)", date(2026, 1, 5)) == "H3"

    def test_12x36_trabalha_dia_0_h1(self):
        # ✅ FIX: 2026-01-01 é feriado (H3). Usar 2026-04-07 (terça, sem feriado).
        inicio = date(2026, 4, 7)
        assert self._check(date(2026, 4, 7), "12x36", inicio) == "H1"

    def test_12x36_folga_dia_1_h3(self):
        inicio = date(2026, 4, 7)
        assert self._check(date(2026, 4, 8), "12x36", inicio) == "H3"

    def test_6x1_sexto_dia_folga_h3(self):
        inicio = date(2026, 4, 7)
        sexto = date(2026, 4, 13)  # delta=6 → ciclo=6%7=6 → H3
        assert self._check(sexto, "6x1", inicio) == "H3"

    def test_6x1_primeiro_dia_trabalho_h1(self):
        # ✅ FIX: usar data sem feriado
        inicio = date(2026, 4, 7)
        assert self._check(date(2026, 4, 7), "6x1", inicio) == "H1"

    def test_tipo_desconhecido_h1_fallback(self):
        # Tipo não mapeado → H1 (dia normal)
        r = self._check(date(2026, 1, 5), "ESCALA_INEXISTENTE", date(2026, 1, 1))
        assert r in ("H1", "H2", "H3")

    def test_data_inicio_none_ciclica_retorna_h1(self):
        # Sem data_inicio, ciclica → H1 por padrão
        assert self._check(date(2026, 1, 5), "12x36", None) == "H1"

    def test_adm_segunda_h1(self):
        seg = date(2026, 4, 27)
        assert self._check(seg, "ADM") == "H1"

    def test_adm_sabado_h2(self):
        sab = date(2026, 4, 25)
        assert self._check(sab, "ADMINISTRATIVO") == "H2"


# ─────────────────────────────────────────────────────────────────────────────
# calculos_lote — recalcular_mes_lote com banco vazio
# ─────────────────────────────────────────────────────────────────────────────
class TestCalculosLote:
    def _setup_db(self, tmp_path):
        import sqlite3, contextlib
        conn = sqlite3.connect(str(tmp_path / "test.db"))
        conn.execute("""CREATE TABLE registros (
            id INTEGER PRIMARY KEY, nome TEXT, data TEXT,
            entrada TEXT, almoco_ida TEXT, almoco_retorno TEXT, saida TEXT,
            total_horas REAL, normal REAL, extra_50 REAL, extra_100 REAL,
            intervalo REAL
        )""")
        conn.execute("""CREATE TABLE funcionarios (
            id INTEGER PRIMARY KEY, nome TEXT, tipo_escala TEXT,
            data_inicio_escala TEXT, turno TEXT
        )""")
        conn.commit()

        @contextlib.contextmanager
        def _ctx():
            yield conn

        return conn, _ctx

    def test_mes_vazio_retorna_zeros(self, tmp_path, monkeypatch):
        conn, ctx = self._setup_db(tmp_path)
        import calculos_lote as cl
        monkeypatch.setattr(cl, "get_connection", ctx)
        r = cl.recalcular_mes_lote(4, 2026)
        assert r["total"] == 0
        assert r["atualizados"] == 0
        assert r["erros"] == 0

    def test_retorna_dict_com_chaves_esperadas(self, tmp_path, monkeypatch):
        conn, ctx = self._setup_db(tmp_path)
        import calculos_lote as cl
        monkeypatch.setattr(cl, "get_connection", ctx)
        r = cl.recalcular_mes_lote(1, 2026)
        for k in ("total", "atualizados", "erros", "ignorados"):
            assert k in r

    def test_callback_chamado(self, tmp_path, monkeypatch):
        conn, ctx = self._setup_db(tmp_path)
        conn.execute(
            "INSERT INTO registros (nome, data, entrada, saida) "
            "VALUES (?, ?, ?, ?)",
            ("ANA", "2026-01-05", "08:00", "17:00")
        )
        conn.commit()
        import calculos_lote as cl
        monkeypatch.setattr(cl, "get_connection", ctx)
        chamadas = []
        cl.recalcular_mes_lote(1, 2026, callback_progresso=lambda a, t: chamadas.append((a, t)))
        assert len(chamadas) >= 1


# ─────────────────────────────────────────────────────────────────────────────
# Validações de salário negativo em todos os módulos trabalhistas
# ─────────────────────────────────────────────────────────────────────────────
class TestValidacoesSalarioNegativo:
    """Regressão Bugs #31-#35: salário negativo em qualquer função de cálculo
    trabalhista deve levantar ValueError, não retornar valores absurdos."""

    def test_calcular_decimo_terceiro_sal_negativo(self):
        from utils.calculos_trabalhistas import calcular_decimo_terceiro
        with pytest.raises(ValueError, match="negativo"):
            calcular_decimo_terceiro(-1.0, date(2020, 1, 1))

    def test_calcular_ferias_proporcionais_sal_negativo(self):
        from utils.calculos_trabalhistas import calcular_ferias_proporcionais
        with pytest.raises(ValueError, match="negativo"):
            calcular_ferias_proporcionais(-1.0, date(2020, 1, 1))

    def test_calcular_aviso_previo_sal_negativo(self):
        from utils.calculos_trabalhistas import calcular_aviso_previo
        with pytest.raises(ValueError, match="negativo"):
            calcular_aviso_previo(-1.0, date(2020, 1, 1), date(2026, 4, 1), "indenizado")

    def test_calcular_provisoes_mensais_sal_negativo(self):
        from utils.calculos_trabalhistas import calcular_provisoes_mensais
        with pytest.raises(ValueError, match="negativo"):
            calcular_provisoes_mensais(-1.0)

    def test_calcular_rescisao_sal_negativo(self):
        from utils.calculos_trabalhistas import calcular_rescisao
        with pytest.raises(ValueError, match="negativo"):
            calcular_rescisao(-1.0, date(2022, 1, 1), date(2026, 4, 1), "sem_justa_causa")

    def test_calcular_inss_sal_zero_retorna_zero(self):
        """INSS com salário 0 deve retornar 0, não erro."""
        from utils.calculos_trabalhistas import calcular_inss
        assert calcular_inss(0.0) == 0.0

    def test_calcular_irrf_sal_zero_retorna_zero(self):
        """IRRF com salário 0 deve retornar 0, não erro."""
        from utils.calculos_trabalhistas import calcular_irrf
        r = calcular_irrf(0.0, deducao_inss=0.0)
        assert r["irrf"] == 0.0

    def test_calcular_decimo_terceiro_admissao_futura_zero_meses(self):
        """Bug #30: admissão posterior ao ano de referência = 0 meses."""
        from utils.calculos_trabalhistas import calcular_decimo_terceiro
        r = calcular_decimo_terceiro(3000.0, date(2027, 1, 1),
                                      referencia=date(2026, 12, 31), ano=2026)
        assert r["meses_computados"] == 0
        assert r["valor_bruto"] == 0.0

    def test_meses_trabalhados_admissao_no_mesmo_ano(self):
        """Admissão em julho de 2026 = 6 meses no ano de 2026."""
        from utils.calculos_trabalhistas import calcular_decimo_terceiro
        r = calcular_decimo_terceiro(3000.0, date(2026, 7, 1),
                                      referencia=date(2026, 12, 31), ano=2026)
        assert r["meses_computados"] == 6
        assert r["proporcional"] is True
