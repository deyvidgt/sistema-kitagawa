# -*- coding: utf-8 -*-
"""UI Streamlit da Pensão Alimentícia (lógica em utils/pensao.py)."""
from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

try:
    from utils.download_utils import exibir_erro as _exibir_erro
except ImportError:
    def _exibir_erro(e, ctx="operação", **kw):
        st.error(f"❌ Não foi possível {ctx}. Motivo: {e}")

try:
    from utils import pensao as pen
except ImportError:
    import pensao as pen

try:
    from utils.cache import listar_nomes_funcionarios_ativos
except ImportError:
    from cache import listar_nomes_funcionarios_ativos


def _brl(v: float) -> str:
    return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _forma(p: dict) -> str:
    if p["tipo_calculo"] == "valor_fixo":
        return _brl(float(p["valor_fixo"] or 0))
    return f"{float(p['percentual'] or 0):g}% — {pen.TIPOS_CALCULO[p['tipo_calculo']].split('% ')[-1]}"


def _tab_cadastrar() -> None:
    nomes = listar_nomes_funcionarios_ativos()
    if not nomes:
        st.info("Nenhum funcionário ativo.")
        return
    tipo = st.selectbox("Forma de cálculo (como está na sentença ou no ofício)", list(pen.TIPOS_CALCULO),
                        format_func=lambda t: pen.TIPOS_CALCULO[t], key="pen_tipo")
    with st.form("form_pensao", clear_on_submit=True):
        c1, c2 = st.columns(2)
        func = c1.selectbox("Funcionário (alimentante)", nomes)
        benef = c2.text_input("Beneficiário", placeholder="Nome de quem recebe (ou do responsável legal)")
        c3, c4 = st.columns(2)
        if tipo == "valor_fixo":
            valor = c3.number_input("Valor (R$)", min_value=0.0, step=50.0, format="%.2f")
            pct = 0.0
        else:
            pct = c3.number_input("Percentual (%)", min_value=0.0, max_value=100.0, step=0.5, format="%.2f")
            valor = 0.0
        cpf_b = c4.text_input("CPF do beneficiário (opcional)")
        c5, c6 = st.columns(2)
        processo = c5.text_input("Nº do processo / ofício", placeholder="0000000-00.0000.0.00.0000")
        pagamento = c6.text_input("Pagar em", placeholder="Banco, agência, conta ou chave Pix")
        c7, c8 = st.columns(2)
        inicio = c7.date_input("Descontar a partir de", value=date.today().replace(day=1), format="DD/MM/YYYY")
        fim = c8.date_input("Até (opcional)", value=None, format="DD/MM/YYYY")
        obs = st.text_input("Observações", placeholder="Ex.: incide também sobre 13º e férias")
        if st.form_submit_button("💾 Cadastrar pensão", type="primary"):
            try:
                pen.cadastrar(func, benef, tipo, pct, valor, processo, pagamento, inicio, fim, cpf_b, obs)
                st.toast(f"✅ Pensão cadastrada para {func}.")
                st.rerun()
            except ValueError as e:
                st.error(f"❌ {e}")
            except Exception as e:
                _exibir_erro(e, ctx="cadastrar a pensão")


def _simulacao(p: dict) -> str:
    """Quanto seria descontado hoje, sobre o salário-base (sem horas extras)."""
    try:
        from utils.folha_mensal import calcular_folha_funcionario
        from utils.db import get_connection
    except ImportError:
        from folha_mensal import calcular_folha_funcionario
        from db import get_connection
    with get_connection() as conn:
        row = conn.execute("SELECT COALESCE(salario_base, 0), COALESCE(dependentes_salario_familia, 0) "
                           "FROM funcionarios WHERE nome = ?", (p["funcionario"],)).fetchone()
    if not row or float(row[0]) <= 0:
        return "—"
    cal = calcular_folha_funcionario(salario_base=float(row[0]), dependentes=int(row[1]), pensoes=[p])
    return _brl(cal["pensao_alimenticia"])


def _tab_ativas() -> None:
    try:
        lista = pen.listar(apenas_ativas=True)
    except Exception as e:
        _exibir_erro(e, ctx="ler as pensões")
        return
    if not lista:
        st.info("Nenhuma pensão ativa.")
        return
    st.dataframe(pd.DataFrame([{
        "Funcionário": p["funcionario"], "Beneficiário": p["beneficiario"], "Cálculo": _forma(p),
        "Pela folha de hoje*": _simulacao(p), "Processo": p["processo"], "Pagar em": p["pagamento"],
        "Desde": p["inicio"], "Até": p["fim"] or "—",
    } for p in lista]), hide_index=True, width="stretch")
    st.caption("*Simulação sobre o salário-base do cadastro, sem horas extras nem adicionais. "
               "O valor real sai na Folha Mensal / Assistente de Folha do mês.")

    st.markdown("**Encerrar pensão** (exoneração, maioridade, acordo)")
    por_id = {p["id"]: p for p in lista}
    c1, c2 = st.columns([3, 1])
    alvo = c1.selectbox("Pensão", list(por_id), key="pen_enc_sel",
                        format_func=lambda i: f"{por_id[i]['funcionario']} → {por_id[i]['beneficiario']}")
    fim = c2.date_input("Último mês descontado", value=date.today(), format="DD/MM/YYYY", key="pen_enc_fim")
    conf = st.checkbox("Confirmar o encerramento (o histórico e os comprovantes continuam)", key="pen_enc_conf")
    if st.button("⏹️ Encerrar", type="secondary", disabled=not conf, key="pen_enc_btn"):
        try:
            pen.encerrar(alvo, fim)
            st.rerun()
        except Exception as e:
            _exibir_erro(e, ctx="encerrar a pensão")


def _tab_comprovantes() -> None:
    try:
        lista = pen.listar(apenas_ativas=False)
    except Exception as e:
        _exibir_erro(e, ctx="ler as pensões")
        return
    if not lista:
        st.info("Nenhuma pensão cadastrada.")
        return
    por_id = {p["id"]: p for p in lista}
    c1, c2 = st.columns([3, 1])
    alvo = c1.selectbox("Pensão", list(por_id), key="pen_comp_sel",
                        format_func=lambda i: f"{por_id[i]['funcionario']} → {por_id[i]['beneficiario']}"
                        + ("" if por_id[i]["ativo"] else " (encerrada)"))
    ano = c2.number_input("Ano", min_value=2020, max_value=2040, value=date.today().year, step=1, key="pen_comp_ano")
    meses = pen.descontos_do_ano(alvo, int(ano))
    if meses:
        st.dataframe(pd.DataFrame([{"Mês": m, "Valor": _brl(v), "Folha": s} for m, v, s in meses]),
                     hide_index=True, width="stretch")
    else:
        st.info("Nenhum desconto desta pensão nas folhas lançadas deste ano.")
    pdf = pen.comprovante_anual(alvo, int(ano))
    if pdf:
        st.download_button("⬇️ Comprovante anual para o beneficiário (PDF)", data=pdf,
                           file_name=f"comprovante_pensao_{alvo}_{int(ano)}.pdf", mime="application/pdf",
                           key="pen_comp_dl")


def aba_pensao() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    cabecalho_pagina("Pensão Alimentícia", icone="⚖️",
                     subtitulo="Descontada sozinha na Folha Mensal e no Assistente de Folha, "
                               "e deduzida da base do IRRF.")
    t1, t2, t3 = st.tabs(["➕ Cadastrar", "📋 Pensões ativas", "🧾 Comprovantes"])
    with t1:
        _tab_cadastrar()
    with t2:
        _tab_ativas()
    with t3:
        _tab_comprovantes()
