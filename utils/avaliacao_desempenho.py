# -*- coding: utf-8 -*-
"""
utils/avaliacao_desempenho.py
==============================
Avaliação de desempenho 360° — formulário configurável, ciclos, histórico.
Persiste em tabelas `avaliacao_ciclos`, `avaliacao_respostas` (migração 4.0).
"""
from __future__ import annotations

import json
import logging
from datetime import date
from typing import Optional

import pandas as pd
import streamlit as st

try:
    from utils.download_utils import botao_imprimir_pdf
except ImportError:
    from download_utils import botao_imprimir_pdf

try:
    from utils.db import get_connection
    from utils.download_utils import plotly_chart as _plotly_chart
    from utils.export_utils import botoes_exportar as _exportar
except ImportError:
    from db import get_connection
    from download_utils import plotly_chart as _plotly_chart
    try:
        from export_utils import botoes_exportar as _exportar
    except ImportError:
        _exportar = None

logger = logging.getLogger(__name__)

try:
    from utils.registros_crud import Campo, secao_editar_excluir
except ImportError:
    from registros_crud import Campo, secao_editar_excluir

_DDL = """
CREATE TABLE IF NOT EXISTS avaliacao_ciclos (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    nome        TEXT NOT NULL,
    periodo     TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'aberto',
    perguntas_json TEXT DEFAULT '[]',
    criado_em   TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE TABLE IF NOT EXISTS avaliacao_respostas (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ciclo_id    INTEGER NOT NULL REFERENCES avaliacao_ciclos(id),
    avaliado    TEXT NOT NULL,
    avaliador   TEXT NOT NULL,
    tipo        TEXT NOT NULL DEFAULT 'gestor',
    respostas_json TEXT DEFAULT '{}',
    nota_geral  REAL DEFAULT 0,
    comentarios TEXT DEFAULT '',
    criado_em   TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    UNIQUE(ciclo_id, avaliado, avaliador)
);
"""

_PERGUNTAS_PADRAO = [
    {"id": 1, "texto": "Qualidade do trabalho entregue", "peso": 1},
    {"id": 2, "texto": "Comprometimento e pontualidade", "peso": 1},
    {"id": 3, "texto": "Trabalho em equipe e comunicação", "peso": 1},
    {"id": 4, "texto": "Proatividade e iniciativa", "peso": 1},
    {"id": 5, "texto": "Conhecimento técnico na função", "peso": 1},
]


def _garantir_tabelas() -> None:
    try:
        with get_connection() as conn:
            conn.executescript(_DDL)
    except Exception as e:
        logger.error("avaliacao._garantir_tabelas: %s", e)


def listar_ciclos() -> pd.DataFrame:
    _garantir_tabelas()
    try:
        with get_connection() as conn:
            return pd.read_sql("SELECT * FROM avaliacao_ciclos ORDER BY criado_em DESC", conn)
    except Exception:
        return pd.DataFrame()


def criar_ciclo(nome: str, periodo: str, perguntas: list) -> int:
    _garantir_tabelas()
    try:
        with get_connection() as conn:
            cur = conn.execute(
                "INSERT INTO avaliacao_ciclos (nome, periodo, perguntas_json) VALUES (?, ?, ?)",
                (nome, periodo, json.dumps(perguntas, ensure_ascii=False)),
            )
            return cur.lastrowid or 0
    except Exception as e:
        logger.error("criar_ciclo: %s", e)
        return 0


def salvar_resposta(ciclo_id: int, avaliado: str, avaliador: str,
                    tipo: str, respostas: dict, comentarios: str) -> bool:
    perguntas = _carregar_perguntas(ciclo_id)
    if perguntas:
        soma = sum(respostas.get(str(p["id"]), 0) * p.get("peso", 1) for p in perguntas)
        peso = sum(p.get("peso", 1) for p in perguntas)
        nota = round(soma / peso, 2) if peso > 0 else 0.0
    else:
        nota = 0.0

    try:
        with get_connection() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO avaliacao_respostas
                   (ciclo_id, avaliado, avaliador, tipo, respostas_json, nota_geral, comentarios)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (ciclo_id, avaliado, avaliador, tipo,
                 json.dumps(respostas), nota, comentarios),
            )
        return True
    except Exception as e:
        logger.error("salvar_resposta: %s", e)
        return False


def _carregar_perguntas(ciclo_id: int) -> list:
    try:
        with get_connection() as conn:
            row = conn.execute(
                "SELECT perguntas_json FROM avaliacao_ciclos WHERE id = ?", (ciclo_id,)
            ).fetchone()
            if row:
                return json.loads(row[0] or "[]")
    except Exception:
        pass
    return _PERGUNTAS_PADRAO


def resultado_ciclo(ciclo_id: int) -> pd.DataFrame:
    try:
        with get_connection() as conn:
            return pd.read_sql(
                """SELECT avaliado, avaliador, tipo, nota_geral, comentarios, criado_em,
                          id, respostas_json
                   FROM avaliacao_respostas WHERE ciclo_id = ?
                   ORDER BY avaliado, tipo""",
                conn, params=(ciclo_id,),
            )
    except Exception:
        return pd.DataFrame()


# ─────────────────────────────────────────────────────────────────────────────
# ABA STREAMLIT
# ─────────────────────────────────────────────────────────────────────────────

def aba_avaliacao_desempenho() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    cabecalho_pagina(
        "Avaliação de Desempenho 360°",
        subtitulo="Ciclos de avaliação configuráveis — gestor, auto-avaliação e pares. Histórico por funcionário.",
        icone="🎯",
    )

    try:
        with get_connection() as conn:
            nomes = [r[0] for r in conn.execute(
                "SELECT nome FROM funcionarios WHERE status='Ativo' ORDER BY nome"
            ).fetchall()]
    except Exception:
        nomes = []

    tab_ciclos, tab_avaliar, tab_result, tab_novo = st.tabs([
        "📋 Ciclos",
        "✏️ Avaliar",
        "📊 Resultados",
        "➕ Novo Ciclo",
    ])

    df_ciclos = listar_ciclos()

    with tab_ciclos:
        if df_ciclos.empty:
            st.info("Nenhum ciclo criado. Use 'Novo Ciclo'.")
        else:
            for _, c in df_ciclos.iterrows():
                badge = "🟢 Aberto" if c["status"] == "aberto" else "🔒 Fechado"
                st.markdown(f"**{c['nome']}** — {c['periodo']}  `{badge}`")
            secao_editar_excluir(
                df_ciclos, "avaliacao_ciclos",
                rotulo=lambda r: f"{r['nome']} — {r['periodo']} ({r['status']})",
                campos=[
                    Campo("nome", "Nome do ciclo", obrigatorio=True), Campo("periodo", "Período"),
                    Campo("status", "Status", "opcoes", ["aberto", "fechado"],
                          rotulos={"aberto": "🟢 Aberto", "fechado": "🔒 Fechado"}),
                ],
                key="av_ciclo_crud", dependentes=[("avaliacao_respostas", "ciclo_id")],
                titulo="✏️ Corrigir, fechar ou excluir um ciclo (excluir apaga as avaliações dele)",
            )

    with tab_avaliar:
        if df_ciclos.empty:
            st.info("Crie um ciclo primeiro.")
        else:
            ciclo_opts = dict(zip(df_ciclos["nome"], df_ciclos["id"]))
            ciclo_sel  = st.selectbox("Ciclo", list(ciclo_opts.keys()), key="av_ciclo")
            ciclo_id   = ciclo_opts[ciclo_sel]
            perguntas  = _carregar_perguntas(ciclo_id)

            c1, c2, c3 = st.columns(3)
            with c1:
                avaliado   = st.selectbox("Avaliado",  nomes, key="av_avaliado")
            with c2:
                avaliador  = st.selectbox("Avaliador", nomes, key="av_avaliador")
            with c3:
                tipo = st.selectbox("Tipo", ["gestor", "auto", "par"], key="av_tipo")

            respostas: dict = {}
            st.markdown("**Preencha as notas (1–5):**")
            for p in perguntas:
                nota = st.slider(
                    p["texto"], min_value=1, max_value=5, value=3,
                    key=f"av_p_{p['id']}",
                )
                respostas[str(p["id"])] = nota

            coment = st.text_area("Comentários gerais", height=80, key="av_coment")

            if st.button("✅ Salvar Avaliação", type="primary", key="av_salvar"):
                ok = salvar_resposta(ciclo_id, avaliado, avaliador, tipo, respostas, coment)
                if ok:
                    st.success("✅ Avaliação salva com sucesso!")
                else:
                    st.error("❌ Falha ao salvar.")

    with tab_result:
        if df_ciclos.empty:
            st.info("Nenhum ciclo disponível.")
        else:
            ciclo_opts2 = dict(zip(df_ciclos["nome"], df_ciclos["id"]))
            ciclo_sel2  = st.selectbox("Ciclo", list(ciclo_opts2.keys()), key="av_res_ciclo")
            ciclo_id2   = ciclo_opts2[ciclo_sel2]
            df_res = resultado_ciclo(ciclo_id2)

            if df_res.empty:
                st.info("Sem avaliações para este ciclo.")
            else:
                # Nota média por avaliado
                df_media = (df_res.groupby("avaliado")["nota_geral"]
                            .mean().reset_index()
                            .rename(columns={"nota_geral": "Nota Média", "avaliado": "Funcionário"})
                            .sort_values("Nota Média", ascending=False))
                df_media["Nota Média"] = df_media["Nota Média"].round(2)

                try:
                    import plotly.express as px
                    fig = px.bar(df_media, x="Funcionário", y="Nota Média",
                                 title=f"Desempenho — {ciclo_sel2}",
                                 color="Nota Média", color_continuous_scale="RdYlGn",
                                 range_color=[1, 5], height=380)
                    fig.add_hline(y=3, line_dash="dash", line_color="gray")
                    _plotly_chart(fig, file_name="avaliacao_resultado.png", width="stretch")
                except Exception:
                    pass

                st.dataframe(df_media, width="stretch", hide_index=True)
                if _exportar:
                    _exportar(df_media, nome="avaliacao_resultado", key_prefix="av_res",
                              titulo_pdf=f"Avaliação de Desempenho — {ciclo_sel2}")

                # Detalhe por pessoa
                if nomes:
                    func_sel = st.selectbox("Ver detalhes de", nomes, key="av_det")
                    df_det = df_res[df_res["avaliado"] == func_sel]
                    if not df_det.empty:
                        _df_det = df_det[["avaliador", "tipo", "nota_geral", "comentarios"]].rename(columns={
                            "avaliador": "Avaliador", "tipo": "Tipo",
                            "nota_geral": "Nota", "comentarios": "Comentários",
                        })
                        st.dataframe(_df_det, width="stretch", hide_index=True)
                        if _exportar:
                            _exportar(_df_det, nome=f"avaliacao_detalhe_{func_sel}",
                                      key_prefix="av_det_tbl", titulo_pdf=f"Avaliação — {func_sel}",
                                      mostrar_pdf=False)

                        _rot_av = lambda r: f"{r['avaliador']} ({r['tipo']}) — nota {r['nota_geral']}"  # noqa: E731
                        _av = st.selectbox("📄 Resultado em PDF da avaliação de", df_det.to_dict("records"),
                                           index=None, key="av_pdf_sel", format_func=_rot_av,
                                           placeholder="Escolha a avaliação")
                        if _av:
                            try:
                                try:
                                    from utils.pdf_documentos import gerar_pdf_avaliacao
                                except ImportError:
                                    from pdf_documentos import gerar_pdf_avaliacao
                                _resp = json.loads(_av.get("respostas_json") or "{}")
                                _notas = [(p["texto"], _resp.get(str(p["id"]), "—"))
                                          for p in _carregar_perguntas(ciclo_id2)]
                                _ciclo = df_ciclos[df_ciclos["id"] == ciclo_id2].iloc[0].to_dict()
                                _pdf_av = gerar_pdf_avaliacao(_ciclo, _av, _notas)
                                st.download_button("📄 Baixar resultado (PDF)", mime="application/pdf",
                                                   key="av_pdf", data=_pdf_av,
                                                   file_name=f"Avaliacao_{func_sel.replace(' ', '_')}.pdf")
                                botao_imprimir_pdf(_pdf_av)
                            except Exception as e:
                                st.error(f"❌ Não foi possível gerar o PDF. Motivo: {e}")

                        secao_editar_excluir(
                            df_det, "avaliacao_respostas", rotulo=_rot_av,
                            campos=[Campo("comentarios", "Comentários", "area")],
                            key=f"av_resp_{ciclo_id2}_{func_sel}",
                            titulo="✏️ Corrigir comentário ou excluir uma avaliação "
                                   "(para mudar as notas, avalie de novo: substitui a anterior)",
                        )

    with tab_novo:
        st.markdown("### Criar Novo Ciclo de Avaliação")
        nome_ciclo = st.text_input("Nome do ciclo", placeholder="Avaliação 2026 — 1º semestre", key="av_nc_nome")
        periodo    = st.text_input("Período", placeholder="Jan/2026 – Jun/2026", key="av_nc_per")
        st.markdown("**Perguntas (edite abaixo ou use o padrão):**")

        perguntas_edit: list = []
        n_pergs = st.number_input("Nº de perguntas", 1, 10, len(_PERGUNTAS_PADRAO), key="av_nc_npergs")
        for i in range(int(n_pergs)):
            txt_pad = _PERGUNTAS_PADRAO[i]["texto"] if i < len(_PERGUNTAS_PADRAO) else f"Pergunta {i+1}"
            texto = st.text_input(f"Pergunta {i+1}", value=txt_pad, key=f"av_nc_p{i}")
            perguntas_edit.append({"id": i+1, "texto": texto, "peso": 1})

        if st.button("✅ Criar Ciclo", type="primary", key="av_nc_criar"):
            if not nome_ciclo:
                st.error("Informe o nome do ciclo.")
            else:
                cid = criar_ciclo(nome_ciclo, periodo, perguntas_edit)
                if cid:
                    st.success(f"✅ Ciclo '{nome_ciclo}' criado (ID {cid}).")
                    st.rerun()
                else:
                    st.error("❌ Falha ao criar ciclo.")
