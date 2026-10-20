# -*- coding: utf-8 -*-
"""
utils/pesquisa_clima.py
=======================
Pesquisa de Clima Organizacional + NPS do Funcionário.
NPS = % promotores (9-10) − % detratores (0-6).
"""
from __future__ import annotations

import json
import logging
from datetime import date, datetime
from typing import Optional

import pandas as pd
import streamlit as st

try:
    from utils.db import get_connection
    from utils.cache import listar_nomes_funcionarios_ativos
except ImportError:
    from db import get_connection
    from cache import listar_nomes_funcionarios_ativos

try:
    from utils.download_utils import exibir_erro as _exibir_erro
except ImportError:
    def _exibir_erro(e, ctx="operação", **kw):
        st.error(f"❌ Não foi possível {ctx}. Motivo: {e}")


def _garantir_tabelas() -> None:
    """Cria as tabelas de pesquisa se não existirem — fallback para ambientes sem migração completa."""
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS pesquisa_clima (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                titulo       TEXT NOT NULL,
                descricao    TEXT DEFAULT '',
                tipo         TEXT NOT NULL DEFAULT 'nps_clima',
                data_inicio  TEXT NOT NULL,
                data_fim     TEXT NOT NULL,
                status       TEXT NOT NULL DEFAULT 'rascunho',
                criado_em    TEXT DEFAULT (datetime('now','localtime'))
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS pesquisa_questoes (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                pesquisa_id INTEGER NOT NULL,
                texto       TEXT NOT NULL,
                tipo        TEXT NOT NULL DEFAULT 'escala5',
                opcoes_json TEXT DEFAULT '[]',
                obrigatoria INTEGER DEFAULT 1,
                ordem       INTEGER DEFAULT 1,
                FOREIGN KEY (pesquisa_id) REFERENCES pesquisa_clima(id)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS pesquisa_respostas (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                pesquisa_id INTEGER NOT NULL,
                questao_id  INTEGER NOT NULL,
                respondente TEXT NOT NULL,
                resposta    TEXT NOT NULL DEFAULT '',
                criado_em   TEXT DEFAULT (datetime('now','localtime')),
                UNIQUE (questao_id, respondente),
                FOREIGN KEY (pesquisa_id) REFERENCES pesquisa_clima(id),
                FOREIGN KEY (questao_id) REFERENCES pesquisa_questoes(id)
            )
        """)

logger = logging.getLogger(__name__)

# ── Tipos de questão ──────────────────────────────────────────────────────────
TIPOS_QUESTAO = {
    "nps":      "Escala NPS (0–10)",
    "escala5":  "Escala de satisfação (1–5)",
    "multipla": "Múltipla escolha",
    "texto":    "Resposta aberta",
}

# ── Template NPS padrão ───────────────────────────────────────────────────────
TEMPLATE_NPS = [
    {"texto": "De 0 a 10, o quanto você recomendaria trabalhar aqui para um amigo ou familiar?",
     "tipo": "nps",       "opcoes": [], "ordem": 1},
    {"texto": "Como você avalia o ambiente de trabalho no seu setor?",
     "tipo": "escala5",   "opcoes": [], "ordem": 2},
    {"texto": "Como você avalia a comunicação da liderança com a equipe?",
     "tipo": "escala5",   "opcoes": [], "ordem": 3},
    {"texto": "Como você avalia as condições físicas do seu local de trabalho (EPI, equipamentos, higiene)?",
     "tipo": "escala5",   "opcoes": [], "ordem": 4},
    {"texto": "Você sente que seu trabalho é reconhecido?",
     "tipo": "multipla",  "opcoes": ["Sempre", "Frequentemente", "Às vezes", "Raramente", "Nunca"], "ordem": 5},
    {"texto": "O que mais lhe satisfaz no trabalho aqui?",
     "tipo": "texto",     "opcoes": [], "ordem": 6},
    {"texto": "O que podemos melhorar para tornar o ambiente de trabalho melhor?",
     "tipo": "texto",     "opcoes": [], "ordem": 7},
]


# ── Funções de banco ──────────────────────────────────────────────────────────

def criar_pesquisa(titulo: str, descricao: str, tipo: str,
                   data_inicio: str, data_fim: str) -> int:
    with get_connection() as conn:
        cur = conn.execute("""
            INSERT INTO pesquisa_clima (titulo, descricao, tipo, data_inicio, data_fim, status)
            VALUES (?, ?, ?, ?, ?, 'rascunho')
        """, (titulo, descricao, tipo, data_inicio, data_fim))
        return cur.lastrowid


def adicionar_questao(pesquisa_id: int, texto: str, tipo: str,
                       opcoes: list, ordem: int) -> int:
    with get_connection() as conn:
        cur = conn.execute("""
            INSERT INTO pesquisa_questoes (pesquisa_id, texto, tipo, opcoes_json, obrigatoria, ordem)
            VALUES (?, ?, ?, ?, 1, ?)
        """, (pesquisa_id, texto, tipo, json.dumps(opcoes, ensure_ascii=False), ordem))
        return cur.lastrowid


def ativar_pesquisa(pesquisa_id: int) -> None:
    with get_connection() as conn:
        conn.execute("UPDATE pesquisa_clima SET status='ativa' WHERE id=?", (pesquisa_id,))


def encerrar_pesquisa(pesquisa_id: int) -> None:
    with get_connection() as conn:
        conn.execute("UPDATE pesquisa_clima SET status='encerrada' WHERE id=?", (pesquisa_id,))


def listar_pesquisas() -> list[dict]:
    _garantir_tabelas()
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT id, titulo, tipo, data_inicio, data_fim, status,
                   (SELECT COUNT(*) FROM pesquisa_questoes WHERE pesquisa_id=pc.id) AS qtd_questoes,
                   (SELECT COUNT(DISTINCT respondente) FROM pesquisa_respostas WHERE pesquisa_id=pc.id) AS qtd_respostas
            FROM pesquisa_clima pc ORDER BY id DESC
        """).fetchall()
    return [dict(zip(["id","titulo","tipo","data_inicio","data_fim","status",
                       "questoes","respostas"], r)) for r in rows]


def listar_questoes(pesquisa_id: int) -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT id, texto, tipo, opcoes_json, obrigatoria, ordem
            FROM pesquisa_questoes WHERE pesquisa_id=? ORDER BY ordem
        """, (pesquisa_id,)).fetchall()
    result = []
    for r in rows:
        d = dict(zip(["id","texto","tipo","opcoes_json","obrigatoria","ordem"], r))
        try:
            d["opcoes"] = json.loads(d["opcoes_json"] or "[]")
        except Exception:
            d["opcoes"] = []
        result.append(d)
    return result


def salvar_resposta(pesquisa_id: int, questao_id: int,
                     respondente: str, resposta: str) -> None:
    with get_connection() as conn:
        conn.execute("""
            INSERT OR REPLACE INTO pesquisa_respostas
                (pesquisa_id, questao_id, respondente, resposta, criado_em)
            VALUES (?, ?, ?, ?, datetime('now','localtime'))
        """, (pesquisa_id, questao_id, respondente, str(resposta)))


def ja_respondeu(pesquisa_id: int, respondente: str) -> bool:
    with get_connection() as conn:
        r = conn.execute("""
            SELECT COUNT(*) FROM pesquisa_respostas
            WHERE pesquisa_id=? AND respondente=?
        """, (pesquisa_id, respondente)).fetchone()
    return (r[0] if r else 0) > 0


def carregar_respostas(pesquisa_id: int) -> pd.DataFrame:
    with get_connection() as conn:
        return pd.read_sql("""
            SELECT pq.texto, pq.tipo, pr.respondente, pr.resposta, pr.criado_em
            FROM pesquisa_respostas pr
            JOIN pesquisa_questoes pq ON pq.id = pr.questao_id
            WHERE pr.pesquisa_id=?
            ORDER BY pq.ordem, pr.respondente
        """, conn, params=[pesquisa_id])


# ── NPS ───────────────────────────────────────────────────────────────────────

def calcular_nps(respostas_nps: list[int]) -> dict:
    """Calcula NPS a partir de lista de notas 0-10."""
    if not respostas_nps:
        return {"nps": 0, "promotores": 0, "neutros": 0, "detratores": 0, "total": 0}
    total = len(respostas_nps)
    prom  = sum(1 for n in respostas_nps if n >= 9)
    det   = sum(1 for n in respostas_nps if n <= 6)
    neut  = total - prom - det
    nps   = round((prom / total - det / total) * 100)
    return {"nps": nps, "promotores": prom, "neutros": neut, "detratores": det, "total": total}


# ── Seções UI ─────────────────────────────────────────────────────────────────

def _secao_gerenciar() -> None:
    st.subheader("📋 Gerenciar Pesquisas")

    pesquisas = listar_pesquisas()

    if pesquisas:
        df = pd.DataFrame(pesquisas)
        df.columns = ["ID", "Título", "Tipo", "Início", "Fim", "Status", "Questões", "Respostas"]
        st.dataframe(df, width="stretch", hide_index=True)

        # Ações rápidas
        ids_ativos = [p["id"] for p in pesquisas if p["status"] == "rascunho"]
        ids_ativos_ativos = [p["id"] for p in pesquisas if p["status"] == "ativa"]

        c1, c2 = st.columns(2)
        if ids_ativos:
            with c1:
                pid_ativar = st.selectbox("Ativar pesquisa (rascunho → ativa)",
                                           ids_ativos, key="pcl_ativar_id")
                if st.button("▶️ Ativar", key="pcl_btn_ativar"):
                    ativar_pesquisa(pid_ativar)
                    st.success("Pesquisa ativada!")
                    st.rerun()

        if ids_ativos_ativos:
            with c2:
                pid_enc = st.selectbox("Encerrar pesquisa ativa",
                                        ids_ativos_ativos, key="pcl_enc_id")
                if st.button("⏹️ Encerrar", key="pcl_btn_enc", type="secondary"):
                    encerrar_pesquisa(pid_enc)
                    st.success("Pesquisa encerrada.")
                    st.rerun()

    st.divider()
    st.markdown("#### ➕ Nova pesquisa")
    with st.form("pcl_nova"):
        titulo = st.text_input("Título da pesquisa", key="pcl_titulo")
        descricao = st.text_area("Descrição / instruções", height=80, key="pcl_desc")
        tipo = st.selectbox("Tipo", ["NPS + Clima (template padrão)", "Personalizada"],
                             key="pcl_tipo")
        c_d1, c_d2 = st.columns(2)
        d_ini = c_d1.date_input("Data de início", value=date.today(), key="pcl_ini", format="DD/MM/YYYY")
        d_fim = c_d2.date_input("Data de fim", key="pcl_fim", format="DD/MM/YYYY")
        criar = st.form_submit_button("Criar pesquisa", type="primary")

    if criar:
        if not titulo:
            st.error("Informe o título.")
        else:
            pid = criar_pesquisa(titulo, descricao,
                                  "nps_clima" if "NPS" in tipo else "personalizada",
                                  str(d_ini), str(d_fim))
            if "NPS" in tipo:
                for q in TEMPLATE_NPS:
                    adicionar_questao(pid, q["texto"], q["tipo"], q["opcoes"], q["ordem"])
                st.success(f"✅ Pesquisa criada (ID {pid}) com {len(TEMPLATE_NPS)} questões do template NPS.")
            else:
                st.success(f"✅ Pesquisa criada (ID {pid}). Adicione questões na aba Questões.")
            st.rerun()


def _secao_responder() -> None:
    st.subheader("📝 Responder Pesquisa")

    pesquisas_ativas = [p for p in listar_pesquisas() if p["status"] == "ativa"]
    if not pesquisas_ativas:
        st.info("Nenhuma pesquisa ativa no momento.")
        return

    pid = st.selectbox("Pesquisa", [p["id"] for p in pesquisas_ativas],
                        format_func=lambda i: next(p["titulo"] for p in pesquisas_ativas if p["id"] == i),
                        key="pcl_resp_pid")

    nomes = listar_nomes_funcionarios_ativos()
    respondente = st.selectbox("Seu nome (anônimo no resultado)", nomes, key="pcl_resp_nome")

    if ja_respondeu(pid, respondente):
        st.success("✅ Você já respondeu esta pesquisa. Obrigado!")
        return

    questoes = listar_questoes(pid)
    if not questoes:
        st.warning("Esta pesquisa não possui questões ainda.")
        return

    with st.form(f"pcl_form_{pid}"):
        respostas: dict[int, str] = {}

        for q in questoes:
            st.markdown(f"**{q['ordem']}. {q['texto']}**")
            if q["tipo"] == "nps":
                val = st.slider("Nota (0 = não recomendaria, 10 = recomendaria muito)",
                                 0, 10, 7, key=f"pcl_q_{q['id']}")
                respostas[q["id"]] = str(val)
            elif q["tipo"] == "escala5":
                labels = {1:"😞 Muito ruim", 2:"😕 Ruim", 3:"😐 Regular", 4:"😊 Bom", 5:"😁 Muito bom"}
                val = st.radio("", list(labels.keys()),
                                format_func=lambda k: labels[k],
                                horizontal=True,
                                key=f"pcl_q_{q['id']}")
                respostas[q["id"]] = str(val)
            elif q["tipo"] == "multipla":
                val = st.radio("", q["opcoes"], key=f"pcl_q_{q['id']}")
                respostas[q["id"]] = val
            else:  # texto
                val = st.text_area("Sua resposta", height=80, key=f"pcl_q_{q['id']}")
                respostas[q["id"]] = val
            st.write("")

        enviar = st.form_submit_button("📤 Enviar respostas", type="primary")

    if enviar:
        try:
            for qid, resp in respostas.items():
                salvar_resposta(pid, qid, respondente, resp)
            st.success("✅ Respostas enviadas! Obrigado pela participação.")
            st.balloons()
        except Exception as e:
            _exibir_erro(e, ctx="salvar respostas")


def _secao_resultados() -> None:
    st.subheader("📊 Resultados")
    try:
        import plotly.express as px
        import plotly.graph_objects as go
    except ImportError:
        st.error("plotly não disponível.")
        return

    pesquisas = [p for p in listar_pesquisas() if p["status"] in ("ativa", "encerrada")]
    if not pesquisas:
        st.info("Nenhuma pesquisa com respostas ainda.")
        return

    pid = st.selectbox("Pesquisa", [p["id"] for p in pesquisas],
                        format_func=lambda i: next(f"{p['titulo']} ({p['status']})"
                                                    for p in pesquisas if p["id"] == i),
                        key="pcl_res_pid")

    df = carregar_respostas(pid)
    if df.empty:
        st.info("Nenhuma resposta registrada ainda.")
        return

    qtd_resp = df["respondente"].nunique()
    st.caption(f"**{qtd_resp}** funcionário(s) responderam")

    # NPS
    df_nps = df[df["tipo"] == "nps"]
    if not df_nps.empty:
        notas = []
        for _, row in df_nps.iterrows():
            try:
                notas.append(int(float(row["resposta"])))
            except Exception:
                pass
        if notas:
            nps_data = calcular_nps(notas)
            nps_score = nps_data["nps"]

            cor = "#2ecc71" if nps_score >= 50 else "#f39c12" if nps_score >= 0 else "#e74c3c"
            st.markdown(f"""
            <div style="background:{cor};padding:20px;border-radius:10px;text-align:center;margin-bottom:16px">
                <h1 style="color:white;margin:0">NPS {nps_score:+d}</h1>
                <p style="color:white;margin:4px 0 0 0">
                    ✅ {nps_data['promotores']} Promotores &nbsp;|&nbsp;
                    😐 {nps_data['neutros']} Neutros &nbsp;|&nbsp;
                    ❌ {nps_data['detratores']} Detratores
                </p>
            </div>
            """, unsafe_allow_html=True)

            fig_nps = px.histogram(x=notas, nbins=11, range_x=[-0.5, 10.5],
                                    labels={"x": "Nota", "count": "Respostas"},
                                    title="Distribuição das notas NPS",
                                    color_discrete_sequence=["#1e5099"])
            fig_nps.update_xaxes(tickvals=list(range(11)))
            st.plotly_chart(fig_nps, width="stretch")

    # Escala 5
    df_esc = df[df["tipo"] == "escala5"]
    if not df_esc.empty:
        st.divider()
        st.markdown("#### Questões de Satisfação (1–5)")
        for pergunta, grp in df_esc.groupby("texto"):
            vals = []
            for v in grp["resposta"]:
                try:
                    vals.append(int(v))
                except Exception:
                    pass
            media = sum(vals) / len(vals) if vals else 0
            st.markdown(f"**{pergunta[:80]}**")
            st.progress(media / 5, text=f"Média: {media:.1f} / 5")

    # Múltipla escolha
    df_mult = df[df["tipo"] == "multipla"]
    if not df_mult.empty:
        st.divider()
        st.markdown("#### Múltipla Escolha")
        for pergunta, grp in df_mult.groupby("texto"):
            contagem = grp["resposta"].value_counts().reset_index()
            contagem.columns = ["Opção", "Votos"]
            fig_bar = px.bar(contagem, x="Votos", y="Opção", orientation="h",
                              title=pergunta[:80], color_discrete_sequence=["#1e5099"])
            st.plotly_chart(fig_bar, width="stretch")

    # Texto aberto
    df_txt = df[df["tipo"] == "texto"]
    if not df_txt.empty:
        st.divider()
        st.markdown("#### Respostas Abertas")
        for pergunta, grp in df_txt.groupby("texto"):
            with st.expander(pergunta[:80]):
                resps = grp["resposta"].dropna().tolist()
                resps = [r for r in resps if str(r).strip()]
                for r in resps:
                    st.markdown(f"• {r}")

    # Download
    try:
        from utils.export_utils import botoes_exportar
    except ImportError:
        pass
    else:
        botoes_exportar(df, f"pesquisa_clima_{pid}", key_prefix=f"pcl_exp_{pid}")


def aba_pesquisa_clima() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    cabecalho_pagina(
        "Pesquisa de Clima & NPS",
        subtitulo="Crie pesquisas de clima organizacional e meça o NPS do funcionário.",
        icone="🌡️",
    )

    tab_ger, tab_resp, tab_res = st.tabs([
        "📋 Gerenciar",
        "📝 Responder",
        "📊 Resultados",
    ])

    with tab_ger:
        _secao_gerenciar()
    with tab_resp:
        _secao_responder()
    with tab_res:
        _secao_resultados()
