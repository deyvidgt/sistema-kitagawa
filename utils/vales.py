# -*- coding: utf-8 -*-
"""
utils/vales.py — Adiantamentos e vales descontados na folha
===========================================================
Cada lançamento tem a competência (AAAA-MM) da folha em que será descontado.
A Folha Mensal e o Assistente de Folha somam os vales do mês como desconto
(total_vales_por_funcionario). Um vale fica "descontado" quando a folha daquele
funcionário no mês está fechada ou paga — aí não pode mais ser excluído.
"""
from __future__ import annotations

import logging
from datetime import date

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

try:
    from utils.download_utils import exibir_erro as _exibir_erro
except ImportError:
    def _exibir_erro(e, ctx="operação", **kw):
        st.error(f"❌ Não foi possível {ctx}. Motivo: {e}")

try:
    from utils.audit import audit as _audit
except ImportError:
    try:
        from audit import audit as _audit
    except ImportError:
        _audit = None

logger = logging.getLogger(__name__)

TIPOS = {"vale": "Vale", "adiantamento": "Adiantamento salarial"}
_MESES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho",
          "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"]


def competencia(mes: int, ano: int) -> str:
    return f"{int(ano):04d}-{int(mes):02d}"


# ─── Banco ────────────────────────────────────────────────────────────────────

def lancar_vale(funcionario: str, valor: float, data: date, comp: str,
                tipo: str = "vale", descricao: str = "", usuario: str = "") -> int:
    if valor <= 0:
        raise ValueError("O valor precisa ser maior que zero.")
    if tipo not in TIPOS:
        raise ValueError("Tipo inválido.")
    if folha_fechada(funcionario, comp):
        raise ValueError(f"A folha de {comp} de {funcionario} já foi fechada.")
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO vales (funcionario, data, competencia, tipo, valor, descricao, registrado_por) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (funcionario, str(data), comp, tipo, round(float(valor), 2), descricao.strip(), usuario),
        )
        novo_id = cur.lastrowid
    if _audit:
        try:
            _audit.registrar_criacao("vales", int(novo_id or 0),
                                     {"funcionario": funcionario, "valor": valor, "competencia": comp})
        except Exception:
            logger.warning("auditoria não registrada (vales)", exc_info=True)
    return int(novo_id or 0)


def folha_fechada(funcionario: str, comp: str) -> bool:
    ano, mes = int(comp[:4]), int(comp[5:7])
    try:
        with get_connection() as conn:
            row = conn.execute(
                "SELECT 1 FROM folha_mensal WHERE funcionario = ? AND mes = ? AND ano = ? "
                "AND status IN ('fechada', 'paga') LIMIT 1",
                (funcionario, mes, ano),
            ).fetchone()
    except Exception:
        return False
    return bool(row)


def listar_vales(comp: str, funcionario: str = "") -> pd.DataFrame:
    """Vales da competência, com a coluna 'descontado' (folha do mês fechada/paga)."""
    ano, mes = int(comp[:4]), int(comp[5:7])
    sql = ("SELECT v.id, v.funcionario, v.data, v.tipo, v.valor, v.descricao, v.registrado_por, "
           "CASE WHEN EXISTS (SELECT 1 FROM folha_mensal f WHERE f.funcionario = v.funcionario "
           "AND f.mes = ? AND f.ano = ? AND f.status IN ('fechada', 'paga')) THEN 1 ELSE 0 END AS descontado "
           "FROM vales v WHERE v.competencia = ?")
    params: list = [mes, ano, comp]
    if funcionario:
        sql += " AND v.funcionario = ?"
        params.append(funcionario)
    sql += " ORDER BY v.funcionario, v.data"
    with get_connection() as conn:
        cur = conn.execute(sql, params)
        return pd.DataFrame(cur.fetchall(), columns=[d[0] for d in cur.description])


def total_vales_por_funcionario(mes: int, ano: int) -> dict[str, float]:
    """{funcionário: soma dos vales da competência} — desconto da folha."""
    try:
        with get_connection() as conn:
            rows = conn.execute(
                "SELECT funcionario, ROUND(SUM(valor), 2) FROM vales WHERE competencia = ? GROUP BY funcionario",
                (competencia(mes, ano),),
            ).fetchall()
    except Exception as e:  # tabela ainda não criada (banco antigo)
        logger.warning("vales.total_vales_por_funcionario: %s", e)
        return {}
    return {r[0]: float(r[1] or 0) for r in rows}


def excluir_vale(vale_id: int) -> None:
    with get_connection() as conn:
        row = conn.execute("SELECT funcionario, competencia, valor FROM vales WHERE id = ?",
                           (int(vale_id),)).fetchone()
    if not row:
        return
    if folha_fechada(row[0], row[1]):
        raise ValueError("Este vale já foi descontado numa folha fechada.")
    with get_connection() as conn:
        conn.execute("DELETE FROM vales WHERE id = ?", (int(vale_id),))
    if _audit:
        try:
            _audit.registrar_exclusao("vales", int(vale_id),
                                      {"funcionario": row[0], "competencia": row[1], "valor": row[2]})
        except Exception:
            logger.warning("auditoria não registrada (vales)", exc_info=True)


def adiantamento_em_lote(percentual: float, data: date, comp: str, usuario: str = "") -> int:
    """Adiantamento quinzenal: lança percentual% do salário-base para cada ativo que ainda não
    tem adiantamento na competência. Devolve quantos foram lançados."""
    if not 0 < percentual <= 100:
        raise ValueError("O percentual precisa estar entre 1 e 100.")
    with get_connection() as conn:
        funcs = conn.execute(
            "SELECT nome, COALESCE(salario_base, 0) FROM funcionarios "
            "WHERE UPPER(TRIM(COALESCE(status, ''))) NOT IN ('DEMITIDO', 'INATIVO') ORDER BY nome"
        ).fetchall()
        ja = {r[0] for r in conn.execute(
            "SELECT DISTINCT funcionario FROM vales WHERE competencia = ? AND tipo = 'adiantamento'", (comp,)
        ).fetchall()}
    n = 0
    for nome, salario in funcs:
        if nome in ja or float(salario) <= 0 or folha_fechada(nome, comp):
            continue
        lancar_vale(nome, round(float(salario) * percentual / 100, 2), data, comp, "adiantamento",
                    f"Adiantamento de {percentual:g}% do salário", usuario)
        n += 1
    return n


# ─── PDF: recibo do vale ──────────────────────────────────────────────────────

def recibo_vale(vale_id: int) -> bytes | None:
    try:
        from utils.documentos_rh import _dados_empresa, _brl, _duas_assinaturas, _local_data, _por_extenso
        from utils.pdf_base import KitagawaPDF
    except ImportError:
        from documentos_rh import _dados_empresa, _brl, _duas_assinaturas, _local_data, _por_extenso
        from pdf_base import KitagawaPDF
    with get_connection() as conn:
        row = conn.execute("SELECT funcionario, data, competencia, tipo, valor, descricao FROM vales WHERE id = ?",
                           (int(vale_id),)).fetchone()
    if not row:
        return None
    nome, data_v, comp, tipo, valor, desc = row
    empresa = _dados_empresa()
    pdf = KitagawaPDF(titulo=f"RECIBO DE {TIPOS.get(tipo, 'Vale').upper()}", subtitulo=empresa["nome"])
    pdf.alias_nb_pages()
    pdf.add_page()
    pdf.ln(12)
    pdf.set_font("Helvetica", "", 11)
    mes_txt = f"{_MESES[int(comp[5:7]) - 1].lower()} de {comp[:4]}"
    pdf.multi_cell(0, 7, pdf._safe(
        f"Recebi de {empresa['nome'] or 'meu empregador'} a importância de {_brl(float(valor))} a título de "
        f"{TIPOS.get(tipo, 'vale').lower()}, que autorizo ser descontada do meu salário de {mes_txt}."
        + (f" Referente a: {desc}." if desc else "")), align="J")
    pdf.ln(6)
    try:
        hoje = date.fromisoformat(str(data_v)[:10])
    except ValueError:
        hoje = date.today()
    _local_data(pdf, empresa, hoje)
    _duas_assinaturas(pdf, empresa, nome)
    return bytes(pdf.output())


# ─── Tela ─────────────────────────────────────────────────────────────────────

def aba_vales() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    cabecalho_pagina("Adiantamentos e Vales", icone="💵",
                     subtitulo="Lançados aqui, descontados sozinhos na folha do mês (Folha Mensal e Assistente de Folha).")
    usuario = str(st.session_state.get("usuario_logado") or "")
    hoje = date.today()
    c1, c2 = st.columns(2)
    mes = c1.selectbox("Competência (mês do desconto)", range(1, 13), index=hoje.month - 1,
                       format_func=lambda m: _MESES[m - 1], key="vl_mes")
    ano = c2.number_input("Ano", min_value=2020, max_value=2040, value=hoje.year, step=1, key="vl_ano")
    comp = competencia(mes, ano)

    tab_lanc, tab_lote, tab_lista = st.tabs(["➕ Lançar", "📦 Adiantamento em lote", "📋 Lançamentos do mês"])

    with tab_lanc:
        nomes = listar_nomes_funcionarios_ativos()
        with st.form("form_vale", clear_on_submit=True):
            f1, f2 = st.columns(2)
            func = f1.selectbox("Funcionário", nomes)
            tipo = f2.selectbox("Tipo", list(TIPOS), format_func=lambda t: TIPOS[t])
            f3, f4 = st.columns(2)
            valor = f3.number_input("Valor (R$)", min_value=0.0, step=10.0, format="%.2f")
            data_v = f4.date_input("Data", value=hoje, format="DD/MM/YYYY")
            desc = st.text_input("Descrição (opcional)", placeholder="Ex.: compra no mercado conveniado")
            if st.form_submit_button("💾 Lançar", type="primary"):
                try:
                    lancar_vale(func, valor, data_v, comp, tipo, desc, usuario)
                    st.toast(f"✅ {TIPOS[tipo]} de R$ {valor:.2f} lançado para {func}.")
                    st.rerun()
                except ValueError as e:
                    st.error(f"❌ {e}")
                except Exception as e:
                    _exibir_erro(e, ctx="lançar o vale")

    with tab_lote:
        st.caption("Lança o adiantamento quinzenal para todos os funcionários ativos com salário no cadastro. "
                   "Quem já tem adiantamento nesta competência fica de fora.")
        l1, l2 = st.columns(2)
        pct = l1.number_input("Percentual do salário (%)", min_value=1.0, max_value=100.0, value=40.0, step=5.0,
                              key="vl_lote_pct")
        data_l = l2.date_input("Data do pagamento", value=hoje, format="DD/MM/YYYY", key="vl_lote_data")
        conf = st.checkbox(f"Confirmar adiantamento de {pct:g}% para todos (competência {comp})", key="vl_lote_conf")
        if st.button("📦 Lançar para todos", type="primary", disabled=not conf, key="vl_lote_btn"):
            try:
                n = adiantamento_em_lote(pct, data_l, comp, usuario)
                st.toast(f"✅ {n} adiantamento(s) lançado(s).")
                st.rerun()
            except Exception as e:
                _exibir_erro(e, ctx="lançar os adiantamentos")

    with tab_lista:
        try:
            df = listar_vales(comp)
        except Exception as e:
            _exibir_erro(e, ctx="ler os vales")
            return
        if df.empty:
            st.info("Nenhum vale nesta competência.")
            return
        st.metric("Total do mês", f"R$ {df['valor'].sum():,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
        mostra = df.assign(
            Tipo=df["tipo"].map(TIPOS), Situação=df["descontado"].map({1: "✅ descontado", 0: "⏳ a descontar"}),
        )[["funcionario", "data", "Tipo", "valor", "descricao", "Situação"]].rename(columns={
            "funcionario": "Funcionário", "data": "Data", "valor": "Valor (R$)", "descricao": "Descrição"})
        st.dataframe(mostra, hide_index=True, width="stretch")

        opcoes = {f"#{r.id} — {r.funcionario} — R$ {r.valor:.2f} ({r.data})": int(r.id) for r in df.itertuples()}
        sel = st.selectbox("Vale", list(opcoes), key="vl_sel")
        b1, b2 = st.columns(2)
        with b1:
            pdf = recibo_vale(opcoes[sel])
            if pdf:
                st.download_button("⬇️ Recibo para assinar (PDF)", data=pdf, file_name=f"recibo_vale_{opcoes[sel]}.pdf",
                                   mime="application/pdf", key="vl_recibo", width="stretch")
                botao_imprimir_pdf(pdf)
        with b2:
            st.warning("⚠️ Esta ação é permanente e não pode ser desfeita.")
            conf_del = st.checkbox("Confirmar exclusão do vale", key="vl_del_conf")
            if st.button("🗑️ Excluir vale", type="secondary", disabled=not conf_del, key="vl_del_btn"):
                try:
                    excluir_vale(opcoes[sel])
                    st.rerun()
                except ValueError as e:
                    st.error(f"❌ {e}")
                except Exception as e:
                    _exibir_erro(e, ctx="excluir o vale")
