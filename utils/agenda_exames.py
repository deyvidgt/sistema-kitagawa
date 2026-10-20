# -*- coding: utf-8 -*-
"""
utils/agenda_exames.py
=======================
Agenda de exames ocupacionais — ASO periódicos por funcionário.
Vincula PCMSO ↔ ASO ↔ PPP automaticamente.
Envia lembrete WhatsApp ao vencer prazo.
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
    from utils.export_utils import botoes_exportar as _exportar
except ImportError:
    from db import get_connection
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
CREATE TABLE IF NOT EXISTS agenda_exames (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    funcionario     TEXT NOT NULL,
    tipo_exame      TEXT NOT NULL DEFAULT 'periodico',
    data_ultimo     TEXT,
    data_prevista   TEXT,
    data_realizado  TEXT,
    status          TEXT NOT NULL DEFAULT 'pendente',
    medico          TEXT DEFAULT '',
    resultado       TEXT DEFAULT '',
    arquivo_nome    TEXT DEFAULT '',
    arquivo_bytes   BLOB,
    observacoes     TEXT DEFAULT '',
    registrado_por  TEXT DEFAULT '',
    criado_em       TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS idx_agenda_func ON agenda_exames (funcionario);
CREATE INDEX IF NOT EXISTS idx_agenda_prev ON agenda_exames (data_prevista);
"""

_TIPOS_EXAME = {
    "admissional":  "Admissional",
    "periodico":    "Periódico",
    "demissional":  "Demissional",
    "retorno":      "Retorno ao trabalho",
    "mudanca":      "Mudança de função",
}

# Periodicidade por risco (NR-7)
_PERIODICIDADE_RISCO = {
    "baixo":  365,   # 1 ano
    "medio":  180,   # 6 meses
    "alto":   90,    # 3 meses
}


def _garantir_tabela() -> None:
    try:
        with get_connection() as conn:
            conn.executescript(_DDL)
    except Exception as e:
        logger.error("agenda_exames._garantir_tabela: %s", e)


def listar_agenda(apenas_pendentes: bool = False) -> pd.DataFrame:
    _garantir_tabela()
    try:
        with get_connection() as conn:
            sql = "SELECT * FROM agenda_exames"
            if apenas_pendentes:
                sql += " WHERE status IN ('pendente', 'atrasado')"
            sql += " ORDER BY data_prevista ASC"
            df = pd.read_sql(sql, conn)
    except Exception:
        return pd.DataFrame()

    if df.empty:
        return df

    hoje = date.today()
    def _alerta(row: pd.Series) -> str:
        try:
            d = date.fromisoformat(str(row["data_prevista"])[:10])
            dias = (d - hoje).days
            if dias < 0:    return "🔴 ATRASADO"
            if dias <= 15:  return "🟠 URGENTE"
            if dias <= 30:  return "🟡 PRÓXIMO"
            return "🟢 OK"
        except Exception:
            return "⚪"

    df["alerta_dias"] = df.apply(_alerta, axis=1)
    return df


def agendar_exame(funcionario: str, tipo: str, data_prevista: str,
                  medico: str, obs: str, usuario: str) -> bool:
    _garantir_tabela()
    try:
        with get_connection() as conn:
            conn.execute(
                """INSERT INTO agenda_exames
                   (funcionario, tipo_exame, data_prevista, medico, observacoes, registrado_por)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (funcionario, tipo, data_prevista, medico, obs, usuario),
            )
        return True
    except Exception as e:
        logger.error("agendar_exame: %s", e)
        return False


def marcar_realizado(exame_id: int, data_realizado: str, resultado: str) -> bool:
    try:
        with get_connection() as conn:
            conn.execute(
                """UPDATE agenda_exames SET status='realizado',
                   data_realizado=?, resultado=? WHERE id=?""",
                (data_realizado, resultado, exame_id),
            )
        return True
    except Exception as e:
        logger.error("marcar_realizado: %s", e)
        return False


def gerar_proximos_periodicos(risco_padrao: str = "baixo") -> int:
    """Cria agendamentos de periódicos para funcionários sem exame recente."""
    _garantir_tabela()
    dias_inter = _PERIODICIDADE_RISCO.get(risco_padrao, 365)
    criados = 0
    try:
        with get_connection() as conn:
            nomes = [r[0] for r in conn.execute(
                "SELECT nome FROM funcionarios WHERE status='Ativo'"
            ).fetchall()]
            for nome in nomes:
                ultimo = conn.execute(
                    """SELECT MAX(data_realizado) FROM agenda_exames
                       WHERE funcionario=? AND tipo_exame='periodico' AND status='realizado'""",
                    (nome,),
                ).fetchone()[0]
                if ultimo:
                    prox = (date.fromisoformat(str(ultimo)[:10]) + timedelta(days=dias_inter)).isoformat()
                else:
                    prox = (date.today() + timedelta(days=30)).isoformat()

                existente = conn.execute(
                    "SELECT id FROM agenda_exames WHERE funcionario=? AND status='pendente' AND tipo_exame='periodico'",
                    (nome,),
                ).fetchone()
                if not existente:
                    conn.execute(
                        "INSERT INTO agenda_exames (funcionario, tipo_exame, data_prevista, registrado_por) VALUES (?,?,?,'sistema')",
                        (nome, "periodico", prox),
                    )
                    criados += 1
    except Exception as e:
        logger.error("gerar_proximos_periodicos: %s", e)
    return criados


def guia_encaminhamento_pdf(exame_id: int) -> tuple[bytes, str]:
    """Guia de encaminhamento para o exame (PDF) e o nome do arquivo."""
    try:
        from utils.pdf_documentos import gerar_pdf_encaminhamento_aso
        from utils.cpf_cripto import decifrar_cpf
        from utils.formatadores import formatar_cpf
    except ImportError:
        from pdf_documentos import gerar_pdf_encaminhamento_aso
        from cpf_cripto import decifrar_cpf
        from formatadores import formatar_cpf
    with get_connection() as conn:
        cur = conn.execute("SELECT funcionario, tipo_exame, data_prevista, medico, observacoes "
                           "FROM agenda_exames WHERE id=?", (exame_id,))
        ex = dict(zip([d[0] for d in cur.description], cur.fetchone()))
        cur = conn.execute("SELECT cpf, funcao, equipe, data_admissao FROM funcionarios WHERE nome=? LIMIT 1",
                           (ex["funcionario"],))
        row = cur.fetchone()
    func = {}
    if row:
        try:
            cpf = formatar_cpf(decifrar_cpf(row[0])) if row[0] else ""
        except Exception:
            cpf = ""
        func = {"cpf": cpf, "funcao": row[1], "setor": row[2], "admissao": row[3]}
    ex["tipo"] = _TIPOS_EXAME.get(ex["tipo_exame"], ex["tipo_exame"])
    nome_arq = f"Encaminhamento_{ex['tipo']}_{ex['funcionario'].replace(' ', '_')}.pdf"
    return gerar_pdf_encaminhamento_aso(ex, func), nome_arq


def enviar_alerta_whatsapp_exame(funcionario: str, data_prevista: str,
                                  tel_gestor: str) -> str:
    msg = (f"📋 Olá! Lembrete: o exame periódico de *{funcionario}* está previsto "
           f"para *{data_prevista}*. Por favor, confirme o agendamento. — Sistema Kitagawa")
    import urllib.parse
    return f"https://wa.me/{tel_gestor.replace('+','').replace(' ','')}?text={urllib.parse.quote(msg)}"


# ─────────────────────────────────────────────────────────────────────────────
# ABA STREAMLIT
# ─────────────────────────────────────────────────────────────────────────────

def aba_agenda_exames() -> None:
    try:
        from utils.ui_estilo import cabecalho_pagina
    except ImportError:
        from ui_estilo import cabecalho_pagina
    cabecalho_pagina(
        "Agenda de Exames Ocupacionais",
        subtitulo="ASO periódicos, admissionais e demissionais com alertas automáticos e integração WhatsApp.",
        icone="🩺",
    )

    try:
        with get_connection() as conn:
            nomes = [r[0] for r in conn.execute(
                "SELECT nome FROM funcionarios WHERE status='Ativo' ORDER BY nome"
            ).fetchall()]
    except Exception:
        nomes = []

    tab_lista, tab_agendar, tab_auto = st.tabs([
        "📋 Agenda",
        "➕ Agendar Exame",
        "⚙️ Automático",
    ])

    with tab_lista:
        apen_pend = st.toggle("Apenas pendentes/atrasados", value=True, key="ae_pend")
        df = listar_agenda(apenas_pendentes=apen_pend)

        if df.empty:
            st.info("Nenhum exame na agenda.")
        else:
            # KPIs
            atrasados = (df["alerta_dias"] == "🔴 ATRASADO").sum()
            urgentes  = (df["alerta_dias"] == "🟠 URGENTE").sum()
            k1, k2, k3 = st.columns(3)
            k1.metric("📋 Total", len(df))
            k2.metric("🔴 Atrasados", int(atrasados))
            k3.metric("🟠 Urgentes",  int(urgentes))

            _df_exames = df[["funcionario", "tipo_exame", "data_prevista", "data_realizado",
                 "alerta_dias", "medico", "status"]].rename(columns={
                "funcionario": "Funcionário", "tipo_exame": "Tipo",
                "data_prevista": "Data Prevista", "data_realizado": "Realizado em",
                "alerta_dias": "Alerta", "medico": "Médico", "status": "Status",
            })
            st.dataframe(_df_exames, width="stretch", hide_index=True)
            if _exportar:
                _exportar(_df_exames, nome="agenda_exames", key_prefix="aso_tbl",
                          titulo_pdf="Agenda de Exames Ocupacionais")

            # Marcar realizado
            st.markdown("#### ✅ Marcar como Realizado")
            pend = df[df["status"].isin(["pendente", "atrasado"])]
            if not pend.empty:
                opts = {f"#{r['id']} {r['funcionario']} ({r['data_prevista']})": r["id"]
                        for _, r in pend.iterrows()}
                sel  = st.selectbox("Exame", list(opts.keys()), key="ae_sel_real")
                c1, c2 = st.columns(2)
                with c1:
                    dt_real = st.date_input("Data realizado", value=date.today(), format="DD/MM/YYYY",
                                            key="ae_dt").isoformat()
                with c2:
                    result  = st.selectbox("Resultado", ["Apto", "Apto c/ restrições", "Inapto"], key="ae_result")
                if st.button("✅ Confirmar", key="ae_conf_real"):
                    marcar_realizado(opts[sel], dt_real, result)
                    st.success("✅ Exame marcado como realizado.")
                    st.rerun()

            secao_editar_excluir(
                df, "agenda_exames",
                rotulo=lambda r: f"#{r['id']} {r['funcionario']} — {_TIPOS_EXAME.get(r['tipo_exame'], r['tipo_exame'])} "
                                 f"— previsto {r['data_prevista'] or '—'} ({r['status']})",
                campos=[
                    Campo("tipo_exame", "Tipo de exame", "opcoes", list(_TIPOS_EXAME), rotulos=_TIPOS_EXAME),
                    Campo("status", "Status", "opcoes", ["pendente", "atrasado", "realizado", "cancelado"],
                          rotulos={"pendente": "Pendente", "atrasado": "Atrasado",
                                   "realizado": "Realizado", "cancelado": "Cancelado"}),
                    Campo("data_prevista", "Data prevista", "data"),
                    Campo("data_realizado", "Realizado em", "data"),
                    Campo("medico", "Médico / clínica"),
                    Campo("resultado", "Resultado", "opcoes", ["", "Apto", "Apto c/ restrições", "Inapto"]),
                    Campo("observacoes", "Observações", "area"),
                ],
                key="ae", titulo="✏️ Corrigir ou excluir um exame da agenda",
            )

            _ex = st.selectbox(
                "📄 Guia de encaminhamento para", df.to_dict("records"), index=None, key="ae_guia_sel",
                placeholder="Escolha o exame para imprimir a guia",
                format_func=lambda r: f"{r['funcionario']} — {_TIPOS_EXAME.get(r['tipo_exame'], r['tipo_exame'])} "
                                      f"— {r['data_prevista'] or 'sem data'}",
            )
            if _ex:
                try:
                    _pdf, _nome = guia_encaminhamento_pdf(int(_ex["id"]))
                    st.download_button("📄 Baixar guia de encaminhamento (PDF)", data=_pdf, file_name=_nome,
                                       mime="application/pdf", key="ae_guia_pdf")
                    botao_imprimir_pdf(_pdf)
                except Exception as e:
                    st.error(f"❌ Não foi possível gerar a guia. Motivo: {e}")

    with tab_agendar:
        c1, c2 = st.columns(2)
        with c1:
            func = st.selectbox("Funcionário", nomes, key="ae_ag_func")
        with c2:
            tipo = st.selectbox("Tipo de exame", list(_TIPOS_EXAME.keys()),
                                format_func=lambda k: _TIPOS_EXAME[k], key="ae_ag_tipo")
        c3, c4 = st.columns(2)
        with c3:
            dt_prev = st.date_input("Data prevista",
                                    value=date.today() + timedelta(days=30),
                                    format="DD/MM/YYYY", key="ae_ag_dt").isoformat()
        with c4:
            medico = st.text_input("Médico / clínica", key="ae_ag_med")
        tel_gest = st.text_input("Tel. gestor para WhatsApp (55XXXXXXXXXX)", key="ae_ag_tel")
        obs = st.text_input("Observações", key="ae_ag_obs")

        if st.button("📅 Agendar Exame", type="primary", key="ae_ag_btn"):
            try:
                from utils.auth import usuario_logado
                _user = usuario_logado() or "sistema"
            except Exception:
                _user = "sistema"
            ok = agendar_exame(func, tipo, dt_prev, medico, obs, _user)
            if ok:
                st.success("✅ Exame agendado.")
                if tel_gest:
                    link = enviar_alerta_whatsapp_exame(func, dt_prev, tel_gest)
                    st.markdown(f"[📲 Enviar lembrete WhatsApp]({link})", unsafe_allow_html=True)
                st.rerun()
            else:
                st.error("❌ Falha ao agendar.")

    with tab_auto:
        st.markdown("### Gerar Agendamentos Periódicos Automaticamente")
        risco = st.selectbox("Nível de risco padrão da empresa (NR-7)",
                             ["baixo", "medio", "alto"],
                             format_func=lambda r: {"baixo": "Baixo (anual)",
                                                    "medio": "Médio (semestral)",
                                                    "alto": "Alto (trimestral)"}[r],
                             key="ae_auto_risco")
        st.info(f"Criará agendamentos para funcionários sem exame periódico recente (intervalo: {_PERIODICIDADE_RISCO[risco]} dias).")
        if st.button("⚙️ Gerar Agendamentos", type="primary", key="ae_auto_btn"):
            n = gerar_proximos_periodicos(risco)
            st.success(f"✅ {n} agendamento(s) criado(s).")
