# -*- coding: utf-8 -*-
"""
utils/funcionarios_listagem.py
================================
Listagem, busca e edição de funcionários.
Extraído de funcionarios.py — responsabilidade única.
"""
import html as _html_mod
import io
import logging
import re
import streamlit as st

try:
    from utils.download_utils import botao_imprimir_pdf
except ImportError:
    from download_utils import botao_imprimir_pdf


try:
    from utils.formatadores import formatar_moeda
except ImportError:
    from formatadores import formatar_moeda

logger = logging.getLogger(__name__)
try:
    from utils.download_utils import exibir_erro as _exibir_erro
except ImportError:
    def _exibir_erro(e, ctx="operação", **kw): st.error(f"❌ Não foi possível {ctx}. Motivo: {e}")
import pandas as pd
from datetime import date, datetime, timedelta
from typing import Optional

from utils.db import get_connection
from utils.download_utils import download_button as _st_download_button
from utils.cpf_cripto import (
    cifrar_cpf, decifrar_cpf, cpf_para_exibicao,
    validar_cpf_formato as _validar_cpf_formato,
)
from utils.funcionarios import (
    _fmt_data_br, _parse_data_iso, _formatar_telefone, _invalidar_cache,
)
try:
    from utils.funcionarios_exportacao import _gerar_pdf_ficha_funcionario
except ImportError:
    try:
        from funcionarios_exportacao import _gerar_pdf_ficha_funcionario
    except ImportError:
        _gerar_pdf_ficha_funcionario = None  # type: ignore


def _status_ferias(admissao: date, registros: list, hoje: date) -> dict:
    """Semáforo de férias do cartão, pela CLT: 12 meses de casa dão direito (art. 130), a
    empresa tem os 12 meses seguintes para conceder (art. 134) e, passado esse prazo, as férias
    estão vencidas — pagas em dobro (art. 137). registros: [(data_inicio, ciclo_inicio)] das
    férias lançadas; partes fracionadas do mesmo período contam uma vez. Os períodos são
    quitados do mais antigo para o mais novo."""
    try:
        from utils.documentos_rh import periodo_aquisitivo, _somar_anos
    except ImportError:
        from documentos_rh import periodo_aquisitivo, _somar_anos

    gozados = set()
    for inicio, ciclo in registros:
        p = periodo_aquisitivo(admissao, inicio, ciclo)
        if p:
            gozados.add((p[0].year, p[0].month))
    adquiridos = 0
    while _somar_anos(admissao, adquiridos + 1) <= hoje:
        adquiridos += 1
    pendentes = [_somar_anos(admissao, k) for k in range(min(len(gozados), adquiridos), adquiridos)]

    if not pendentes:
        inicio_atual = _somar_anos(admissao, adquiridos)
        pct = (hoje - inicio_atual).days / 365 * 100
        return {"cor": "#2e7d32", "label": "🟢 Em dia", "pct": min(100, pct)}
    vencidos = sum(1 for p in pendentes if _somar_anos(p, 2) <= hoje)
    if vencidos:
        return {"cor": "#c62828", "pct": 100,
                "label": f"⛔ VENCIDAS ({vencidos} período{'s' if vencidos > 1 else ''})"}
    limite = _somar_anos(pendentes[0], 2)
    dias = (limite - hoje).days
    pct = min(100, (365 - dias) / 365 * 100)
    if dias <= 60:
        return {"cor": "#e65100", "label": f"⚠️ Conceder em {dias}d", "pct": pct}
    return {"cor": "#f9a825", "label": f"🟡 A conceder — prazo em {dias}d", "pct": pct}


@st.cache_data(ttl=120, show_spinner=False)
def _carregar_lista_funcionarios(limite: int = 1000) -> pd.DataFrame:
    """Lista de funcionários para a tela de listagem.

    Cacheada (TTL 120s) e invalidada em toda edição/exclusão via
    ``_invalidar_cache()`` → ``invalidar('funcionarios')``. Evita reler o
    ``SELECT *`` (com os BLOBs de foto) do banco a cada tecla digitada na busca.
    """
    with get_connection() as conn:
        return pd.read_sql(
            f"""
            SELECT * FROM funcionarios
            ORDER BY
                CASE WHEN TRIM(status) = 'Ativo' THEN 0 ELSE 1 END ASC,
                nome ASC
            LIMIT {int(limite)}
            """,
            conn,
        )


def secao_listagem() -> None:
    """Seção 2 — Listagem, busca e edição de funcionários."""
    st.info(
        "**Lista de Colaboradores** — busque por nome, filtre por status ou equipe. "
        "Clique em **✏️ Editar** para atualizar o cadastro, ou nos ícones de ação "
        "(🦺 EPI, 🚗 CNH, 🎓 NR, 📋 OS) para navegar direto ao módulo do colaborador."
    )
    st.write("### 📝 Lista de Colaboradores")

    # Banner auto-rescisão (aparece após marcar funcionário como Demitido)
    _alerta_resc = st.session_state.pop("_rescisao_alerta", None)
    if _alerta_resc:
        _col_banner, _col_btn_resc = st.columns([3, 1])
        with _col_banner:
            st.warning(f"🚪 **{_alerta_resc}** marcado como Demitido. Calcule a rescisão trabalhista.")
        with _col_btn_resc:
            if st.button("🧮 Calcular Rescisão", key="_auto_rescisao_btn",
                         type="primary", width="stretch"):
                st.session_state["_navegar_para_aba"] = "Calculadora de Rescisão"
                st.rerun()

    col_busca, col_status, col_equipe, col_funcao = st.columns([3, 1, 1, 1])
    with col_busca:
        busca_nome = st.text_input(
            "🔍 Buscar por nome",
            placeholder="Digite parte do nome...",
            key="busca_funcionario",
            help="Busca parcial sem distinção de maiúsculas/minúsculas",
        )
    with col_status:
        filtro_status = st.selectbox(
            "Status",
            ["Todos", "Ativo", "Demitido"],
            key="filtro_status_func",
            help="Filtrar por situação contratual",
        )

    # Filtros de equipe/setor e função/cargo
    try:
        with get_connection() as _conn_eq:
            _equipes = ["Todas"] + sorted({
                r[0] for r in _conn_eq.execute(
                    "SELECT DISTINCT TRIM(equipe) FROM funcionarios WHERE equipe IS NOT NULL AND TRIM(equipe)!= ''"
                ).fetchall()
            })
            _funcoes = ["Todas"] + sorted({
                r[0] for r in _conn_eq.execute(
                    "SELECT DISTINCT TRIM(funcao) FROM funcionarios WHERE funcao IS NOT NULL AND TRIM(funcao)!= ''"
                ).fetchall()
            })
    except Exception:
        _equipes = ["Todas"]
        _funcoes = ["Todas"]

    with col_equipe:
        filtro_equipe = st.selectbox(
            "🏘️ Equipe",
            _equipes,
            key="filtro_equipe_func",
            help="Filtrar por equipe ou setor",
        ) if len(_equipes) > 2 else "Todas"

    with col_funcao:
        filtro_funcao = st.selectbox(
            "🏷️ Função",
            _funcoes,
            key="filtro_funcao_func",
            help="Filtrar por cargo ou função",
        ) if len(_funcoes) > 2 else "Todas"

    _LIMIT_LISTA = 1000
    try:
        # .copy() — o df vem de cache; filtros/atribuições abaixo não podem
        # mutar o objeto cacheado compartilhado.
        df_funcs = _carregar_lista_funcionarios(_LIMIT_LISTA).copy()

        # Garante coluna telefone mesmo em bancos sem a coluna (fallback de segurança)
        if "telefone" not in df_funcs.columns:
            df_funcs["telefone"] = None

        # Aplica filtros
        if busca_nome and not df_funcs.empty:
            df_funcs = df_funcs[
                df_funcs["nome"].str.contains(busca_nome.strip().upper(), na=False, regex=False)
            ]
        if filtro_status != "Todos" and not df_funcs.empty:
            df_funcs = df_funcs[
                df_funcs["status"].str.strip().str.capitalize() == filtro_status
            ]
        if filtro_equipe != "Todas" and not df_funcs.empty and "equipe" in df_funcs.columns:
            df_funcs = df_funcs[
                df_funcs["equipe"].str.strip() == filtro_equipe
            ]
        if filtro_funcao != "Todas" and not df_funcs.empty and "funcao" in df_funcs.columns:
            df_funcs = df_funcs[
                df_funcs["funcao"].str.strip() == filtro_funcao
            ]

        if df_funcs.empty:
            if busca_nome or filtro_status != "Todos":
                st.info("🔍 Nenhum colaborador encontrado com os filtros aplicados.")
            else:
                st.info("Nenhum colaborador cadastrado ainda.")
            return

        _total_sem_filtro = len(df_funcs)
        st.caption(f"Exibindo {len(df_funcs)} colaborador(es)"
                   + (f" ⚠️ limite {_LIMIT_LISTA} atingido" if _total_sem_filtro >= _LIMIT_LISTA else ""))

        # ── Pré-carrega dados de férias para o semáforo de vencimento ─────────
        _ferias_status: dict = {}   # nome → {"cor": str, "label": str, "pct": float}
        try:
            _hoje_f = date.today()
            with get_connection() as _conn_fer_list:
                _df_fer_all = pd.read_sql(
                    "SELECT nome_funcionario, data_inicio, ciclo_inicio FROM ferias",
                    _conn_fer_list,
                )
                _df_adm_all = pd.read_sql(
                    "SELECT nome, data_admissao FROM funcionarios WHERE data_admissao IS NOT NULL",
                    _conn_fer_list,
                )
            _regs_fer: dict = {}
            for _nf, _ini_f, _ciclo_f in _df_fer_all.itertuples(index=False):
                _ini_d = pd.to_datetime(_ini_f, errors="coerce")
                if not pd.isna(_ini_d):
                    _regs_fer.setdefault(_nf, []).append((_ini_d.date(), _ciclo_f))
            _adm_map    = dict(zip(_df_adm_all["nome"], _df_adm_all["data_admissao"]))

            for _nome_f in df_funcs["nome"].tolist():
                _adm_d = pd.to_datetime(_adm_map.get(_nome_f), errors="coerce")
                if pd.isna(_adm_d) or _adm_d.date() > _hoje_f:
                    continue
                try:
                    _ferias_status[_nome_f] = _status_ferias(
                        _adm_d.date(), _regs_fer.get(_nome_f, []), _hoje_f)
                except Exception:
                    pass
        except Exception as _e_fer_pre:
            import logging as _log_fer
            _log_fer.getLogger(__name__).debug("ferias semáforo: %s", _e_fer_pre)

        # ── Paginação ─────────────────────────────────────────────────────
        # Cada cartão tem foto, popover e vários botões: montar todos (~37) a
        # cada clique custava ~300ms só de widgets do Streamlit. Busca e filtros
        # continuam valendo para a lista inteira; a página volta à 1 quando mudam.
        _POR_PAGINA = 12
        _n_paginas = max(1, -(-len(df_funcs) // _POR_PAGINA))
        _assinatura = (busca_nome, filtro_status, filtro_equipe, filtro_funcao)
        if st.session_state.get("_func_lista_filtros") != _assinatura:
            st.session_state["_func_lista_filtros"] = _assinatura
            st.session_state["func_lista_pagina"] = 1
        if st.session_state.get("func_lista_pagina", 1) > _n_paginas:
            st.session_state["func_lista_pagina"] = 1
        if _n_paginas > 1:
            # botões de página (1 clique) em vez de abrir uma lista suspensa
            _pagina = st.segmented_control(
                "Página",
                list(range(1, _n_paginas + 1)),
                key="func_lista_pagina",
                required=True,
            ) or 1
            _ini = (_pagina - 1) * _POR_PAGINA
            st.caption(f"Colaboradores {_ini + 1}–{min(_ini + _POR_PAGINA, len(df_funcs))} "
                       f"de {len(df_funcs)}")
            df_funcs = df_funcs.iloc[_ini:_ini + _POR_PAGINA]

        # ─────────────────────────────────────────────────────
        # 2a. CARTÕES
        # ─────────────────────────────────────────────────────
        for index, row in df_funcs.iterrows():
            status_limpo = str(row.get("status", "Ativo")).strip().capitalize()
            is_demitido  = status_limpo == "Demitido"

            cor_txt     = "#808495" if is_demitido else "var(--text-primary, #31333F)"
            bg_header   = "rgba(50,50,60,0.6)" if is_demitido else "var(--card-bg, #f8f9fb)"
            estilo_base = f"style='color: {cor_txt};'"

            data_adm      = str(row.get("data_admissao", "")).split(" ")[0]
            tel_raw       = str(row.get("telefone") or "").strip()
            tel_exibir    = _formatar_telefone(tel_raw)
            cpf_exibir    = cpf_para_exibicao(row.get("cpf")) or "—"
            contrat_val   = str(row.get("contratado_proprietario") or "").strip()
            contrat_label = contrat_val if contrat_val else "—"
            escala        = row.get("tipo_escala") or row.get("escala") or "N/A"
            try:
                sal_fmt = f"{formatar_moeda(float(row.get('salario_base') or row.get('salario') or 0.0))}"
            except (TypeError, ValueError):
                sal_fmt = "R$ 0,00"

            with st.container():
                badge_demitido = (
                    "&nbsp;&nbsp;<span style='font-size:0.75rem; background:#e74c3c; "
                    "color:#fff; border-radius:4px; padding:2px 6px;'>DEMITIDO</span>"
                    if is_demitido else ""
                )

                # ── Cabeçalho: foto + nome ────────────────────────────────
                foto_bytes = row.get("foto_bytes")
                col_foto, col_nome = st.columns([1, 12])
                with col_foto:
                    if foto_bytes and isinstance(foto_bytes, (bytes, bytearray)):
                        try:
                            st.image(foto_bytes, width=52)
                        except Exception:
                            st.markdown("👤")
                    else:
                        st.markdown(
                            "<div style='width:48px;height:52px;border-radius:6px;"
                            "background:#e8edf2;display:flex;align-items:center;"
                            "justify-content:center;font-size:1.6rem'>👤</div>",
                            unsafe_allow_html=True,
                        )
                with col_nome:
                    st.markdown(
                        f"""<div style="background-color:{bg_header}; padding:10px 15px;
                            border-radius:10px 10px 0 0; border:1px solid var(--border,#ddd); border-bottom:none;">
                            <h3 style="color:{cor_txt}; margin:0; font-size:1.2rem;">
                                {_html_mod.escape(str(row['nome']))}{badge_demitido}
                            </h3></div>""",
                        unsafe_allow_html=True,
                    )

                with st.container(border=True):
                    c_info, c_pdf_card, c_ficha, c_cnh, c_os, c_nr, c_edit, c_del = st.columns([4, 0.8, 0.8, 0.8, 0.8, 0.8, 0.7, 0.7])

                    with c_info:
                        d1, d2, d3 = st.columns(3)
                        with d1:
                            st.markdown(
                                f"<div {estilo_base}>🆔 <b>Matrícula CBO:</b> {row.get('matricula', '—') or '—'}</div>",
                                unsafe_allow_html=True,
                            )
                            st.markdown(
                                f"<div {estilo_base}>📄 <b>CPF:</b> {cpf_exibir}</div>",
                                unsafe_allow_html=True,
                            )
                            st.markdown(
                                f"<div {estilo_base}>🛠️ <b>Função:</b> {row.get('funcao', 'N/A') or 'N/A'}</div>",
                                unsafe_allow_html=True,
                            )
                            st.markdown(
                                f"<div {estilo_base}>🤝 <b>Contrat. Prop.:</b> {contrat_label}</div>",
                                unsafe_allow_html=True,
                            )
                        with d2:
                            st.markdown(
                                f"<div {estilo_base}>📅 <b>Admissão:</b> {data_adm or '—'}</div>",
                                unsafe_allow_html=True,
                            )
                            # Telefone com link WhatsApp
                            if tel_raw:
                                digits  = re.sub(r"\D", "", tel_raw)
                                wa_link = f"https://wa.me/55{digits}"
                                st.markdown(
                                    f"<div {estilo_base}>📱 <b>Telefone:</b> "
                                    f"<a href='{wa_link}' target='_blank' "
                                    f"style='color:#25D366;'>{tel_exibir} 💬</a></div>",
                                    unsafe_allow_html=True,
                                )
                            else:
                                st.markdown(
                                    f"<div {estilo_base}>📱 <b>Telefone:</b> —</div>",
                                    unsafe_allow_html=True,
                                )
                            if is_demitido:
                                data_dem_exibir = str(row.get("data_demissao", "") or "").split(" ")[0]
                                st.markdown(
                                    f"<div style='color:#c0392b;'>🚪 <b>Demissão:</b> {data_dem_exibir or '—'}</div>",
                                    unsafe_allow_html=True,
                                )
                            else:
                                st.markdown(
                                    f"<div {estilo_base}>👥 <b>Equipe:</b> {row.get('equipe', 'N/A') or 'N/A'}</div>",
                                    unsafe_allow_html=True,
                                )
                        with d3:
                            st.markdown(
                                f"<div {estilo_base}>💰 <b>Salário:</b> {sal_fmt}</div>",
                                unsafe_allow_html=True,
                            )
                            st.markdown(
                                f"<div {estilo_base}>📅 <b>Escala:</b> {escala}</div>",
                                unsafe_allow_html=True,
                            )
                            st.markdown(
                                f"<div {estilo_base}>🕒 <b>Turno:</b> {row.get('turno', 'N/A') or 'N/A'}</div>",
                                unsafe_allow_html=True,
                            )
                            # ── Semáforo de férias ────────────────────────
                            if not is_demitido:
                                _fs = _ferias_status.get(row["nome"])
                                if _fs:
                                    st.markdown(
                                        f"<div style='margin-top:6px;'>"
                                        f"<div style='font-size:.75rem;font-weight:600;"
                                        f"color:{_fs['cor']};'>"
                                        f"🏖️ Férias: {_fs['label']}</div>"
                                        f"<div style='background:var(--bg-secondary,#e8ecf0);border-radius:4px;"
                                        f"height:5px;margin-top:3px;overflow:hidden;'>"
                                        f"<div style='width:{_fs['pct']:.0f}%;height:100%;"
                                        f"background:{_fs['cor']};border-radius:4px;'>"
                                        f"</div></div></div>",
                                        unsafe_allow_html=True,
                                    )


                        _chave_pdf_card = f"_ficha_pdf_{row['nome']}"
                        if _chave_pdf_card not in st.session_state:
                            with st.popover("📄", help=f"Gerar PDF da ficha de {row['nome']}",
                                            width="stretch"):
                                st.markdown(f"**📄 Ficha de {row['nome'].split()[0]}**")
                                _cidade_key = f"_pdf_cidade_{index}"
                                _cidade_inp = st.text_input(
                                    "Cidade / Local para assinatura",
                                    value=st.session_state.get(_cidade_key, ""),
                                    placeholder="Ex: Iturama, MG",
                                    key=f"inp_cidade_{index}",
                                )
                                if st.button("🖨️ Gerar PDF", key=f"btn_pdf_{index}",
                                             type="primary", width="stretch"):
                                    st.session_state[_cidade_key] = _cidade_inp
                                    with st.spinner("Gerando..."):
                                        try:
                                            _pdf_ficha = _gerar_pdf_ficha_funcionario(
                                                dict(row),
                                                cidade=_cidade_inp.strip() if _cidade_inp else "",
                                            )
                                            st.session_state[_chave_pdf_card] = _pdf_ficha
                                            st.rerun()
                                        except Exception as _e_pfc:
                                            _exibir_erro(_e_pfc, "Funcionários")
                        else:
                            _nome_sf = re.sub(r"[^\w]", "_", row["nome"])[:40]
                            _st_download_button(
                                "⬇️ PDF",
                                data=st.session_state[_chave_pdf_card],
                                file_name=f"Ficha_{_nome_sf}.pdf",
                                mime="application/pdf",
                                key=f"dl_ficha_{index}",
                                width="stretch",
                                help="Baixar ficha PDF",
                            )
                            botao_imprimir_pdf(st.session_state[_chave_pdf_card], label="🖨️")
                            if st.button(
                                "🔄",
                                key=f"btn_pdf_reset_{index}",
                                help="Regerar PDF com nova cidade",
                                width="stretch",
                            ):
                                del st.session_state[_chave_pdf_card]
                                st.rerun()

                    with c_ficha:
                        if st.button("📁", key=f"btn_ficha_{index}",
                                     help=f"Abrir ficha de {row['nome']}"):
                            st.session_state["kitagawa_func_ativo"] = row["nome"]
                            st.session_state["_navegar_para_aba"] = "Ficha do Funcionário"
                            _nome_rec = row["nome"]
                            _rec_list = st.session_state.get("_func_recentes", [])
                            if _nome_rec in _rec_list:
                                _rec_list.remove(_nome_rec)
                            _rec_list.insert(0, _nome_rec)
                            st.session_state["_func_recentes"] = _rec_list[:5]
                            st.rerun()
                    with c_cnh:
                        if st.button("🚗", key=f"btn_cnh_{index}",
                                     help=f"CNH de {row['nome']}"):
                            st.session_state["kitagawa_func_ativo"] = row["nome"]
                            st.session_state["_navegar_para_aba"] = "CNH"
                            st.rerun()
                    with c_os:
                        if st.button("📋", key=f"btn_os_{index}",
                                     help=f"Ordem de Serviço de {row['nome']}"):
                            st.session_state["kitagawa_func_ativo"] = row["nome"]
                            st.session_state["_navegar_para_aba"] = "Ordem de Serviço"
                            st.rerun()
                    with c_nr:
                        if st.button("🎓", key=f"btn_nr_{index}",
                                     help=f"Cursos NR de {row['nome']}"):
                            st.session_state["kitagawa_func_ativo"] = row["nome"]
                            st.session_state["_navegar_para_aba"] = "Cursos NR"
                            st.rerun()
                    with c_edit:
                        if st.button("📝 Editar", key=f"btn_ed_{index}"):
                            st.session_state[f"editando_{row['nome']}"] = True
                            st.session_state["kitagawa_func_ativo"] = row["nome"]
                            st.rerun()
                        # ── Histórico de alterações ───────────────────────
                        if st.button("📋", key=f"btn_hist_{index}",
                                     help=f"Ver histórico de alterações de {row['nome']}"):
                            _chave_hist = f"_show_hist_{row['nome']}"
                            st.session_state[_chave_hist] = not st.session_state.get(_chave_hist, False)

                    # ── Painel de histórico inline ─────────────────────────
                    _chave_hist_panel = f"_show_hist_{row['nome']}"
                    if st.session_state.get(_chave_hist_panel, False):
                        with st.container(border=True):
                            st.markdown(f"**📋 Histórico de Alterações — {row['nome']}**")
                            try:
                                from utils.db_config import get_historico as _get_hist
                                with get_connection() as _conn_hist:
                                    _df_hist = pd.read_sql(
                                        """
                                        SELECT timestamp, acao, usuario,
                                               dados_antigos, dados_novos
                                        FROM historico_alteracoes
                                        WHERE tabela = 'funcionarios'
                                          AND (dados_novos LIKE ? OR dados_antigos LIKE ?)
                                        ORDER BY timestamp DESC LIMIT 50
                                        """,
                                        _conn_hist,
                                        params=[f"%{row['nome']}%", f"%{row['nome']}%"],
                                    )
                                if _df_hist.empty:
                                    st.info("Nenhuma alteração registrada para este colaborador.")
                                else:
                                    import json as _json
                                    for _, _hr in _df_hist.iterrows():
                                        _ts = str(_hr.get("timestamp",""))[:16]
                                        _acao = str(_hr.get("acao",""))
                                        _usr  = str(_hr.get("usuario","") or "sistema")
                                        _ico  = {"CREATE":"🟢","UPDATE":"🔵","DELETE":"🔴"}.get(_acao,"⚪")
                                        with st.expander(
                                            f"{_ico} {_acao} · {_ts} · por {_usr}",
                                            expanded=False,
                                        ):
                                            _col_a, _col_n = st.columns(2)
                                            with _col_a:
                                                st.caption("Antes")
                                                try:
                                                    _dados_a = _json.loads(_hr["dados_antigos"] or "{}")
                                                    for _k, _v in _dados_a.items():
                                                        st.text(f"{_k}: {_v}")
                                                except Exception:
                                                    st.text(_hr.get("dados_antigos") or "—")
                                            with _col_n:
                                                st.caption("Depois")
                                                try:
                                                    _dados_n = _json.loads(_hr["dados_novos"] or "{}")
                                                    for _k, _v in _dados_n.items():
                                                        st.text(f"{_k}: {_v}")
                                                except Exception:
                                                    st.text(_hr.get("dados_novos") or "—")
                            except Exception as _e_hist:
                                st.warning(f"Histórico indisponível: {_e_hist}")
                            if st.button("✖ Fechar histórico", key=f"btn_hist_close_{index}"):
                                st.session_state[_chave_hist_panel] = False
                                st.rerun()

                    with c_del:
                        _chave_pede_conf = f"pede_conf_excluir_{row['nome']}"
                        _chave_nome_conf = f"nome_conf_excluir_{row['nome']}"

                        # Passo 1 — botão abre confirmação inline (sem popover)
                        if not st.session_state.get(_chave_pede_conf, False):
                            if st.button("🗑️", key=f"btn_del_{index}", help="Excluir funcionário"):
                                st.session_state[_chave_pede_conf] = True
                                st.session_state[_chave_nome_conf] = row["nome"]
                                st.rerun()
                        else:
                            # Passo 2 — confirmação explícita: nome diferente para cada func
                            # Garante que só o botão deste funcionário confirma a exclusão
                            _nome_alvo = st.session_state.get(_chave_nome_conf, "")
                            st.error(f"⚠️ Excluir **{_nome_alvo}**?")
                            _cc1, _cc2 = st.columns(2)
                            if _cc1.button("✅ Sim, excluir", key=f"btn_conf_del_{index}",
                                           type="primary", width="stretch"):
                                try:
                                    with get_connection() as conn_del:
                                        conn_del.execute(
                                            "DELETE FROM funcionarios WHERE nome=?",
                                            (_nome_alvo,),
                                        )
                                    _invalidar_cache()
                                    # Limpa os estados de confirmação antes de rerun
                                    st.session_state.pop(_chave_pede_conf, None)
                                    st.session_state.pop(_chave_nome_conf, None)
                                    st.success(f"Funcionário {_nome_alvo} excluído.")
                                    st.rerun()
                                except Exception as _e_del:
                                    _exibir_erro(_e_del, "Funcionários")
                            if _cc2.button("❌ Cancelar", key=f"btn_canc_del_{index}",
                                           width="stretch"):
                                st.session_state.pop(_chave_pede_conf, None)
                                st.session_state.pop(_chave_nome_conf, None)
                                st.rerun()

                # ─────────────────────────────────────────────────
                # 2b. FORMULÁRIO DE EDIÇÃO INLINE
                # ─────────────────────────────────────────────────
                if st.session_state.get(f"editando_{row['nome']}", False):
                    with st.form(key=f"form_ed_{index}"):
                        st.info(f"✏️ Editando: **{row['nome']}**")

                        novo_nome_input = st.text_input(
                            "Nome Completo", value=row["nome"],
                            help="Nome completo conforme carteira de trabalho",
                        )

                        # Linha: Função, Matrícula, CPF, Admissão
                        e1, e2, e3, e4 = st.columns(4)
                        nova_func = e1.text_input("Função", value=row.get("funcao", "") or "",
                                                  help="Ex: Tratorista, Operador de Máquinas, Auxiliar Agrícola")
                        nova_mat  = e2.text_input("Matrícula CBO", value=row.get("matricula", "") or "",
                                                  help="Código CBO da função (opcional)")
                        novo_cpf  = e3.text_input(
                            "CPF",
                            value=decifrar_cpf(row.get("cpf")) or "",
                            placeholder="000.000.000-00",
                            help="CPF sem pontos ou traços — será validado automaticamente",
                        )
                        nova_adm  = e4.text_input(
                            "📅 Admissão (DD-MM-AAAA)",
                            value=_fmt_data_br(row.get("data_admissao", "")),
                            placeholder="DD-MM-AAAA",
                            help="Ex: 15-05-2022",
                        )

                        # Linha: Turno, Equipe, Escala, Status
                        e5, e6, e7, e8 = st.columns(4)
                        opcoes_turno = ["T.A", "T.B", "ADM"]
                        turno_atual  = row.get("turno", "T.A") or "T.A"
                        if turno_atual not in opcoes_turno:
                            turno_atual = "T.B"
                        idx_turno  = opcoes_turno.index(turno_atual)
                        novo_turno = e5.selectbox("Turno", opcoes_turno, index=idx_turno,
                                                   help="T.A = manhã/tarde · T.B = tarde/noite · ADM = administrativo")
                        nova_eq    = e6.text_input("Equipe", value=row.get("equipe", "") or "",
                                                   help="Nome da equipe ou setor (ex: Colheita, Plantio)")

                        from config import Config
                        opcoes_escala = list(Config.schedule.ESCALAS_DISPONIVEIS)
                        escala_atual  = str(row.get("tipo_escala") or row.get("escala") or "5x2").strip()
                        idx_escala    = next(
                            (i for i, opt in enumerate(opcoes_escala) if opt.lower() == escala_atual.lower()),
                            None,
                        )
                        # Escala fora da lista (ex.: "5X2", "4X2" do banco) entra como opção:
                        # antes caía no índice 2 (12x36) e o Salvar trocava a escala sem ninguém ver.
                        if idx_escala is None:
                            opcoes_escala.insert(0, escala_atual)
                            idx_escala = 0
                        nova_esc    = e7.selectbox("Escala", opcoes_escala, index=idx_escala,
                                                    help="Escala de trabalho definida no contrato")
                        novo_status = e8.selectbox(
                            "Status",
                            ["Ativo", "Demitido"],
                            index=1 if is_demitido else 0,
                            help="Demitido oculta o colaborador dos relatórios ativos",
                        )

                        # Linha: Salário, Telefone, Contratado Proprietário
                        f9, f10, f11 = st.columns([1, 1, 1.5])
                        try:
                            val_salario = float(row.get("salario_base") or row.get("salario") or 0.0)
                        except (TypeError, ValueError):
                            val_salario = 0.0
                        novo_sal = f9.number_input("Salário Base (R$)", value=val_salario, step=100.0,
                                                   help="Salário mensal bruto. Base para holerite, FGTS e rescisão.")

                        tel_atual = str(row.get("telefone") or "").strip()
                        novo_tel  = f10.text_input(
                            "📱 Telefone / WhatsApp",
                            value=_formatar_telefone(tel_atual) if tel_atual else "",
                            placeholder="(99) 99999-9999",
                            help="Com DDD. Usado para envio de holerite via WhatsApp.",
                        )
                        nova_contrat = f11.text_input(
                            "🤝 Contratado pelo Proprietário",
                            value=str(row.get("contratado_proprietario") or "").strip(),
                            placeholder="Nome do proprietário (opcional)",
                            help="Para fazendas com múltiplos proprietários — identifica quem contratou diretamente.",
                        )

                        novo_email = st.text_input(
                            "✉️ E-mail", value=str(row.get("email") or "").strip(),
                            placeholder="nome@exemplo.com", key=f"ed_email_{index}",
                            help="Para enviar aviso e recibo de férias, contrato e outros documentos.",
                        )

                        # ── Data de nascimento ────────────────────────────
                        nova_data_nasc = st.text_input(
                            "🎂 Data de Nascimento (DD-MM-AAAA)",
                            value=_fmt_data_br(row.get("data_nascimento", "")),
                            placeholder="DD-MM-AAAA",
                            help="Ex: 15-05-1990. Usado para alertas de aniversário.",
                            key=f"ed_nasc_{index}",
                        )

                        # ── Foto do funcionário (opcional) ─────────────────
                        st.markdown("**📷 Foto do Funcionário** *(opcional)*")
                        _foto_col1, _foto_col2 = st.columns([1, 2])
                        with _foto_col1:
                            # Exibe foto atual se houver
                            _foto_atual = row.get("foto_bytes")
                            if _foto_atual:
                                try:
                                    st.image(
                                        _foto_atual,
                                        caption="Foto atual",
                                        width=120,
                                    )
                                except Exception:
                                    st.caption("Foto inválida")
                            else:
                                st.markdown(
                                    "<div style='width:100px;height:120px;border:2px dashed #ccc;"
                                    "border-radius:8px;display:flex;align-items:center;"
                                    "justify-content:center;color:#aaa;font-size:.8rem'>Sem foto</div>",
                                    unsafe_allow_html=True,
                                )
                        with _foto_col2:
                            nova_foto_upload = st.file_uploader(
                                "Enviar nova foto",
                                type=["jpg", "jpeg", "png", "webp"],
                                key=f"ed_foto_{index}",
                                help="JPG ou PNG, máx. 2 MB. A foto fica salva no banco de dados.",
                                label_visibility="collapsed",
                            )
                            if nova_foto_upload is not None:
                                _tam_kb = nova_foto_upload.size / 1024
                                if _tam_kb > 2048:
                                    st.warning("⚠️ Foto muito grande. Use imagens menores que 2 MB.")
                                    nova_foto_upload = None
                                else:
                                    st.image(nova_foto_upload, caption="Pré-visualização", width=120)
                            if _foto_atual and st.checkbox(
                                "🗑️ Remover foto atual", key=f"ed_rm_foto_{index}"
                            ):
                                nova_foto_upload = b""  # flag para remover

                        # ── Novos campos do Roteiro de Admissão ──────────
                        with st.expander("📄 Documentos e Dados Complementares", expanded=True):
                            st.markdown(
                                "<div style='font-size:11px;font-weight:700;letter-spacing:.7px;"
                                "text-transform:uppercase;color:var(--accent,#1d74e7);margin-bottom:8px'>"
                                "📄 CTPS / PIS</div>",
                                unsafe_allow_html=True,
                            )
                            ed1, ed2, ed3 = st.columns([2, 1.5, 1])
                            novo_rg    = ed1.text_input("RG", value=str(row.get("rg") or ""))
                            novo_rg_uf = ed2.text_input("UF do RG", value=str(row.get("rg_uf") or ""))
                            novo_pis   = ed3.text_input("PIS/NIT", value=str(row.get("pis") or ""))

                            ed4, ed5, ed6 = st.columns([3, 1.5, 1.5])
                            novo_titulo = ed4.text_input("Título de Eleitor", value=str(row.get("titulo_eleitor") or ""))
                            novo_zona   = ed5.text_input("Zona", value=str(row.get("zona_eleitoral") or ""))
                            novo_secao  = ed6.text_input("Seção", value=str(row.get("secao_eleitoral") or ""))

                            ed7, ed8 = st.columns(2)
                            _opcoes_grau = ["Analfabeto","Fundamental Incompleto","Fundamental Completo",
                                            "Médio Incompleto","Médio Completo","Superior Incompleto",
                                            "Superior Completo","Pós-Graduação"]
                            _grau_atual = str(row.get("grau_instrucao") or "Fundamental Incompleto")
                            _idx_grau   = _opcoes_grau.index(_grau_atual) if _grau_atual in _opcoes_grau else 1
                            novo_grau  = ed7.selectbox("Grau de Instrução", _opcoes_grau, index=_idx_grau, key=f"ed_grau_{index}")
                            _opcoes_ecivil = ["Solteiro(a)","Casado(a)","Divorciado(a)","Viúvo(a)","União Estável"]
                            _ecivil_atual  = str(row.get("estado_civil") or "Solteiro(a)")
                            _idx_ecivil    = _opcoes_ecivil.index(_ecivil_atual) if _ecivil_atual in _opcoes_ecivil else 0
                            novo_ecivil = ed8.selectbox("Estado Civil", _opcoes_ecivil, index=_idx_ecivil, key=f"ed_ecivil_{index}")

                            st.markdown(
                                "<div style='font-size:11px;font-weight:700;letter-spacing:.7px;"
                                "text-transform:uppercase;color:var(--accent,#1d74e7);margin:10px 0 8px'>"
                                "📄 CTPS</div>",
                                unsafe_allow_html=True,
                            )
                            ed9, ed10, ed11 = st.columns([2, 1.5, 1])
                            novo_ctps      = ed9.text_input("CTPS Nº", value=str(row.get("ctps") or ""))
                            novo_ctps_ser  = ed10.text_input("Série CTPS", value=str(row.get("ctps_serie") or ""))
                            novo_ctps_uf   = ed11.text_input("UF CTPS", value=str(row.get("ctps_uf") or ""))

                            st.markdown(
                                "<div style='font-size:11px;font-weight:700;letter-spacing:.7px;"
                                "text-transform:uppercase;color:var(--accent,#1d74e7);margin:10px 0 8px'>"
                                "📍 Contato e Endereço</div>",
                                unsafe_allow_html=True,
                            )
                            novo_endereco  = st.text_input("Endereço", value=str(row.get("endereco") or ""))
                            novo_horario   = st.text_input("Horário de Trabalho", value=str(row.get("horario_trabalho") or ""))
                            novo_sindicato = st.text_input("Sindicato", value=str(row.get("sindicato") or ""))

                            st.markdown(
                                "<div style='font-size:11px;font-weight:700;letter-spacing:.7px;"
                                "text-transform:uppercase;color:var(--accent,#1d74e7);margin:10px 0 8px'>"
                                "📝 Complementares</div>",
                                unsafe_allow_html=True,
                            )
                            ed12, ed13, ed14 = st.columns([1, 2, 1])
                            _opcoes_agente = ["Não","Sim"]
                            _agente_atual  = str(row.get("agente_nocivo") or "Não").replace("Nao","Não")
                            _idx_agente    = 1 if _agente_atual == "Sim" else 0
                            novo_agente    = ed12.selectbox("Agente Nocivo", _opcoes_agente, index=_idx_agente, key=f"ed_agente_{index}")
                            novo_ag_qual   = ed13.text_input("Qual agente", value=str(row.get("agente_nocivo_qual") or ""), disabled=(novo_agente == "Não"))
                            novo_dep       = ed14.number_input("Dep. Sal.Família", min_value=0, max_value=20,
                                                               value=int(row.get("dependentes_salario_familia") or 0),
                                                               key=f"ed_dep_{index}")

                            _opcoes_reside = ["Não","Sim"]
                            _reside_atual  = str(row.get("reside_propriedade") or "Não").replace("Nao","Não")
                            _idx_reside    = 1 if _reside_atual == "Sim" else 0
                            novo_reside    = st.selectbox("Reside na Propriedade", _opcoes_reside, index=_idx_reside, key=f"ed_reside_{index}")

                            _opcoes_tsal = ["Mensal","Por Hora","Quinzenal","Comissão"]
                            _tsal_atual  = str(row.get("tipo_salario") or "Mensal")
                            _idx_tsal    = _opcoes_tsal.index(_tsal_atual) if _tsal_atual in _opcoes_tsal else 0
                            novo_tsal    = st.selectbox("Tipo de Salário", _opcoes_tsal, index=_idx_tsal, key=f"ed_tsal_{index}")

                        # Data de demissão (condicional)
                        data_dem_atual = str(row.get("data_demissao", "") or "").strip()
                        nova_data_dem  = None
                        if novo_status == "Demitido" or is_demitido:
                            try:
                                val_dem = (
                                    date.fromisoformat(data_dem_atual)
                                    if data_dem_atual and len(data_dem_atual) == 10
                                    else date.today()
                                )
                            except ValueError:
                                val_dem = date.today()
                            nova_data_dem = st.date_input(
                                "📅 Data da Demissão",
                                value=val_dem,
                                format="DD/MM/YYYY",
                                key=f"data_dem_{index}",
                                help="Data de saída do colaborador da empresa.",
                            )

                        col_salvar, col_cancelar = st.columns([1, 1])
                        salvar_clicked   = col_salvar.form_submit_button("✅ Atualizar Dados", type="primary")
                        cancelar_clicked = col_cancelar.form_submit_button("❌ Cancelar")

                        if cancelar_clicked:
                            st.session_state[f"editando_{row['nome']}"] = False
                            st.rerun()

                        if salvar_clicked:
                            with st.spinner("⏳ Salvando alterações..."):
                             try:
                                # ✅ FIX BUG #13: validar CPF antes de cifrar e salvar.
                                # No fluxo de cadastro (novo funcionário) havia validação,
                                # mas no fluxo de edição o CPF era cifrado sem checar se
                                # os dígitos verificadores estavam corretos.
                                novo_cpf_strip = (novo_cpf or "").strip()
                                if novo_cpf_strip and not _validar_cpf_formato(novo_cpf_strip):
                                    st.error(
                                        "❌ CPF inválido. Verifique os dígitos e tente novamente. "
                                        "Formato esperado: 000.000.000-00"
                                    )
                                    st.stop()

                                status_final = str(novo_status).strip().capitalize() if novo_status else "Ativo"
                                f_nome  = str(novo_nome_input).strip().upper() if novo_nome_input else row["nome"]
                                f_func  = str(nova_func).upper().strip() if nova_func else "NÃO INFORMADO"
                                f_mat   = str(nova_mat).strip() if nova_mat else None
                                f_eq    = str(nova_eq).upper().strip() if nova_eq else "GERAL"
                                f_esc   = str(nova_esc).upper() if nova_esc else "5X2"
                                f_turno = str(novo_turno) if novo_turno else "T.A"
                                f_sal   = novo_sal if novo_sal is not None else 0.0
                                f_tel   = re.sub(r"\D", "", novo_tel) if novo_tel else None
                                f_data_dem = (
                                    nova_data_dem.strftime("%Y-%m-%d")
                                    if nova_data_dem and status_final == "Demitido"
                                    else (None if status_final == "Ativo" else data_dem_atual or None)
                                )

                                def _limpa(v):
                                    s = str(v or "").strip()
                                    return s if s and s not in ("None","nan") else None

                                # Processa foto
                                _foto_bytes_novo = None
                                _foto_mime_novo = None
                                if nova_foto_upload is not None:
                                    if nova_foto_upload == b"":
                                        # Remover foto
                                        _foto_bytes_novo = b""
                                        _foto_mime_novo = None
                                    elif hasattr(nova_foto_upload, 'read'):
                                        _foto_bytes_novo = nova_foto_upload.read()
                                        _foto_mime_novo = nova_foto_upload.type or "image/jpeg"

                                with get_connection() as conn_up:
                                    # UPDATE principal
                                    conn_up.execute(
                                        """
                                        UPDATE funcionarios
                                        SET nome=?, status=?, funcao=?, matricula=?,
                                            data_admissao=?, equipe=?, salario_base=?,
                                            tipo_escala=?, turno=?, data_demissao=?,
                                            cpf=?, contratado_proprietario=?, telefone=?,
                                            data_nascimento=?,
                                            rg=?, rg_uf=?, pis=?,
                                            titulo_eleitor=?, zona_eleitoral=?, secao_eleitoral=?,
                                            grau_instrucao=?, estado_civil=?,
                                            ctps=?, ctps_serie=?, ctps_uf=?,
                                            endereco=?, horario_trabalho=?, sindicato=?,
                                            agente_nocivo=?, agente_nocivo_qual=?,
                                            dependentes_salario_familia=?,
                                            reside_propriedade=?, tipo_salario=?
                                        WHERE nome=?
                                        """,
                                        (
                                            f_nome, status_final, f_func, f_mat,
                                            _parse_data_iso(nova_adm), f_eq, f_sal, f_esc, f_turno,
                                            f_data_dem,
                                            cifrar_cpf(novo_cpf.strip()) if novo_cpf else None,
                                            nova_contrat.strip().upper() if nova_contrat else None,
                                            f_tel,
                                            _parse_data_iso(nova_data_nasc) if nova_data_nasc and nova_data_nasc.strip() else None,
                                            _limpa(novo_rg), _limpa(novo_rg_uf), _limpa(novo_pis),
                                            _limpa(novo_titulo), _limpa(novo_zona), _limpa(novo_secao),
                                            novo_grau, novo_ecivil,
                                            _limpa(novo_ctps), _limpa(novo_ctps_ser), _limpa(novo_ctps_uf),
                                            _limpa(novo_endereco), _limpa(novo_horario), _limpa(novo_sindicato),
                                            novo_agente, _limpa(novo_ag_qual) if novo_agente == "Sim" else None,
                                            int(novo_dep),
                                            novo_reside, novo_tsal,
                                            row["nome"],
                                        ),
                                    )
                                    try:  # coluna da migração 4.15: banco antigo segue sem e-mail
                                        conn_up.execute("UPDATE funcionarios SET email=? WHERE nome=?",
                                                        ((novo_email or "").strip().lower() or None, f_nome))
                                    except Exception as _e_em:
                                        logger.warning("edição: e-mail não gravado: %s", _e_em)
                                    # Foto: UPDATE separado (BLOB pode ser grande)
                                    if _foto_bytes_novo is not None:
                                        conn_up.execute(
                                            "UPDATE funcionarios SET foto_bytes=?, foto_mime=? WHERE nome=?",
                                            (
                                                _foto_bytes_novo if _foto_bytes_novo != b"" else None,
                                                _foto_mime_novo,
                                                f_nome,
                                            ),
                                        )

                                # ✅ MELHORIA: registrar automaticamente no histórico salarial
                                # quando o salário base for alterado — antes apenas o módulo
                                # historico_salarial.py registrava manualmente.
                                import math as _math
                                if not _math.isclose(val_salario, f_sal, rel_tol=1e-9) and f_sal > 0:
                                    try:
                                        from utils.historico_salarial import registrar_reajuste as _reg_reaj
                                        from utils.auth import usuario_logado as _usr_logado
                                        _resp = _usr_logado() or ""
                                        _reg_reaj(
                                            nome=row["nome"],
                                            salario_anterior=val_salario,
                                            salario_novo=f_sal,
                                            motivo="Edição de cadastro",
                                            responsavel=_resp,
                                        )
                                    except Exception as _e_hs:
                                        logger.warning("funcionarios: falha ao registrar histórico salarial — %s", _e_hs)

                                st.success(f"✅ Dados de **{row['nome']}** atualizados com sucesso!")
                                st.session_state[f"editando_{row['nome']}"] = False
                                _invalidar_cache()
                                if status_final == "Demitido":
                                    st.session_state["_rescisao_alerta"] = f_nome
                                st.rerun()
                             except Exception as e_up:
                                st.error(f"❌ Erro na atualização: {e_up}")

    except Exception as e:
        _exibir_erro(e, "Funcionários")
