# -*- coding: utf-8 -*-
"""UI Streamlit do Desligamento guiado (lógica em utils/desligamento.py)."""
from __future__ import annotations

from datetime import date

import streamlit as st

try:
    from utils.download_utils import exibir_erro as _exibir_erro
except ImportError:
    def _exibir_erro(e, ctx="operação", **kw):
        st.error(f"❌ Não foi possível {ctx}. Motivo: {e}")

try:
    from utils import desligamento as dsl
except ImportError:
    import desligamento as dsl

try:
    from utils.cache import listar_nomes_funcionarios_ativos
except ImportError:
    from cache import listar_nomes_funcionarios_ativos

try:
    from utils.relatorio_turnover import MOTIVOS_SAIDA
except ImportError:
    from relatorio_turnover import MOTIVOS_SAIDA

_ROTULO = {"epi": "🦺 EPIs", "uniforme": "👕 Uniformes", "ferramenta": "🔧 Ferramentas"}

# Motivo do desligamento → tipo da Calculadora de Rescisão
_TIPO_DO_MOTIVO = {
    "Sem Justa Causa": "sem_justa_causa", "Pedido de Demissão": "pedido_demissao",
    "Justa Causa": "justa_causa", "Acordo Mútuo": "acordo", "Culpa Recíproca": "culpa_reciproca",
    "Término de Contrato": "termino_contrato",
}


def _ir_para(aba: str) -> None:
    st.session_state["_navegar_para_aba"] = aba
    st.rerun()


def _pos_desligamento(nome: str) -> None:
    st.success(f"✅ {nome} foi desligado(a). Próximos passos:")
    c1, c2, c3 = st.columns(3)
    if c1.button("📤 e-Social S-2299", key="dsl_ir_esocial", width="stretch"):
        _ir_para("e-Social XML")
    if c2.button("📊 CAGED", key="dsl_ir_caged", width="stretch"):
        _ir_para("CAGED")
    if c3.button("↩️ Novo desligamento", key="dsl_novo", width="stretch"):
        st.session_state.pop("_dsl_feito", None)
        st.rerun()


def aba_desligamento() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    cabecalho_pagina("Desligamento", icone="🚪",
                     subtitulo="Passo a passo: devoluções, verbas rescisórias, baixa no cadastro e obrigações.")

    feito = st.session_state.get("_dsl_feito")
    if feito:
        _pos_desligamento(feito)
        return

    nomes = listar_nomes_funcionarios_ativos()
    if not nomes:
        st.info("Nenhum funcionário ativo.")
        return
    c1, c2, c3 = st.columns([3, 2, 2])
    nome = c1.selectbox("👤 Funcionário", nomes, key="dsl_func")
    data_d = c2.date_input("Data do desligamento", value=date.today(), format="DD/MM/YYYY", key="dsl_data")
    motivo = c3.selectbox("Motivo", MOTIVOS_SAIDA, key="dsl_motivo")

    # 1. Aviso prévio
    st.markdown("#### 1️⃣ Aviso prévio")
    if motivo in ("Justa Causa", "Término de Contrato", "Aposentadoria", "Falecimento"):
        st.caption("Neste motivo não há aviso prévio.")
    else:
        try:
            try:
                from utils.aviso_previo import secao_aviso_previo
            except ImportError:
                from aviso_previo import secao_aviso_previo
            secao_aviso_previo(nome, motivo, key="dsl_avp")
        except Exception as e:
            _exibir_erro(e, ctx="montar o aviso prévio")

    # 2. Pendências
    st.markdown("#### 2️⃣ Devoluções")
    try:
        pend = dsl.pendencias(nome)
    except Exception as e:
        _exibir_erro(e, ctx="ler as pendências")
        return
    total = sum(len(df) for df in pend.values())
    if not total:
        st.success("✅ Nada a devolver: sem EPI, uniforme ou ferramenta em aberto.")
    for tipo, df in pend.items():
        if df.empty:
            continue
        st.markdown(f"**{_ROTULO[tipo]}**")
        for r in df.itertuples():
            a, b = st.columns([4, 1])
            if tipo == "ferramenta":
                a.write(f"{r.tipo} nº {r.numero} {r.marca}".strip())
            else:
                a.write(f"{r.item} — {r.quantidade} un. (entregue em {r.data_entrega})")
            if b.button("↩️ Devolvido", key=f"dsl_dev_{tipo}_{r.id}", width="stretch"):
                try:
                    dsl.devolver(tipo, int(r.id))
                    st.rerun()
                except Exception as e:
                    _exibir_erro(e, ctx="registrar a devolução")
    if total:
        st.caption("Itens consumidos ou perdidos podem ficar em aberto: o desligamento não depende disso.")

    # Módulos de estoque (cada um no seu banco): só conferência, não impede o desligamento
    nos_modulos = dsl.pendencias_modulos(nome)
    if nos_modulos:
        st.markdown("**📦 Nos módulos de estoque**")
        for modulo, itens in nos_modulos.items():
            for item in itens:
                st.write(f"{modulo}: {item}")

    # 3. Verbas
    st.markdown("#### 3️⃣ Verbas rescisórias")
    if st.button("🧮 Abrir a Calculadora de Rescisão neste funcionário", key="dsl_rescisao"):
        # a Calculadora lê e apaga este preset antes de montar os campos
        st.session_state["_rescisao_preset"] = {"nome": nome, "data": data_d,
                                                "tipo": _TIPO_DO_MOTIVO.get(motivo)}
        _ir_para("Calculadora de Rescisão")
    st.caption("Abre com o funcionário, a data e o tipo daqui. Calcule, gere o TRCT e clique em "
               "**💾 Registrar esta rescisão** para controlar o prazo de pagamento.")

    # 4. Efetivar
    st.markdown("#### 4️⃣ Baixa no cadastro")
    exame = st.checkbox("Agendar exame demissional (Agenda de Exames) para a data do desligamento",
                        value=True, key="dsl_exame")
    st.warning("⚠️ O funcionário sai das listas de ativos (ponto, escala, folha). "
               "Para desfazer, edite o cadastro em Funcionários.")
    conf = st.checkbox(f"Confirmar o desligamento de {nome} em {data_d:%d/%m/%Y} ({motivo})", key="dsl_conf")
    if st.button("🚪 Efetivar desligamento", type="primary", disabled=not conf, key="dsl_efetivar"):
        try:
            dsl.efetivar(nome, data_d, motivo, str(st.session_state.get("usuario_logado") or ""), exame)
            st.session_state["_dsl_feito"] = nome
            st.rerun()
        except ValueError as e:
            st.error(f"❌ {e}")
        except Exception as e:
            _exibir_erro(e, ctx="efetivar o desligamento")
