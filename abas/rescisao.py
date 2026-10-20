# -*- coding: utf-8 -*-
"""
abas/rescisao.py
=================
Calculadora de Rescisão Contratual — Sistema Kitagawa.

Interface para calcular verbas rescisórias conforme CLT e
legislação vigente. Usa calcular_rescisao() de calculos_trabalhistas.py.

Tipos suportados:
  sem_justa_causa, justa_causa, pedido_demissao, acordo, culpa_reciproca
"""
from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Optional

import pandas as pd
import streamlit as st

try:
    from utils.download_utils import botao_imprimir_pdf
except ImportError:
    from download_utils import botao_imprimir_pdf

try:
    from utils.db import get_connection
    from utils.export_utils import botoes_exportar as _exportar
except ImportError:
    from db import get_connection
    try:
        from export_utils import botoes_exportar as _exportar
    except ImportError:
        _exportar = None

try:
    from utils.calculos_trabalhistas import calcular_rescisao, _TIPOS_DEMISSAO
except ImportError:
    from calculos_trabalhistas import calcular_rescisao, _TIPOS_DEMISSAO

try:
    from utils.formatadores import formatar_moeda
except ImportError:
    def formatar_moeda(v): return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

try:
    from utils.download_utils import exibir_erro as _exibir_erro
except ImportError:
    def _exibir_erro(e, ctx="operação", **kw): st.error(f"❌ Não foi possível {ctx}. Motivo: {e}")

logger = logging.getLogger(__name__)


def _buscar_dados_funcionario(nome: str) -> dict:
    """Busca salário e data de admissão do funcionário no banco."""
    try:
        with get_connection() as conn:
            row = conn.execute(
                "SELECT COALESCE(salario_base,0), COALESCE(data_admissao,'') "
                "FROM funcionarios WHERE nome=? AND TRIM(UPPER(COALESCE(status,''))) NOT IN ('DEMITIDO','INATIVO')",
                (nome,),
            ).fetchone()
        if row:
            salario = float(row[0] or 0)
            adm_str = row[1] or ""
            adm_date: Optional[date] = None
            if adm_str:
                try:
                    adm_date = datetime.strptime(adm_str[:10], "%Y-%m-%d").date()
                except Exception:
                    pass
            return {"salario_base": salario, "admissao": adm_date}
    except Exception as e:
        logger.warning("rescisao._buscar_dados: %s", e)
    return {"salario_base": 0.0, "admissao": None}


def _ferias_gozadas(nome: str) -> tuple[int, int]:
    """Retorna (períodos de 30 dias gozados, total de dias) a partir da tabela ferias."""
    try:
        with get_connection() as conn:
            row = conn.execute(
                "SELECT COALESCE(SUM(julianday(data_fim) - julianday(data_inicio) + 1), 0)"
                " FROM ferias WHERE nome_funcionario = ?",
                (nome,),
            ).fetchone()
        dias = int(float(row[0] or 0)) if row else 0
        return dias // 30, dias
    except Exception as e:
        logger.warning("rescisao._ferias_gozadas: %s", e)
        return 0, 0


def _saldo_banco_horas(nome: str) -> float:
    """Retorna saldo de banco de horas em horas."""
    try:
        from utils.banco_horas import obter_saldo
        return obter_saldo(nome)
    except Exception:
        pass
    try:
        with get_connection() as conn:
            row = conn.execute(
                "SELECT COALESCE(SUM(CASE WHEN tipo='CREDITO' THEN horas ELSE 0 END),0)"
                " - COALESCE(SUM(CASE WHEN tipo='DEBITO'  THEN horas ELSE 0 END),0)"
                " FROM banco_horas WHERE nome_funcionario=?",
                (nome,),
            ).fetchone()
        return round(float(row[0]) if row else 0.0, 2)
    except Exception:
        return 0.0


def _exibir_resultado(r: dict) -> None:
    """Exibe breakdown completo da rescisão calculada."""
    st.markdown("---")
    st.subheader("📊 Resultado do Cálculo")

    # Header cards
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Tempo de Casa", r["tempo_casa"])
    c2.metric("Salário Base", formatar_moeda(r["salario_base"]))
    c3.metric("Total Bruto", formatar_moeda(r["total_bruto"]))
    c4.metric("💰 Total Líquido", formatar_moeda(r["total_liquido"]))

    st.divider()

    # Tabela de verbas
    st.markdown("**📋 Verbas Rescisórias**")
    if r.get("detalhes"):
        df_verbas = pd.DataFrame(r["detalhes"])
        df_verbas["valor"] = df_verbas["valor"].apply(formatar_moeda)
        _df_verbas = df_verbas.rename(columns={"verba": "Verba", "valor": "Valor"})
        st.dataframe(_df_verbas, width="stretch", hide_index=True)
        if _exportar:
            _exportar(_df_verbas, nome="rescisao_verbas", key_prefix="resc_tbl",
                      titulo_pdf="Verbas Rescisórias")

    st.divider()

    # Descontos
    col_desc = st.columns(2)
    with col_desc[0]:
        st.markdown("**💸 Descontos**")
        descontos = [
            ("INSS", r.get("inss_rescisao", 0)),
            ("IRRF", r.get("irrf_rescisao", 0)),
        ]
        for nome_d, val_d in descontos:
            if val_d:
                st.write(f"• {nome_d}: {formatar_moeda(val_d)}")
            else:
                st.write(f"• {nome_d}: isento")
    with col_desc[1]:
        st.markdown("**ℹ️ Aviso Prévio**")
        av = r.get("aviso_previo", {})
        if av:
            st.write(f"• Dias: **{av.get('dias_total', 0)}** ({av.get('dias_base', 30)} base + {av.get('dias_acrescimo', 0)} acréscimo)")
            st.write(f"• Tipo: **{av.get('tipo', '—').title()}**")
            if av.get("valor_aviso", 0):
                st.write(f"• Valor: {formatar_moeda(av['valor_aviso'])}")

    # FGTS info
    if r.get("multa_fgts", 0):
        st.divider()
        st.info(
            f"**FGTS:** Mês corrente: {formatar_moeda(r['fgts_mes'])} | "
            f"Multa rescisória: {formatar_moeda(r['multa_fgts'])} "
            f"(depositado na conta FGTS do empregado, não incluído no líquido pago)"
        )

    # Total final
    st.divider()
    total_col = st.columns([2, 1, 1])
    total_col[1].metric("Total Bruto",  formatar_moeda(r["total_bruto"]))
    total_col[2].metric("Total Líquido", formatar_moeda(r["total_liquido"]))


def _aviso_estabilidade(nome: str, resultado: dict) -> None:
    """Alerta se o funcionário tem estabilidade provisória na data da demissão."""
    if not nome:
        return
    try:
        try:
            from utils.afastamentos import estabilidades
        except ImportError:
            from afastamentos import estabilidades
        itens = estabilidades(resultado["demissao"], nome)
    except Exception as e:
        logger.warning("rescisao: estabilidades — %s", e)
        return
    if not itens:
        return
    linhas = "\n".join(
        f"- {i['motivo']}: estável até **{i['ate']:%d/%m/%Y}** ({i['base_legal']})" if i["ate"]
        else f"- {i['motivo']}: estável enquanto durar ({i['base_legal']})"
        for i in itens)
    if resultado["tipo_demissao"] == "justa_causa":
        st.warning(f"⚠️ **{nome} tem estabilidade provisória.** A justa causa precisa estar bem "
                   f"documentada — a estabilidade não protege contra falta grave.\n\n{linhas}")
    elif resultado["tipo_demissao"] == "pedido_demissao":
        st.warning(f"⚠️ **{nome} tem estabilidade provisória.** O pedido de demissão de empregado "
                   f"estável só vale com assistência do sindicato (CLT art. 500).\n\n{linhas}")
    else:
        st.error(f"🛑 **{nome} tem estabilidade provisória na data da demissão.** Demitir agora "
                 f"pode gerar reintegração ou indenização de todo o período estável.\n\n{linhas}")


def _botao_trct(nome: str, resultado: dict) -> None:
    """TRCT em PDF com as verbas do cálculo, para empregador e trabalhador assinarem."""
    st.divider()
    st.markdown("**📄 Termo de Rescisão (TRCT)**")
    if not nome:
        st.caption("Informe o nome do funcionário e calcule de novo para gerar o TRCT.")
        return
    st.caption("Imprima em 2 vias: uma fica com o trabalhador. O pagamento deve sair em até "
               "10 dias do fim do contrato (CLT art. 477, §6º).")
    try:
        try:
            from utils.trct import gerar_trct
        except ImportError:
            from trct import gerar_trct
        base = "".join(c if c.isalnum() else "_" for c in nome).strip("_")
        pdf = gerar_trct(nome, resultado)
        st.download_button(
            "⬇️ Gerar TRCT para assinatura (PDF)", data=pdf,
            file_name=f"TRCT_{base}_{resultado['demissao']:%Y-%m-%d}.pdf",
            mime="application/pdf", key="rescisao_trct", width="stretch")
        botao_imprimir_pdf(pdf)
    except Exception as e:
        _exibir_erro(e, ctx="gerar o TRCT")


def aba_rescisao() -> None:
    """Aba de Calculadora de Rescisão Contratual. Chamada pelo app.py."""
    try:
        from utils.ui_estilo import cabecalho_pagina, divisor_secao
    except ImportError:
        from ui_estilo import cabecalho_pagina, divisor_secao
    cabecalho_pagina("Calculadora de Rescisão Contratual", subtitulo="Calcula verbas rescisórias conforme CLT, Lei 12.506/2011 (aviso prévio), Lei 13.467/2017 (reforma trabalhista) e tabelas INSS/IRRF 2026.", icone="🧮")

    st.info(
        "**Como usar:** selecione o funcionário (dados preenchidos automaticamente do cadastro), "
        "informe a data de demissão e o tipo, e clique em **Calcular**. "
        "O saldo de banco de horas é carregado automaticamente."
    )

    # ── Seleção de funcionário ────────────────────────────────────────────────
    try:
        with get_connection() as conn:
            nomes = [
                r[0] for r in conn.execute(
                    "SELECT nome FROM funcionarios WHERE TRIM(UPPER(COALESCE(status,''))) NOT IN ('DEMITIDO','INATIVO') "
                    "ORDER BY nome"
                ).fetchall()
            ]
    except Exception:
        nomes = []

    col_func, col_tipo = st.columns(2)

    with col_func:
        modo = st.radio("Dados do funcionário", ["Buscar do cadastro", "Informar manualmente"],
                        horizontal=True, key="rescisao_modo")

    if modo == "Buscar do cadastro" and nomes:
        func_sel = col_func.selectbox("👤 Funcionário", nomes, key="rescisao_func")
        dados    = _buscar_dados_funcionario(func_sel)
        salario_val = dados["salario_base"]
        admissao_val = dados["admissao"] or date.today()
        saldo_bh     = _saldo_banco_horas(func_sel)
        per_gozados, dias_gozados = _ferias_gozadas(func_sel)
    else:
        func_sel     = col_func.text_input("👤 Nome do Funcionário", key="rescisao_func_manual")
        salario_val  = 0.0
        admissao_val = date.today()
        saldo_bh     = 0.0
        per_gozados, dias_gozados = 0, 0

    # ── Formulário principal ──────────────────────────────────────────────────
    with st.form("form_rescisao"):
        st.markdown("### Dados da Rescisão")
        r1c1, r1c2, r1c3 = st.columns(3)

        salario = r1c1.number_input(
            "💰 Salário Base (R$)", min_value=0.0, value=float(salario_val),
            step=100.0, format="%.2f", key="rescisao_salario",
        )
        admissao = r1c2.date_input(
            "📅 Data de Admissão", value=admissao_val, format="DD/MM/YYYY",
            key="rescisao_admissao",
        )
        demissao = r1c3.date_input(
            "📅 Data de Demissão", value=date.today(), format="DD/MM/YYYY",
            key="rescisao_demissao",
        )

        tipo_label = col_tipo.selectbox(
            "⚖️ Tipo de Demissão",
            list(_TIPOS_DEMISSAO.values()),
            key="rescisao_tipo",
        )
        tipo_key = {v: k for k, v in _TIPOS_DEMISSAO.items()}[tipo_label]

        r2c1, r2c2, r2c3 = st.columns(3)
        saldo_bh_input = r2c1.number_input(
            "⏱️ Saldo Banco de Horas (h)",
            value=float(saldo_bh),
            step=0.5, format="%.2f",
            help="Positivo = crédito para pagar; Negativo = débito a descontar",
            key="rescisao_bh",
        )
        fgts_acumulado = r2c2.number_input(
            "🏦 FGTS Acumulado (R$)",
            min_value=0.0, value=0.0, step=100.0, format="%.2f",
            help="Saldo total do FGTS do trabalhador (para cálculo da multa). "
                 "Se não souber, deixe 0 — a multa não será calculada.",
            key="rescisao_fgts",
        )
        periodos_gozados = r2c3.number_input(
            "🏖️ Períodos de férias já gozados",
            min_value=0, value=int(per_gozados), step=1,
            help=(
                f"Sugestão a partir das férias registradas no sistema ({dias_gozados} dias). "
                "Os períodos completos não gozados entram como férias vencidas; "
                "os que passaram do prazo concessivo são pagos em dobro (CLT art. 137)."
            ),
            key="rescisao_per_gozados",
        )

        calcular = st.form_submit_button("🧮 Calcular Rescisão", type="primary", width="stretch")

    if calcular:
        if salario <= 0:
            st.error("❌ Informe o salário base.")
            return
        if demissao < admissao:
            st.error("❌ Data de demissão anterior à admissão.")
            return
        try:
            resultado = calcular_rescisao(
                salario_base=salario,
                admissao=admissao,
                demissao=demissao,
                tipo_demissao=tipo_key,
                saldo_banco_horas=saldo_bh_input,
                fgts_acumulado=fgts_acumulado,
                periodos_gozados=int(periodos_gozados),
            )
            st.session_state["rescisao_resultado"] = resultado
            st.session_state["rescisao_nome"] = (func_sel or "").strip()
        except ValueError as ve:
            st.error(f"❌ Erro de validação: {ve}")
            return
        except Exception as e:
            _exibir_erro(e, "calcular rescisão")
            return

    if "rescisao_resultado" in st.session_state:
        _aviso_estabilidade(st.session_state.get("rescisao_nome", ""), st.session_state["rescisao_resultado"])
        _exibir_resultado(st.session_state["rescisao_resultado"])
        _botao_trct(st.session_state.get("rescisao_nome", ""), st.session_state["rescisao_resultado"])

        st.divider()
        st.caption(
            "⚠️ Este cálculo é uma estimativa baseada nas informações fornecidas. "
            "Consulte o departamento jurídico para rescisões com particularidades (processo judicial, "
            "acordo homologado, verbas salariais variáveis, etc.)."
        )
