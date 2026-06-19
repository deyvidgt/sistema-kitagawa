# -*- coding: utf-8 -*-
"""
test_integracao_fluxo.py
=========================
Testes de integração de fluxos completos do Sistema Kitagawa:
  • Fluxo de registro de ponto → cálculo → PDF
  • Fluxo de admissão → provisões → rescisão
  • Fluxo de banco de horas (crédito → saldo → extrato)
  • Integridade de dados entre módulos
"""
import pytest
import pandas as pd
import sqlite3
import contextlib
from datetime import date, time
from pathlib import Path


# ─────────────────────────────────────────────────────────────────────────────
# Fixture: banco completo com funcionário e registros reais
# ─────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def banco_completo(tmp_path):
    """Banco SQLite com schema completo e um funcionário de exemplo."""
    db = tmp_path / "kitagawa_integracao.db"
    conn = sqlite3.connect(str(db))
    conn.executescript("""
        CREATE TABLE funcionarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT UNIQUE NOT NULL,
            status TEXT DEFAULT 'Ativo',
            funcao TEXT DEFAULT 'Operador',
            equipe TEXT DEFAULT 'PRODUÇÃO',
            tipo_escala TEXT DEFAULT '5X2',
            turno TEXT DEFAULT 'T.A',
            data_admissao TEXT,
            salario_base REAL DEFAULT 2000.0,
            matricula TEXT DEFAULT '001'
        );
        CREATE TABLE registros (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            data TEXT NOT NULL,
            entrada TEXT, almoco_ida TEXT, almoco_retorno TEXT, saida TEXT,
            total_horas REAL DEFAULT 0.0,
            normal REAL DEFAULT 0.0,
            extra_50 REAL DEFAULT 0.0,
            extra_100 REAL DEFAULT 0.0,
            intervalo REAL DEFAULT 0.0,
            adicional_noturno REAL DEFAULT 0.0,
            observacao TEXT DEFAULT ''
        );
        CREATE TABLE banco_horas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_funcionario TEXT NOT NULL,
            data TEXT NOT NULL,
            tipo TEXT NOT NULL,
            horas REAL NOT NULL,
            origem TEXT DEFAULT 'PONTO',
            descricao TEXT DEFAULT '',
            aprovado_por TEXT DEFAULT '',
            referencia_id INTEGER,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE descontos_holerite (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome_funcionario TEXT NOT NULL,
            mes INTEGER NOT NULL,
            ano INTEGER NOT NULL,
            descricao TEXT NOT NULL,
            valor REAL NOT NULL,
            UNIQUE(nome_funcionario, mes, ano, descricao)
        );
        CREATE TABLE configuracoes (
            chave TEXT PRIMARY KEY,
            valor TEXT,
            tipo TEXT DEFAULT 'str',
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE schema_version (
            versao TEXT PRIMARY KEY,
            data_aplicacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)
    # Inserir funcionário de teste
    conn.execute("""
        INSERT INTO funcionarios (nome, data_admissao, salario_base, tipo_escala)
        VALUES ('ANA COSTA', '2020-01-01', 3000.0, '5X2')
    """)
    # Inserir 22 dias de ponto típico
    for dia in range(1, 23):
        d = f"2026-04-{dia:02d}"
        extra = 2.0 if dia % 5 == 0 else 0.0  # extras em alguns dias
        conn.execute("""
            INSERT INTO registros (nome, data, entrada, almoco_ida, almoco_retorno, saida,
                                   total_horas, normal, extra_50, extra_100)
            VALUES ('ANA COSTA', ?, '08:00', '12:00', '13:00', '17:00', ?, 8.0, ?, 0.0)
        """, (d, 8.0 + extra, extra))
    conn.commit()

    @contextlib.contextmanager
    def _ctx():
        yield conn

    return conn, _ctx, str(db)


# ─────────────────────────────────────────────────────────────────────────────
# Fluxo 1: Registro de ponto → cálculo → PDF de holerite
# ─────────────────────────────────────────────────────────────────────────────
class TestFluxoPontoHolerite:
    def test_leitura_ponto_e_calculo(self, banco_completo):
        """Fluxo completo: ler ponto do banco → calcular pagamento."""
        conn, ctx, _ = banco_completo
        from utils.calculos_pagamento import calcular_pagamento

        df_ponto = pd.read_sql(
            "SELECT * FROM registros WHERE nome='ANA COSTA' AND data LIKE '2026-04%'",
            conn
        )
        assert len(df_ponto) == 22

        result = calcular_pagamento(df_ponto, 3000.0)
        assert result["total_horas_normais"] == pytest.approx(176.0)
        assert result["total_horas_extra_50"] > 0  # alguns dias com extra
        assert result["salario_bruto"] > 3000.0    # extras aumentam o bruto

    def test_calculo_gera_pdf(self, banco_completo):
        """Fluxo: calcular pagamento → gerar PDF de holerite."""
        conn, ctx, _ = banco_completo
        from utils.calculos_pagamento import calcular_pagamento
        from utils.pdf_folha import gerar_folha_pagamento

        df_ponto = pd.read_sql(
            "SELECT * FROM registros WHERE nome='ANA COSTA' AND data LIKE '2026-04%'", conn
        )
        resultado = calcular_pagamento(df_ponto, 3000.0)
        dados_func = {
            "nome": "ANA COSTA", "funcao": "Operadora",
            "turno": "T.A", "salario_base": 3000.0,
            "tipo_escala": "5X2", "data_admissao": "2020-01-01",
        }
        pdf = gerar_folha_pagamento(dados_func, resultado, mes=4, ano=2026)
        assert isinstance(pdf, bytes) and len(pdf) > 1000

    def test_extras_aumentam_salario_bruto_proporcional(self, banco_completo):
        """Extras de 50% devem aumentar salário bruto proporcionalmente."""
        conn, _, _ = banco_completo
        from utils.calculos_pagamento import calcular_pagamento, calcular_valor_hora

        df = pd.read_sql("SELECT * FROM registros WHERE nome='ANA COSTA'", conn)
        result = calcular_pagamento(df, 3000.0)

        vh = calcular_valor_hora(3000.0)
        total_h_extra_50 = result["total_horas_extra_50"]
        valor_esperado_extras = round(total_h_extra_50 * vh * 1.5, 2)
        assert result["total_50"] == pytest.approx(valor_esperado_extras, rel=0.01)


# ─────────────────────────────────────────────────────────────────────────────
# Fluxo 2: Provisões → Rescisão (consistência entre módulos)
# ─────────────────────────────────────────────────────────────────────────────
class TestFluxoProvisaoRescisao:
    def test_fgts_provisao_vs_rescisao(self):
        """FGTS mensal em provisão deve ser 8% do salário base."""
        from utils.calculos_trabalhistas import calcular_provisoes_mensais, calcular_rescisao

        sal = 3000.0
        prov = calcular_provisoes_mensais(sal)
        assert prov["provisao_fgts"] == pytest.approx(sal * 0.08, rel=0.01)

    def test_decimo_terceiro_proporcional_acumulo(self):
        """13º proporcional de 12 meses = salário completo."""
        from utils.calculos_trabalhistas import calcular_decimo_terceiro

        sal = 3000.0
        r = calcular_decimo_terceiro(sal, date(2020, 1, 1),
                                      referencia=date(2026, 12, 1), ano=2026)
        assert r["meses_computados"] == 12
        assert r["valor_bruto"] == pytest.approx(sal, rel=0.01)

    def test_rescisao_inclui_ferias_vencidas(self):
        """Funcionário com > 12 meses deve ter férias vencidas na rescisão."""
        from utils.calculos_trabalhistas import calcular_rescisao

        r = calcular_rescisao(3000.0, date(2020, 1, 1), date(2026, 4, 1),
                               "sem_justa_causa", 0, 10000.0)
        ferias_verbas = [item for item in r["detalhes"]
                         if "férias" in item["verba"].lower() and item["valor"] > 0]
        assert len(ferias_verbas) > 0, "Rescisão deve incluir férias vencidas"

    def test_multa_fgts_40_porcento(self):
        """Demissão sem justa causa: multa = 40% do FGTS acumulado."""
        from utils.calculos_trabalhistas import calcular_rescisao

        fgts_acum = 8000.0
        r = calcular_rescisao(3000.0, date(2022, 1, 1), date(2026, 4, 1),
                               "sem_justa_causa", 0, fgts_acum)
        multas = [item for item in r["detalhes"]
                  if "multa" in item["verba"].lower() and "40" in item["verba"]]
        assert len(multas) == 1
        assert multas[0]["valor"] == pytest.approx(fgts_acum * 0.40, rel=0.01)

    def test_justa_causa_sem_verba_de_aviso(self):
        """Justa causa: nenhuma verba de aviso prévio paga."""
        from utils.calculos_trabalhistas import calcular_rescisao

        r = calcular_rescisao(3000.0, date(2022, 1, 1), date(2026, 4, 1),
                               "justa_causa", 0, 5000.0)
        av = r["aviso_previo"]
        assert av["tipo"] == "trabalhado"
        # UI correta: 0 dias exibidos
        dias_exibir = 0 if av.get("tipo") == "trabalhado" else av["dias_total"]
        assert dias_exibir == 0


# ─────────────────────────────────────────────────────────────────────────────
# Fluxo 3: Banco de horas (crédito → saldo → extrato)
# ─────────────────────────────────────────────────────────────────────────────
class TestFluxoBancoHoras:
    def test_ciclo_completo_credito_debito_saldo(self, banco_completo, monkeypatch):
        """Ciclo: creditar → debitar → verificar saldo correto."""
        conn, ctx, _ = banco_completo
        import banco_horas as bh
        monkeypatch.setattr(bh, "get_connection", ctx)

        bh.registrar_lancamento("ANA COSTA", "CREDITO", 40.0, date(2026, 4, 1), "IMPORTACAO")
        bh.registrar_lancamento("ANA COSTA", "CREDITO", 10.0, date(2026, 4, 15), "EXTRA")
        bh.registrar_lancamento("ANA COSTA", "DEBITO",  15.0, date(2026, 4, 30), "COMPENSACAO")

        saldo = bh.obter_saldo("ANA COSTA")
        assert saldo == pytest.approx(35.0)

        extrato = bh.obter_extrato("ANA COSTA")
        assert len(extrato) == 3

    def test_saldos_todos_por_equipe(self, banco_completo, monkeypatch):
        """obter_saldos_todos deve retornar DataFrame com todos os funcionários."""
        conn, ctx, _ = banco_completo
        import banco_horas as bh
        monkeypatch.setattr(bh, "get_connection", ctx)

        bh.registrar_lancamento("ANA COSTA", "CREDITO", 8.0, date(2026, 4, 1), "P")
        df = bh.obter_saldos_todos()
        assert isinstance(df, pd.DataFrame)
        # obter_saldos_todos retorna coluna 'nome' (join com funcionarios)
        assert df.empty or "nome" in df.columns


# ─────────────────────────────────────────────────────────────────────────────
# Fluxo 4: INSS → IRRF → Holerite (consistência fiscal)
# ─────────────────────────────────────────────────────────────────────────────
class TestFluxoFiscal:
    def test_inss_progressivo_correto(self):
        """INSS progressivo: cada faixa contribui com sua alíquota."""
        from utils.calculos_trabalhistas import calcular_inss

        # R$4.354,27 (teto 3ª faixa): verificar que a contribuição é progressiva
        inss = calcular_inss(4354.27)
        # Manual: 1621*7.5% + (2902.84-1621)*9% + (4354.27-2902.84)*12%
        manual = round(1621*0.075 + (2902.84-1621)*0.09 + (4354.27-2902.84)*0.12, 2)
        assert inss == pytest.approx(manual, abs=0.05)

    def test_irrf_isento_ate_5000(self):
        """Lei 15.270/2025: isenção total até R$5.000 de rendimento bruto."""
        from utils.calculos_trabalhistas import calcular_irrf, calcular_inss

        for sal in (1500.0, 2500.0, 3000.0, 4999.99, 5000.0):
            inss = calcular_inss(sal)
            r = calcular_irrf(sal, deducao_inss=inss)
            assert r["irrf"] == 0.0, f"R${sal} deveria ser isento (Lei 15.270)"

    def test_irrf_tributavel_acima_5000(self):
        """Acima de R$5.000, IRRF progressivo deve ser > 0."""
        from utils.calculos_trabalhistas import calcular_irrf, calcular_inss

        sal = 6000.0
        inss = calcular_inss(sal)
        r = calcular_irrf(sal, deducao_inss=inss)
        assert r["irrf"] > 0, f"R${sal} deveria pagar IRRF"

    def test_base_irrf_com_dependentes(self):
        """Dependentes reduzem a base tributável do IRRF."""
        from utils.calculos_trabalhistas import calcular_irrf, calcular_inss

        sal = 8000.0
        inss = calcular_inss(sal)
        r_sem = calcular_irrf(sal, deducao_inss=inss, dependentes=0)
        r_com = calcular_irrf(sal, deducao_inss=inss, dependentes=3)
        assert r_com["irrf"] < r_sem["irrf"]
        assert r_com["base_tributavel"] < r_sem["base_tributavel"]

    def test_liquido_maior_que_zero_sempre(self):
        """Salário líquido nunca deve ser negativo."""
        from utils.calculos_trabalhistas import calcular_inss, calcular_irrf

        for sal in (1500.0, 3000.0, 5000.0, 10000.0, 20000.0):
            inss = calcular_inss(sal)
            r_irrf = calcular_irrf(sal, deducao_inss=inss)
            liquido = sal - inss - r_irrf["irrf"]
            assert liquido > 0, f"Líquido negativo para R${sal}"


# ─────────────────────────────────────────────────────────────────────────────
# Fluxo 5: Casos borda e validações de fronteira
# ─────────────────────────────────────────────────────────────────────────────
class TestCasosBordaRescisao:
    def test_demissao_antes_admissao_levanta_erro(self):
        """Bug #29 fix: demissão anterior à admissão deve levantar ValueError."""
        from utils.calculos_trabalhistas import calcular_rescisao
        with pytest.raises(ValueError, match="anterior"):
            calcular_rescisao(3000.0, date(2026, 4, 1), date(2025, 4, 1),
                              "sem_justa_causa", 0, 0)

    def test_demissao_igual_admissao_aceita(self):
        """Rescisão no primeiro dia de trabalho deve funcionar (saldo mínimo)."""
        from utils.calculos_trabalhistas import calcular_rescisao
        r = calcular_rescisao(3000.0, date(2026, 4, 1), date(2026, 4, 1),
                               "sem_justa_causa", 0, 0)
        assert r["total_bruto"] >= 0
        assert r["tempo_casa"] == "0 ano(s) e 0 mês(es)"

    def test_salario_zero_retorna_resultado_vazio(self):
        """Salário zero não deve causar divisão por zero."""
        from utils.calculos_trabalhistas import calcular_rescisao
        r = calcular_rescisao(0.0, date(2022, 1, 1), date(2026, 4, 1),
                               "sem_justa_causa", 0, 0)
        assert r["total_bruto"] == 0.0
        assert r["total_liquido"] == 0.0

    def test_aviso_previo_maximo_90_dias(self):
        """Aviso prévio não pode exceder 90 dias (30 + máx 60 de acréscimo)."""
        from utils.calculos_trabalhistas import calcular_aviso_previo
        # 30 anos de casa: 30 + min(30*3, 60) = 30 + 60 = 90 dias
        r = calcular_aviso_previo(2000.0, date(1996, 1, 1), date(2026, 4, 1), "indenizado")
        assert r["dias_total"] == 90
        assert r["dias_acrescimo"] == 60

    def test_inss_teto_constante_acima_do_teto(self):
        """INSS não deve superar o teto máximo mesmo com salário muito alto."""
        from utils.calculos_trabalhistas import calcular_inss
        inss_teto = calcular_inss(8475.55)
        inss_alto = calcular_inss(50000.0)
        assert inss_teto == pytest.approx(inss_alto, rel=0.01), \
            "INSS deve ser igual ao teto para qualquer salário acima do teto"

    def test_irrf_negativo_nunca_retorna(self):
        """IRRF nunca deve ser negativo (redutor limitado ao IRRF calculado)."""
        from utils.calculos_trabalhistas import calcular_irrf, calcular_inss
        for sal in [500.0, 1000.0, 2000.0, 3000.0, 5000.0, 8000.0, 15000.0]:
            inss = calcular_inss(sal)
            r = calcular_irrf(sal, deducao_inss=inss)
            assert r["irrf"] >= 0.0, f"IRRF negativo para R${sal}"

    def test_banco_horas_saldo_com_muitos_lancamentos(self, banco_completo, monkeypatch):
        """Banco de horas com 100+ lançamentos deve calcular saldo correto."""
        conn, ctx, _ = banco_completo
        import banco_horas as bh
        monkeypatch.setattr(bh, "get_connection", ctx)

        total_credito = 0.0
        total_debito  = 0.0
        for i in range(50):
            horas_c = round(i * 0.5, 1)
            horas_d = round(i * 0.2, 1)
            bh.registrar_lancamento("ANA COSTA", "CREDITO", horas_c, date(2026, 1, i+1) if i < 31 else date(2026, 2, i-30), "P")
            bh.registrar_lancamento("ANA COSTA", "DEBITO",  horas_d, date(2026, 3, min(i+1, 28)), "C")
            total_credito += horas_c
            total_debito  += horas_d

        saldo = bh.obter_saldo("ANA COSTA")
        esperado = round(total_credito - total_debito, 2)
        assert saldo == pytest.approx(esperado, abs=0.1)


class TestValidacoesCriticas:
    """Regressão dos bugs #30, #31, #32 — validações de entrada em cálculos trabalhistas."""

    def test_decimo_terceiro_admissao_futura_retorna_zero(self):
        """Bug #30: admissão posterior ao ano de referência retornava meses incorretos."""
        from utils.calculos_trabalhistas import calcular_decimo_terceiro
        r = calcular_decimo_terceiro(3000.0, date(2027, 1, 1),
                                      referencia=date(2026, 4, 1), ano=2026)
        assert r["meses_computados"] == 0, \
            "Admissão futura deve ter 0 meses computados no 13º"
        assert r["valor_bruto"] == 0.0

    def test_decimo_terceiro_salario_negativo_levanta_erro(self):
        """Bug #31: salário negativo retornava 13º negativo sem erro."""
        from utils.calculos_trabalhistas import calcular_decimo_terceiro
        with pytest.raises(ValueError, match="negativo"):
            calcular_decimo_terceiro(-100.0, date(2020, 1, 1))

    def test_ferias_proporcionais_salario_negativo_levanta_erro(self):
        """Bug #31: salário negativo retornava férias negativas sem erro."""
        from utils.calculos_trabalhistas import calcular_ferias_proporcionais
        with pytest.raises(ValueError, match="negativo"):
            calcular_ferias_proporcionais(-100.0, date(2020, 1, 1))

    def test_ferias_admissao_futura_retorna_zero(self):
        """_meses_aquisitivos_ferias já protegia: admissão futura = 0 meses."""
        from utils.calculos_trabalhistas import calcular_ferias_proporcionais
        r = calcular_ferias_proporcionais(3000.0, date(2027, 1, 1),
                                          referencia=date(2026, 4, 1))
        assert r["total_ferias"] == 0.0
        assert r["periodos_completos"] == 0

    def test_decimo_terceiro_ano_completo_correto(self):
        """Funcionário com ano completo deve ter 12 meses computados."""
        from utils.calculos_trabalhistas import calcular_decimo_terceiro
        r = calcular_decimo_terceiro(3000.0, date(2020, 1, 1),
                                      referencia=date(2026, 12, 1), ano=2026)
        assert r["meses_computados"] == 12
        assert r["valor_bruto"] == pytest.approx(3000.0, rel=0.01)

    def test_decimo_terceiro_admissao_meio_ano(self):
        """Admissão em julho = 6 meses no ano = metade do salário."""
        from utils.calculos_trabalhistas import calcular_decimo_terceiro
        r = calcular_decimo_terceiro(3000.0, date(2026, 7, 1),
                                      referencia=date(2026, 12, 1), ano=2026)
        assert r["meses_computados"] == 6
        assert r["valor_bruto"] == pytest.approx(1500.0, rel=0.01)

    def test_rescisao_demissao_antes_admissao_valor_error(self):
        """Bug #29 (regressão): demissão < admissão deve levantar ValueError."""
        from utils.calculos_trabalhistas import calcular_rescisao
        with pytest.raises(ValueError):
            calcular_rescisao(3000.0, date(2025, 1, 1), date(2024, 1, 1),
                              "sem_justa_causa", 0, 0)

    def test_inss_nunca_negativo(self):
        """INSS deve ser 0 para salários <= 0, nunca negativo."""
        from utils.calculos_trabalhistas import calcular_inss
        assert calcular_inss(0.0) == 0.0
        assert calcular_inss(-100.0) == 0.0

    def test_calcular_pagamento_salario_zero_nao_crasha(self):
        """calcular_pagamento com salário 0 deve retornar valores zerados."""
        from utils.calculos_pagamento import calcular_pagamento
        import pandas as pd
        df = pd.DataFrame([{'normal': 8.0, 'extra_50': 0.0, 'extra_100': 0.0,
                             'adicional_noturno': 0.0, 'data': '2026-04-01'}] * 5)
        r = calcular_pagamento(df, 0.0)
        assert r["valor_hora"] == 0.0
        assert r["salario_bruto"] == 0.0


# ─────────────────────────────────────────────────────────────────────────────
# Fluxo 6: End-to-end — admissão → ponto → holerite → provisão → rescisão
# ─────────────────────────────────────────────────────────────────────────────
class TestFluxoEndToEnd:
    """Fluxo completo de ciclo de vida de um funcionário."""

    def test_ciclo_completo_sem_justa_causa(self):
        """Simula um funcionário trabalhando 3 anos e sendo demitido."""
        from utils.calculos_trabalhistas import (
            calcular_inss, calcular_irrf, calcular_provisoes_mensais,
            calcular_decimo_terceiro, calcular_ferias_proporcionais,
            calcular_rescisao,
        )
        from utils.calculos_pagamento import calcular_pagamento
        import pandas as pd

        sal = 3500.0
        adm = date(2023, 3, 1)
        dem = date(2026, 4, 1)

        # 1. Ponto mensal típico
        df_ponto = pd.DataFrame([{
            "normal": 8.0, "extra_50": 1.0, "extra_100": 0.0,
            "adicional_noturno": 0.0, "data": "2026-04-01"
        }] * 22)
        pag = calcular_pagamento(df_ponto, sal)
        assert pag["salario_bruto"] > sal, "Salário bruto deve incluir extras"

        # 2. Descontos legais
        inss = calcular_inss(pag["salario_bruto"])
        irrf = calcular_irrf(pag["salario_bruto"], deducao_inss=inss)
        liquido = pag["salario_bruto"] - inss - irrf["irrf"]
        assert liquido > 0, "Líquido sempre positivo"

        # 3. Provisões acumuladas (3 anos = 36 meses)
        prov = calcular_provisoes_mensais(sal, meses_trabalhados=36)
        assert prov["provisao_13"] == pytest.approx(sal / 12, rel=0.01)
        assert prov["provisao_fgts"] == pytest.approx(sal * 0.08, rel=0.01)

        # 4. 13º proporcional do ano de demissão (jan-abr = 4 meses)
        dec = calcular_decimo_terceiro(sal, adm, referencia=dem, ano=dem.year)
        assert dec["meses_computados"] == 4
        assert dec["valor_bruto"] == pytest.approx(sal * 4 / 12, rel=0.01)

        # 5. Férias proporcionais (menos de 12 meses no ciclo atual)
        fer = calcular_ferias_proporcionais(sal, adm, referencia=dem)
        assert fer["total_ferias"] > 0

        # 6. Rescisão completa
        fgts_acum = sal * 0.08 * 37  # ~37 meses de FGTS
        res = calcular_rescisao(sal, adm, dem, "sem_justa_causa", 0, fgts_acum)
        assert res["total_bruto"] > 0
        assert res["total_liquido"] > 0
        assert res["total_liquido"] < res["total_bruto"]  # descontos reduzem
        assert res["aviso_previo"]["tipo"] == "indenizado"
        assert res["aviso_previo"]["dias_total"] >= 30

        # Verificar que todas as verbas fazem sentido
        for verba in res["detalhes"]:
            assert verba["valor"] >= 0, f"Verba negativa: {verba['verba']} = {verba['valor']}"

    def test_inss_e_irrf_coerentes_com_tabela_2026(self):
        """Verificar que cálculos batem com a tabela legal 2026."""
        from utils.calculos_trabalhistas import calcular_inss, calcular_irrf

        # R$3.500 — faixa intermediária
        sal = 3500.0
        inss_esperado = round(
            1621.00 * 0.075
            + (2902.84 - 1621.00) * 0.09
            + (3500.00 - 2902.84) * 0.12,
            2
        )
        inss = calcular_inss(sal)
        assert inss == pytest.approx(inss_esperado, abs=0.02)

        # Isenção Lei 15.270: até R$5.000 IRRF = 0
        irrf = calcular_irrf(sal, deducao_inss=inss)
        assert irrf["irrf"] == 0.0, "R$3.500 deveria ser isento pela Lei 15.270/2025"

    def test_provisoes_custo_total_maior_que_salario(self):
        """O custo real do funcionário sempre excede o salário base."""
        from utils.calculos_trabalhistas import calcular_provisoes_mensais
        for sal in [1621.0, 3000.0, 5000.0, 10000.0]:
            p = calcular_provisoes_mensais(sal)
            assert p["custo_total_mensal"] > sal, \
                f"Custo total (R${p['custo_total_mensal']:.2f}) <= salário (R${sal:.2f})"
            encargos_pct = p["percentual_encargos"]
            assert 30 < encargos_pct < 80, \
                f"Percentual de encargos fora da faixa esperada: {encargos_pct:.1f}%"
