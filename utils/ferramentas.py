# -*- coding: utf-8 -*-
"""
utils/ferramentas.py
====================
Controle de ferramentas rastreáveis — facões, podões e equipamentos rurais.

NR-31 exige identificação individual de ferramentas cortantes. Cada facão
recebe número gravado; este módulo vincula ferramenta↔funcionário e mantém
histórico de entregas, devoluções e condições.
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

TIPOS_FERRAMENTA = [
    "Facão de Corte",
    "Podão",
    "Foice",
    "Enxada",
    "Lima / Afiador",
    "Machado",
    "Outros",
]

STATUS_FERRAMENTA = ["Disponível", "Em uso", "Em manutenção", "Extraviado", "Descartado"]
CONDICOES = ["Ótima", "Boa", "Regular", "Ruim"]


# ── DB ────────────────────────────────────────────────────────────────────────

def criar_tabelas_ferramentas() -> None:
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS ferramentas (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                numero           TEXT NOT NULL UNIQUE,
                tipo             TEXT NOT NULL DEFAULT 'Facão de Corte',
                marca            TEXT DEFAULT '',
                data_compra      TEXT DEFAULT '',
                status           TEXT NOT NULL DEFAULT 'Disponível',
                condicao         TEXT DEFAULT 'Boa',
                funcionario_atual TEXT DEFAULT NULL,
                observacoes      TEXT DEFAULT '',
                criado_em        TEXT NOT NULL DEFAULT (datetime('now','localtime'))
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS ferramentas_historico (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                ferramenta_id    INTEGER NOT NULL REFERENCES ferramentas(id),
                ferramenta_numero TEXT NOT NULL,
                funcionario      TEXT NOT NULL,
                data_entrega     TEXT NOT NULL,
                data_devolucao   TEXT DEFAULT NULL,
                condicao_saida   TEXT DEFAULT 'Boa',
                condicao_retorno TEXT DEFAULT NULL,
                registrado_por   TEXT DEFAULT '',
                observacoes      TEXT DEFAULT '',
                criado_em        TEXT NOT NULL DEFAULT (datetime('now','localtime'))
            )
        """)
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_ferr_numero ON ferramentas(numero)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_ferr_status ON ferramentas(status)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_ferrhist_func ON ferramentas_historico(funcionario)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_ferrhist_id ON ferramentas_historico(ferramenta_id)"
        )


def cadastrar_ferramenta(numero: str, tipo: str, marca: str = "",
                         data_compra: str = "", condicao: str = "Boa",
                         observacoes: str = "") -> None:
    with get_connection() as conn:
        conn.execute(
            """INSERT INTO ferramentas (numero, tipo, marca, data_compra, condicao, observacoes)
               VALUES (?,?,?,?,?,?)""",
            (numero.strip().upper(), tipo, marca, data_compra, condicao, observacoes),
        )


def listar_ferramentas(status: Optional[str] = None) -> pd.DataFrame:
    try:
        with get_connection() as conn:
            sql = "SELECT * FROM ferramentas"
            params: list = []
            if status:
                sql += " WHERE status = ?"
                params.append(status)
            sql += " ORDER BY numero"
            return pd.read_sql(sql, conn, params=params)
    except Exception as e:
        logger.error("ferramentas.listar: %s", e)
        return pd.DataFrame()


def entregar_ferramenta(ferramenta_id: int, numero: str, funcionario: str,
                        data_entrega: str, condicao_saida: str,
                        registrado_por: str = "", obs: str = "") -> None:
    with get_connection() as conn:
        conn.execute(
            """UPDATE ferramentas SET status='Em uso', funcionario_atual=?, condicao=?
               WHERE id=?""",
            (funcionario, condicao_saida, ferramenta_id),
        )
        conn.execute(
            """INSERT INTO ferramentas_historico
               (ferramenta_id, ferramenta_numero, funcionario, data_entrega,
                condicao_saida, registrado_por, observacoes)
               VALUES (?,?,?,?,?,?,?)""",
            (ferramenta_id, numero, funcionario, data_entrega,
             condicao_saida, registrado_por, obs),
        )


def devolver_ferramenta(ferramenta_id: int, condicao_retorno: str,
                        data_devolucao: str, obs: str = "") -> None:
    with get_connection() as conn:
        novo_status = "Disponível" if condicao_retorno in ("Ótima", "Boa", "Regular") else "Em manutenção"
        conn.execute(
            """UPDATE ferramentas SET status=?, funcionario_atual=NULL, condicao=?
               WHERE id=?""",
            (novo_status, condicao_retorno, ferramenta_id),
        )
        conn.execute(
            """UPDATE ferramentas_historico SET data_devolucao=?, condicao_retorno=?,
                      observacoes = CASE WHEN observacoes='' THEN ? ELSE observacoes||' | '||? END
               WHERE id = (
                   SELECT id FROM ferramentas_historico
                   WHERE ferramenta_id=? AND data_devolucao IS NULL
                   ORDER BY id DESC LIMIT 1
               )""",
            (data_devolucao, condicao_retorno, obs, obs, ferramenta_id),
        )


def listar_historico(ferramenta_id: Optional[int] = None,
                     funcionario: Optional[str] = None) -> pd.DataFrame:
    try:
        with get_connection() as conn:
            where, params = [], []
            if ferramenta_id:
                where.append("ferramenta_id = ?")
                params.append(ferramenta_id)
            if funcionario:
                where.append("funcionario = ?")
                params.append(funcionario)
            sql = "SELECT * FROM ferramentas_historico"
            if where:
                sql += " WHERE " + " AND ".join(where)
            sql += " ORDER BY criado_em DESC LIMIT 500"
            return pd.read_sql(sql, conn, params=params)
    except Exception as e:
        logger.error("ferramentas.listar_historico: %s", e)
        return pd.DataFrame()


def ajustar_apos_edicao(ferramenta_id: int) -> None:
    """Status mudou à mão (extraviado, descartado, voltou da manutenção...): se estava com
    alguém, fecha a entrega em aberto no histórico e tira o funcionário atual."""
    with get_connection() as conn:
        row = conn.execute("SELECT status, condicao FROM ferramentas WHERE id=?", (ferramenta_id,)).fetchone()
        if not row or row[0] == "Em uso":
            return
        conn.execute(
            """UPDATE ferramentas_historico SET data_devolucao=?, condicao_retorno=?
               WHERE ferramenta_id=? AND data_devolucao IS NULL""",
            (date.today().isoformat(), row[0] if row[0] in ("Extraviado", "Descartado") else row[1],
             ferramenta_id),
        )
        conn.execute("UPDATE ferramentas SET funcionario_atual=NULL WHERE id=?", (ferramenta_id,))


def _motivo_nao_excluir(ferr: dict) -> Optional[str]:
    with get_connection() as conn:
        n = conn.execute("SELECT COUNT(*) FROM ferramentas_historico WHERE ferramenta_id=?",
                         (int(ferr["id"]),)).fetchone()[0]
    if n:
        return (f"a ferramenta já tem {n} movimentação(ões) no histórico. "
                "Para tirá-la de uso, mude o status para **Descartado** ou **Extraviado** acima.")
    return None


def _botao_termo(historico_id: int, key: str) -> None:
    """Termo de entrega e responsabilidade da ferramenta (para o funcionário assinar)."""
    try:
        from utils.pdf_documentos import gerar_pdf_termo_ferramenta
    except ImportError:
        from pdf_documentos import gerar_pdf_termo_ferramenta
    try:
        with get_connection() as conn:
            cur = conn.execute(
                """SELECT h.ferramenta_numero, h.funcionario, h.data_entrega, h.condicao_saida,
                          h.observacoes, f.tipo, f.marca
                   FROM ferramentas_historico h LEFT JOIN ferramentas f ON f.id = h.ferramenta_id
                   WHERE h.id=?""", (historico_id,))
            row = cur.fetchone()
            cols = [d[0] for d in cur.description]
        if not row:
            return
        ent = dict(zip(cols, row))
        pdf = gerar_pdf_termo_ferramenta(ent)
        st.download_button("📄 Baixar termo de entrega (PDF)", data=pdf,
                           mime="application/pdf", key=key,
                           file_name=f"Termo_{ent['ferramenta_numero']}_{ent['funcionario'].replace(' ', '_')}.pdf")
        botao_imprimir_pdf(pdf)
    except Exception as e:
        _exibir_erro(e, "gerar o termo de entrega")


def contar_por_status() -> dict[str, int]:
    try:
        with get_connection() as conn:
            rows = conn.execute(
                "SELECT status, COUNT(*) FROM ferramentas GROUP BY status"
            ).fetchall()
        return {r[0]: r[1] for r in rows}
    except Exception:
        return {}


# ── UI ────────────────────────────────────────────────────────────────────────

def aba_ferramentas() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina

    cabecalho_pagina(
        "Ferramentas Rastreáveis",
        subtitulo="Controle individual de facões e equipamentos rurais por número "
                  "de série. NR-31 exige identificação de cada ferramenta cortante.",
        icone="🔪",
    )

    criar_tabelas_ferramentas()

    _nomes = [""] + listar_nomes_funcionarios_ativos()

    tab_cad, tab_mov, tab_inv, tab_hist = st.tabs(
        ["➕ Cadastro", "🔄 Entrega / Devolução", "📦 Inventário", "📋 Histórico"]
    )

    # ── CADASTRO ──────────────────────────────────────────────────────────────
    with tab_cad:
        st.subheader("Nova ferramenta")
        c1, c2, c3 = st.columns(3)
        with c1:
            numero = st.text_input("Número (gravado na ferramenta)", placeholder="ex: FC-001", key="ferr_num")
            tipo = st.selectbox("Tipo", TIPOS_FERRAMENTA, key="ferr_tipo")
        with c2:
            marca = st.text_input("Marca / Fabricante", key="ferr_marca")
            data_compra = st.date_input("Data de compra", value=None, key="ferr_compra", format="DD/MM/YYYY")
        with c3:
            condicao = st.selectbox("Condição inicial", CONDICOES, key="ferr_cond")
            obs = st.text_input("Observações", key="ferr_obs")

        if st.button("✅ Cadastrar", type="primary", key="ferr_btn_cad"):
            if not numero:
                st.warning("Informe o número da ferramenta.")
            else:
                try:
                    cadastrar_ferramenta(
                        numero=numero,
                        tipo=tipo,
                        marca=marca,
                        data_compra=str(data_compra) if data_compra else "",
                        condicao=condicao,
                        observacoes=obs,
                    )
                    st.success(f"✅ {tipo} **{numero.upper()}** cadastrado.")
                    st.rerun()
                except Exception as e:
                    if "UNIQUE" in str(e):
                        st.error(f"Número **{numero.upper()}** já existe no cadastro.")
                    else:
                        _exibir_erro(e, "cadastrar ferramenta")

    # ── ENTREGA / DEVOLUÇÃO ───────────────────────────────────────────────────
    with tab_mov:
        df_all = listar_ferramentas()
        if df_all.empty:
            st.info("Nenhuma ferramenta cadastrada.")
        else:
            _op = st.radio("Operação", ["Entrega ao funcionário", "Devolução"], horizontal=True, key="ferr_op")

            if _op == "Entrega ao funcionário":
                _ent = st.session_state.get("_ferr_entregue")
                if _ent:
                    st.success(f"✅ **{_ent[0]}** entregue para {_ent[1]}.")
                    with get_connection() as conn:
                        _hid = conn.execute(
                            "SELECT MAX(id) FROM ferramentas_historico WHERE ferramenta_numero=? AND funcionario=?",
                            _ent).fetchone()[0]
                    if _hid:
                        _botao_termo(int(_hid), key="ferr_termo_novo")
                disp = df_all[df_all["status"] == "Disponível"]
                if disp.empty:
                    st.info("Nenhuma ferramenta disponível para entrega.")
                else:
                    _opts = disp["numero"].tolist()
                    num_sel = st.selectbox("Ferramenta", _opts, key="ferr_ent_num",
                                           format_func=lambda n: f"{n} — {disp[disp['numero']==n]['tipo'].values[0]}")
                    func_sel = st.selectbox("Funcionário", _nomes, key="ferr_ent_func")
                    c1, c2 = st.columns(2)
                    with c1:
                        dt_ent = st.date_input("Data entrega", value=date.today(), key="ferr_ent_dt", format="DD/MM/YYYY")
                        cond_saida = st.selectbox("Condição na saída", CONDICOES, key="ferr_ent_cond")
                    with c2:
                        resp = st.text_input("Registrado por", key="ferr_ent_resp")
                        obs_ent = st.text_input("Observações", key="ferr_ent_obs")

                    if st.button("📤 Registrar Entrega", type="primary", key="ferr_btn_ent"):
                        if not func_sel:
                            st.warning("Selecione o funcionário.")
                        else:
                            row = disp[disp["numero"] == num_sel].iloc[0]
                            try:
                                entregar_ferramenta(
                                    ferramenta_id=int(row["id"]),
                                    numero=num_sel,
                                    funcionario=func_sel,
                                    data_entrega=str(dt_ent),
                                    condicao_saida=cond_saida,
                                    registrado_por=resp,
                                    obs=obs_ent,
                                )
                                # a mensagem e o termo aparecem depois do rerun (o st.success sumia com ele)
                                st.session_state["_ferr_entregue"] = (num_sel, func_sel)
                                st.rerun()
                            except Exception as e:
                                _exibir_erro(e, "registrar entrega")

            else:  # Devolução
                em_uso = df_all[df_all["status"] == "Em uso"]
                if em_uso.empty:
                    st.info("Nenhuma ferramenta em uso no momento.")
                else:
                    _opts_dev = em_uso["numero"].tolist()
                    num_dev = st.selectbox(
                        "Ferramenta a devolver", _opts_dev, key="ferr_dev_num",
                        format_func=lambda n: (
                            f"{n} — com {em_uso[em_uso['numero']==n]['funcionario_atual'].values[0]}"
                        ),
                    )
                    c1, c2 = st.columns(2)
                    with c1:
                        dt_dev = st.date_input("Data devolução", value=date.today(), key="ferr_dev_dt", format="DD/MM/YYYY")
                        cond_ret = st.selectbox("Condição na devolução", CONDICOES, key="ferr_dev_cond")
                    with c2:
                        obs_dev = st.text_input("Observações", key="ferr_dev_obs")

                    if st.button("📥 Registrar Devolução", type="primary", key="ferr_btn_dev"):
                        row = em_uso[em_uso["numero"] == num_dev].iloc[0]
                        try:
                            devolver_ferramenta(
                                ferramenta_id=int(row["id"]),
                                condicao_retorno=cond_ret,
                                data_devolucao=str(dt_dev),
                                obs=obs_dev,
                            )
                            _msg = "" if cond_ret in ("Ótima", "Boa", "Regular") else " → enviada para manutenção."
                            st.success(f"✅ **{num_dev}** devolvida.{_msg}")
                            st.rerun()
                        except Exception as e:
                            _exibir_erro(e, "registrar devolução")

    # ── INVENTÁRIO ────────────────────────────────────────────────────────────
    with tab_inv:
        contagem = contar_por_status()
        cols = st.columns(len(STATUS_FERRAMENTA))
        for i, s in enumerate(STATUS_FERRAMENTA):
            cols[i].metric(s, contagem.get(s, 0))

        st.divider()
        filtro_st = st.selectbox("Filtrar por status", ["Todos"] + STATUS_FERRAMENTA, key="ferr_inv_filt")
        df_inv = listar_ferramentas(status=filtro_st if filtro_st != "Todos" else None)
        if df_inv.empty:
            st.info("Nenhuma ferramenta encontrada.")
        else:
            st.dataframe(
                df_inv[["numero","tipo","marca","status","condicao","funcionario_atual","data_compra"]]
                .rename(columns={
                    "numero":"Nº","tipo":"Tipo","marca":"Marca","status":"Status",
                    "condicao":"Condição","funcionario_atual":"Com funcionário","data_compra":"Compra",
                }),
                width="stretch", hide_index=True,
            )
            st.caption(f"{len(df_inv)} ferramenta(s)")
            secao_editar_excluir(
                df_inv, "ferramentas",
                rotulo=lambda r: f"{r['numero']} — {r['tipo']} — {r['status']}"
                                 + (f" (com {r['funcionario_atual']})" if r.get("funcionario_atual") else ""),
                campos=[
                    Campo("numero", "Número (gravado na ferramenta)", obrigatorio=True),
                    Campo("tipo", "Tipo", "opcoes", TIPOS_FERRAMENTA),
                    Campo("marca", "Marca / Fabricante"),
                    Campo("data_compra", "Data de compra", "data"),
                    Campo("status", "Status", "opcoes", [s for s in STATUS_FERRAMENTA if s != "Em uso"]),
                    Campo("condicao", "Condição", "opcoes", CONDICOES),
                    Campo("observacoes", "Observações", "area"),
                ],
                key="ferr", ao_salvar=ajustar_apos_edicao, pode_excluir=_motivo_nao_excluir,
                titulo="✏️ Corrigir, mudar status ou excluir uma ferramenta",
            )

    # ── HISTÓRICO ─────────────────────────────────────────────────────────────
    with tab_hist:
        c1, c2 = st.columns(2)
        with c1:
            func_hist = st.selectbox("Funcionário", ["Todos"] + _nomes[1:], key="ferr_hist_func")
        with c2:
            st.write("")

        df_h = listar_historico(
            funcionario=func_hist if func_hist != "Todos" else None,
        )
        if df_h.empty:
            st.info("Nenhum registro de movimentação.")
        else:
            st.dataframe(
                df_h[["ferramenta_numero","funcionario","data_entrega","data_devolucao",
                       "condicao_saida","condicao_retorno","registrado_por"]]
                .rename(columns={
                    "ferramenta_numero":"Ferramenta","funcionario":"Funcionário",
                    "data_entrega":"Entrega","data_devolucao":"Devolução",
                    "condicao_saida":"Cond. Saída","condicao_retorno":"Cond. Retorno",
                    "registrado_por":"Registrado por",
                }),
                width="stretch", hide_index=True,
            )
            st.caption(f"{len(df_h)} movimentação(ões)")
            _mov = st.selectbox(
                "📄 Termo de entrega de", df_h.to_dict("records"), index=None, key="ferr_hist_termo",
                placeholder="Escolha a entrega para imprimir o termo",
                format_func=lambda r: f"{r['ferramenta_numero']} — {r['funcionario']} — entregue {r['data_entrega']}",
            )
            if _mov:
                _botao_termo(int(_mov["id"]), key="ferr_termo_hist")
