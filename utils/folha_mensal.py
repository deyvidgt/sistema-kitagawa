# -*- coding: utf-8 -*-
"""
utils/folha_mensal.py
=====================
Folha de pagamento mensal automatizada.

Tabela: folha_mensal
"""
from __future__ import annotations

import json
import logging
from datetime import date
from typing import Optional

import pandas as pd
import streamlit as st

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

try:
    from utils.cache import listar_nomes_funcionarios_ativos
except ImportError:
    from cache import listar_nomes_funcionarios_ativos

try:
    from utils.calculos_trabalhistas import calcular_inss, calcular_irrf
    from utils.constantes_trabalhistas import SALARIO_MINIMO, FGTS_ALIQUOTA
except ImportError:
    try:
        from calculos_trabalhistas import calcular_inss, calcular_irrf
        from constantes_trabalhistas import SALARIO_MINIMO, FGTS_ALIQUOTA
    except ImportError:
        SALARIO_MINIMO = 1621.0
        FGTS_ALIQUOTA = 0.08
        def calcular_inss(s): return s * 0.09
        def calcular_irrf(s, d=0): return max(0.0, s * 0.075 - 142.80)

try:
    from utils.calculos_pagamento import regra_noturno
except ImportError:
    from calculos_pagamento import regra_noturno

try:
    from utils.download_utils import exibir_erro as _exibir_erro, download_button as _dl_btn
except ImportError:
    def _exibir_erro(e, ctx="operação", **kw): st.error(f"❌ Não foi possível {ctx}. Motivo: {e}")
    _dl_btn = st.download_button


try:
    from utils.formatadores import num_br
except ImportError:
    from formatadores import num_br


try:
    from utils.formatadores import formatar_moeda
except ImportError:
    from formatadores import formatar_moeda

logger = logging.getLogger(__name__)

MESES = ["Janeiro","Fevereiro","Março","Abril","Maio","Junho",
         "Julho","Agosto","Setembro","Outubro","Novembro","Dezembro"]

STATUS_FOLHA = {
    "rascunho": "📝 Rascunho",
    "fechada": "🔒 Fechada",
    "paga": "✅ Paga",
}

# Percentuais padrão de adicionais
PERCENTUAL_DSR = 1/6          # adicional DSR sobre HE
FGTS_RATE = FGTS_ALIQUOTA
HORAS_MES = 220.0


# ─── Cálculos ─────────────────────────────────────────────────────────────────

def calcular_folha_funcionario(
    salario_base: float,
    horas_extras_50: float = 0.0,
    horas_extras_100: float = 0.0,
    adicional_noturno_h: float = 0.0,
    adicional_periculosidade: bool = False,
    adicional_insalubridade: str = "",   # "", "minimo", "medio", "maximo"
    vt: float = 0.0,
    va_vr: float = 0.0,
    outros_proventos: float = 0.0,
    faltas: int = 0,
    dependentes: int = 0,
    adiantamentos: float = 0.0,
    pensoes: Optional[list] = None,
) -> dict:
    """
    Calcula proventos e descontos da folha mensal.
    Retorna dict com todos os componentes.
    """
    valor_hora = salario_base / HORAS_MES

    # Proventos (horas negativas viram 0 — não podem reduzir o salário)
    he50 = max(0.0, horas_extras_50) * valor_hora * 1.5
    he100 = max(0.0, horas_extras_100) * valor_hora * 2.0
    adic_not = max(0.0, adicional_noturno_h) * valor_hora * regra_noturno()[2]
    perig = salario_base * 0.30 if adicional_periculosidade else 0.0
    _insalub_rates = {"minimo": 0.10, "medio": 0.20, "maximo": 0.40}
    insalub = SALARIO_MINIMO * _insalub_rates.get(str(adicional_insalubridade or "").strip().lower(), 0.0)

    desconto_falta = min(salario_base, (salario_base / 30) * max(0, faltas))

    total_proventos = (
        salario_base + he50 + he100 + adic_not + perig + insalub + outros_proventos
    )
    base_inss = total_proventos - desconto_falta
    inss = calcular_inss(base_inss)
    # Redutor da Lei 15.270/2025 usa o rendimento bruto — o INSS entra como dedução.
    pensao_detalhe: dict = {}
    if pensoes:  # pensão judicial: descontada e dedutível da base do IRRF (utils/pensao.py)
        try:
            from utils.pensao import calcular_descontos
        except ImportError:
            from pensao import calcular_descontos
        pensao_detalhe, irrf = calcular_descontos(pensoes, base_inss, inss, dependentes, SALARIO_MINIMO)
    else:
        irrf_result = calcular_irrf(base_inss, dependentes, deducao_inss=inss)
        irrf = irrf_result["irrf"] if isinstance(irrf_result, dict) else irrf_result
    pensao_total = round(sum(pensao_detalhe.values()), 2)
    fgts = base_inss * FGTS_RATE
    desconto_vt = min(vt, salario_base * 0.06)   # teto legal 6% do salário

    total_descontos = inss + irrf + desconto_falta + desconto_vt + adiantamentos + pensao_total
    liquido = total_proventos - total_descontos

    return {
        # Proventos
        "salario_base": salario_base,
        "horas_extras_50": he50,
        "horas_extras_100": he100,
        "adicional_noturno": adic_not,
        "adicional_periculosidade": perig,
        "adicional_insalubridade": insalub,
        "outros_proventos": outros_proventos,
        "total_proventos": total_proventos,
        # Descontos
        "desconto_falta": desconto_falta,
        "inss": inss,
        "irrf": irrf,
        "desconto_vt": desconto_vt,
        "adiantamentos": adiantamentos,
        "pensao_alimenticia": pensao_total,
        "pensao_detalhe": {str(k): v for k, v in pensao_detalhe.items()},
        "total_descontos": total_descontos,
        # Resultado
        "fgts": fgts,
        "liquido": max(0.0, liquido),
    }


# ─── DB ──────────────────────────────────────────────────────────────────────

def salvar_folha(dados: dict) -> int:
    sql = """
        INSERT OR REPLACE INTO folha_mensal (
            funcionario, mes, ano, salario_base,
            proventos_json, descontos_json, fgts, liquido,
            status, registrado_por, observacoes
        ) VALUES (
            :funcionario, :mes, :ano, :salario_base,
            :proventos_json, :descontos_json, :fgts, :liquido,
            :status, :registrado_por, :observacoes
        )
    """
    try:
        with get_connection() as conn:
            # Remove eventual duplicata
            conn.execute(
                "DELETE FROM folha_mensal WHERE funcionario=? AND mes=? AND ano=?",
                (dados["funcionario"], dados["mes"], dados["ano"])
            )
            cur = conn.execute(sql, dados)
            return cur.lastrowid
    except Exception as e:
        logger.error("folha_mensal.salvar: %s", e)
        return -1


def listar_folhas(mes: int = 0, ano: int = 0, funcionario: str = "") -> pd.DataFrame:
    conds, params = ["1=1"], []
    if mes:
        conds.append("mes=?"); params.append(mes)
    if ano:
        conds.append("ano=?"); params.append(ano)
    if funcionario:
        conds.append("funcionario=?"); params.append(funcionario)
    sql = f"""
        SELECT id, funcionario, mes, ano, salario_base,
               fgts, liquido, status, criado_em
        FROM folha_mensal
        WHERE {' AND '.join(conds)}
        ORDER BY ano DESC, mes DESC, funcionario
    """
    try:
        with get_connection() as conn:
            return pd.read_sql(sql, conn, params=params)
    except Exception as e:
        logger.error("folha_mensal.listar: %s", e)
        return pd.DataFrame()


def obter_folha(mes: int, ano: int, funcionario: str) -> Optional[dict]:
    try:
        with get_connection() as conn:
            cur = conn.execute(
                "SELECT * FROM folha_mensal WHERE funcionario=? AND mes=? AND ano=?",
                (funcionario, mes, ano)
            )
            row = cur.fetchone()
            if row:
                d = dict(zip([c[0] for c in cur.description], row))
                d["proventos"] = json.loads(d.get("proventos_json") or "{}")
                d["descontos"] = json.loads(d.get("descontos_json") or "{}")
                return d
    except Exception as e:
        logger.error("folha_mensal.obter: %s", e)
    return None


def fechar_folha(mes: int, ano: int) -> int:
    """Fecha todas as folhas do mês/ano. Retorna qtd atualizada."""
    try:
        with get_connection() as conn:
            cur = conn.execute(
                "UPDATE folha_mensal SET status='fechada' WHERE mes=? AND ano=? AND status='rascunho'",
                (mes, ano)
            )
            return cur.rowcount
    except Exception as e:
        logger.error("folha_mensal.fechar: %s", e)
        return 0


def marcar_paga(mes: int, ano: int) -> int:
    try:
        with get_connection() as conn:
            cur = conn.execute(
                "UPDATE folha_mensal SET status='paga' WHERE mes=? AND ano=? AND status='fechada'",
                (mes, ano)
            )
            return cur.rowcount
    except Exception as e:
        logger.error("folha_mensal.pagar: %s", e)
        return 0


def _buscar_todos_funcionarios() -> pd.DataFrame:
    try:
        with get_connection() as conn:
            return pd.read_sql(
                """SELECT nome, cargo, setor, COALESCE(salario_base,0) as salario_base,
                          COALESCE(dependentes_salario_familia,0) as dependentes
                   FROM funcionarios WHERE status='Ativo' ORDER BY nome""",
                conn,
            )
    except Exception as e:
        logger.error("folha_mensal.buscar_funcs: %s", e)
        return pd.DataFrame()


# ─── PDF ─────────────────────────────────────────────────────────────────────

def _gerar_pdf_resumo(mes: int, ano: int, df: pd.DataFrame) -> bytes:
    try:
        from fpdf import FPDF
    except ImportError:
        raise RuntimeError("fpdf2 não instalado.")

    _MAP = {
        "ã":"a","â":"a","á":"a","à":"a","õ":"o","ô":"o","ó":"o","ê":"e","é":"e",
        "í":"i","ú":"u","ç":"c","Ã":"A","Â":"A","Á":"A","Õ":"O","Ô":"O","Ó":"O",
        "Ê":"E","É":"E","Í":"I","Ú":"U","Ç":"C","—":" - ",
    }
    def s(v) -> str:
        t = str(v) if v is not None else ""
        for a, b in _MAP.items(): t = t.replace(a, b)
        return t

    pdf = FPDF(orientation="L", unit="mm", format="A4")
    pdf.set_margins(10, 10, 10)
    pdf.add_page()
    W = 277

    try:
        from utils.pdf_base import inserir_logo as _inserir_logo
    except ImportError:
        from pdf_base import inserir_logo as _inserir_logo
    _inserir_logo(pdf)

    pdf.set_font("Helvetica","B",14)
    mes_nome = MESES[mes-1] if 1 <= mes <= 12 else str(mes)
    pdf.cell(W, 8, f"FOLHA DE PAGAMENTO - {mes_nome.upper()}/{ano}", align="C", ln=True)
    pdf.set_font("Helvetica","",8)
    from datetime import datetime
    pdf.cell(W, 4, f"Emitida em {datetime.now().strftime('%d/%m/%Y %H:%M')}", align="C", ln=True)
    pdf.ln(3)

    # Cabeçalho tabela
    cols = ["Funcionario","Cargo","Salario Base","Total Prov.","INSS","IRRF","FGTS","Liquido"]
    widths = [55,40,25,25,20,20,20,25]
    pdf.set_font("Helvetica","B",8)
    pdf.set_fill_color(30,58,92); pdf.set_text_color(255,255,255)
    for c, w in zip(cols, widths):
        pdf.cell(w, 6, c, border=1, align="C", fill=True)
    pdf.ln()
    pdf.set_text_color(0,0,0); pdf.set_font("Helvetica","",8)

    total_sal, total_liq, total_fgts = 0.0, 0.0, 0.0
    fill = False
    pdf.set_fill_color(235,241,250)
    for _, row in df.iterrows():
        try:
            prov = json.loads(row.get("proventos_json") or "{}")
            desc = json.loads(row.get("descontos_json") or "{}")
        except Exception:
            prov = {}; desc = {}
        sal = float(row.get("salario_base",0))
        tot_p = prov.get("total_proventos", sal)
        inss = desc.get("inss", 0)
        irrf = desc.get("irrf", 0)
        fgts = float(row.get("fgts", sal*FGTS_RATE))
        liq = float(row.get("liquido",0))
        total_sal += sal; total_liq += liq; total_fgts += fgts

        vals = [
            s(row.get("funcionario","")),
            s(row.get("cargo","")) if "cargo" in row else "",
            f"{formatar_moeda(sal)}",
            f"{formatar_moeda(tot_p)}",
            f"{formatar_moeda(inss)}",
            f"{formatar_moeda(irrf)}",
            f"{formatar_moeda(fgts)}",
            f"{formatar_moeda(liq)}",
        ]
        for v, w in zip(vals, widths):
            pdf.cell(w, 5, v, border=1, fill=fill)
        pdf.ln(); fill = not fill

    # Totais
    pdf.set_font("Helvetica","B",8)
    pdf.set_fill_color(30,58,92); pdf.set_text_color(255,255,255)
    total_row = [f"TOTAL ({len(df)})","","",f"{formatar_moeda(total_sal)}","","",
                 f"{formatar_moeda(total_fgts)}",f"{formatar_moeda(total_liq)}"]
    for v, w in zip(total_row, widths):
        pdf.cell(w, 6, v, border=1, fill=True, align="C" if not v.startswith("R$") else "R")
    pdf.ln()

    return bytes(pdf.output())


# ─── UI ──────────────────────────────────────────────────────────────────────

def _tab_processar() -> None:
    st.subheader("Processar Folha Mensal")
    hoje = date.today()
    c1, c2 = st.columns(2)
    mes = c1.selectbox("Mês de referência *", range(1, 13),
                        format_func=lambda m: MESES[m-1], index=hoje.month-1, key="fm_mes")
    ano = c2.number_input("Ano *", min_value=2020, max_value=2035,
                           value=hoje.year, step=1, key="fm_ano")

    funcs_df = _buscar_todos_funcionarios()
    if funcs_df.empty:
        st.warning("Nenhum funcionário ativo."); return

    st.info(f"**{len(funcs_df)}** funcionários ativos serão incluídos.")

    with st.expander("⚙️ Adicionais globais para este mês"):
        c3, c4 = st.columns(2)
        he50_h = c3.number_input("HE 50% (horas médias por func.)", 0.0, 100.0, 0.0, key="fm_he50")
        he100_h = c4.number_input("HE 100% (horas)", 0.0, 100.0, 0.0, key="fm_he100")

    try:
        from utils.vales import total_vales_por_funcionario
    except ImportError:
        from vales import total_vales_por_funcionario
    vales_mes = total_vales_por_funcionario(int(mes), int(ano))
    try:
        from utils.pensao import regras_da_competencia
    except ImportError:
        from pensao import regras_da_competencia
    pensoes_mes = regras_da_competencia(int(mes), int(ano))
    if pensoes_mes:
        st.caption(f"⚖️ {len(pensoes_mes)} funcionário(s) com pensão alimentícia neste mês — entra como desconto "
                   "e é deduzida da base do IRRF.")
    if vales_mes:
        st.caption(f"💵 {len(vales_mes)} funcionário(s) com adiantamentos/vales neste mês "
                   f"({formatar_moeda(sum(vales_mes.values()))}) — entram como desconto.")

    if st.button("⚙️ Calcular Folha", type="primary", width="stretch", key="fm_calc"):
        resultados = []
        for _, func in funcs_df.iterrows():
            cal = calcular_folha_funcionario(
                salario_base=float(func["salario_base"]),
                horas_extras_50=float(he50_h),
                horas_extras_100=float(he100_h),
                dependentes=int(func.get("dependentes", 0)),
                adiantamentos=vales_mes.get(func["nome"], 0.0),
                pensoes=pensoes_mes.get(func["nome"]),
            )
            prov = {k: v for k, v in cal.items()
                    if k in ("salario_base","horas_extras_50","horas_extras_100",
                              "adicional_noturno","total_proventos","outros_proventos")}
            desc = {k: v for k, v in cal.items()
                    if k in ("desconto_falta","inss","irrf","desconto_vt","adiantamentos",
                             "pensao_alimenticia","pensao_detalhe","total_descontos")}
            dados = {
                "funcionario": func["nome"],
                "mes": int(mes), "ano": int(ano),
                "salario_base": float(func["salario_base"]),
                "proventos_json": json.dumps(prov),
                "descontos_json": json.dumps(desc),
                "fgts": cal["fgts"],
                "liquido": cal["liquido"],
                "status": "rascunho",
                "registrado_por": st.session_state.get("usuario_logado","Sistema"),
                "observacoes": "",
            }
            salvar_folha(dados)
            resultados.append({**dados, "cargo": func.get("cargo","")})

        st.success(f"✅ Folha calculada para {len(resultados)} funcionários!")
        st.session_state["_fm_calc_done"] = True
        st.rerun()


def _tab_visualizar() -> None:
    st.subheader("Visualizar Folha")
    hoje = date.today()
    c1, c2 = st.columns(2)
    mes = c1.selectbox("Mês", range(1,13), format_func=lambda m: MESES[m-1],
                        index=hoje.month-1, key="fm_v_mes")
    ano = c2.number_input("Ano", min_value=2020, max_value=2035,
                           value=hoje.year, step=1, key="fm_v_ano")

    df = listar_folhas(int(mes), int(ano))
    if df.empty:
        st.info("Nenhuma folha para este período. Processe na aba **Processar**."); return

    df_ex = df.copy()
    df_ex["status"] = df_ex["status"].map(STATUS_FOLHA).fillna(df_ex["status"])
    st.dataframe(df_ex, width="stretch", hide_index=True)

    m1, m2, m3 = st.columns(3)
    m1.metric("Total Bruto", f"R$ {num_br(df['salario_base'].sum(), ',.2f')}")
    m2.metric("Total Líquido", f"R$ {num_br(df['liquido'].sum(), ',.2f')}")
    m3.metric("Total FGTS", f"R$ {num_br(df['fgts'].sum(), ',.2f')}")

    # PDF
    if st.button("📄 Gerar Resumo PDF", width="stretch", key="fm_pdf"):
        try:
            # Busca detalhes completos
            with get_connection() as conn:
                df_full = pd.read_sql(
                    "SELECT f.*, func.cargo FROM folha_mensal f "
                    "LEFT JOIN funcionarios func ON func.nome=f.funcionario "
                    "WHERE f.mes=? AND f.ano=?",
                    conn,
                    params=(int(mes), int(ano))
                )
            pdf_b = _gerar_pdf_resumo(int(mes), int(ano), df_full)
            fname = f"Folha_{MESES[mes-1]}_{ano}.pdf"
            _dl_btn("⬇️ Baixar PDF", data=pdf_b, file_name=fname,
                    mime="application/pdf", key="fm_dl")
        except Exception as e:
            _exibir_erro(e, ctx="gerar PDF da folha")

    st.markdown("---")
    col_fech, col_paga = st.columns(2)
    with col_fech:
        status_atual = df["status"].iloc[0] if not df.empty else ""
        if status_atual == "rascunho":
            if st.button("🔒 Fechar Folha", width="stretch", key="fm_fechar"):
                n = fechar_folha(int(mes), int(ano))
                st.success(f"{n} registro(s) fechado(s)."); st.rerun()
    with col_paga:
        if status_atual == "fechada":
            if st.button("✅ Marcar como Paga", width="stretch", key="fm_paga"):
                n = marcar_paga(int(mes), int(ano))
                st.success(f"{n} registro(s) marcado(s) como pago(s)."); st.rerun()


def _tab_historico() -> None:
    st.subheader("Histórico de Folhas")
    _hoje = __import__("datetime").date.today()
    col_fn, col_ano, col_st = st.columns([3, 1, 1])
    with col_fn:
        func_sel = st.selectbox("Filtrar por Funcionário", [""] + listar_nomes_funcionarios_ativos(),
                                key="fm_h_func")
    with col_ano:
        ano_sel = st.number_input("Ano", min_value=2020, max_value=_hoje.year,
                                  value=_hoje.year, step=1, key="fm_h_ano")
    with col_st:
        status_sel = st.selectbox("Status", ["Todos", "Aberto", "Pago", "Cancelado"],
                                  key="fm_h_status")

    df = listar_folhas(funcionario=func_sel, ano=int(ano_sel))
    if df.empty:
        st.info("Nenhum registro."); return

    if status_sel != "Todos" and "status" in df.columns:
        df = df[df["status"].str.strip().str.capitalize() == status_sel]

    df_ex = df.copy()
    df_ex["mes_nome"] = df_ex["mes"].apply(lambda m: MESES[int(m)-1] if 1<=int(m)<=12 else str(m))
    df_ex["status"] = df_ex["status"].map(STATUS_FOLHA).fillna(df_ex["status"])
    st.dataframe(df_ex[["funcionario","mes_nome","ano","salario_base","liquido","fgts","status"]],
                 width="stretch", hide_index=True)
    st.caption(f"{len(df)} registro(s)")


def aba_folha_mensal() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        try:
            from ui_estilo import cabecalho_pagina
        except ImportError:
            def cabecalho_pagina(t, s="", i=""): st.title(f"{i} {t}")

    cabecalho_pagina("Folha Mensal", "Processamento Automatizado da Folha de Pagamento", "💼")
    tab1, tab2, tab3 = st.tabs(["⚙️ Processar", "📊 Visualizar", "📋 Histórico"])
    with tab1: _tab_processar()
    with tab2: _tab_visualizar()
    with tab3: _tab_historico()
