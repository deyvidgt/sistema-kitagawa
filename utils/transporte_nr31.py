# -*- coding: utf-8 -*-
"""
utils/transporte_nr31.py
=========================
Controle de transporte de trabalhadores rurais — NR-31 art. 28.

Obrigações legais:
  • Veículos devem ter laudo de vistoria com validade ≤ 6 meses (NR-31.28.7)
  • Capacidade máxima de passageiros deve ser respeitada
  • Registro de viagens para fiscalização

Tabelas:
  transporte_veiculos  — cadastro de veículos com vistoria
  transporte_viagens   — registro de viagens por data/veículo/passageiros
"""
from __future__ import annotations

import json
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
    from utils.cache import listar_nomes_funcionarios_ativos
except ImportError:
    from db import get_connection
    from cache import listar_nomes_funcionarios_ativos

try:
    from utils.download_utils import exibir_erro as _exibir_erro
    from utils.export_utils import botoes_exportar as _bex
except ImportError:
    def _exibir_erro(e, ctx="operação", **kw):
        st.error(f"❌ Não foi possível {ctx}. Motivo: {e}")
    _bex = None

try:
    from utils.ui_estilo import cabecalho_pagina, divisor_secao
except ImportError:
    from ui_estilo import cabecalho_pagina, divisor_secao

logger = logging.getLogger(__name__)

# ── Constantes ────────────────────────────────────────────────────────────────

TIPOS_VEICULO = [
    "Ônibus rural",
    "Micro-ônibus",
    "Van / Sprinter",
    "Caminhonete (passageiros)",
    "Trator com reboque de passageiros",
    "Outros",
]

DIAS_ALERTA_VISTORIA = 30   # aviso quando vistoria vence em ≤ 30 dias


# ── Schema ────────────────────────────────────────────────────────────────────

def _criar_tabelas() -> None:
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS transporte_veiculos (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                placa           TEXT NOT NULL UNIQUE,
                tipo            TEXT NOT NULL DEFAULT 'Ônibus rural',
                marca_modelo    TEXT DEFAULT '',
                capacidade      INTEGER NOT NULL DEFAULT 1,
                motorista       TEXT DEFAULT '',
                data_vistoria   TEXT DEFAULT '',
                validade_vistoria TEXT DEFAULT '',
                ativo           INTEGER DEFAULT 1,
                observacoes     TEXT DEFAULT '',
                criado_em       TEXT DEFAULT (datetime('now','localtime'))
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS transporte_viagens (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                data            TEXT NOT NULL,
                veiculo_id      INTEGER NOT NULL,
                origem          TEXT DEFAULT '',
                destino         TEXT DEFAULT '',
                horario_saida   TEXT DEFAULT '',
                horario_retorno TEXT DEFAULT '',
                passageiros     TEXT NOT NULL DEFAULT '[]',
                motorista       TEXT DEFAULT '',
                km_inicial      REAL DEFAULT 0,
                km_final        REAL DEFAULT 0,
                observacoes     TEXT DEFAULT '',
                criado_por      TEXT DEFAULT '',
                criado_em       TEXT DEFAULT (datetime('now','localtime')),
                FOREIGN KEY (veiculo_id) REFERENCES transporte_veiculos(id)
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_transp_viagem_data
            ON transporte_viagens(data)
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_transp_viagem_veiculo
            ON transporte_viagens(veiculo_id)
        """)


try:
    _criar_tabelas()
except Exception as _e:
    logger.warning("transporte_nr31: falha ao criar tabelas: %s", _e)


# ── Helpers de banco ──────────────────────────────────────────────────────────

def listar_veiculos(apenas_ativos: bool = True) -> pd.DataFrame:
    _criar_tabelas()
    q = "SELECT * FROM transporte_veiculos"
    if apenas_ativos:
        q += " WHERE ativo = 1"
    q += " ORDER BY placa"
    try:
        with get_connection() as conn:
            return pd.read_sql(q, conn)
    except Exception as e:
        logger.error("listar_veiculos: %s", e)
        return pd.DataFrame()


def salvar_veiculo(dados: dict) -> int:
    with get_connection() as conn:
        cur = conn.execute("""
            INSERT INTO transporte_veiculos
              (placa, tipo, marca_modelo, capacidade, motorista,
               data_vistoria, validade_vistoria, ativo, observacoes)
            VALUES (?,?,?,?,?,?,?,1,?)
        """, (
            dados["placa"].upper().strip(),
            dados.get("tipo", "Ônibus rural"),
            dados.get("marca_modelo", ""),
            int(dados.get("capacidade", 1)),
            dados.get("motorista", ""),
            dados.get("data_vistoria", ""),
            dados.get("validade_vistoria", ""),
            dados.get("observacoes", ""),
        ))
        return cur.lastrowid


def atualizar_veiculo(vid: int, dados: dict) -> bool:
    try:
        with get_connection() as conn:
            conn.execute("""
                UPDATE transporte_veiculos SET
                  tipo=?, marca_modelo=?, capacidade=?, motorista=?,
                  data_vistoria=?, validade_vistoria=?, observacoes=?
                WHERE id=?
            """, (
                dados.get("tipo", ""),
                dados.get("marca_modelo", ""),
                int(dados.get("capacidade", 1)),
                dados.get("motorista", ""),
                dados.get("data_vistoria", ""),
                dados.get("validade_vistoria", ""),
                dados.get("observacoes", ""),
                vid,
            ))
        return True
    except Exception as e:
        logger.error("atualizar_veiculo: %s", e)
        return False


def desativar_veiculo(vid: int) -> bool:
    try:
        with get_connection() as conn:
            conn.execute("UPDATE transporte_veiculos SET ativo=0 WHERE id=?", (vid,))
        return True
    except Exception as e:
        logger.error("desativar_veiculo: %s", e)
        return False


def registrar_viagem(dados: dict) -> int:
    passageiros = dados.get("passageiros", [])
    if isinstance(passageiros, list):
        passageiros_json = json.dumps(passageiros, ensure_ascii=False)
    else:
        passageiros_json = str(passageiros)
    try:
        with get_connection() as conn:
            cur = conn.execute("""
                INSERT INTO transporte_viagens
                  (data, veiculo_id, origem, destino, horario_saida, horario_retorno,
                   passageiros, motorista, km_inicial, km_final, observacoes, criado_por)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
            """, (
                dados.get("data", str(date.today())),
                int(dados["veiculo_id"]),
                dados.get("origem", ""),
                dados.get("destino", ""),
                dados.get("horario_saida", ""),
                dados.get("horario_retorno", ""),
                passageiros_json,
                dados.get("motorista", ""),
                float(dados.get("km_inicial", 0)),
                float(dados.get("km_final", 0)),
                dados.get("observacoes", ""),
                dados.get("criado_por", ""),
            ))
            return cur.lastrowid
    except Exception as e:
        logger.error("registrar_viagem: %s", e)
        return 0


def listar_viagens(dias: int = 30) -> pd.DataFrame:
    corte = str(date.today() - timedelta(days=dias))
    try:
        with get_connection() as conn:
            return pd.read_sql("""
                SELECT v.id, v.data, v.horario_saida, v.horario_retorno,
                       vei.placa, vei.tipo, v.origem, v.destino,
                       v.motorista, v.passageiros, v.km_inicial, v.km_final,
                       v.observacoes
                FROM transporte_viagens v
                JOIN transporte_veiculos vei ON vei.id = v.veiculo_id
                WHERE v.data >= ?
                ORDER BY v.data DESC, v.horario_saida DESC
            """, conn, params=(corte,))
    except Exception as e:
        logger.error("listar_viagens: %s", e)
        return pd.DataFrame()


def alertas_vistoria_vencendo() -> list[dict]:
    """Veículos com vistoria vencida ou vencendo em ≤ 30 dias."""
    _criar_tabelas()
    hoje = str(date.today())
    limite = str(date.today() + timedelta(days=DIAS_ALERTA_VISTORIA))
    alertas = []
    try:
        with get_connection() as conn:
            rows = conn.execute(
                """SELECT placa, tipo, validade_vistoria
                FROM transporte_veiculos
                WHERE ativo=1
                  AND validade_vistoria != ''
                  AND validade_vistoria <= ?
                ORDER BY validade_vistoria""",
                (limite,),
            ).fetchall()
        for placa, tipo, val in rows:
            critico = val < hoje
            alertas.append({
                "placa": placa,
                "tipo": tipo,
                "validade": val,
                "nivel": "critico" if critico else "alto",
                "mensagem": (
                    f"Vistoria VENCIDA em {val}: {placa} ({tipo})"
                    if critico else
                    f"Vistoria vence em {val}: {placa} ({tipo})"
                ),
            })
    except Exception as e:
        logger.error("alertas_vistoria_vencendo: %s", e)
    return alertas


# ── UI ────────────────────────────────────────────────────────────────────────

try:
    from utils.registros_crud import Campo, secao_editar_excluir
except ImportError:
    from registros_crud import Campo, secao_editar_excluir


def _tab_veiculos() -> None:
    st.subheader("Frota de Veículos")

    df = listar_veiculos()
    if not df.empty:
        hoje = str(date.today())
        limite30 = str(date.today() + timedelta(days=30))

        def _semaforo(val):
            if not val or str(val).strip() == "":
                return "⚪ Sem data"
            if val < hoje:
                return f"🔴 Vencida ({val})"
            if val <= limite30:
                return f"🟡 Vence em {val}"
            return f"🟢 OK ({val})"

        df_exib = df[["placa", "tipo", "marca_modelo", "capacidade",
                       "motorista", "validade_vistoria"]].copy()
        df_exib["validade_vistoria"] = df_exib["validade_vistoria"].apply(_semaforo)
        df_exib.columns = ["Placa", "Tipo", "Modelo", "Capacidade",
                            "Motorista", "Vistoria NR-31"]
        st.dataframe(df_exib, width="stretch", hide_index=True)
        if _bex:
            _bex(df_exib, "frota_veiculos", key_prefix="trp_vei",
                 titulo_pdf="Frota — Transporte Rural NR-31")

    st.divider()
    with st.expander("➕ Cadastrar veículo", expanded=df.empty):
        # Frota do Abastecimento (banco próprio dele): escolher preenche placa e modelo
        try:
            from modulos.abastecimento.integracao import frota as _frota_abs
            _ja = set(df["placa"].astype(str).str.upper()) if not df.empty else set()
            _frota = {v["placa"].upper(): v for v in _frota_abs() if v["placa"].upper() not in _ja}
        except Exception as e:  # módulo indisponível: segue só com a digitação
            logger.warning("transporte: frota do abastecimento indisponível: %s", e)
            _frota = {}
        if _frota:
            def _puxar_da_frota():
                v = _frota.get(st.session_state.get("trp_frota_abs"))
                if v:
                    st.session_state["trp_placa"] = v["placa"].upper()
                    st.session_state["trp_marca"] = v["modelo"]
            st.selectbox("🚚 Puxar da frota do Abastecimento", [None] + list(_frota),
                         format_func=lambda p: "— digitar abaixo —" if p is None
                         else (f"{p} — {_frota[p]['modelo']}" if _frota[p]["modelo"] else p),
                         key="trp_frota_abs", on_change=_puxar_da_frota,
                         help="Veículos cadastrados no ⛽ Abastecimento que ainda não estão aqui.")
        c1, c2 = st.columns(2)
        placa       = c1.text_input("Placa", key="trp_placa").upper().strip()
        tipo        = c2.selectbox("Tipo", TIPOS_VEICULO, key="trp_tipo")
        c3, c4 = st.columns(2)
        marca       = c3.text_input("Marca / Modelo", key="trp_marca")
        cap         = c4.number_input("Capacidade (passageiros)", min_value=1, max_value=80,
                                       value=20, key="trp_cap")
        motorista   = st.text_input("Motorista responsável", key="trp_motorista")
        c5, c6 = st.columns(2)
        d_vist      = c5.date_input("Data da última vistoria", key="trp_dvist", format="DD/MM/YYYY")
        v_vist      = c6.date_input("Validade da vistoria",
                                     value=date.today() + timedelta(days=180),
                                     key="trp_vvist", format="DD/MM/YYYY")
        obs         = st.text_area("Observações", height=68, key="trp_obs")

        if st.button("💾 Salvar veículo", key="trp_salvar_vei", type="primary"):
            if not placa:
                st.error("Informe a placa.")
            else:
                try:
                    salvar_veiculo({
                        "placa": placa, "tipo": tipo, "marca_modelo": marca,
                        "capacidade": cap, "motorista": motorista,
                        "data_vistoria": str(d_vist), "validade_vistoria": str(v_vist),
                        "observacoes": obs,
                    })
                    st.success(f"✅ Veículo {placa} cadastrado.")
                    st.rerun()
                except Exception as e:
                    _exibir_erro(e, ctx="cadastrar veículo")

    # Desativar veículo
    if not df.empty:
        with st.expander("🗑️ Desativar veículo"):
            st.warning("⚠️ Esta ação é permanente e não pode ser desfeita.")
            sel_v = st.selectbox("Veículo", df["placa"].tolist(), key="trp_desat_sel")
            conf_v = st.checkbox(f"Confirmar desativação de {sel_v}", key="trp_desat_conf")
            if st.button("🗑️ Desativar", key="trp_desat_btn",
                         type="secondary", disabled=not conf_v):
                vid = int(df[df["placa"] == sel_v]["id"].iloc[0])
                if desativar_veiculo(vid):
                    st.success(f"Veículo {sel_v} desativado.")
                    st.rerun()


def _tab_viagens() -> None:
    st.subheader("Registro de Viagens")

    df_vei = listar_veiculos()
    if df_vei.empty:
        st.info("Cadastre veículos na aba Frota antes de registrar viagens.")
        return

    nomes = listar_nomes_funcionarios_ativos()
    mapa_vei = {row["placa"]: row["id"] for _, row in df_vei.iterrows()}

    with st.expander("➕ Nova viagem", expanded=True):
        c1, c2, c3 = st.columns(3)
        data_viag   = c1.date_input("Data", key="trp_v_data", format="DD/MM/YYYY")
        placa_sel   = c2.selectbox("Veículo", list(mapa_vei.keys()), key="trp_v_placa")
        motorista_v = c3.text_input("Motorista", key="trp_v_motor")
        c4, c5 = st.columns(2)
        origem      = c4.text_input("Origem", placeholder="Ex.: Alojamento Norte", key="trp_v_orig")
        destino     = c5.text_input("Destino", placeholder="Ex.: Frente B7", key="trp_v_dest")
        c6, c7 = st.columns(2)
        h_saida     = c6.text_input("Horário saída (HH:MM)", placeholder="05:30", key="trp_v_hsai")
        h_ret       = c7.text_input("Horário retorno (HH:MM)", placeholder="17:30", key="trp_v_hret")
        c8, c9 = st.columns(2)
        km_ini      = c8.number_input("KM inicial", min_value=0.0, step=1.0, key="trp_v_kmi")
        km_fim      = c9.number_input("KM final",   min_value=0.0, step=1.0, key="trp_v_kmf")

        passageiros = st.multiselect(
            "Passageiros", nomes, key="trp_v_pass",
            help="Selecione todos os trabalhadores transportados nesta viagem", placeholder="Escolha uma ou mais opções",
        )
        cap_vei = int(df_vei[df_vei["placa"] == placa_sel]["capacidade"].iloc[0])
        if passageiros and len(passageiros) > cap_vei:
            st.error(f"⛔ Excede capacidade do veículo ({cap_vei} lugares) — infração NR-31.")

        obs_v = st.text_area("Observações", height=68, key="trp_v_obs")

        if st.button("💾 Registrar viagem", key="trp_v_salvar", type="primary"):
            if not passageiros:
                st.error("Selecione ao menos um passageiro.")
            elif len(passageiros) > cap_vei:
                st.error("Corrija o número de passageiros antes de registrar.")
            else:
                vid = int(mapa_vei[placa_sel])
                ok = registrar_viagem({
                    "data": str(data_viag),
                    "veiculo_id": vid,
                    "origem": origem,
                    "destino": destino,
                    "horario_saida": h_saida,
                    "horario_retorno": h_ret,
                    "passageiros": passageiros,
                    "motorista": motorista_v,
                    "km_inicial": km_ini,
                    "km_final": km_fim,
                    "observacoes": obs_v,
                })
                if ok:
                    st.success(f"✅ Viagem registrada! {len(passageiros)} passageiro(s).")
                    st.rerun()
                else:
                    st.error("Erro ao registrar viagem.")

    st.divider()
    st.subheader("Histórico de Viagens")
    dias_hist = st.selectbox("Período", [7, 15, 30, 60, 90],
                              format_func=lambda d: f"Últimos {d} dias", key="trp_dias_hist")
    df_viag = listar_viagens(dias=dias_hist)
    if df_viag.empty:
        st.info("Nenhuma viagem registrada no período.")
        return

    df_viag["n_pass"] = df_viag["passageiros"].apply(
        lambda x: len(json.loads(x)) if x and x.startswith("[") else 0
    )
    df_exib = df_viag[["data", "placa", "tipo", "origem", "destino",
                         "horario_saida", "horario_retorno", "motorista", "n_pass"]].copy()
    df_exib.columns = ["Data", "Placa", "Tipo", "Origem", "Destino",
                        "Saída", "Retorno", "Motorista", "Passageiros"]
    st.dataframe(df_exib, width="stretch", hide_index=True)
    st.caption(f"{len(df_viag)} viagem(ns) nos últimos {dias_hist} dias")
    if _bex:
        _bex(df_exib, "viagens_transporte", key_prefix="trp_hist",
             titulo_pdf=f"Viagens — Transporte Rural NR-31 (últimos {dias_hist} dias)")

    _rot_viagem = lambda r: f"{r['data']} {r['horario_saida'] or ''} · {r['placa']} · {r['origem'] or '?'} → {r['destino'] or '?'}"  # noqa: E731
    _v = st.selectbox("📄 Lista de passageiros da viagem", df_viag.to_dict("records"), index=None,
                      key="trp_pdf_sel", placeholder="Escolha a viagem para imprimir", format_func=_rot_viagem)
    if _v:
        try:
            try:
                from utils.pdf_documentos import gerar_pdf_viagem
            except ImportError:
                from pdf_documentos import gerar_pdf_viagem
            with get_connection() as conn:
                cur = conn.execute("SELECT * FROM transporte_veiculos WHERE placa=?", (_v["placa"],))
                vei = dict(zip([d[0] for d in cur.description], cur.fetchone() or ()))
            _pdf_viagem = gerar_pdf_viagem(_v, vei, json.loads(_v["passageiros"] or "[]"))
            st.download_button("📄 Baixar lista de passageiros (PDF)", mime="application/pdf", key="trp_pdf",
                               data=_pdf_viagem,
                               file_name=f"Viagem_{_v['data']}_{_v['placa']}.pdf")
            botao_imprimir_pdf(_pdf_viagem)
        except Exception as e:
            _exibir_erro(e, ctx="gerar a lista de passageiros")

    secao_editar_excluir(
        df_viag, "transporte_viagens", rotulo=_rot_viagem,
        campos=[
            Campo("data", "Data", "data", obrigatorio=True),
            Campo("horario_saida", "Saída", "hora"), Campo("horario_retorno", "Retorno", "hora"),
            Campo("origem", "Origem"), Campo("destino", "Destino"), Campo("motorista", "Motorista"),
            Campo("km_inicial", "Km inicial", "numero"), Campo("km_final", "Km final", "numero"),
            Campo("passageiros", "Passageiros", "lista", listar_nomes_funcionarios_ativos()),
            Campo("observacoes", "Observações", "area"),
        ],
        key="trp_viag", titulo="✏️ Corrigir ou excluir uma viagem",
    )


def _tab_compliance() -> None:
    st.subheader("Compliance — Vistorias NR-31")
    alertas = alertas_vistoria_vencendo()
    if not alertas:
        st.success("✅ Todas as vistorias estão em dia.")
    else:
        for a in alertas:
            if a["nivel"] == "critico":
                st.error(f"🔴 {a['mensagem']}")
            else:
                st.warning(f"🟡 {a['mensagem']}")

    st.divider()
    df = listar_veiculos()
    if df.empty:
        return
    hoje_str = str(date.today())
    df["status_vistoria"] = df["validade_vistoria"].apply(
        lambda v: "🔴 Vencida" if v and v < hoje_str
        else ("🟡 Vence em breve" if v and v <= str(date.today() + timedelta(days=30))
              else ("🟢 OK" if v else "⚪ Sem data"))
    )
    st.dataframe(
        df[["placa", "tipo", "capacidade", "motorista",
            "data_vistoria", "validade_vistoria", "status_vistoria"]].rename(columns={
            "placa": "Placa", "tipo": "Tipo", "capacidade": "Cap.",
            "motorista": "Motorista", "data_vistoria": "Vistoria",
            "validade_vistoria": "Válido até", "status_vistoria": "Status",
        }),
        width="stretch",
        hide_index=True,
    )


def aba_transporte_nr31() -> None:
    cabecalho_pagina(
        "Transporte de Trabalhadores Rurais",
        subtitulo=(
            "Controle de veículos e viagens conforme NR-31 art. 28. "
            "Vistorias obrigatórias a cada 6 meses."
        ),
        icone="🚌",
    )

    tab_vei, tab_viag, tab_comp = st.tabs([
        "🚌 Frota", "📋 Viagens", "✅ Compliance",
    ])

    with tab_vei:
        _tab_veiculos()
    with tab_viag:
        _tab_viagens()
    with tab_comp:
        _tab_compliance()
