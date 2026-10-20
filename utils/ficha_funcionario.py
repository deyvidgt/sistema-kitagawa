# -*- coding: utf-8 -*-
"""
Ficha digital e Painel 360° do funcionário.

Módulo extraído de uploads_manager.py para reduzir o tempo de carga inicial.
As funções públicas são reexportadas via facade em uploads_manager.py.
"""
from __future__ import annotations

import logging
import sys
from datetime import date, datetime

import pandas as pd
import streamlit as st

try:
    from utils.uploads_manager import (
        garantir_pasta_funcionario,
        listar_pasta_funcionario,
        _sanitizar_nome,
        pasta_funcionario,
        salvar_no_funcionario,
        gerar_nome_aso,
        abrir_pasta_funcionario,
        CATEGORIAS_FUNCIONARIO,
        ICONES_CATEGORIA,
        _SUFIXO_ASO,
    )
except ImportError:
    from uploads_manager import (
        garantir_pasta_funcionario,
        listar_pasta_funcionario,
        _sanitizar_nome,
        pasta_funcionario,
        salvar_no_funcionario,
        gerar_nome_aso,
        abrir_pasta_funcionario,
        CATEGORIAS_FUNCIONARIO,
        ICONES_CATEGORIA,
        _SUFIXO_ASO,
    )

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

try:
    try:
        from utils.storage_drive import (
            _modo_drive as _drive_ativo,
            url_pasta_funcionario_drive as _url_pasta_drive,
        )
    except (ImportError, KeyError):
        from storage_drive import (
            _modo_drive as _drive_ativo,
            url_pasta_funcionario_drive as _url_pasta_drive,
        )
except Exception:
    def _drive_ativo() -> bool: return False  # type: ignore[misc]
    def _url_pasta_drive(n: str): return None  # type: ignore[misc]

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# FICHA DIGITAL DO FUNCIONÁRIO
# ─────────────────────────────────────────────────────────────────────────────

def _ler_arquivo(item: dict) -> bytes:
    """Bytes de um item de listar_pasta_funcionario (disco ou só no Drive)."""
    if item.get("caminho"):
        with open(item["caminho"], "rb") as arq:
            return arq.read()
    try:
        from utils.storage_drive import ler as _ler_drive
    except ImportError:
        from storage_drive import ler as _ler_drive
    dados = _ler_drive(item["caminho_logico"])
    if dados is None:
        raise FileNotFoundError(item["caminho_logico"])
    return dados


def widget_ficha_funcionario(nome: str) -> None:
    """
    Renderiza a pasta digital completa de um funcionário no Streamlit.
    Mostra dados do banco (ocorrências, EPI, cursos, atestados, ASOs, documentos)
    e arquivos em disco — tudo integrado em uma única visão.

    Uso:
        from utils.uploads_manager import widget_ficha_funcionario
        widget_ficha_funcionario(nome_selecionado)
    """
    # Uma única conexão para as ~11 leituras da ficha (antes: uma por query —
    # no Turso cada conexão é uma ida à rede). Sem cache: os dados continuam
    # frescos logo após um upload/edição.
    from contextlib import ExitStack
    with ExitStack() as pilha:
        _widget_ficha_impl(nome, pilha)


def _widget_ficha_impl(nome: str, _pilha) -> None:
    garantir_pasta_funcionario(nome)
    arqs = listar_pasta_funcionario(nome)
    total_arqs = sum(len(v) for v in arqs.values())

    # ── Cabeçalho da ficha ────────────────────────────────────────────────────
    _nome_san = _sanitizar_nome(nome)
    _caminho_rel = f"uploads/{_nome_san}/<tipo>/<ano>/"
    col_h1, col_h2 = st.columns([4, 1])
    with col_h1:
        st.subheader(f"📁 {nome}")
        if _drive_ativo():
            st.caption(f"☁️ Google Drive — `{_caminho_rel}`  —  {total_arqs} arquivo(s)")
        else:
            st.caption(f"📂 `{_caminho_rel}`  —  {total_arqs} arquivo(s) em disco")
    with col_h2:
        if _drive_ativo():
            # Cacheia a URL na sessão para não chamar a API em todo rerun
            _url_key = f"_drive_url_{_nome_san}"
            _url = st.session_state.get(_url_key)
            if _url is None:
                _url = _url_pasta_drive(_nome_san)
                if _url:
                    st.session_state[_url_key] = _url
            if _url:
                st.link_button("🔎 Ver no Drive", url=_url, width="stretch",
                               help="Busca no Drive os arquivos com o nome do funcionário")
            else:
                st.caption("☁️ aguardando Drive…")
        elif sys.platform == "win32":
            if st.button("📂 Abrir pasta", key=f"abrir_pasta_{nome}",
                         width="stretch", help="Abrir no Explorer"):
                abrir_pasta_funcionario(nome)
        else:
            # Servidor (nuvem): abrir pasta rodaria no servidor, não no navegador
            st.caption("☁️ Google Drive não configurado — confira "
                       "GOOGLE_DRIVE_CLIENT_ID / GOOGLE_DRIVE_REFRESH_TOKEN nos Secrets.")

    # ── Dados do banco agrupados por origem ───────────────────────────────────
    _conn_ref: list = []

    def _query(sql: str, params: tuple = ()) -> pd.DataFrame:
        try:
            if not _conn_ref:
                _conn_ref.append(_pilha.enter_context(get_connection()))
            return pd.read_sql(sql, _conn_ref[0], params=params)
        except Exception:
            return pd.DataFrame()

    # Dados do funcionário
    df_func = _query(
        "SELECT * FROM funcionarios WHERE nome=? LIMIT 1", (nome,)
    )

    # Sumários rápidos para os badges
    n_oco  = len(_query("SELECT id FROM ocorrencias WHERE nome_funcionario=? AND status='Ativo'", (nome,)))
    n_epi  = len(_query("SELECT id FROM entrega_epi WHERE funcionario=? AND devolvido=0", (nome,)))
    n_cur  = len(_query("SELECT id FROM cursos_nr WHERE nome_funcionario=?", (nome,)))
    n_ate  = len(_query("SELECT id FROM atestados WHERE nome_funcionario=?", (nome,)))
    n_doc  = len(_query("SELECT id FROM documentos_funcionario WHERE nome_func=?", (nome,)))

    # ── Abas da ficha ─────────────────────────────────────────────────────────
    abas = st.tabs([
        f"👤 Dados",
        f"🏥 ASO & Saúde ({n_ate})",
        f"🦺 EPI ({n_epi})",
        f"🎓 Cursos ({n_cur})",
        f"⚠️ Ocorrências ({n_oco})",
        f"📁 Documentos ({n_doc})",
        f"💾 Arquivos em Disco ({total_arqs})",
    ])

    # ── ABA 1: DADOS PESSOAIS ─────────────────────────────────────────────────
    with abas[0]:
        if df_func.empty:
            st.info("Funcionário não encontrado no banco.")
        else:
            r = df_func.iloc[0]
            cols = st.columns(3)
            # Descriptografar CPF antes de exibir
            try:
                from utils.cpf_cripto import cpf_para_exibicao as _cpf_exib
            except ImportError:
                try:
                    from cpf_cripto import cpf_para_exibicao as _cpf_exib
                except ImportError:
                    _cpf_exib = lambda x: x or "—"

            _cpf_bruto = r.get("cpf", "") if hasattr(r, "get") else getattr(r, "cpf", "")
            _cpf_display = _cpf_exib(_cpf_bruto) if _cpf_bruto else "—"

            campos = [
                ("Cargo / Função",    "cargo",           None),
                ("Setor",             "setor",           None),
                ("Data de Admissão",  "data_admissao",   None),
                ("CPF",               None,              _cpf_display),
                ("RG",                "rg",              None),
                ("Data de Nascimento","data_nascimento", None),
                ("Telefone",          "telefone",        None),
                ("Status",            "status",          None),
                ("Salário",           "salario_base",    None),
            ]
            for i, (label, col, val_fixo) in enumerate(campos):
                if val_fixo is not None:
                    val = val_fixo
                else:
                    val = r.get(col, "—") if hasattr(r, "get") else getattr(r, col, "—")
                # Formatar salário
                if label == "Salário" and val and val != "—":
                    try:
                        val = f"R$ {float(val):,.2f}".replace(",","X").replace(".",",").replace("X",".")
                    except (ValueError, TypeError):
                        pass
                # Formatar data de admissão
                if label == "Data de Admissão" and val and val != "—":
                    try:
                        d = date.fromisoformat(str(val)[:10])
                        val = d.strftime("%d/%m/%Y")
                    except Exception:
                        pass
                cols[i % 3].metric(label, val or "—")

    # ── ABA 2: ASO & SAÚDE ───────────────────────────────────────────────────
    with abas[1]:
        # ASOs em disco
        arqs_aso = arqs.get("ASO", [])
        if arqs_aso:
            st.markdown("**📂 ASOs em disco:**")
            for a in arqs_aso:
                c1, c2 = st.columns([5, 1])
                c1.markdown(f"🏥 `{a['nome']}` — {a['tamanho_kb']} KB")
                if c2.button("⬇️", key=f"dl_aso_{nome}_{a['nome']}",
                              help="Baixar arquivo"):
                    try:
                        st.session_state[f"_bytes_aso_{a['nome']}"] = _ler_arquivo(a)
                    except Exception:
                        pass
                bkey = f"_bytes_aso_{a['nome']}"
                if bkey in st.session_state:
                    st.download_button(
                        f"💾 {a['nome']}", data=st.session_state[bkey],
                        file_name=a["nome"], mime="application/pdf",
                        key=f"dl2_aso_{nome}_{a['nome']}",
                    )
            st.divider()

        # Atestados no banco
        df_ate = _query(
            """SELECT tipo, data_inicio, data_fim, dias, cid, medico, observacao
               FROM atestados WHERE nome_funcionario=?
               ORDER BY data_inicio DESC""", (nome,)
        )
        if not df_ate.empty:
            st.markdown("**📋 Atestados registrados no banco:**")
            df_ate.columns = ["Tipo", "Início", "Fim", "Dias", "CID", "Médico", "Obs."]
            st.dataframe(df_ate, width="stretch", hide_index=True)
            total_dias = df_ate["Dias"].sum() if "Dias" in df_ate else 0
            st.caption(f"Total de dias de afastamento: **{total_dias}**")

        # Upload rápido de ASO
        with st.expander("➕ Adicionar ASO em disco"):
            tipo_aso = st.selectbox("Tipo", list(_SUFIXO_ASO.keys()),
                                    key=f"aso_tipo_{nome}")
            arq_up = st.file_uploader("PDF do ASO", type=["pdf","jpg","png"],
                                       key=f"aso_up_{nome}")
            if st.button("💾 Salvar ASO", key=f"aso_salvar_{nome}") and arq_up:
                nome_arq = gerar_nome_aso(nome, tipo_aso)
                caminho = salvar_no_funcionario(nome, "ASO", nome_arq, arq_up.read())
                if caminho:
                    st.success(f"✅ Salvo em `{caminho.name}`")
                    st.rerun()

    # ── ABA 3: EPI ────────────────────────────────────────────────────────────
    with abas[2]:
        df_epi = _query(
            """SELECT e.nome AS epi, ee.tamanho, ee.quantidade,
                      ee.data_entrega, ee.data_validade, ee.devolvido,
                      ee.motivo_troca, ee.responsavel
               FROM entrega_epi ee
               JOIN epis e ON e.id = ee.epi_id
               WHERE ee.funcionario=?
               ORDER BY ee.data_entrega DESC""", (nome,)
        )
        # Arquivos EPI em disco
        arqs_epi = arqs.get("EPI", [])
        if arqs_epi:
            st.markdown("**📂 Fichas de EPI em disco:**")
            for a in arqs_epi:
                st.markdown(f"🦺 `{a['nome']}` — {a['tamanho_kb']} KB")
            st.divider()

        if not df_epi.empty:
            df_epi["devolvido"] = df_epi["devolvido"].map({0: "Não", 1: "Sim"})
            df_epi.columns = ["EPI", "Tamanho", "Qtd", "Entrega",
                               "Validade", "Devolvido", "Motivo Troca", "Responsável"]
            # Destacar vencidos
            hoje = pd.Timestamp.today()
            def _cor_val(v):
                try:
                    d = pd.to_datetime(v)
                    return "🔴" if d < hoje else "🟢"
                except Exception:
                    return "⬜"
            df_epi["Val."] = df_epi["Validade"].apply(_cor_val)
            st.dataframe(df_epi, width="stretch", hide_index=True)
        else:
            st.info("Nenhuma entrega de EPI registrada.")

    # ── ABA 4: CURSOS NR ──────────────────────────────────────────────────────
    with abas[3]:
        df_cur = _query(
            """SELECT nr_codigo, nr_nome, tipo_treinamento,
                      data_realizacao, data_vencimento, carga_horaria,
                      instrutor, instituicao, certificado_num
               FROM cursos_nr WHERE nome_funcionario=?
               ORDER BY data_realizacao DESC""", (nome,)
        )
        arqs_cur = arqs.get("Cursos NR", [])
        if arqs_cur:
            st.markdown("**📂 Certificados em disco:**")
            for a in arqs_cur:
                st.markdown(f"🎓 `{a['nome']}` — {a['tamanho_kb']} KB")
            st.divider()

        if not df_cur.empty:
            hoje = pd.Timestamp.today()
            def _status(row):
                try:
                    venc = pd.to_datetime(row["data_vencimento"])
                    d = (venc - hoje).days
                    if d < 0:    return "🔴 Vencido"
                    if d < 30:   return "🟡 Vence em breve"
                    return "🟢 Regular"
                except Exception:
                    return "⬜"
            df_cur["Status"] = df_cur.apply(_status, axis=1)
            df_cur.columns = ["Código", "Curso", "Tipo", "Realização",
                               "Vencimento", "CH (h)", "Instrutor", "Local", "Certificado", "Status"]
            st.dataframe(df_cur, width="stretch", hide_index=True)
        else:
            st.info("Nenhum curso/treinamento registrado.")

    # ── ABA 5: OCORRÊNCIAS ────────────────────────────────────────────────────
    with abas[4]:
        df_oco = _query(
            """SELECT data_ocorrencia, tipo, gravidade, descricao,
                      providencia, status, dias_suspensao, artigo_violado
               FROM ocorrencias WHERE nome_funcionario=?
               ORDER BY data_ocorrencia DESC""", (nome,)
        )
        arqs_oco = arqs.get("Ocorrências", [])
        if arqs_oco:
            st.markdown("**📂 Documentos de ocorrências em disco:**")
            for a in arqs_oco:
                st.markdown(f"⚠️ `{a['nome']}` — {a['tamanho_kb']} KB")
            st.divider()

        if not df_oco.empty:
            _grav_cor = {"Leve": "🟡", "Média": "🟠", "Grave": "🔴", "Gravíssima": "⛔"}
            df_oco["Grav."] = df_oco["gravidade"].map(lambda g: _grav_cor.get(g, "⬜"))
            df_oco.columns = ["Data", "Tipo", "Gravidade", "Descrição",
                               "Providência", "Status", "Dias Susp.", "Artigo", "Grav."]
            st.dataframe(df_oco, width="stretch", hide_index=True)
            if df_oco["Dias Susp."].sum() > 0:
                st.caption(f"Total de dias de suspensão: **{df_oco['Dias Susp.'].sum()}**")
        else:
            st.info("Nenhuma ocorrência registrada.")

    # ── ABA 6: DOCUMENTOS PESSOAIS (banco) ────────────────────────────────────
    with abas[5]:
        df_doc = _query(
            """SELECT tipo_doc, descricao, arquivo_nome, data_upload,
                      validade, tamanho_kb, id
               FROM documentos_funcionario WHERE nome_func=?
               ORDER BY tipo_doc, data_upload DESC""", (nome,)
        )
        arqs_pes = arqs.get("Documentos Pessoais", [])
        if arqs_pes:
            st.markdown("**📂 Documentos em disco:**")
            for a in arqs_pes:
                st.markdown(f"🆔 `{a['nome']}` — {a['tamanho_kb']} KB")
            st.divider()

        if not df_doc.empty:
            hoje = pd.Timestamp.today()
            def _val_status(v):
                if not v or str(v).strip() == "":
                    return ""
                try:
                    d = pd.to_datetime(v)
                    return "🔴 Vencido" if d < hoje else "🟢 Válido"
                except Exception:
                    return ""
            df_doc["Val."] = df_doc["validade"].apply(_val_status)
            df_doc = df_doc.drop(columns=["id"])
            df_doc.columns = ["Tipo", "Descrição", "Arquivo", "Upload", "Validade", "KB", "Val."]
            st.dataframe(df_doc, width="stretch", hide_index=True)
        else:
            st.info("Nenhum documento pessoal cadastrado.")

        # Upload rápido de documento pessoal
        with st.expander("➕ Enviar documento para a pasta em disco"):
            cat_sel = st.selectbox(
                "Categoria", CATEGORIAS_FUNCIONARIO,
                key=f"cat_sel_{nome}"
            )
            arq_doc = st.file_uploader(
                "Arquivo (PDF, JPG, PNG)",
                type=["pdf","jpg","jpeg","png"],
                key=f"doc_up_{nome}"
            )
            if st.button("💾 Salvar na pasta", key=f"doc_salvar_{nome}") and arq_doc:
                caminho = salvar_no_funcionario(
                    nome, cat_sel, arq_doc.name, arq_doc.read()
                )
                if caminho:
                    st.success(f"✅ Salvo em `{caminho.parent.name}/{caminho.name}`")
                    st.rerun()

    # ── ABA 7: TODOS OS ARQUIVOS EM DISCO ────────────────────────────────────
    with abas[6]:
        if total_arqs == 0:
            st.info("Nenhum arquivo deste funcionário ainda.")
        else:
            for cat in CATEGORIAS_FUNCIONARIO:
                lista = arqs.get(cat, [])
                if not lista:
                    continue
                ico = ICONES_CATEGORIA.get(cat, "📁")
                with st.expander(f"{ico} {cat} ({len(lista)})", expanded=True):
                    for a in lista:
                        c1, c2 = st.columns([6, 1])
                        ext_ico = {"pdf": "📄", ".pdf": "📄",
                                   "jpg": "🖼️", ".jpg": "🖼️",
                                   "png": "🖼️", ".png": "🖼️"}.get(a["extensao"], "📎")
                        ts = datetime.fromtimestamp(a["modificado"]).strftime("%d/%m/%Y")
                        c1.markdown(
                            f"{ext_ico} `{a['nome']}` "
                            f"<span style='color:gray;font-size:.8em'>"
                            f"{a['tamanho_kb']} KB — {ts}</span>",
                            unsafe_allow_html=True
                        )
                        if c2.button("⬇️", key=f"dl_disk_{nome}_{cat}_{a['nome']}"):
                            try:
                                bts = _ler_arquivo(a)
                                st.download_button(
                                    f"💾 {a['nome']}", data=bts,
                                    file_name=a["nome"], mime="application/octet-stream",
                                    key=f"dl2_disk_{nome}_{cat}_{a['nome']}",
                                )
                            except Exception as ex:
                                st.error(f"Erro: {ex}")
        st.caption(
            f"📂 Localização: `uploads/<tipo>/<ano>/{_sanitizar_nome(nome)} - …`"
        )


# ═══════════════════════════════════════════════════════════════════════════════
# PAINEL 360° DO FUNCIONÁRIO
# ═══════════════════════════════════════════════════════════════════════════════

def _p360_css() -> None:
    """Injeta CSS do painel 360° (chamado uma vez por sessão)."""
    if st.session_state.get("_p360_css_ok"):
        return
    st.markdown("""
    <style>
    .p360-avatar{width:52px;height:52px;border-radius:50%;background:#E1F5EE;
        display:flex;align-items:center;justify-content:center;
        font-weight:600;font-size:16px;color:#0F6E56;flex-shrink:0}
    .p360-badge{display:inline-flex;align-items:center;gap:4px;font-size:11px;
        font-weight:500;padding:2px 9px;border-radius:20px;margin:2px 3px 2px 0}
    /* .p360-badge.x + !important: o tema força a cor de todo span (texto claro
       no tema escuro), e o selo tem fundo claro próprio */
    .p360-badge.p360-ok  {background:#E1F5EE;color:#0F6E56 !important}
    .p360-badge.p360-warn{background:#FAEEDA;color:#854F0B !important}
    .p360-badge.p360-err {background:#FCEBEB;color:#A32D2D !important}
    .p360-badge.p360-info{background:#E6F1FB;color:#185FA5 !important}
    .p360-badge.p360-gray{background:#F1EFE8;color:#5F5E5A !important}
    .p360-card{background:var(--color-background-primary);border:0.5px solid var(--color-border-tertiary);
        border-radius:12px;padding:14px 16px;height:100%}
    .p360-metric-val{font-size:24px;font-weight:600;color:var(--color-text-primary);line-height:1.2}
    .p360-metric-lbl{font-size:12px;color:var(--color-text-secondary);margin-top:3px}
    .p360-section{font-size:11px;font-weight:600;letter-spacing:.06em;text-transform:uppercase;
        color:var(--color-text-secondary);margin:16px 0 6px}
    .p360-row{display:flex;justify-content:space-between;align-items:center;
        padding:7px 0;border-bottom:0.5px solid var(--color-border-tertiary);font-size:13px}
    .p360-row:last-child{border-bottom:none}
    .p360-tl{display:flex;gap:10px;padding:6px 0;border-bottom:0.5px solid var(--color-border-tertiary)}
    .p360-tl:last-child{border-bottom:none}
    .p360-dot{width:8px;height:8px;border-radius:50%;margin-top:5px;flex-shrink:0}
    .p360-alert-bar{border-left:3px solid;padding:8px 12px;border-radius:0 8px 8px 0;
        margin-bottom:6px;font-size:13px}
    .p360-alert-err{border-color:#E24B4A;background:#FCEBEB;color:#A32D2D}
    .p360-alert-warn{border-color:#EF9F27;background:#FAEEDA;color:#854F0B}
    .p360-alert-ok{border-color:#1D9E75;background:#E1F5EE;color:#0F6E56}
    </style>
    """, unsafe_allow_html=True)
    st.session_state["_p360_css_ok"] = True


def _p360_iniciais(nome: str) -> str:
    partes = [p for p in nome.split() if p and p[0].isupper()]
    if len(partes) >= 2:
        return partes[0][0] + partes[-1][0]
    return nome[:2].upper()


@st.cache_data(ttl=60, show_spinner=False)
def _p360_query(sql: str, params: tuple = ()) -> list:
    """Query segura que retorna lista de dicts.

    Cacheada (TTL 60s) — o painel 360° dispara ~11 destas por render e o
    Streamlit re-executa tudo a cada interação. Invalidada em edições de
    funcionário via ``_limpar_funcionarios``; demais tabelas auto-expiram no TTL.
    """
    try:
        with get_connection() as conn:
            # Não usar conn.row_factory: a conexão do libsql/Turso não suporta
            # esse atributo. Montar os dicts a partir de cursor.description
            # funciona tanto no sqlite3 local quanto no libsql remoto.
            cur = conn.execute(sql, params)
            cols = [d[0] for d in cur.description]
            return [dict(zip(cols, row)) for row in cur.fetchall()]
    except Exception:
        return []


def _p360_tabela_existe(nome_tabela: str) -> bool:
    rows = _p360_query(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (nome_tabela,)
    )
    return bool(rows)


def widget_painel_360(nome: str) -> None:
    """
    Painel 360° completo do funcionário — visão unificada de todos os dados.

    Exibe em uma única tela:
    • Header com avatar, badges de status automáticos e alertas críticos
    • Métricas rápidas: salário, faltas, ocorrências, tempo de empresa
    • EPI — todos os itens com status de validade colorido
    • Saúde: ASOs, atestados, ocorrências
    • Documentos: CNH, OS, cursos, arquivos em disco
    • Linha do tempo unificada (todos os eventos em ordem cronológica)
    • Evolução salarial
    """
    from datetime import timedelta

    _p360_css()
    hoje = date.today()

    # ── 1. DADOS BRUTOS ───────────────────────────────────────────────────────
    func_rows = _p360_query(
        "SELECT * FROM funcionarios WHERE nome=? LIMIT 1", (nome,)
    )
    f = func_rows[0] if func_rows else {}

    sal_hist = _p360_query(
        "SELECT * FROM historico_salarial WHERE nome_funcionario=? ORDER BY data_reajuste",
        (nome,)
    )
    ocorrs = _p360_query(
        "SELECT * FROM ocorrencias WHERE nome_funcionario=? ORDER BY data_ocorrencia DESC",
        (nome,)
    )
    ates = _p360_query(
        "SELECT * FROM atestados WHERE nome_funcionario=? ORDER BY data_inicio DESC",
        (nome,)
    )

    # EPI com join
    epi_rows = _p360_query("""
        SELECT ee.*, ep.nome AS epi_nome, ep.ca_numero
        FROM entrega_epi ee
        LEFT JOIN epis ep ON ep.id = ee.epi_id
        WHERE ee.funcionario=? AND ee.devolvido=0
        ORDER BY ee.data_validade ASC
    """, (nome,))

    # Tabelas opcionais
    cnh_rows = _p360_query(
        "SELECT * FROM cnh_funcionarios WHERE nome_funcionario=? ORDER BY created_at DESC LIMIT 1",
        (nome,)
    ) if _p360_tabela_existe("cnh_funcionarios") else []
    cnh = cnh_rows[0] if cnh_rows else {}

    os_rows = _p360_query(
        "SELECT * FROM ordens_servico WHERE nome_funcionario=? ORDER BY data_emissao DESC",
        (nome,)
    ) if _p360_tabela_existe("ordens_servico") else []

    cursos = _p360_query(
        "SELECT * FROM cursos_nr WHERE nome_funcionario=? ORDER BY data_realizacao DESC",
        (nome,)
    ) if _p360_tabela_existe("cursos_nr") else []

    bh = _p360_query(
        "SELECT SUM(horas) as saldo FROM banco_horas WHERE nome_funcionario=?",
        (nome,)
    ) if _p360_tabela_existe("banco_horas") else []
    saldo_bh = bh[0].get("saldo", 0) if bh else 0

    arqs_disco = listar_pasta_funcionario(nome)
    total_arqs = sum(len(v) for v in arqs_disco.values())

    # ── 2. CÁLCULOS E STATUS ──────────────────────────────────────────────────
    salario_atual = float(f.get("salario_base") or f.get("salario") or 0)
    data_adm = f.get("data_admissao", "") or ""
    try:
        d_adm = date.fromisoformat(str(data_adm)[:10])
        meses_empresa = (hoje.year - d_adm.year) * 12 + (hoje.month - d_adm.month)
        tempo_str = f"{meses_empresa // 12}a {meses_empresa % 12}m" if meses_empresa >= 12 else f"{meses_empresa}m"
    except Exception:
        d_adm = None
        tempo_str = "—"

    # Evolução salarial
    sal_inicial = float(sal_hist[0]["salario_anterior"]) if sal_hist else salario_atual
    variacao_pct = round((salario_atual - sal_inicial) / sal_inicial * 100, 1) if sal_inicial else 0

    # EPI: classificar validades
    epi_criticos, epi_atencao, epi_ok = [], [], []
    for e in epi_rows:
        val_str = e.get("data_validade") or ""
        if not val_str:
            epi_ok.append(e)
            continue
        try:
            d_val = date.fromisoformat(str(val_str)[:10])
            dias = (d_val - hoje).days
            if dias < 0 or dias <= 30:
                epi_criticos.append((e, dias))
            elif dias <= 90:
                epi_atencao.append((e, dias))
            else:
                epi_ok.append(e)
        except Exception:
            epi_ok.append(e)

    # ASO mais recente
    aso_mais_recente = next((a for a in ates if a.get("tipo", "").upper() in ("ASO", "PERIÓDICO", "PERIODICO", "ADMISSIONAL")), None)

    # CNH status
    cnh_dias = None
    if cnh and cnh.get("validade"):
        try:
            cnh_dias = (date.fromisoformat(str(cnh["validade"])[:10]) - hoje).days
        except Exception:
            pass

    # OS mais recente
    os_recente = os_rows[0] if os_rows else {}

    # Badges automáticos
    badges = []
    status_func = str(f.get("status", "Ativo") or "Ativo").strip().capitalize()
    badges.append(("ok" if status_func == "Ativo" else "err", status_func))

    if epi_criticos:
        badges.append(("err", f"{len(epi_criticos)} EPI vencendo"))
    elif epi_atencao:
        badges.append(("warn", f"{len(epi_atencao)} EPI atenção"))

    if cnh_dias is not None:
        cat = cnh.get("categoria", "")
        if cnh_dias < 0:
            badges.append(("err", f"CNH {cat} VENCIDA"))
        elif cnh_dias <= 90:
            badges.append(("warn", f"CNH {cat} — {cnh_dias}d"))
        else:
            badges.append(("ok", f"CNH {cat} — {cnh.get('validade','')[:10]}"))

    if os_recente:
        badges.append(("ok", "OS assinada"))
    else:
        badges.append(("warn", "Sem OS"))

    if aso_mais_recente:
        badges.append(("info", f"ASO — {str(aso_mais_recente.get('data_inicio',''))[:7]}"))

    oc_ativos = [o for o in ocorrs if str(o.get("status","")).strip().lower() == "ativo"]
    if oc_ativos:
        badges.append(("err", f"{len(oc_ativos)} ocorrência(s) ativa(s)"))

    # ── 3. ALERTAS CRÍTICOS ───────────────────────────────────────────────────
    alertas = []
    for e, dias in epi_criticos:
        nome_epi = e.get("epi_nome") or e.get("epi_id", "")
        ca = e.get("ca_numero") or ""
        tipo = "err" if dias < 0 else "warn"
        msg = (f"EPI VENCIDO: {nome_epi}" + (f" CA:{ca}" if ca else "") +
               (f" — venceu há {abs(dias)} dia(s)" if dias < 0 else f" — vence em {dias} dia(s)"))
        alertas.append((tipo, msg))

    if cnh_dias is not None and cnh_dias < 0:
        alertas.append(("err", f"CNH {cnh.get('categoria','')} VENCIDA — motorista impedido de dirigir legalmente"))
    elif cnh_dias is not None and cnh_dias <= 30:
        alertas.append(("warn", f"CNH vence em {cnh_dias} dia(s) — providenciar renovação"))

    if not os_recente:
        alertas.append(("warn", "Nenhuma Ordem de Serviço registrada — emissão obrigatória (NR-01)"))

    # ── 4. RENDER HEADER ──────────────────────────────────────────────────────
    iniciais = _p360_iniciais(nome)
    funcao = f.get("funcao") or f.get("cargo") or "—"
    equipe = f.get("equipe") or "—"
    data_adm_fmt = d_adm.strftime("%d/%m/%Y") if d_adm else "—"

    badges_html = "".join(
        f'<span class="p360-badge p360-{cls}">{txt}</span>'
        for cls, txt in badges
    )

    st.markdown(f"""
    <div style="background:var(--color-background-primary);border:0.5px solid var(--color-border-tertiary);
        border-radius:12px;padding:16px;display:flex;gap:14px;align-items:flex-start;margin-bottom:14px">
      <div class="p360-avatar">{iniciais}</div>
      <div style="flex:1;min-width:0">
        <div style="font-size:18px;font-weight:600;color:var(--color-text-primary)">{nome}</div>
        <div style="font-size:13px;color:var(--color-text-secondary);margin-top:2px">
          {funcao} &nbsp;·&nbsp; {equipe} &nbsp;·&nbsp; Admitido {data_adm_fmt} ({tempo_str})
        </div>
        <div style="margin-top:8px">{badges_html}</div>
      </div>
    </div>
    """, unsafe_allow_html=True)

    # Alertas críticos
    if alertas:
        for tipo, msg in alertas:
            cls = "p360-alert-err" if tipo == "err" else "p360-alert-warn"
            icone = "⚠️" if tipo == "warn" else "🔴"
            st.markdown(f'<div class="p360-alert-bar {cls}">{icone} {msg}</div>',
                        unsafe_allow_html=True)
        st.markdown("")

    # ── 5. MÉTRICAS RÁPIDAS ───────────────────────────────────────────────────
    m1, m2, m3, m4, m5 = st.columns(5)

    sal_fmt = f"R$ {salario_atual:,.2f}".replace(",","X").replace(".",",").replace("X",".")
    m1.metric("💰 Salário", sal_fmt,
              f"+{variacao_pct}%" if variacao_pct > 0 else None)

    m2.metric("📋 EPIs ativos", len(epi_rows),
              f"{len(epi_criticos)} vencendo" if epi_criticos else None,
              delta_color="inverse" if epi_criticos else "normal")

    m3.metric("⚠️ Ocorrências", len(oc_ativos),
              "Ativas" if oc_ativos else "Nenhuma",
              delta_color="inverse" if oc_ativos else "normal")

    m4.metric("🩺 Atestados", len(ates))

    m5.metric("📁 Arquivos", total_arqs,
              f"{len(arqs_disco)} categorias" if arqs_disco else None)

    st.divider()

    # ── 6. COLUNAS PRINCIPAIS ─────────────────────────────────────────────────
    col_esq, col_dir = st.columns([6, 4], gap="medium")

    # ── COLUNA ESQUERDA ───────────────────────────────────────────────────────
    with col_esq:

        # EPI completo
        st.markdown('<div class="p360-section">🦺 Equipamentos de Proteção Individual</div>',
                    unsafe_allow_html=True)

        if not epi_rows:
            st.info("Nenhum EPI registrado.")
        else:
            # Críticos primeiro
            for e, dias in epi_criticos:
                nome_epi = e.get("epi_nome") or "EPI"
                ca = e.get("ca_numero") or ""
                val = str(e.get("data_validade", ""))[:10]
                cls = "err" if dias < 0 else "warn"
                badge = (f"VENCIDO há {abs(dias)}d" if dias < 0
                         else f"Vence em {dias}d")
                ca_txt = f" CA:{ca}" if ca else ""
                st.markdown(
                    f'<div class="p360-row">'
                    f'<span style="color:var(--color-text-primary)">{nome_epi}{ca_txt}</span>'
                    f'<span class="p360-badge p360-{cls}">{badge}</span>'
                    f'</div>', unsafe_allow_html=True
                )
            for e, dias in epi_atencao:
                nome_epi = e.get("epi_nome") or "EPI"
                ca = e.get("ca_numero") or ""
                val = str(e.get("data_validade", ""))[:10]
                ca_txt = f" CA:{ca}" if ca else ""
                st.markdown(
                    f'<div class="p360-row">'
                    f'<span style="color:var(--color-text-primary)">{nome_epi}{ca_txt}</span>'
                    f'<span class="p360-badge p360-warn">Vence em {dias}d</span>'
                    f'</div>', unsafe_allow_html=True
                )
            for e in epi_ok:
                nome_epi = e.get("epi_nome") or "EPI"
                ca = e.get("ca_numero") or ""
                val = str(e.get("data_validade", ""))[:10]
                ca_txt = f" CA:{ca}" if ca else ""
                val_txt = val if val else "Sem validade"
                st.markdown(
                    f'<div class="p360-row">'
                    f'<span style="color:var(--color-text-primary)">{nome_epi}{ca_txt}</span>'
                    f'<span class="p360-badge p360-ok">{val_txt}</span>'
                    f'</div>', unsafe_allow_html=True
                )

        # Atestados e ASOs
        if ates:
            st.markdown('<div class="p360-section">🩺 Saúde — Atestados e ASOs</div>',
                        unsafe_allow_html=True)
            for a in ates[:5]:
                tipo = a.get("tipo") or "Atestado"
                data = str(a.get("data_inicio", ""))[:10]
                dias_at = a.get("dias") or ""
                descr = a.get("descricao_cid") or a.get("cid") or ""
                col_a, col_b = st.columns([3, 1])
                col_a.markdown(
                    f'<div class="p360-row"><span style="color:var(--color-text-primary)">'
                    f'{tipo} — {descr[:40] or "—"}</span></div>',
                    unsafe_allow_html=True
                )
                col_b.markdown(
                    f'<div class="p360-row" style="justify-content:flex-end">'
                    f'<span class="p360-badge p360-info">{data}'
                    f'{(" · " + str(dias_at) + "d") if dias_at else ""}</span></div>',
                    unsafe_allow_html=True
                )

        # Ocorrências
        if ocorrs:
            st.markdown('<div class="p360-section">⚠️ Ocorrências disciplinares</div>',
                        unsafe_allow_html=True)
            for o in ocorrs[:4]:
                tipo = o.get("tipo") or "Ocorrência"
                data = str(o.get("data_ocorrencia", ""))[:10]
                status_o = str(o.get("status", "")).strip()
                cls_o = "err" if status_o.lower() == "ativo" else "gray"
                st.markdown(
                    f'<div class="p360-row">'
                    f'<span style="color:var(--color-text-primary)">{tipo}</span>'
                    f'<span style="display:flex;gap:6px;align-items:center">'
                    f'<span style="font-size:12px;color:var(--color-text-secondary)">{data}</span>'
                    f'<span class="p360-badge p360-{cls_o}">{status_o or "—"}</span>'
                    f'</span></div>', unsafe_allow_html=True
                )

    # ── COLUNA DIREITA ────────────────────────────────────────────────────────
    with col_dir:

        # CNH
        if cnh:
            st.markdown('<div class="p360-section">🚗 CNH</div>', unsafe_allow_html=True)
            cat_cnh = cnh.get("categoria", "—")
            val_cnh = str(cnh.get("validade", ""))[:10]
            cls_cnh = "err" if (cnh_dias is not None and cnh_dias < 0) else \
                      "warn" if (cnh_dias is not None and cnh_dias <= 90) else "ok"
            st.markdown(f"""
            <div class="p360-card" style="margin-bottom:12px">
              <div class="p360-row">
                <span style="color:var(--color-text-secondary)">Categoria</span>
                <span class="p360-badge p360-info" style="font-size:14px;padding:3px 12px">{cat_cnh}</span>
              </div>
              <div class="p360-row">
                <span style="color:var(--color-text-secondary)">Validade</span>
                <span class="p360-badge p360-{cls_cnh}">{val_cnh}</span>
              </div>
              <div class="p360-row">
                <span style="color:var(--color-text-secondary)">Registro</span>
                <span style="color:var(--color-text-primary);font-size:12px">{cnh.get('numero_registro','—')}</span>
              </div>
            </div>""", unsafe_allow_html=True)

        # Ordem de Serviço
        st.markdown('<div class="p360-section">📋 Ordem de Serviço</div>',
                    unsafe_allow_html=True)
        if os_recente:
            data_os = str(os_recente.get("data_emissao",""))[:10]
            func_os = os_recente.get("funcao","—")
            obra_os = os_recente.get("obra","—")
            ass_os = "✅ Assinada" if os_recente.get("assinado") else "⏳ Pendente"
            cls_os = "ok" if os_recente.get("assinado") else "warn"
            st.markdown(f"""
            <div class="p360-card" style="margin-bottom:12px">
              <div class="p360-row">
                <span style="color:var(--color-text-secondary)">Data</span>
                <span style="color:var(--color-text-primary);font-size:13px">{data_os}</span>
              </div>
              <div class="p360-row">
                <span style="color:var(--color-text-secondary)">Função</span>
                <span style="color:var(--color-text-primary);font-size:12px">{func_os[:25]}</span>
              </div>
              <div class="p360-row">
                <span style="color:var(--color-text-secondary)">Obra</span>
                <span style="color:var(--color-text-primary);font-size:12px">{obra_os[:25]}</span>
              </div>
              <div class="p360-row">
                <span style="color:var(--color-text-secondary)">Status</span>
                <span class="p360-badge p360-{cls_os}">{ass_os}</span>
              </div>
              {f'<div class="p360-row"><span style="color:var(--color-text-secondary)">Total OS</span><span style="color:var(--color-text-primary)">{len(os_rows)}</span></div>' if len(os_rows) > 1 else ''}
            </div>""", unsafe_allow_html=True)
        else:
            st.markdown(
                '<div class="p360-alert-bar p360-alert-warn">Nenhuma OS registrada</div>',
                unsafe_allow_html=True
            )

        # Cursos NR
        if cursos:
            st.markdown('<div class="p360-section">🎓 Cursos NR</div>',
                        unsafe_allow_html=True)
            for c_nr in cursos[:4]:
                nr = c_nr.get("nr") or c_nr.get("curso") or "NR"
                data_c = str(c_nr.get("data_realizacao",""))[:10]
                valid_c = str(c_nr.get("data_validade",""))[:10]
                try:
                    dias_c = (date.fromisoformat(valid_c) - hoje).days if valid_c else 999
                    cls_c = "err" if dias_c < 0 else "warn" if dias_c <= 90 else "ok"
                    val_show = valid_c if valid_c else data_c
                except Exception:
                    cls_c, val_show = "gray", data_c
                st.markdown(
                    f'<div class="p360-row">'
                    f'<span style="color:var(--color-text-primary)">{nr}</span>'
                    f'<span class="p360-badge p360-{cls_c}">{val_show}</span>'
                    f'</div>', unsafe_allow_html=True
                )

        # Arquivos em disco
        st.markdown('<div class="p360-section">📁 Arquivos salvos</div>',
                    unsafe_allow_html=True)
        icones_cat = {
            "EPI":"🦺","ASO":"🏥","CNH":"🚗","Cursos NR":"🎓",
            "Ocorrências":"⚠️","Ordem de Serviço":"📋","Periódicos":"🩺",
            "Folha de Ponto":"📅","Histórico":"📜","Outros":"📄",
        }
        if arqs_disco:
            rows_html = ""
            for cat, lista in arqs_disco.items():
                if lista:
                    ico = icones_cat.get(cat, "📄")
                    rows_html += (
                        f'<div class="p360-row">'
                        f'<span style="color:var(--color-text-secondary)">{ico} {cat}</span>'
                        f'<span class="p360-badge p360-info">{len(lista)} arquivo(s)</span>'
                        f'</div>'
                    )
            st.markdown(f'<div class="p360-card">{rows_html}</div>',
                        unsafe_allow_html=True)
        else:
            st.caption("Nenhum arquivo em disco ainda.")

    st.divider()

    # ── 7. LINHA DO TEMPO UNIFICADA ───────────────────────────────────────────
    st.markdown('<div class="p360-section">🕐 Linha do tempo — todos os eventos</div>',
                unsafe_allow_html=True)

    eventos = []

    # Admissão
    if d_adm:
        eventos.append((d_adm, "ok", f"Admissão — {funcao}, {equipe}"))

    # Histórico salarial
    for s in sal_hist:
        try:
            d = date.fromisoformat(str(s["data_reajuste"])[:10])
            ant = float(s.get("salario_anterior") or 0)
            nov = float(s.get("salario_novo") or 0)
            pct = round((nov - ant) / ant * 100, 1) if ant else 0
            ant_fmt = f"R$ {ant:,.0f}".replace(",",".")
            nov_fmt = f"R$ {nov:,.0f}".replace(",",".")
            eventos.append((d, "info", f"Reajuste salarial: {ant_fmt} → {nov_fmt} ({'+' if pct>0 else ''}{pct}%)"))
        except Exception:
            pass

    # Ocorrências
    for o in ocorrs:
        try:
            d = date.fromisoformat(str(o["data_ocorrencia"])[:10])
            eventos.append((d, "err", f"Ocorrência: {o.get('tipo','—')}"))
        except Exception:
            pass

    # Atestados
    for a in ates:
        try:
            d = date.fromisoformat(str(a["data_inicio"])[:10])
            tipo_a = a.get("tipo", "Atestado")
            dias_a = a.get("dias")
            eventos.append((d, "warn" if tipo_a == "Atestado" else "ok",
                            f"{tipo_a}" + (f" — {dias_a} dia(s)" if dias_a else "")))
        except Exception:
            pass

    # Entregas EPI
    for e in epi_rows[-5:]:
        try:
            d = date.fromisoformat(str(e["data_entrega"])[:10])
            nome_e = e.get("epi_nome") or "EPI"
            eventos.append((d, "gray", f"Entrega: {nome_e}"))
        except Exception:
            pass

    # OS
    for o in os_rows:
        try:
            d = date.fromisoformat(str(o["data_emissao"])[:10])
            eventos.append((d, "ok", f"OS assinada — {o.get('funcao','—')}"))
        except Exception:
            pass

    # Cursos
    for c_nr in cursos:
        try:
            d = date.fromisoformat(str(c_nr.get("data_realizacao",""))[:10])
            eventos.append((d, "info", f"Curso: {c_nr.get('nr','')} concluído"))
        except Exception:
            pass

    # Ordenar decrescente
    eventos.sort(key=lambda x: x[0], reverse=True)

    dot_cores = {"ok":"#1D9E75","warn":"#EF9F27","err":"#E24B4A","info":"#378ADD","gray":"#888780"}

    if eventos:
        cols_tl = st.columns(2)
        for i, (d_ev, tipo_ev, txt_ev) in enumerate(eventos[:16]):
            col_tl = cols_tl[i % 2]
            cor = dot_cores.get(tipo_ev, "#888780")
            data_fmt = d_ev.strftime("%d/%m/%Y")
            col_tl.markdown(
                f'<div class="p360-tl">'
                f'<div class="p360-dot" style="background:{cor}"></div>'
                f'<div>'
                f'<div style="font-size:11px;color:var(--color-text-secondary)">{data_fmt}</div>'
                f'<div style="font-size:13px;color:var(--color-text-primary)">{txt_ev}</div>'
                f'</div></div>',
                unsafe_allow_html=True
            )
    else:
        st.info("Nenhum evento registrado ainda.")

    # ── 8. EVOLUÇÃO SALARIAL ──────────────────────────────────────────────────
    if sal_hist and len(sal_hist) >= 1:
        st.markdown('<div class="p360-section">💰 Evolução salarial</div>',
                    unsafe_allow_html=True)
        try:
            import plotly.graph_objects as go
            datas_sal = [str(s["data_reajuste"])[:10] for s in sal_hist]
            vals_sal  = [float(s["salario_novo"]) for s in sal_hist]
            if salario_atual and (not vals_sal or vals_sal[-1] != salario_atual):
                datas_sal.append(str(hoje))
                vals_sal.append(salario_atual)

            fig = go.Figure(go.Scatter(
                x=datas_sal, y=vals_sal,
                mode="lines+markers",
                line=dict(color="#1D9E75", width=2),
                marker=dict(size=7, color="#1D9E75"),
                fill="tozeroy",
                fillcolor="rgba(29,158,117,0.08)",
            ))
            fig.update_layout(
                height=160, margin=dict(l=0,r=0,t=0,b=0),
                yaxis=dict(tickprefix="R$ ", gridcolor="rgba(0,0,0,0.06)"),
                xaxis=dict(gridcolor="rgba(0,0,0,0.06)"),
                plot_bgcolor="rgba(0,0,0,0)",
                paper_bgcolor="rgba(0,0,0,0)",
                showlegend=False,
            )
            st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
        except Exception:
            sal_fmt_v = " → ".join(
                f"R$ {float(s['salario_novo']):,.0f}".replace(",",".") for s in sal_hist
            )
            st.caption(f"Histórico: {sal_fmt_v}")

    # ── 9. AÇÕES RÁPIDAS ──────────────────────────────────────────────────────
    st.divider()
    st.markdown('<div class="p360-section">Ações rápidas</div>', unsafe_allow_html=True)

    btn_cols = st.columns(5)
    acoes = [
        ("📝 Ocorrência", "_navegar_para_aba", "Ocorrências"),
        ("🦺 EPI",        "_navegar_para_aba", "EPI"),
        ("🩺 Atestado",   "_navegar_para_aba", "Atestados"),
        ("🚗 CNH",        "_navegar_para_aba", "CNH"),
        ("📋 Ordem de Serviço", "_navegar_para_aba", "Ordem de Serviço"),
    ]
    for col, (label, key, aba) in zip(btn_cols, acoes):
        with col:
            if st.button(label, key=f"p360_acao_{aba}_{nome}", width="stretch"):
                st.session_state["kitagawa_func_ativo"] = nome
                st.session_state[key] = aba
                st.rerun()
