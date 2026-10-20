# -*- coding: utf-8 -*-
"""
utils/nr31.py
=============
NR-31 — Segurança e Saúde no Trabalho na Agricultura.

Checklist de conformidade para empresas de colheita de cana-de-açúcar
(terceirizadas), cobrindo água, sanitários, transporte, EPIs, saúde
e segurança conforme Portaria MTE 86/2005 (NR-31).
"""
from __future__ import annotations

import json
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
except ImportError:
    from db import get_connection

try:
    from utils.download_utils import exibir_erro as _exibir_erro
except ImportError:
    def _exibir_erro(e, ctx="operação", **kw):
        st.error(f"❌ Não foi possível {ctx}. Motivo: {e}")

logger = logging.getLogger(__name__)

try:
    from utils.audit import audit as _audit
except ImportError:
    try:
        from audit import audit as _audit
    except ImportError:
        _audit = None

# ── Itens do checklist NR-31 ─────────────────────────────────────────────────
# (codigo, categoria, descricao)
ITENS_NR31: list[tuple[str, str, str]] = [
    # Água e Alimentação
    ("agua_01", "Água e Alimentação", "Água potável disponível no campo (mín. 1,5 L/hora/trabalhador)"),
    ("agua_02", "Água e Alimentação", "Ponto de água a no máximo 200 m do local de trabalho"),
    ("alim_01", "Água e Alimentação", "Local adequado para refeições: sombra, protegido do sol/chuva"),
    ("alim_02", "Água e Alimentação", "Utensílios individuais: prato, talheres, copo descartável/higienizado"),
    # Instalações Sanitárias
    ("san_01", "Sanitários Volantes", "Sanitários químicos disponíveis (1 para cada 20 trabalhadores)"),
    ("san_02", "Sanitários Volantes", "Sanitários a no máximo 200 m do local de trabalho"),
    ("san_03", "Sanitários Volantes", "Sanitários higienizados diariamente com registro"),
    # Transporte
    ("tran_01", "Transporte Rural", "Veículo com banco fixo, cinto de segurança e cobertura"),
    ("tran_02", "Transporte Rural", "Motorista habilitado CNH categoria D ou E"),
    ("tran_03", "Transporte Rural", "Vistoria do veículo válida (DENATRAN/DETRAN)"),
    ("tran_04", "Transporte Rural", "Número de passageiros dentro da capacidade — sem superlotação"),
    # EPIs Rurais
    ("epi_01", "EPIs Rurais", "Facão/podão com número de identificação gravado (rastreável)"),
    ("epi_02", "EPIs Rurais", "Perneiras de couro cobrindo da canela à coxa"),
    ("epi_03", "EPIs Rurais", "Luvas de raspa resistentes a corte"),
    ("epi_04", "EPIs Rurais", "Botina com biqueira de aço e solado antiderrapante"),
    ("epi_05", "EPIs Rurais", "Óculos de proteção (uso em operações com risco de projéteis)"),
    ("epi_06", "EPIs Rurais", "Chapéu de aba larga ou capacete com proteção solar"),
    ("epi_07", "EPIs Rurais", "Protetor solar FPS 30+ fornecido pela empresa"),
    # Saúde e Emergência
    ("sau_01", "Saúde e Emergência", "Kit de primeiros socorros acessível e completo no campo"),
    ("sau_02", "Saúde e Emergência", "Protocolo de calor definido: pausas obrigatórias em WBGT ≥ 25°C (pesado)"),
    ("sau_03", "Saúde e Emergência", "PCMSO atualizado com riscos rurais (calor, agrotóxicos, animais)"),
    ("sau_04", "Saúde e Emergência", "PGR atualizado com riscos específicos da colheita"),
    # Segurança e Treinamento
    ("seg_01", "Segurança", "CIPA rural constituída e em funcionamento"),
    ("seg_02", "Segurança", "DDS realizado antes do início do turno (registro assinado)"),
    ("seg_03", "Segurança", "Trabalhadores treinados em NR-31 (documentar datas)"),
    ("seg_04", "Segurança", "Área de colheita inspecionada antes do início: buracos, animais peçonhentos"),
    ("seg_05", "Segurança", "Sinalização delimitando a área de trabalho ativa"),
]

_OPCOES_CONFORMIDADE = ["Conforme", "Não Conforme", "N/A"]
_TURNOS = ["Manhã", "Tarde", "Noite", "Jornada Completa"]
_CATEGORIAS = list(dict.fromkeys(c for _, c, _ in ITENS_NR31))


# ── DB ────────────────────────────────────────────────────────────────────────

def criar_tabela_nr31() -> None:
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS nr31_checklist (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                data        TEXT NOT NULL,
                turno       TEXT NOT NULL DEFAULT 'Manhã',
                frente      TEXT DEFAULT '',
                responsavel TEXT NOT NULL,
                item_codigo TEXT NOT NULL,
                conforme    TEXT NOT NULL DEFAULT 'N/A'
                            CHECK(conforme IN ('Conforme','Não Conforme','N/A')),
                observacao  TEXT DEFAULT '',
                criado_em   TEXT NOT NULL DEFAULT (datetime('now','localtime'))
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_nr31_data ON nr31_checklist(data)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_nr31_resp ON nr31_checklist(responsavel)")


def registrar_inspecao(data: str, turno: str, frente: str,
                       responsavel: str, respostas: dict[str, tuple[str, str]]) -> int:
    """
    Salva uma inspeção NR-31 completa.
    respostas: {item_codigo: (conforme, observacao)}
    Retorna número de itens gravados.
    """
    with get_connection() as conn:
        conn.execute(
            "DELETE FROM nr31_checklist WHERE data=? AND turno=? AND frente=? AND responsavel=?",
            (data, turno, frente, responsavel),
        )
        for cod, (conf, obs) in respostas.items():
            conn.execute(
                """INSERT INTO nr31_checklist
                   (data, turno, frente, responsavel, item_codigo, conforme, observacao)
                   VALUES (?,?,?,?,?,?,?)""",
                (data, turno, frente, responsavel, cod, conf, obs),
            )
    return len(respostas)


def listar_inspecoes(limit: int = 50) -> pd.DataFrame:
    try:
        with get_connection() as conn:
            return pd.read_sql(
                """SELECT data, turno, frente, responsavel,
                          COUNT(*) as total_itens,
                          SUM(CASE WHEN conforme='Conforme' THEN 1 ELSE 0 END) as conformes,
                          SUM(CASE WHEN conforme='Não Conforme' THEN 1 ELSE 0 END) as nao_conformes,
                          MIN(criado_em) as criado_em
                   FROM nr31_checklist
                   GROUP BY data, turno, frente, responsavel
                   ORDER BY data DESC, criado_em DESC
                   LIMIT ?""",
                conn, params=(limit,),
            )
    except Exception as e:
        logger.error("nr31.listar_inspecoes: %s", e)
        return pd.DataFrame()


def carregar_inspecao(data: str, turno: str, frente: str, responsavel: str) -> dict:
    try:
        with get_connection() as conn:
            rows = conn.execute(
                """SELECT item_codigo, conforme, observacao
                   FROM nr31_checklist
                   WHERE data=? AND turno=? AND frente=? AND responsavel=?""",
                (data, turno, frente, responsavel),
            ).fetchall()
        return {r[0]: (r[1], r[2]) for r in rows}
    except Exception:
        return {}


def excluir_inspecao(data: str, turno: str, frente: str, responsavel: str) -> int:
    """Apaga uma inspeção inteira (todos os itens). Retorna quantos itens saíram."""
    with get_connection() as conn:
        cur = conn.execute(
            "DELETE FROM nr31_checklist WHERE data=? AND turno=? AND frente=? AND responsavel=?",
            (data, turno, frente, responsavel),
        )
        n = cur.rowcount or 0
    if _audit:
        _audit.registrar_exclusao("nr31_checklist", 0, {"data": data, "turno": turno, "frente": frente,
                                                        "responsavel": responsavel, "itens": n})
    return n


def contar_nao_conformes_hoje() -> int:
    try:
        with get_connection() as conn:
            r = conn.execute(
                """SELECT COUNT(*) FROM nr31_checklist
                   WHERE date(data)=date('now','localtime') AND conforme='Não Conforme'"""
            ).fetchone()
        return r[0] if r else 0
    except Exception:
        return 0


# ── UI ────────────────────────────────────────────────────────────────────────

def aba_nr31() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina

    cabecalho_pagina(
        "NR-31 — Segurança Rural",
        subtitulo="Checklist de conformidade para colheita de cana. "
                  "Portaria MTE 86/2005 — obrigação diária antes do início do turno.",
        icone="🌾",
    )

    criar_tabela_nr31()

    # ── TAB 1: CHECKLIST ──────────────────────────────────────────────────────
    # função (e não st.stop()): sem responsável, só esta aba para — o Histórico continua aparecendo
    def _checklist_do_dia() -> None:
        c1, c2, c3, c4 = st.columns([2, 1, 2, 2])
        with c1:
            data_sel = st.date_input("Data", value=date.today(), key="nr31_data", format="DD/MM/YYYY")
        with c2:
            turno_sel = st.selectbox("Turno", _TURNOS, key="nr31_turno")
        with c3:
            frente_sel = st.text_input("Frente / Talhão", placeholder="ex: Frente A – Quadra 12", key="nr31_frente")
        with c4:
            resp_sel = st.text_input("Responsável pela inspeção", placeholder="Nome do encarregado", key="nr31_resp")

        if not resp_sel:
            st.info("Preencha o responsável para iniciar o checklist.")
            return

        # Carrega inspeção anterior se existir
        _anterior = carregar_inspecao(str(data_sel), turno_sel, frente_sel, resp_sel)
        if _anterior:
            st.info("✏️ Esta inspeção já foi salva: as respostas abaixo são as gravadas. "
                    "Corrija e clique em **Salvar Inspeção** para substituir.")
        # chave por inspeção: trocar data/turno/frente/responsável recarrega as respostas daquela
        _k = f"{data_sel}_{turno_sel}_{frente_sel}_{resp_sel}"

        respostas: dict[str, tuple[str, str]] = {}
        nc_count = 0

        for cat in _CATEGORIAS:
            itens_cat = [(cod, desc) for cod, c, desc in ITENS_NR31 if c == cat]
            st.markdown(f"#### {cat}")
            for cod, desc in itens_cat:
                prev_conf, prev_obs = _anterior.get(cod, ("N/A", ""))
                _ci, _co = st.columns([2, 3])
                with _ci:
                    conf = st.selectbox(
                        desc, _OPCOES_CONFORMIDADE,
                        index=_OPCOES_CONFORMIDADE.index(prev_conf) if prev_conf in _OPCOES_CONFORMIDADE else 2,
                        key=f"nr31_{cod}_conf_{_k}",
                    )
                with _co:
                    obs = st.text_input(
                        "Observação", value=prev_obs,
                        placeholder="Descreva o problema ou ação corretiva...",
                        key=f"nr31_{cod}_obs_{_k}",
                        label_visibility="collapsed",
                    )
                respostas[cod] = (conf, obs)
                if conf == "Não Conforme":
                    nc_count += 1
            st.divider()

        total = len(respostas)
        conf_ct = sum(1 for c, _ in respostas.values() if c == "Conforme")
        pct = round(conf_ct / total * 100) if total else 0

        _k1, _k2, _k3 = st.columns(3)
        _k1.metric("Total de itens", total)
        _k2.metric("Conformes", conf_ct, help=f"{pct}% do total")
        color = "red" if nc_count > 0 else "green"
        _k3.metric("Não Conformes", nc_count)

        if nc_count > 0:
            st.error(
                f"⚠️ **{nc_count} item(s) não conforme(s).** "
                "Corrija antes do início do turno ou documente justificativa."
            )

        if st.button("💾 Salvar Inspeção", type="primary", width="stretch", key="nr31_salvar"):
            try:
                n = registrar_inspecao(str(data_sel), turno_sel, frente_sel, resp_sel, respostas)
                st.success(f"✅ Inspeção salva — {n} itens registrados. "
                           f"Conformidade: {pct}%")
            except Exception as e:
                _exibir_erro(e, "salvar inspeção NR-31")

    tab_check, tab_hist = st.tabs(["📋 Checklist do Dia", "📊 Histórico"])


    with tab_check:
        _checklist_do_dia()

    # ── TAB 2: HISTÓRICO ──────────────────────────────────────────────────────
    with tab_hist:
        df = listar_inspecoes()
        if df.empty:
            st.info("Nenhuma inspeção registrada ainda.")
            return

        df["conformidade_%"] = (df["conformes"] / df["total_itens"] * 100).round(1)
        df_ex = df.rename(columns={
            "data": "Data", "turno": "Turno", "frente": "Frente",
            "responsavel": "Responsável", "total_itens": "Itens",
            "conformes": "Conformes", "nao_conformes": "Não Conf.",
            "conformidade_%": "Conf. %",
        })

        def _cor_linha(row):
            nc = row.get("Não Conf.", 0)
            if nc == 0:
                return ["background-color:#e8f5e9"] * len(row)
            if nc >= 3:
                return ["background-color:#ffebee"] * len(row)
            return ["background-color:#fff8e1"] * len(row)

        st.dataframe(
            df_ex[["Data","Turno","Frente","Responsável","Itens","Conformes","Não Conf.","Conf. %"]]
            .style.apply(_cor_linha, axis=1),
            width="stretch", hide_index=True,
        )
        st.caption(f"{len(df)} inspeção(ões) registrada(s)")

        with st.expander("✏️ Corrigir ou excluir uma inspeção"):
            insp = st.selectbox(
                "Inspeção", df.to_dict("records"), index=None, key="nr31_h_sel",
                placeholder="Escolha a inspeção",
                format_func=lambda r: f"{r['data']} · {r['turno']} · {r['frente'] or 'sem frente'} · "
                                      f"{r['responsavel']} ({r['nao_conformes']} não conf.)",
            )
            if insp:
                try:
                    try:
                        from utils.pdf_documentos import gerar_pdf_inspecao_nr31
                    except ImportError:
                        from pdf_documentos import gerar_pdf_inspecao_nr31
                    _resp = carregar_inspecao(str(insp["data"]), insp["turno"], insp["frente"] or "", insp["responsavel"])
                    _itens = [{"categoria": cat, "descricao": desc, "conforme": _resp[cod][0], "observacao": _resp[cod][1]}
                              for cod, cat, desc in ITENS_NR31 if cod in _resp]
                    _pdf_insp = gerar_pdf_inspecao_nr31(insp, _itens)
                    st.download_button(
                        "📄 Baixar checklist desta inspeção (PDF)",
                        data=_pdf_insp, mime="application/pdf",
                        file_name=f"NR31_{insp['data']}_{insp['turno']}_{(insp['frente'] or 'frente').replace(' ', '_')}.pdf",
                        key="nr31_h_pdf",
                    )
                    botao_imprimir_pdf(_pdf_insp)
                except Exception as e:
                    _exibir_erro(e, "gerar o PDF da inspeção")
                if st.button("✏️ Abrir no Checklist do Dia para corrigir", key="nr31_h_abrir"):
                    from datetime import date as _d
                    st.session_state["nr31_data"] = _d.fromisoformat(str(insp["data"])[:10])
                    st.session_state["nr31_turno"] = insp["turno"]
                    st.session_state["nr31_frente"] = insp["frente"] or ""
                    st.session_state["nr31_resp"] = insp["responsavel"]
                    st.toast("Aberta na aba 📋 Checklist do Dia.", icon="✏️")
                    st.rerun()
                st.warning("⚠️ Esta ação é permanente e não pode ser desfeita.")
                _conf = st.checkbox("Confirmar exclusão desta inspeção", key="nr31_h_conf")
                if st.button("🗑️ Excluir inspeção", key="nr31_h_excluir", type="secondary", disabled=not _conf):
                    n = excluir_inspecao(str(insp["data"]), insp["turno"], insp["frente"] or "", insp["responsavel"])
                    st.toast(f"Inspeção excluída ({n} itens).", icon="🗑️")
                    st.session_state.pop("nr31_h_sel", None)
                    st.rerun()
