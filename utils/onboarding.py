# -*- coding: utf-8 -*-
"""
utils/onboarding.py
===================
Checklist de integração (onboarding) de novos funcionários.

Tabela: onboarding_tarefas
"""
from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Optional

import pandas as pd
import streamlit as st

try:
    from utils.download_utils import botao_imprimir_pdf
except ImportError:
    from download_utils import botao_imprimir_pdf

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

try:
    from utils.cache import listar_nomes_funcionarios_ativos
except ImportError:
    from cache import listar_nomes_funcionarios_ativos

logger = logging.getLogger(__name__)

try:
    from utils.registros_crud import Campo, secao_editar_excluir
except ImportError:
    from registros_crud import Campo, secao_editar_excluir

# Categorias e tarefas padrão do onboarding
TEMPLATES: dict[str, list[str]] = {
    "Documentação": [
        "Cópia da CTPS",
        "Cópia do RG e CPF",
        "Comprovante de residência",
        "Foto 3x4",
        "Certidão de nascimento / casamento",
        "Cartão do PIS/PASEP",
        "Declaração de dependentes para IR",
        "Dados bancários para pagamento",
        "Contrato de trabalho assinado",
        "Ficha de salário/cargo assinada",
    ],
    "Saúde e Segurança": [
        "Exame admissional (ASO)",
        "Treinamento de integração SST",
        "Entrega e assinatura de EPIs",
        "Apresentação das NRs aplicáveis ao cargo",
        "Cadastro no eSocial (se aplicável)",
    ],
    "TI e Acesso": [
        "Cadastro no sistema de ponto",
        "Criação de e-mail corporativo",
        "Acesso aos sistemas internos",
        "Entrega de crachá",
    ],
    "Integração": [
        "Apresentação à equipe",
        "Tour pelas instalações",
        "Apresentação ao gestor direto",
        "Explicação das normas internas",
        "Apresentação do manual do colaborador",
        "Definição de metas dos primeiros 90 dias",
    ],
    "Benefícios": [
        "Cadastro no plano de saúde (se houver)",
        "Cadastro no vale-transporte",
        "Cadastro no vale-alimentação",
    ],
}


# ─── DB ──────────────────────────────────────────────────────────────────────

def criar_checklist(funcionario: str, prazo_dias: int = 5) -> int:
    """Cria checklist padrão para novo funcionário. Retorna qtd de tarefas criadas."""
    prazo = (date.today() + timedelta(days=prazo_dias)).isoformat()
    rows = []
    for cat, tarefas in TEMPLATES.items():
        for tarefa in tarefas:
            rows.append((funcionario, tarefa, cat, "RH", prazo, 0, ""))
    sql = """
        INSERT INTO onboarding_tarefas
            (funcionario, tarefa, categoria, responsavel, prazo, concluido, observacoes)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """
    try:
        with get_connection() as conn:
            conn.executemany(sql, rows)
        return len(rows)
    except Exception as e:
        logger.error("onboarding.criar_checklist: %s", e)
        return 0


def listar_tarefas(funcionario: str) -> pd.DataFrame:
    sql = """
        SELECT id, categoria, tarefa, responsavel, prazo, concluido, observacoes
        FROM onboarding_tarefas
        WHERE funcionario=?
        ORDER BY categoria, tarefa
    """
    try:
        with get_connection() as conn:
            return pd.read_sql(sql, conn, params=(funcionario,))
    except Exception as e:
        logger.error("onboarding.listar_tarefas: %s", e)
        return pd.DataFrame()


def listar_funcionarios_onboarding() -> list[str]:
    try:
        with get_connection() as conn:
            rows = conn.execute(
                "SELECT DISTINCT funcionario FROM onboarding_tarefas ORDER BY funcionario"
            ).fetchall()
            return [r[0] for r in rows]
    except Exception as e:
        logger.error("onboarding.listar_funcionarios: %s", e)
        return []


def atualizar_tarefa(task_id: int, concluido: bool, obs: str = "") -> bool:
    try:
        with get_connection() as conn:
            conn.execute(
                "UPDATE onboarding_tarefas SET concluido=?, observacoes=? WHERE id=?",
                (int(concluido), obs, task_id),
            )
        return True
    except Exception as e:
        logger.error("onboarding.atualizar_tarefa: %s", e)
        return False


def adicionar_tarefa(funcionario: str, tarefa: str, categoria: str,
                     responsavel: str, prazo: str) -> bool:
    try:
        with get_connection() as conn:
            conn.execute(
                """INSERT INTO onboarding_tarefas
                   (funcionario, tarefa, categoria, responsavel, prazo, concluido, observacoes)
                   VALUES (?, ?, ?, ?, ?, 0, '')""",
                (funcionario, tarefa, categoria, responsavel, prazo),
            )
        return True
    except Exception as e:
        logger.error("onboarding.adicionar_tarefa: %s", e)
        return False


def deletar_tarefas_funcionario(funcionario: str) -> bool:
    try:
        with get_connection() as conn:
            conn.execute(
                "DELETE FROM onboarding_tarefas WHERE funcionario=?", (funcionario,)
            )
        return True
    except Exception as e:
        logger.error("onboarding.deletar: %s", e)
        return False


def _progresso(df: pd.DataFrame) -> tuple[int, int]:
    total = len(df)
    feitos = int(df["concluido"].sum()) if not df.empty else 0
    return feitos, total


# ─── UI ──────────────────────────────────────────────────────────────────────

def _tab_checklist() -> None:
    st.subheader("Checklist de Onboarding")
    funcionarios = listar_funcionarios_onboarding()
    if not funcionarios:
        st.info("Nenhum checklist criado ainda. Use a aba **Novo Onboarding**.")
        return

    func = st.selectbox("Funcionário", funcionarios, key="ob_sel")
    df = listar_tarefas(func)
    if df.empty:
        st.info("Sem tarefas."); return

    feitos, total = _progresso(df)
    pct = int(feitos / total * 100) if total else 0
    st.progress(pct / 100, text=f"{feitos}/{total} tarefas concluídas ({pct}%)")
    try:
        try:
            from utils.pdf_documentos import gerar_pdf_onboarding
        except ImportError:
            from pdf_documentos import gerar_pdf_onboarding
        pdf = gerar_pdf_onboarding(func, df.to_dict("records"))
        st.download_button("📄 Baixar checklist (PDF)", data=pdf,
                           mime="application/pdf", key=f"ob_pdf_{func}",
                           file_name=f"Onboarding_{func.replace(' ', '_')}.pdf")
        botao_imprimir_pdf(pdf)
    except Exception as e:
        logger.warning("onboarding: PDF — %s", e)
        st.caption("⚠️ Não foi possível gerar o PDF do checklist.")

    hoje = date.today().isoformat()
    for cat in df["categoria"].unique():
        sub = df[df["categoria"] == cat].reset_index(drop=True)
        with st.expander(f"**{cat}** — {int(sub['concluido'].sum())}/{len(sub)}", expanded=pct < 100):
            for _, row in sub.iterrows():
                col_chk, col_txt, col_obs = st.columns([1, 4, 3])
                chk = col_chk.checkbox(
                    "", value=bool(row["concluido"]),
                    key=f"ob_chk_{row['id']}"
                )
                vencido = not bool(row["concluido"]) and row["prazo"] and row["prazo"] < hoje
                label = f"~~{row['tarefa']}~~" if bool(row["concluido"]) else row["tarefa"]
                if vencido:
                    label = f"⚠️ {row['tarefa']}"
                col_txt.markdown(f"**{label}**  \n*Resp: {row['responsavel']} | Prazo: {row['prazo']}*")
                obs_val = col_obs.text_input(
                    "Obs", value=row["observacoes"] or "",
                    key=f"ob_obs_{row['id']}", label_visibility="collapsed"
                )
                if chk != bool(row["concluido"]) or obs_val != (row["observacoes"] or ""):
                    atualizar_tarefa(int(row["id"]), chk, obs_val)
                    st.rerun()

    st.markdown("---")
    with st.expander("➕ Adicionar tarefa manual"):
        cats = list(TEMPLATES.keys()) + ["Outro"]
        c1, c2 = st.columns(2)
        nova_cat = c1.selectbox("Categoria", cats, key="ob_nova_cat")
        nova_tar = c2.text_input("Tarefa", key="ob_nova_tar")
        c3, c4 = st.columns(2)
        nova_resp = c3.text_input("Responsável", value="RH", key="ob_nova_resp")
        nova_prazo = c4.date_input("Prazo", value=date.today() + timedelta(days=5), key="ob_nova_prazo", format="DD/MM/YYYY")
        if st.button("Adicionar", key="ob_add"):
            if nova_tar.strip():
                adicionar_tarefa(func, nova_tar.strip(), nova_cat, nova_resp, str(nova_prazo))
                st.success("Adicionado!"); st.rerun()

    secao_editar_excluir(
        df, "onboarding_tarefas",
        rotulo=lambda r: f"{'✅' if r['concluido'] else '⏳'} {r['categoria']} — {r['tarefa']} (prazo {r['prazo'] or '—'})",
        campos=[
            Campo("tarefa", "Tarefa", obrigatorio=True),
            Campo("categoria", "Categoria", "opcoes", list(TEMPLATES.keys()) + ["Outro"]),
            Campo("responsavel", "Responsável"), Campo("prazo", "Prazo", "data"),
            Campo("concluido", "Concluída", "sim_nao"),
            Campo("observacoes", "Observações", "area"),
        ],
        key=f"ob_{func}", titulo="✏️ Corrigir ou excluir uma tarefa",
    )


def _tab_novo() -> None:
    st.subheader("Iniciar Onboarding para Novo Funcionário")
    funcionarios = listar_nomes_funcionarios_ativos()
    if not funcionarios:
        st.warning("Nenhum funcionário ativo cadastrado."); return

    existentes = set(listar_funcionarios_onboarding())
    disponiveis = [f for f in funcionarios if f not in existentes]
    if not disponiveis:
        st.info("Todos os funcionários já possuem checklist. Selecione na aba Checklist.")
        return

    c1, c2 = st.columns(2)
    func = c1.selectbox("Funcionário *", disponiveis, key="ob_novo_func")
    prazo_dias = c2.number_input("Prazo padrão (dias)", min_value=1, max_value=90,
                                  value=5, key="ob_novo_prazo")

    st.info(f"Serão criadas **{sum(len(t) for t in TEMPLATES.values())}** tarefas padrão "
            f"em {len(TEMPLATES)} categorias.")

    if st.button("🚀 Criar Checklist", type="primary", width="stretch", key="ob_criar"):
        n = criar_checklist(func, int(prazo_dias))
        if n:
            st.success(f"✅ {n} tarefas criadas para {func}!")
            st.rerun()
        else:
            st.error("Erro ao criar checklist.")


def _tab_painel() -> None:
    st.subheader("Painel de Onboarding")
    funcionarios = listar_funcionarios_onboarding()
    if not funcionarios:
        st.info("Nenhum onboarding iniciado."); return

    rows = []
    for func in funcionarios:
        df = listar_tarefas(func)
        feitos, total = _progresso(df)
        pct = int(feitos / total * 100) if total else 0
        vencidas = 0
        hoje = date.today().isoformat()
        if not df.empty:
            vencidas = int(
                ((df["concluido"] == 0) & (df["prazo"] < hoje)).sum()
            )
        rows.append({
            "Funcionário": func,
            "Progresso": f"{feitos}/{total} ({pct}%)",
            "Tarefas Vencidas": vencidas,
            "Concluído": "✅" if pct == 100 else "",
        })

    painel = pd.DataFrame(rows)
    st.dataframe(painel, width="stretch", hide_index=True)

    st.markdown("---")
    st.warning("⚠️ Esta ação é permanente e não pode ser desfeita.")
    conf = st.checkbox("Confirmar exclusão do checklist", key="ob_del_conf")
    del_func = st.selectbox("Excluir checklist de:", funcionarios, key="ob_del_sel")
    if st.button("🗑️ Excluir Checklist", disabled=not conf, type="secondary",
                 key="ob_del_btn", width="stretch"):
        if deletar_tarefas_funcionario(del_func):
            st.success(f"Checklist de {del_func} removido."); st.rerun()


def aba_onboarding() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        try:
            from ui_estilo import cabecalho_pagina
        except ImportError:
            def cabecalho_pagina(t, s="", i=""): st.title(f"{i} {t}")

    cabecalho_pagina("Onboarding", "Integração de Novos Funcionários", "🧭")
    tab1, tab2, tab3 = st.tabs(["📋 Checklist", "➕ Novo Onboarding", "📊 Painel"])
    with tab1: _tab_checklist()
    with tab2: _tab_novo()
    with tab3: _tab_painel()
