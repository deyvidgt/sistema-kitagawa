# -*- coding: utf-8 -*-
"""
utils/dds.py
============
DDS — Diálogo Diário de Segurança.

Requisito NR-31 para empresas rurais: registro diário do tema de segurança
abordado antes do início do turno, com lista de participantes assinada.
Funciona como evidência legal em fiscalizações da SRTE.
"""
from __future__ import annotations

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

logger = logging.getLogger(__name__)

try:
    from utils.registros_crud import Campo, secao_editar_excluir
except ImportError:
    from registros_crud import Campo, secao_editar_excluir

# ── Temas sugeridos (NR-31 / NR-6 / NR-15) ───────────────────────────────────
TEMAS_SUGERIDOS = [
    "Uso correto de EPIs (facão, perneira, luva, bota)",
    "Cuidados com calor: hidratação e pausas NR-15",
    "Transporte seguro: comportamento no ônibus fretado",
    "Prevenção de acidentes com ferramentas cortantes",
    "Identificação de animais peçonhentos no campo",
    "Procedimento em caso de acidente: CAT e primeiros socorros",
    "Sinalização da área de colheita — onde não entrar",
    "Saúde: sintomas de insolação, desidratação e desmaio",
    "Higiene pessoal e sanitários volantes",
    "Devolução e conservação do equipamento individual",
    "Manutenção do facão: como afiar e guardar com segurança",
    "Prevenção de incêndio em canavial",
    "Ergonomia: postura no corte de cana",
    "Outros (digitar tema)",
]

_TURNOS = ["Manhã", "Tarde", "Noite", "Jornada Completa"]


# ── DB ────────────────────────────────────────────────────────────────────────

def criar_tabela_dds() -> None:
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS dds (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                data          TEXT NOT NULL,
                turno         TEXT NOT NULL DEFAULT 'Manhã',
                frente        TEXT DEFAULT '',
                condutor      TEXT NOT NULL,
                tema          TEXT NOT NULL,
                participantes TEXT NOT NULL DEFAULT '[]',
                observacoes   TEXT DEFAULT '',
                criado_em     TEXT NOT NULL DEFAULT (datetime('now','localtime'))
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_dds_data ON dds(data)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_dds_condutor ON dds(condutor)")


def registrar_dds(
    data: str,
    turno: str,
    frente: str,
    condutor: str,
    tema: str,
    participantes: list[str],
    observacoes: str = "",
) -> int:
    """Salva DDS. Retorna id inserido."""
    import json
    with get_connection() as conn:
        cur = conn.execute(
            """INSERT INTO dds
               (data, turno, frente, condutor, tema, participantes, observacoes)
               VALUES (?,?,?,?,?,?,?)""",
            (data, turno, frente, condutor, tema,
             json.dumps(participantes, ensure_ascii=False), observacoes),
        )
        return cur.lastrowid or 0


def listar_dds(limit: int = 100) -> pd.DataFrame:
    try:
        import json
        with get_connection() as conn:
            df = pd.read_sql(
                """SELECT id, data, turno, frente, condutor, tema,
                          participantes, observacoes, criado_em
                   FROM dds ORDER BY data DESC, id DESC LIMIT ?""",
                conn, params=(limit,),
            )
        if not df.empty and "participantes" in df.columns:
            df["_qtd_part"] = df["participantes"].apply(
                lambda x: len(json.loads(x)) if x else 0
            )
        return df
    except Exception as e:
        logger.error("dds.listar: %s", e)
        return pd.DataFrame()


def _botao_pdf_dds(dds_id: int, key: str) -> None:
    """Lista de presença do DDS para imprimir e colher as assinaturas."""
    try:
        from utils.pdf_documentos import gerar_pdf_dds
    except ImportError:
        from pdf_documentos import gerar_pdf_dds
    import json
    try:
        with get_connection() as conn:
            cur = conn.execute("SELECT data, turno, frente, condutor, tema, participantes, observacoes "
                               "FROM dds WHERE id=?", (dds_id,))
            row = cur.fetchone()
            cols = [d[0] for d in cur.description]
        if not row:
            return
        dds = dict(zip(cols, row))
        pdf = gerar_pdf_dds(dds, json.loads(dds.get("participantes") or "[]"))
        st.download_button("📄 Baixar lista de presença (PDF)", data=pdf, mime="application/pdf",
                           file_name=f"DDS_{dds['data']}_{dds['turno']}.pdf", key=key)
        botao_imprimir_pdf(pdf)
    except Exception as e:
        _exibir_erro(e, "gerar a lista de presença do DDS")


def contar_dds_hoje() -> int:
    try:
        with get_connection() as conn:
            r = conn.execute(
                "SELECT COUNT(*) FROM dds WHERE date(data)=date('now','localtime')"
            ).fetchone()
        return r[0] if r else 0
    except Exception:
        return 0


# ── UI ────────────────────────────────────────────────────────────────────────

def aba_dds() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina

    cabecalho_pagina(
        "DDS — Diálogo Diário de Segurança",
        subtitulo="Registro obrigatório do tema de segurança abordado antes do turno. "
                  "NR-31 art. 87 — evidência legal exigida na fiscalização SRTE.",
        icone="🗣️",
    )

    criar_tabela_dds()
    _nomes = listar_nomes_funcionarios_ativos()

    tab_reg, tab_hist = st.tabs(["📝 Registrar DDS", "📋 Histórico"])

    # ── REGISTRO ──────────────────────────────────────────────────────────────
    with tab_reg:
        _salvo = st.session_state.get("_dds_salvo")
        if _salvo:
            st.success(f"✅ DDS #{_salvo[0]} registrado — {_salvo[1]} participante(s). Tema: *{_salvo[2]}*")
            _botao_pdf_dds(int(_salvo[0]), key="dds_pdf_novo")
        c1, c2, c3 = st.columns(3)
        with c1:
            data_sel = st.date_input("Data", value=date.today(), key="dds_data", format="DD/MM/YYYY")
            turno_sel = st.selectbox("Turno", _TURNOS, key="dds_turno")
        with c2:
            frente_sel = st.text_input("Frente / Equipe",
                                       placeholder="ex: Frente A – Quadra 12",
                                       key="dds_frente")
            condutor_sel = st.text_input("Condutor do DDS",
                                         placeholder="Nome do encarregado / SESMT",
                                         key="dds_condutor")
        with c3:
            tema_opcao = st.selectbox("Tema abordado", TEMAS_SUGERIDOS, key="dds_tema_sel")
            if tema_opcao == "Outros (digitar tema)":
                tema_final = st.text_input("Descreva o tema", key="dds_tema_custom")
            else:
                tema_final = tema_opcao

        st.divider()
        st.markdown("**Participantes** — selecione os trabalhadores presentes no DDS")
        participantes = st.multiselect(
            "Funcionários presentes",
            options=_nomes,
            default=[],
            key="dds_participantes",
            placeholder="Pesquise pelo nome...",
        )

        obs_sel = st.text_area(
            "Observações adicionais",
            placeholder="Dúvidas levantadas, incidentes relatados, encaminhamentos...",
            key="dds_obs",
            height=80,
        )

        n_part = len(participantes)
        if n_part > 0:
            st.info(f"✅ **{n_part} participante(s)** selecionado(s) para este DDS.")
        else:
            st.warning("Selecione ao menos um participante.")

        if st.button("💾 Registrar DDS", type="primary",
                     width="stretch", key="dds_btn_salvar",
                     disabled=(not condutor_sel or not tema_final or n_part == 0)):
            try:
                _id = registrar_dds(
                    data=str(data_sel),
                    turno=turno_sel,
                    frente=frente_sel,
                    condutor=condutor_sel,
                    tema=tema_final,
                    participantes=participantes,
                    observacoes=obs_sel,
                )
                # a mensagem e o PDF aparecem depois do rerun (antes o st.success sumia com ele)
                st.session_state["_dds_salvo"] = (_id, n_part, tema_final[:60])
                st.rerun()
            except Exception as e:
                _exibir_erro(e, "registrar DDS")

    # ── HISTÓRICO ─────────────────────────────────────────────────────────────
    with tab_hist:
        c1, c2 = st.columns([2, 1])
        with c1:
            busca = st.text_input("Buscar tema / condutor", key="dds_hist_busca",
                                  placeholder="Digite para filtrar...")
        with c2:
            dias = st.number_input("Últimos (dias)", min_value=1,
                                   max_value=365, value=30, step=1, key="dds_hist_dias")

        df = listar_dds(limit=500)
        if df.empty:
            st.info("Nenhum DDS registrado ainda.")
            return

        # Filtro data
        df["data_dt"] = pd.to_datetime(df["data"], errors="coerce")
        cutoff = pd.Timestamp.today() - pd.Timedelta(days=int(dias))
        df = df[df["data_dt"] >= cutoff]

        # Filtro busca
        if busca:
            mask = (
                df["tema"].str.contains(busca, case=False, na=False) |
                df["condutor"].str.contains(busca, case=False, na=False) |
                df["frente"].str.contains(busca, case=False, na=False)
            )
            df = df[mask]

        if df.empty:
            st.info("Nenhum resultado para os filtros.")
            return

        # KPIs
        k1, k2, k3 = st.columns(3)
        k1.metric("DDS no período", len(df))
        k2.metric("Participações totais", df.get("_qtd_part", pd.Series([0])).sum())
        k3.metric("Condutores únicos", df["condutor"].nunique())

        import json
        df_ex = df[["data","turno","frente","condutor","tema","_qtd_part"]].copy()
        df_ex = df_ex.rename(columns={
            "data":"Data","turno":"Turno","frente":"Frente",
            "condutor":"Condutor","tema":"Tema","_qtd_part":"Participantes",
        })
        st.dataframe(df_ex, width="stretch", hide_index=True)
        secao_editar_excluir(
            df, "dds",
            rotulo=lambda r: f"{r['data']} · {r['turno']} · {r['tema'][:50]} · {r['condutor']}",
            campos=[
                Campo("data", "Data", "data", obrigatorio=True), Campo("turno", "Turno", "opcoes", _TURNOS),
                Campo("frente", "Frente / Equipe"), Campo("condutor", "Condutor do DDS", obrigatorio=True),
                Campo("tema", "Tema abordado", obrigatorio=True),
                Campo("participantes", "Participantes", "lista", listar_nomes_funcionarios_ativos()),
                Campo("observacoes", "Observações", "area"),
            ],
            key="dds", titulo="✏️ Corrigir ou excluir um DDS",
        )

        # Detalhe de participantes
        if not df.empty:
            st.markdown("---")
            st.markdown("**Ver participantes de um DDS**")
            idx_sel = st.selectbox(
                "DDS",
                df["id"].tolist(),
                format_func=lambda i: " · ".join(str(v) for v in df[df["id"] == i][["data", "turno", "tema"]].values[0])
                if not df[df["id"] == i].empty else str(i),
                key="dds_det_sel",
            )
            _botao_pdf_dds(int(idx_sel), key="dds_pdf_hist")
            row_det = df[df["id"] == idx_sel]
            if not row_det.empty:
                parts = json.loads(row_det.iloc[0]["participantes"] or "[]")
                st.markdown(f"**Tema:** {row_det.iloc[0]['tema']}")
                st.markdown(f"**Condutor:** {row_det.iloc[0]['condutor']}")
                if parts:
                    st.markdown("**Participantes:**")
                    cols = st.columns(3)
                    for i, nome in enumerate(parts):
                        cols[i % 3].write(f"• {nome}")
                else:
                    st.info("Nenhum participante registrado.")
